"""Dev helper: synthesize Chinese test clips with edge-tts and convert to WAV.

Requires the optional ``edge-tts`` package (not needed by LiveSub at runtime).
"""

from __future__ import annotations

import asyncio
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

VOICE = "zh-CN-XiaoxiaoNeural"
RATE = 48000
LINES = [
    "大家好，欢迎来到本期视频。今天我们聊聊人工智能字幕。",
    "这是一段用来测试实时语音识别的中文语音。",
    "今晚八点，我们会在电影院门口见面，不要迟到。",
    "画面很精彩，配乐也很好听，希望字幕能够准确显示。",
    "感谢观看，记得点赞、收藏并关注我们，下期再见。",
]


def _write_wav(path: Path, mono: np.ndarray, rate: int = RATE, channels: int = 2) -> None:
    pcm = np.clip(mono, -1.0, 1.0)
    pcm16 = (pcm * 32767.0).astype("<i2")
    data = np.repeat(pcm16[:, None], channels, axis=1)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(data.tobytes())


async def _synth() -> None:
    import edge_tts

    out_dir = ROOT / "test_audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    from faster_whisper.audio import decode_audio

    clips: list[np.ndarray] = []
    for index, text in enumerate(LINES, start=1):
        mp3 = out_dir / f"line_{index:02d}.mp3"
        wav = out_dir / f"line_{index:02d}.wav"
        await edge_tts.Communicate(text, VOICE).save(str(mp3))
        audio = decode_audio(str(mp3), sampling_rate=RATE)
        _write_wav(wav, audio)
        clips.append(audio.astype(np.float32))
        print(f"WROTE {wav} ({len(audio) / RATE:.1f}s)", flush=True)

    gap = np.zeros(int(RATE * 0.45), dtype=np.float32)
    joined = np.concatenate([np.concatenate([clip, gap]) for clip in clips])
    long_wav = out_dir / "long_dialogue.wav"
    _write_wav(long_wav, joined)
    print(f"WROTE {long_wav} ({len(joined) / RATE:.1f}s)", flush=True)

    # A 16 kHz mono copy for direct ASR tests without loopback.
    decoded = decode_audio(str(long_wav), sampling_rate=16000)
    _write_wav(out_dir / "long_dialogue_16k_mono.wav", decoded, rate=16000, channels=1)

    # The TTS engine clamps "+200%" to about 2x, so only generate a 2x copy here.
    # True 1.5x/2x/3x comparison audio is produced by physically time-compressing
    # normal speech inside tools/probe_desktop_speed.py.
    joined_text = "".join(LINES)
    fast_mp3 = out_dir / "long_dialogue_2x.mp3"
    fast_wav = out_dir / "long_dialogue_2x.wav"
    await edge_tts.Communicate(joined_text, VOICE, rate="+100%").save(str(fast_mp3))
    fast_audio = decode_audio(str(fast_mp3), sampling_rate=RATE)
    _write_wav(fast_wav, fast_audio)
    print(f"WROTE {fast_wav} ({len(fast_audio) / RATE:.1f}s, 2x)", flush=True)


if __name__ == "__main__":
    asyncio.run(_synth())
