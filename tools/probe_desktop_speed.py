"""Real-speech check for the desktop WSOLA speed adaptation.

For each playback speed we synthesise normal 1x speech with edge-tts, compress
it with WSOLA (so 1.5x/2x/3x are physically exact, not TTS rate presets), then
feed the fast audio and its WSOLA-normalised version to the same local
faster-whisper model and compare character error rates.  Developer probe only.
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


class _Compressor(TimeStretchNormalizer):
    """WSOLA in the opposite direction: make clean speech faster."""

    MIN_SPEED = 0.25
    MAX_SPEED = 3.0
    ENABLE_THRESHOLD = 0.01

    @classmethod
    def clamp_speed(cls, speed: float) -> float:
        return max(cls.MIN_SPEED, min(cls.MAX_SPEED, float(speed)))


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


def compress_speed(audio: np.ndarray, factor: float) -> np.ndarray:
    compressor = _Compressor(1.0 / factor)
    outputs: list[np.ndarray] = []
    for start in range(0, int(audio.size), 1003):
        outputs.append(compressor.process(audio[start : start + 1003]))
    outputs.append(compressor.flush())
    return np.concatenate(outputs)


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

    mp3 = OUT_DIR / "tts_1.0x.mp3"
    asyncio.run(synth("+0%", mp3))
    clean = decode_audio(str(mp3), sampling_rate=SAMPLE_RATE).astype(np.float32)

    failures = 0
    for speed in (1.5, 2.0, 3.0):
        raw = compress_speed(clean, speed)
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
            f"speed={speed:.2f}x clean={clean.size / SAMPLE_RATE:.1f}s "
            f"raw={raw.size / SAMPLE_RATE:.1f}s adapted={adapted.size / SAMPLE_RATE:.1f}s "
            f"(expected {expected / SAMPLE_RATE:.1f}s) "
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
        if abs(adapted.size - clean.size) > clean.size * 0.01:
            failures += 1
            print("  adapted audio drifted far from original duration", flush=True)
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
