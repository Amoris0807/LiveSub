from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Iterator, Optional

import numpy as np

CAPTURE_RATE = 16000
CAPTURE_CHANNELS = 2
_NATIVE_CHUNK_SECONDS = 0.03


class AudioDeviceError(RuntimeError):
    pass


@dataclass(frozen=True)
class LoopbackDevice:
    id: str
    name: str
    channels: int = 2
    is_default: bool = False

    @property
    def label(self) -> str:
        prefix = "默认输出 · " if self.is_default else ""
        return f"{prefix}{self.name}"


def _pyaudio():
    try:
        import pyaudiowpatch as pyaudio
    except Exception as exc:  # pragma: no cover - depends on host
        raise AudioDeviceError(f"音频采集组件加载失败：{exc}") from exc
    return pyaudio


def _clean_name(name: str) -> str:
    name = str(name or "")
    if name.endswith(" [Loopback]"):
        name = name[: -len(" [Loopback]")]
    return name.strip()


def _enumerate_loopbacks(p, pa) -> list[dict]:
    """Enumerate WASAPI loopback endpoints using their native format."""
    wasapi = p.get_host_api_info_by_type(pa.paWASAPI)
    default_name = ""
    try:
        info = p.get_device_info_by_index(int(wasapi["defaultOutputDevice"]))
        default_name = _clean_name(info.get("name", ""))
    except Exception:
        default_name = ""

    entries: list[dict] = []
    for raw in p.get_loopback_device_info_generator():
        name = _clean_name(raw.get("name", ""))
        try:
            rate = int(round(float(raw.get("defaultSampleRate") or 0)))
            channels = max(1, int(raw.get("maxInputChannels") or 2))
            index = int(raw.get("index"))
        except Exception:
            continue
        if not name or rate <= 0:
            continue
        entries.append(
            {
                "name": name,
                "index": index,
                "rate": rate,
                "channels": channels,
                "is_default": bool(default_name and name == default_name),
            }
        )

    entries.sort(key=lambda e: (not e["is_default"], e["name"].casefold()))
    if entries and not any(e["is_default"] for e in entries):
        entries[0]["is_default"] = True

    name_counts: dict[str, int] = {}
    for entry in entries:
        count = name_counts.get(entry["name"], 0) + 1
        name_counts[entry["name"]] = count
        entry["id"] = entry["name"] if count == 1 else f"{entry['name']} #{count}"
    return entries


def list_loopback_devices() -> list[LoopbackDevice]:
    """Return WASAPI loopback endpoints, default speaker first."""
    pa = _pyaudio()
    p = pa.PyAudio()
    try:
        entries = _enumerate_loopbacks(p, pa)
    except Exception as exc:
        raise AudioDeviceError(f"读取音频输出设备失败：{exc}") from exc
    finally:
        try:
            p.terminate()
        except Exception:
            pass
    return [
        LoopbackDevice(
            id=e["id"],
            name=e["name"],
            channels=e["channels"],
            is_default=e["is_default"],
        )
        for e in entries
    ]


def _pick_device(
    entries: list[dict], device_id: str, device_name: str
) -> tuple[dict, Optional[str]]:
    default = entries[0]
    if device_id:
        for entry in entries:
            if entry["id"] == device_id:
                return entry, None
        if device_name:
            for entry in entries:
                if entry["name"] == device_name:
                    return entry, None
        return default, f"原来的音频设备已断开，已切换到「{default['name']}」"
    if device_name:
        for entry in entries:
            if entry["name"] == device_name:
                return entry, None
    return default, None


def resolve_loopback(
    device_id: str = "", device_name: str = ""
) -> tuple[LoopbackDevice, Optional[str]]:
    """Resolve a saved device, falling back to the current default output.

    Returns (device, warning).  warning is None when the requested device exists.
    """
    devices = list_loopback_devices()
    if not devices:
        raise AudioDeviceError("没有检测到可用的音频输出设备")

    default = next((d for d in devices if d.is_default), devices[0])
    if device_id:
        for device in devices:
            if device.id == device_id:
                return device, None
        if device_name:
            for device in devices:
                if device.name == device_name:
                    return device, None
        return default, f"原来的音频设备已断开，已切换到「{default.name}」"
    if device_name:
        for device in devices:
            if device.name == device_name:
                return device, None
    return default, None


