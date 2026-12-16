"""Real-speech check for the desktop WSOLA speed adaptation.

For each playback speed we synthesise speech with edge-tts at that speaking
rate, feed the raw audio and the WSOLA-normalised audio to the same local
faster-whisper model, and compare character error rates.  This is a developer
probe, not part of the running app.
"""

from __future__ import annotations

import asyncio
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import edge_tts  # noqa: E402
from faster_whisper.audio import decode_audio  # noqa: E402

from livesub.speech_vad import SileroSpeechDetector  # noqa: E402
from livesub.timescale import TimeStretchNormalizer  # noqa: E402
from livesub.transcriber import Transcriber, to_simplified  # noqa: E402
from livesub.vad import StreamingSegmenter  # noqa: E402

OUT_DIR = ROOT / "test_audio" / "speed_desktop"
SAMPLE_RATE = 16000
VOICE = "zh-CN-XiaoxiaoNeural"

SENTENCES = [
    "大家好，欢迎来到本期视频。今天我们聊聊人工智能字幕。",
    "这是一段用来测试实时语音识别的中文语音。",
    "今晚八点，我们会在电影院门口见面，不要迟到。",
    "画面很精彩，配乐也很好听，希望字幕能够准确显示。",
    "感谢观看，记得点赞、收藏并关注我们，下期再见。",
]
REFERENCE = "".join(SENTENCES)


def normalize(text: str) -> str:
    text = to_simplified(text)
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text)


def edit_distance(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, 1):
        current = [i]
        for j, char_b in enumerate(b, 1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (char_a != char_b),
                )
            )
        previous = current
    return previous[-1]


def cer(reference: str, hypothesis: str) -> float:
    ref = normalize(reference)
    hyp = normalize(hypothesis)
    return edit_distance(ref, hyp) / max(1, len(ref))


async def synth(rate: str, path: Path) -> None:
    communicate = edge_tts.Communicate("".join(SENTENCES), VOICE, rate=rate)
    await communicate.save(str(path))


def normalize_speed(audio: np.ndarray, speed: float) -> np.ndarray:
    normalizer = TimeStretchNormalizer(speed)
    outputs: list[np.ndarray] = []
    for start in range(0, int(audio.size), 1003):
        outputs.append(normalizer.process(audio[start : start + 1003]))
    outputs.append(normalizer.flush())
    return np.concatenate(outputs)


def stream_transcribe(
    audio: np.ndarray, transcriber: Transcriber
) -> tuple[int, list[str]]:
    """Run the same 512-sample Silero VAD stream the app uses."""
    detector = SileroSpeechDetector()
    segmenter = StreamingSegmenter()
    finals: list[str] = []
    partials = 0
    padded = np.zeros(audio.size + 512, dtype=np.float32)
    padded[: audio.size] = audio
    for offset in range(0, padded.size, 512):
        frame = padded[offset : offset + 512]
        if frame.size < 512:
            frame = np.pad(frame, (0, 512 - frame.size))
        events = segmenter.feed(frame, speech_prob=detector(frame))
        for event in events:
            if event.kind == "final":
                text = transcriber.transcribe(event.audio, partial=False).text
                if text:
                    finals.append(text)
            else:
                partials += 1
    for event in segmenter.flush():
        if event.kind == "final":
            text = transcriber.transcribe(event.audio, partial=False).text
            if text:
                finals.append(text)
    return partials, finals


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    transcriber = Transcriber(model_key="small", language="zh", prefer_gpu=True)
    transcriber.load()
    print(f"ASR backend: {transcriber.device_label}", flush=True)

    failures = 0
    for speed, rate in ((1.5, "+50%"), (2.0, "+100%"), (3.0, "+200%")):
        mp3 = OUT_DIR / f"tts_{speed:.1f}x.mp3"
        asyncio.run(synth(rate, mp3))
        raw = decode_audio(str(mp3), sampling_rate=SAMPLE_RATE).astype(np.float32)
        adapted = normalize_speed(raw, speed)
        expected = int(round(raw.size * speed))
        raw_result = transcriber.transcribe(raw, partial=False)
        adapted_result = transcriber.transcribe(adapted, partial=False)
        raw_error = cer(REFERENCE, raw_result.text)
        adapted_error = cer(REFERENCE, adapted_result.text)
        raw_partials, raw_finals = stream_transcribe(raw, transcriber)
        fit_partials, fit_finals = stream_transcribe(adapted, transcriber)
        raw_stream_error = cer(REFERENCE, "".join(raw_finals))
        fit_stream_error = cer(REFERENCE, "".join(fit_finals))
        print(
            f"speed={speed:.2f}x raw={raw.size / SAMPLE_RATE:.1f}s "
            f"adapted={adapted.size / SAMPLE_RATE:.1f}s (expected {expected / SAMPLE_RATE:.1f}s) "
            f"whisper_CER raw={raw_error:.3f} adapted={adapted_error:.3f}",
            flush=True,
        )
        print(
            f"  streaming VAD: raw finals={len(raw_finals)} CER={raw_stream_error:.3f}; "
            f"adapted finals={len(fit_finals)} CER={fit_stream_error:.3f}",
            flush=True,
        )
        print(f"  whole RAW: {raw_result.text}", flush=True)
        print(f"  whole FIT: {adapted_result.text}", flush=True)
        if adapted.size != expected:
            failures += 1
            print(f"  length mismatch: got {adapted.size}, expected {expected}", flush=True)
        if len(fit_finals) <= len(raw_finals):
            failures += 1
            print("  WSOLA did not restore sentence boundaries", flush=True)
        if fit_stream_error > raw_stream_error + 0.03:
            failures += 1
            print("  WSOLA streamed recognition degraded unexpectedly", flush=True)
        for index, line in enumerate(fit_finals, 1):
            print(f"    adapted final {index}: {line}", flush=True)

    print("SUMMARY (streaming subtitle segmentation with Silero VAD)", flush=True)
    print("SPEED_DESKTOP_OK" if failures == 0 else f"SPEED_DESKTOP_FAILURES={failures}")
    raise SystemExit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()
