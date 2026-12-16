from __future__ import annotations

import queue
import threading
import time
import logging
from typing import Optional

import numpy as np
from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .audio_capture import (
    CAPTURE_RATE,
    AudioDeviceError,
    mix_to_mono,
    open_loopback,
)
from .catalog import MODEL_SPECS
from .config import (
    AUTO_SPEED,
    SPEED_OPTIONS,
    sensitivity_to_speech_threshold,
    sensitivity_to_threshold,
    speed_to_float,
)
from .speed_detect import PlaybackSpeedDetector
from .timescale import TimeStretchNormalizer
from .transcriber import (
    DownloadCancelled,
    ModelDownloadProgress,
    Transcriber,
    TranscriberError,
    download_model,
    model_ready,
)
from .vad import StreamingSegmenter

FRAME_MS = 32
FRAME_SAMPLES = CAPTURE_RATE * FRAME_MS // 1000  # 512, matches Silero VAD
RECORD_FRAMES = 1024  # 64 ms -> two 32 ms frames

logger = logging.getLogger(__name__)


class CaptureThread(QThread):
    """WASAPI loopback capture + streaming VAD, feeding the ASR queue."""

    level = Signal(float)
    device_ready = Signal(str, str, str)
    capture_failed = Signal(str)
    capture_ended = Signal()
    speed_detected = Signal(int, float, float)

    def __init__(
        self,
        device_id: str,
        device_name: str,
        sensitivity: int,
        asr_queue: "queue.Queue[Optional[tuple]]",
        stop_event: threading.Event,
        speed_percent: int = 100,
    ) -> None:
        super().__init__()
        self.device_id = device_id
        self.device_name = device_name
        self.sensitivity = sensitivity
        self.asr_queue = asr_queue
        self.stop_event = stop_event
        self.auto_speed = int(speed_percent) == AUTO_SPEED
        self.speed_percent = (
            100
            if self.auto_speed or int(speed_percent) not in SPEED_OPTIONS
            else int(speed_percent)
        )

    def _make_segmenter(self, previous_uid: int = 0) -> StreamingSegmenter:
        segmenter = StreamingSegmenter(
            threshold=sensitivity_to_threshold(self.sensitivity),
            speech_threshold=sensitivity_to_speech_threshold(self.sensitivity),
            sample_rate=CAPTURE_RATE,
            frame_ms=FRAME_MS,
        )
        # Speed switches restart the segmenter; keep utterance ids unique for
        # the lifetime of this capture thread so finals are never deduplicated.
        segmenter.uid = max(0, int(previous_uid))
        return segmenter

    def _dispatch(
        self, events, time_scale: float = 1.0, base_time: float = 0.0
    ) -> None:
        for event in events:
            if event.kind == "start":
                continue
            start = base_time + event.start * time_scale
            end = base_time + event.end * time_scale
            if event.kind == "partial":
                # Never let stale partials pile up behind slow inference.
                if self.asr_queue.qsize() < 10:
                    try:
                        self.asr_queue.put_nowait(
                            ("partial", event.uid, event.audio, start, end, event.rev)
                        )
                    except queue.Full:
                        pass
            elif event.kind == "final":
                job = ("final", event.uid, event.audio, start, end, event.rev)
                try:
                    self.asr_queue.put(job, timeout=3.0)
                except queue.Full:
                    pass

    def run(self) -> None:  # noqa: D401 - QThread entry point
        segmenter = self._make_segmenter()
        speech_detector = None
        try:
            from .speech_vad import SileroSpeechDetector

            speech_detector = SileroSpeechDetector()
        except Exception as exc:  # fall back to the energy gate
            logger.info("Silero VAD unavailable, using energy gate: %s", exc)
        speed = speed_to_float(self.speed_percent)
        normalizer = TimeStretchNormalizer(speed) if speed > 1.02 else None
        time_scale = 1.0 / speed if normalizer is not None else 1.0
        current_percent = self.speed_percent
        auto_speed = self.auto_speed
        speed_detector = PlaybackSpeedDetector() if auto_speed else None
        auto_candidate: Optional[int] = None
        auto_hits = 0
        pending = np.zeros(0, dtype=np.float32)
        # Real-time position of the current segmenter's sample 0.  Switching
        # playback speed restarts the segmenter, so without this offset its
        # timestamps would jump back to zero on every automatic speed change.
        timeline_offset = 0.0
        segmenter_frames = 0

        def consume(mono_audio: np.ndarray, force: bool = False) -> None:
            nonlocal pending, segmenter_frames
            if mono_audio.size == 0:
                return
            pending = (
                np.concatenate((pending, mono_audio)) if pending.size else mono_audio
            )
            while pending.size >= FRAME_SAMPLES:
                frame = pending[:FRAME_SAMPLES]
                pending = pending[FRAME_SAMPLES:]
                if self.stop_event.is_set() and not force:
                    break
                prob = speech_detector(frame) if speech_detector is not None else None
                events = segmenter.feed(frame, speech_prob=prob)
                self._dispatch(events, time_scale, timeline_offset)
                segmenter_frames += 1

        def flush_current() -> None:
            nonlocal pending, segmenter_frames
            if normalizer is not None:
                consume(normalizer.flush(), force=True)
            while pending.size >= FRAME_SAMPLES:
                frame = pending[:FRAME_SAMPLES]
                pending = pending[FRAME_SAMPLES:]
                prob = speech_detector(frame) if speech_detector is not None else None
                events = segmenter.feed(frame, speech_prob=prob)
                self._dispatch(events, time_scale, timeline_offset)
                segmenter_frames += 1
            if pending.size:
                padded = np.zeros(FRAME_SAMPLES, dtype=np.float32)
                padded[: min(pending.size, FRAME_SAMPLES)] = pending[:FRAME_SAMPLES]
                prob = speech_detector(padded) if speech_detector is not None else None
                events = segmenter.feed(
                    padded, speech_prob=prob if prob is not None else 0.0
                )
                self._dispatch(events, time_scale, timeline_offset)
                segmenter_frames += 1
            self._dispatch(segmenter.flush(), time_scale, timeline_offset)
            pending = np.zeros(0, dtype=np.float32)

        def switch_speed(new_percent: int) -> None:
            nonlocal normalizer, segmenter, time_scale, current_percent, speed
            nonlocal timeline_offset, segmenter_frames
            previous_uid = segmenter.uid
            # Finish the current utterance in the old time base before the
            # sample-rate relationship changes.
            flush_current()
            timeline_offset += (
                segmenter_frames * FRAME_SAMPLES / CAPTURE_RATE * time_scale
            )
            segmenter_frames = 0
            speed = speed_to_float(new_percent)
            normalizer = TimeStretchNormalizer(speed) if speed > 1.02 else None
            time_scale = 1.0 / speed if normalizer is not None else 1.0
            segmenter = self._make_segmenter(previous_uid)
            current_percent = new_percent

        try:
            with open_loopback(
                self.device_id, self.device_name, block_frames=RECORD_FRAMES
            ) as (recorder, device, warning):
                self.device_ready.emit(device.id, device.name, warning or "")
                while not self.stop_event.is_set():
                    data = recorder.record(
                        numframes=RECORD_FRAMES,
                        should_stop=self.stop_event.is_set,
                    )
                    mono = mix_to_mono(data)
                    if mono.size == 0:
                        continue

                    rms = float(np.sqrt(np.mean(np.square(mono, dtype=np.float64))))
                    # Perceptual-ish scaling for the waveform meter.
                    self.level.emit(min(1.0, (rms / 0.12) ** 0.55))

                    if speed_detector is not None:
                        suggestion = speed_detector.feed(mono)
                        if suggestion is not None:
                            suggested, confidence, syllable_hz = suggestion
                            if suggested == auto_candidate:
                                auto_hits += 1
                            else:
                                auto_candidate = suggested
                                auto_hits = 1
                            if suggested == current_percent:
                                auto_candidate = None
                                auto_hits = 0
                            elif auto_hits >= 2:
                                switch_speed(suggested)
                                auto_candidate = None
                                auto_hits = 0
                                self.speed_detected.emit(
                                    suggested, float(confidence), float(syllable_hz)
                                )

                    if normalizer is not None:
                        mono = normalizer.process(mono)
                    consume(mono)

                # Flush the time-stretcher first, then the VAD, so the tail of
                # a sped-up sentence still reaches the recogniser.
                flush_current()
        except AudioDeviceError as exc:
            self.capture_failed.emit(str(exc))
        except Exception as exc:  # device unplugged, driver failure, ...
            self.capture_failed.emit(f"音频采集中断：{type(exc).__name__}: {exc}")
        finally:
            try:
                self.asr_queue.put(None, timeout=2.0)
            except queue.Full:
                pass
            self.level.emit(0.0)
            self.capture_ended.emit()