class LoopbackRecorder:
    """Blocking reader with the same shape as the previous soundcard recorder.

    Captures the endpoint's native format (usually 48 kHz float32 stereo) and
    resamples to 16 kHz mono with PyAV's high-quality resampler.  The public
    ``record(numframes)`` always returns exactly that many 16 kHz samples.
    """

    def __init__(self, stream, native_rate: int, channels: int, out_rate: int = CAPTURE_RATE):
        from av.audio.frame import AudioFrame
        from av.audio.resampler import AudioResampler

        self._stream = stream
        self._AudioFrame = AudioFrame
        self.native_rate = int(native_rate)
        self.channels = max(1, int(channels))
        self.out_rate = int(out_rate)
        self._chunk = max(256, int(self.native_rate * _NATIVE_CHUNK_SECONDS))
        self._resampler = AudioResampler(format="flt", layout="mono", rate=self.out_rate)
        self._buffer = np.empty(0, dtype=np.float32)
        self._closed = False

    def _pull(self) -> bool:
        if self._closed:
            return False
        # A WASAPI loopback endpoint stops delivering packets while nothing is
        # playing on it.  A blocking read() would then hang forever, which
        # would also freeze the Stop button.  Poll the stream instead and let
        # the caller check its stop flag between polls.
        try:
            available = int(self._stream.get_read_available())
        except Exception:
            available = self._chunk
        if available < self._chunk:
            return False
        try:
            raw = self._stream.read(self._chunk, exception_on_overflow=False)
        except Exception as exc:
            raise AudioDeviceError(f"读取系统音频失败：{exc}") from exc

        pcm = np.frombuffer(raw, dtype=np.float32)
        usable = pcm.size - (pcm.size % self.channels)
        if usable <= 0:
            return False
        mono = pcm[:usable].reshape(-1, self.channels).mean(axis=1, dtype=np.float32)
        frame = self._AudioFrame.from_ndarray(
            np.ascontiguousarray(mono.reshape(1, -1)), format="flt", layout="mono"
        )
        frame.sample_rate = self.native_rate
        pieces = [
            np.asarray(out.to_ndarray(), dtype=np.float32).reshape(-1)
            for out in self._resampler.resample(frame)
        ]
        if pieces:
            chunk = np.concatenate(pieces).astype(np.float32, copy=False)
            self._buffer = (
                np.concatenate((self._buffer, chunk)) if self._buffer.size else chunk
            )
        return True

    def record(
        self, numframes: int, should_stop: Optional[Callable[[], bool]] = None
    ) -> np.ndarray:
        numframes = max(0, int(numframes))
        while self._buffer.size < numframes and not self._closed:
            if should_stop is not None and should_stop():
                break
            pulled = self._pull()
            if not pulled and self._buffer.size < numframes:
                time.sleep(0.004)
        if self._buffer.size >= numframes:
            out = self._buffer[:numframes]
            self._buffer = self._buffer[numframes:]
        else:
            out = np.concatenate(
                (self._buffer, np.zeros(numframes - self._buffer.size, dtype=np.float32))
            )
            self._buffer = np.empty(0, dtype=np.float32)
        return np.ascontiguousarray(out.reshape(-1, 1), dtype=np.float32)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._stream.stop_stream()
        except Exception:
            pass
        try:
            self._stream.close()
        except Exception:
            pass


@contextmanager
def open_loopback(
    device_id: str = "",
    device_name: str = "",
    block_frames: int = 960,
) -> Iterator[tuple[LoopbackRecorder, LoopbackDevice, Optional[str]]]:
    """Open a native-format WASAPI loopback stream and yield a 16 kHz recorder."""
    pa = _pyaudio()
    p = pa.PyAudio()
    recorder: Optional[LoopbackRecorder] = None
    try:
        try:
            entries = _enumerate_loopbacks(p, pa)
        except Exception as exc:
            raise AudioDeviceError(f"读取音频输出设备失败：{exc}") from exc
        if not entries:
            raise AudioDeviceError("没有检测到可用的音频输出设备")
        entry, warning = _pick_device(entries, device_id, device_name)
        device = LoopbackDevice(
            id=entry["id"],
            name=entry["name"],
            channels=entry["channels"],
            is_default=entry["is_default"],
        )
        chunk = max(256, int(int(entry["rate"]) * _NATIVE_CHUNK_SECONDS))
        try:
            stream = p.open(
                format=pa.paFloat32,
                channels=int(entry["channels"]),
                rate=int(entry["rate"]),
                input=True,
                input_device_index=int(entry["index"]),
                frames_per_buffer=chunk,
            )
        except Exception as exc:
            raise AudioDeviceError(f"打开音频设备「{device.name}」失败：{exc}") from exc
        recorder = LoopbackRecorder(
            stream,
            native_rate=int(entry["rate"]),
            channels=int(entry["channels"]),
            out_rate=CAPTURE_RATE,
        )
        yield recorder, device, warning
    finally:
        if recorder is not None:
            recorder.close()
        try:
            p.terminate()
        except Exception:
            pass


def mix_to_mono(data: np.ndarray) -> np.ndarray:
    """Convert recorder output to a clipped, contiguous mono float32 array."""
    array = np.asarray(data, dtype=np.float32)
    if array.ndim == 2:
        mono = array.mean(axis=1)
    else:
        mono = array.reshape(-1)
    return np.ascontiguousarray(np.clip(mono, -1.0, 1.0), dtype=np.float32)
