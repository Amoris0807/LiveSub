"""Isolated end-to-end probe: play to one output endpoint and capture its loopback."""

from __future__ import annotations

import sys
import threading
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pyaudiowpatch as pa
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from livesub.audio_capture import list_loopback_devices
from livesub.engine import RecognitionEngine


def find_render_index(p: pa.PyAudio, name: str) -> int | None:
    wasapi = p.get_host_api_info_by_type(pa.paWASAPI)
    wanted = name.replace(" [Loopback]", "").strip()
    for i in range(p.get_device_count()):
        info = p.get_device_info_by_index(i)
        if int(info.get("hostApi", -1)) != int(wasapi["index"]):
            continue
        if info.get("isLoopbackDevice"):
            continue
        if int(info.get("maxOutputChannels", 0)) <= 0:
            continue
        if str(info.get("name", "")).replace(" [Loopback]", "").strip() == wanted:
            return i
    return None


def play_wav_to_device(wav_path: Path, device_name: str) -> None:
    p = pa.PyAudio()
    try:
        index = find_render_index(p, device_name)
        if index is None:
            print("no render endpoint for", device_name, flush=True)
            return
        with wave.open(str(wav_path), "rb") as f:
            channels = f.getnchannels()
            rate = f.getframerate()
            width = f.getsampwidth()
            pcm = f.readframes(f.getnframes())
        if width != 2:
            print("expected 16-bit wav", flush=True)
            return
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        stream = p.open(
            format=pa.paFloat32,
            channels=channels,
            rate=rate,
            output=True,
            output_device_index=index,
        )
        block = rate // 20
        for i in range(0, len(audio), block * channels):
            stream.write(audio[i : i + block * channels].tobytes())
        stream.stop_stream()
        stream.close()
    finally:
        p.terminate()


def main() -> int:
    wav = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "test_audio" / "long_dialogue.wav"
    sensitivity = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    language = sys.argv[3] if len(sys.argv) > 3 else "zh"
    app = QCoreApplication(sys.argv[:1])
    engine = RecognitionEngine()
    started = time.monotonic()
    finals: list[str] = []
    partials = 0

    def log(*parts) -> None:
        print(f"[{time.monotonic() - started:5.1f}s]", *parts, flush=True)

    devices = list_loopback_devices()
    if not devices:
        log("NO LOOPBACK DEVICES")
        return 2
    device = next((d for d in devices if "H25T7" in d.name), devices[0])
    if device.is_default and len(devices) > 1:
        device = next((d for d in devices if not d.is_default), device)
    log("target", device.name, "default=", device.is_default)
    log("model loading")

    engine.model_loaded.connect(lambda t, k, d, n: log("MODEL_READY", t, k, d, n))
    engine.model_load_failed.connect(lambda t, k, e: log("MODEL_FAILED", t, k, e))
    engine.model_needs_download.connect(lambda t, k: log("MODEL_MISSING", t, k))
    engine.status_message.connect(lambda text, level: log("STATUS", level, text))
    engine.capture_error.connect(lambda text: log("CAPTURE_ERROR", text))
    engine.device_ready.connect(lambda i, n, w: log("DEVICE_READY", n, w))

    def on_partial(uid, text, st, en):
        nonlocal partials
        partials += 1
        log(f"PARTIAL #{uid} {st:.1f}-{en:.1f}: {text}")

    def on_final(uid, text, lang, st, en):
        finals.append(text)
        log(f"FINAL #{uid} {st:.1f}-{en:.1f} [{lang}]: {text}")

    engine.partial_text.connect(on_partial)
    engine.final_text.connect(on_final)
    engine.state_changed.connect(lambda s: log("STATE", s))

    loop = QEventLoop()
    engine.model_loaded.connect(lambda *_: loop.quit())
    engine.model_load_failed.connect(lambda *_: loop.quit())
    engine.prepare_model("small", language, True, auto_download=False)
    QTimer.singleShot(120_000, loop.quit)
    loop.exec()
    if not engine.transcriber.loaded:
        log("model did not load")
        return 3

    engine.start_listening(device.id, device.name, sensitivity)
    QTimer.singleShot(
        1200,
        lambda: (
            log("PLAY via endpoint", device.name),
            threading.Thread(
                target=play_wav_to_device, args=(wav, device.name), daemon=True
            ).start(),
        ),
    )
    QTimer.singleShot(34_000, lambda: (log("STOP"), engine.stop_listening()))
    stop_loop = QEventLoop()
    engine.stopped.connect(stop_loop.quit)
    QTimer.singleShot(45_000, stop_loop.quit)
    stop_loop.exec()

    log("finals:", len(finals), "partials:", partials)
    for line in finals:
        log("  >", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