class ASRThread(QThread):
    """Serial inference worker.  Finals are ordered; stale partials are skipped."""

    partial_result = Signal(int, str, float, float, int)
    final_result = Signal(int, str, str, float, float, float)
    asr_failed = Signal(str)
    ended = Signal()

    def __init__(
        self,
        transcriber: Transcriber,
        asr_queue: "queue.Queue[Optional[tuple]]",
        stop_event: threading.Event,
    ) -> None:
        super().__init__()
        self.transcriber = transcriber
        self.asr_queue = asr_queue
        self.stop_event = stop_event
        self._last_error_text = ""

    def run(self) -> None:  # noqa: D401
        while True:
            job = self.asr_queue.get()
            if job is None:
                break
            kind, uid, audio, start, end, _rev = job
            if self.stop_event.is_set() and kind == "partial":
                continue
            try:
                result = self.transcriber.transcribe(audio, partial=(kind == "partial"))
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                if message != self._last_error_text:
                    self._last_error_text = message
                    self.asr_failed.emit(message)
                continue
            if kind == "partial":
                self.partial_result.emit(uid, result.text, start, end, _rev)
            else:
                self.final_result.emit(
                    uid,
                    result.text,
                    result.language,
                    start,
                    end,
                    result.language_probability,
                )
        self.ended.emit()


