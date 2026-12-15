"""Dev probe: does WSOLA time-stretching help real sped-up speech?

Generates Chinese speech at 1.5x and 2.0x with edge-tts (pitch preserved),
converts it with the same Java TimeStretchNormalizer used by the Android app,
then compares faster-whisper transcripts before/after the speed adaptation.
"""
from __future__ import annotations

import asyncio
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import edge_tts
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "tools" / "_speed_probe"
CLASSES = WORK / "classes"
MODEL = Path(os.environ.get("LIVESUB_WHISPER_MODEL", ROOT.parent / "LiveSub" / "models" / "faster-whisper-small"))
MODEL_CN = ROOT / "app" / "src" / "main" / "assets" / "model-cn"
JAVAC = os.environ.get("JAVAC") or shutil.which("javac") or r"C:\Program Files\Java\jdk-24\bin\javac.exe"
JAVA = os.environ.get("JAVA") or shutil.which("java") or r"C:\Program Files\Java\jdk-24\bin\java.exe"
TEXT = (
    "大家好，欢迎来到本期视频。今天我们聊聊人工智能字幕。"
    "这是一段用来测试实时语音识别的中文语音。"
    "今晚八点，我们会在电影院门口见面，不要迟到。"
    "画面很精彩，配乐也很好听，希望字幕能够准确显示。"
    "感谢观看，记得点赞、收藏并关注我们，下期再见。"
)


def normalize(text: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]", "", text).lower()


def edit_distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def write_wav(path: Path, samples: np.ndarray) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(samples.astype("<i2").tobytes())


def transcribe(model: WhisperModel, samples: np.ndarray) -> str:
    audio = samples.astype(np.float32) / 32768.0
    segments, _ = model.transcribe(audio, language="zh", beam_size=3, vad_filter=False,
                                   condition_on_previous_text=False)
    return "".join(segment.text for segment in segments).strip()


def short_path(path: Path) -> str:
    buffer = ctypes.create_unicode_buffer(1024)
    length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    return buffer.value if length else str(path)


def transcribe_vosk(model, pcm_bytes: bytes) -> str:
    recognizer = vosk.KaldiRecognizer(model, 16000)
    parts = []
    for offset in range(0, len(pcm_bytes), 3200):
        chunk = pcm_bytes[offset:offset + 3200]
        if recognizer.AcceptWaveform(chunk):
            parts.append(json.loads(recognizer.Result()).get("text", ""))
    parts.append(json.loads(recognizer.FinalResult()).get("text", ""))
    return " ".join(part for part in parts if part).strip()


def main() -> int:
    global vosk
    WORK.mkdir(parents=True, exist_ok=True)
    CLASSES.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        JAVAC, "-encoding", "UTF-8",
        "-d", str(CLASSES),
        str(ROOT / "app/src/main/java/com/livesub/mobile/TimeStretchNormalizer.java"),
        str(ROOT / "tools/TimeStretchCheck.java"),
    ], check=True)
    try:
        import torch
        torch_lib = Path(torch.__file__).parent / "lib"
        if torch_lib.is_dir():
            os.add_dll_directory(str(torch_lib))
            os.environ["PATH"] = str(torch_lib) + os.pathsep + os.environ.get("PATH", "")
    except Exception as error:
        print("torch DLL path not added:", error, flush=True)
    print("loading whisper...", flush=True)
    whisper = WhisperModel(str(MODEL), device="cuda", compute_type="float16")
    vosk_model = None
    try:
        import vosk
        try:
            vosk.SetLogLevel(-1)
        except Exception:
            pass
        print("loading vosk model...", flush=True)
        try:
            vosk_model = vosk.Model(short_path(MODEL_CN))
        except Exception:
            # Vosk 的 C 库在 Windows 上读不了含中文的模型路径，复制到 ASCII 临时目录。
            ascii_model = Path(tempfile.gettempdir()) / "livesub_vosk_model_cn"
            if not (ascii_model / "conf" / "model.conf").exists():
                shutil.copytree(MODEL_CN, ascii_model, dirs_exist_ok=True)
            vosk_model = vosk.Model(str(ascii_model))
    except Exception as error:
        print("vosk skipped:", repr(error), flush=True)

    for speed in (1.5, 2.0, 3.0):
        mp3 = WORK / f"speech_{speed}x.mp3"
        if not mp3.exists():
            rate = f"+{int(round((speed - 1) * 100))}%"
            print(f"synthesizing {speed}x ({rate})...", flush=True)
            asyncio.run(edge_tts.Communicate(TEXT, "zh-CN-XiaoxiaoNeural", rate=rate).save(str(mp3)))
        audio = decode_audio(str(mp3), sampling_rate=16000)
        raw_samples = np.clip(np.round(audio * 32768.0), -32768, 32767).astype("<i2")
        raw_path = WORK / f"raw_{speed}x.raw"
        fit_path = WORK / f"fit_{speed}x.raw"
        raw_path.write_bytes(raw_samples.tobytes())
        subprocess.run([
            JAVA, "-cp", str(CLASSES),
            "TimeStretchCheck", "raw", str(speed), str(raw_path), str(fit_path),
        ], check=True)
        fit_samples = np.frombuffer(fit_path.read_bytes(), dtype="<i2")
        write_wav(WORK / f"raw_{speed}x.wav", raw_samples)
        write_wav(WORK / f"fit_{speed}x.wav", fit_samples)

        raw_text = transcribe(whisper, raw_samples)
        fit_text = transcribe(whisper, fit_samples)
        print(f"\n=== speed {speed}x  raw={len(raw_samples)} samples ({len(raw_samples)/16000:.1f}s) "
              f"fit={len(fit_samples)} samples ({len(fit_samples)/16000:.1f}s)")
        print("expected :", TEXT)
        print("raw ASR  :", raw_text)
        print("fit ASR  :", fit_text)
        reference = normalize(TEXT)
        raw_cer = edit_distance(normalize(raw_text), reference) / len(reference)
        fit_cer = edit_distance(normalize(fit_text), reference) / len(reference)
        print(f"CER raw={raw_cer:.3f}  fit={fit_cer:.3f}")
        print("FIT_CLOSER_TO_EXPECTED:", fit_cer < raw_cer)
        if vosk_model is not None:
            raw_vosk = transcribe_vosk(vosk_model, raw_path.read_bytes())
            fit_vosk = transcribe_vosk(vosk_model, fit_path.read_bytes())
            raw_vosk_cer = edit_distance(normalize(raw_vosk), reference) / len(reference)
            fit_vosk_cer = edit_distance(normalize(fit_vosk), reference) / len(reference)
            print("vosk raw :", raw_vosk)
            print("vosk fit :", fit_vosk)
            print(f"VOSK CER raw={raw_vosk_cer:.3f}  fit={fit_vosk_cer:.3f}")
            print("VOSK_FIT_CLOSER_TO_EXPECTED:", fit_vosk_cer < raw_vosk_cer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