class RecognitionEngine(QObject):
    """Owns the model worker, capture thread and ASR thread."""

    state_changed = Signal(str)
    status_message = Signal(str, str)  # text, level ("info" | "ok" | "warn" | "error")
    level_changed = Signal(float)
    device_ready = Signal(str, str, str)
    partial_text = Signal(int, str, float, float)
    final_text = Signal(int, str, str, float, float)
    capture_error = Signal(str)
    speed_detected = Signal(int, float, float)
    stopped = Signal()

    # Model lifecycle (token lets the UI ignore superseded requests)
    model_download_started = Signal(int, str)
    model_progress = Signal(int, int, int, str, float)
    model_download_finished = Signal(int, str)
    model_download_failed = Signal(int, str, str)
    model_download_cancelled = Signal(int, str)
    model_load_started = Signal(int, str)
    model_loaded = Signal(int, str, str, str)
    model_load_failed = Signal(int, str, str)
    model_needs_download = Signal(int, str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.transcriber = Transcriber()
        self._state = "idle"
        self._model_seq = 0
        self._loaded_key: Optional[str] = None
        self._loaded_prefer_gpu: Optional[bool] = None
        self._loaded_device = ""
        self._download_cancel: Optional[threading.Event] = None
        self._model_queue: "queue.Queue[tuple]" = queue.Queue()
        self._model_state = "empty"
        self._selected_model_key = "small"

        self._asr_queue: "queue.Queue[Optional[tuple]]" = queue.Queue(maxsize=96)
        self._capture_thread: Optional[CaptureThread] = None
        self._asr_thread: Optional[ASRThread] = None
        self._stop_capture: Optional[threading.Event] = None
        self._stop_asr: Optional[threading.Event] = None
        self._final_uids: set[int] = set()
        self._shutting_down = False

        self._model_thread = threading.Thread(
            target=self._model_loop, name="LiveSubModelWorker", daemon=True
        )
        self._model_thread.start()

    # ------------------------------------------------------------------ state
    @property
    def state(self) -> str:
        return self._state

    @property
    def model_state(self) -> str:
        return self._model_state

    @property
    def loaded_key(self) -> Optional[str]:
        return self._loaded_key

    def _set_state(self, state: str) -> None:
        if state != self._state:
            self._state = state
            self.state_changed.emit(state)

    # ------------------------------------------------------------- model worker
    def _model_loop(self) -> None:
        while True:
            command, payload = self._model_queue.get()
            if command == "shutdown":
                return
            if command == "load":
                self._handle_load(payload)
            elif command == "download_load":
                self._handle_download(payload)
            elif command == "download":
                self._handle_download_only(payload)

    def _configure_transcriber(self, payload: dict) -> None:
        self.transcriber.model_key = payload["model_key"]
        self.transcriber.language = payload["language"]
        self.transcriber.prefer_gpu = payload["prefer_gpu"]

    def _handle_load(self, payload: dict) -> None:
        token = payload["token"]
        model_key = payload["model_key"]
        if token != self._model_seq:
            return
        if not model_ready(model_key):
            self.model_load_failed.emit(token, model_key, "模型文件尚未下载完整")
            return
        self.model_load_started.emit(token, model_key)
        try:
            self._configure_transcriber(payload)
            self.transcriber.load()
        except Exception as exc:
            self.model_load_failed.emit(token, model_key, str(exc))
            return
        if token != self._model_seq:
            return
        self._loaded_key = model_key
        self._loaded_prefer_gpu = payload["prefer_gpu"]
        self._loaded_device = self.transcriber.device_label
        self.model_loaded.emit(
            token, model_key, self.transcriber.device_label, self.transcriber.fallback_note
        )

    def _handle_download_only(self, payload: dict) -> None:
        self._download_and_maybe_load(payload, load_after=False)

    def _handle_download(self, payload: dict) -> None:
        self._download_and_maybe_load(payload, load_after=True)

    def _download_and_maybe_load(self, payload: dict, load_after: bool) -> None:
        token = payload["token"]
        model_key = payload["model_key"]
        cancel: threading.Event = payload["cancel"]
        if token != self._model_seq:
            return

        self.model_download_started.emit(token, model_key)
        last_time = {"t": time.monotonic(), "b": 0, "speed": 0.0}

        def on_progress(progress: ModelDownloadProgress) -> None:
            if token != self._model_seq:
                return
            now = time.monotonic()
            dt = now - last_time["t"]
            if dt >= 0.4:
                delta = max(0, progress.downloaded - last_time["b"])
                if delta > 0:
                    last_time["speed"] = delta / dt
                    last_time["t"] = now
                    last_time["b"] = progress.downloaded
                else:
                    last_time["t"] = now
            self.model_progress.emit(
                token,
                progress.downloaded,
                progress.total,
                progress.filename,
                last_time["speed"],
            )

        try:
            download_model(model_key, progress=on_progress, cancel=cancel)
        except DownloadCancelled:
            self.model_download_cancelled.emit(token, model_key)
            return
        except Exception as exc:
            self.model_download_failed.emit(token, model_key, str(exc))
            return

        if token != self._model_seq:
            return
        self.model_download_finished.emit(token, model_key)
        if not load_after:
            return
        self._handle_load(payload)

    def prepare_model(
        self,
        model_key: str,
        language: str,
        prefer_gpu: bool,
        auto_download: bool = False,
    ) -> int:
        """Select a model and load it (optionally downloading it first)."""
        if model_key not in MODEL_SPECS:
            return -1
        self._model_seq += 1
        token = self._model_seq
        self._selected_model_key = model_key

        if self._download_cancel is not None:
            self._download_cancel.set()
            self._download_cancel = None

        payload = {
            "token": token,
            "model_key": model_key,
            "language": language,
            "prefer_gpu": bool(prefer_gpu),
        }

        # Refresh language immediately even when a loaded model is reused.
        self.transcriber.language = language

        if model_ready(model_key):
            if (
                self.transcriber.loaded
                and self._loaded_key == model_key
                and self._loaded_prefer_gpu == bool(prefer_gpu)
            ):
                self._model_state = "ready"
                QTimer.singleShot(
                    0,
                    lambda: self.model_loaded.emit(
                        token, model_key, self._loaded_device, ""
                    ),
                )
                return token
            self._model_state = "loading"
            self._model_queue.put(("load", payload))
            return token

        if auto_download:
            self._model_state = "downloading"
            cancel = threading.Event()
            self._download_cancel = cancel
            payload["cancel"] = cancel
            self._model_queue.put(("download_load", payload))
        else:
            self._model_state = "missing"
            QTimer.singleShot(
                0, lambda: self.model_needs_download.emit(token, model_key)
            )
        return token

    def cancel_download(self) -> None:
        if self._download_cancel is not None:
            self._download_cancel.set()

    def set_language(self, language: str) -> None:
        self.transcriber.language = language

    def set_hotwords(self, terms: list[str]) -> None:
        self.transcriber.set_hotwords(terms)

    def set_course_mode(self, enabled: bool, topic: str = "") -> None:
        self.transcriber.set_course_mode(enabled, topic)

    # ---------------------------------------------------------------- capture
    def start_listening(
        self,
        device_id: str,
        device_name: str,
        sensitivity: int,
        speed_percent: int = 100,
    ) -> bool:
        if self._state in ("starting", "listening", "stopping"):
            return False
        if not self.transcriber.loaded or self._loaded_key != self._selected_model_key:
            self.status_message.emit("语音模型尚未就绪，稍等加载完成", "warn")
            return False

        # Drain any leftovers before a new session.
        while True:
            try:
                self._asr_queue.get_nowait()
            except queue.Empty:
                break

        self._final_uids.clear()
        self._stop_capture = threading.Event()
        self._stop_asr = threading.Event()

        self._capture_thread = CaptureThread(
            device_id,
            device_name,
            sensitivity,
            self._asr_queue,
            self._stop_capture,
            speed_percent,
        )
        self._asr_thread = ASRThread(
            self.transcriber, self._asr_queue, self._stop_asr
        )
        self._capture_thread.level.connect(self.level_changed)
        self._capture_thread.device_ready.connect(self._on_device_ready)
        self._capture_thread.capture_failed.connect(self._on_capture_failed)
        self._capture_thread.speed_detected.connect(self.speed_detected)
        self._asr_thread.partial_result.connect(self._on_partial_result)
        self._asr_thread.final_result.connect(self._on_final_result)
        self._asr_thread.asr_failed.connect(self._on_asr_failed)
        self._asr_thread.ended.connect(self._on_asr_ended)

        self._set_state("starting")
        self._asr_thread.start()
        self._capture_thread.start()
        return True

    def stop_listening(self) -> None:
        if self._state not in ("starting", "listening"):
            return
        self._set_state("stopping")
        if self._stop_capture is not None:
            self._stop_capture.set()
        if self._stop_asr is not None:
            self._stop_asr.set()

    def _on_device_ready(self, device_id: str, device_name: str, warning: str) -> None:
        if self._state == "stopping":
            return
        self._set_state("listening")
        self.device_ready.emit(device_id, device_name, warning)

    def _on_capture_failed(self, message: str) -> None:
        self.capture_error.emit(message)
        self.status_message.emit(message, "error")
        if self._state in ("starting", "listening"):
            self._set_state("stopping")
            if self._stop_asr is not None:
                self._stop_asr.set()

    def _on_asr_failed(self, message: str) -> None:
        self.status_message.emit(f"识别出错：{message}", "error")

    def _on_partial_result(self, uid: int, text: str, start: float, end: float, _rev: int) -> None:
        if uid in self._final_uids:
            return
        self.partial_text.emit(uid, text, start, end)

    def _on_final_result(
        self, uid: int, text: str, language: str, start: float, end: float, _prob: float
    ) -> None:
        self._final_uids.add(uid)
        if text:
            self.final_text.emit(uid, text, language, start, end)

    def _on_asr_ended(self) -> None:
        capture = self._capture_thread
        asr = self._asr_thread
        self._capture_thread = None
        self._asr_thread = None
        if capture is not None:
            capture.wait(1200)
        if asr is not None:
            asr.wait(1200)
        self._stop_capture = None
        self._stop_asr = None
        self.level_changed.emit(0.0)
        if not self._shutting_down:
            self._set_state("idle")
            self.stopped.emit()

    # ---------------------------------------------------------------- shutdown
    def shutdown(self) -> None:
        self._shutting_down = True
        if self._state in ("starting", "listening", "stopping"):
            if self._stop_capture is not None:
                self._stop_capture.set()
            if self._stop_asr is not None:
                self._stop_asr.set()
            # Unblock an ASR thread waiting on the queue.
            try:
                self._asr_queue.put_nowait(None)
            except queue.Full:
                pass
        if self._download_cancel is not None:
            self._download_cancel.set()
        self._model_queue.put(("shutdown", None))
        for thread in (self._capture_thread, self._asr_thread):
            if thread is not None:
                thread.wait(3500)
        self._model_thread.join(timeout=4.0)
