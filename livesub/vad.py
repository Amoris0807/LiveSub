from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass
class SegmentEvent:
    """One step emitted by the streaming segmenter.

    kind is one of: "start", "partial", "final".
    Audio is present for "partial" and "final".
    """

    kind: str
    uid: int
    audio: Optional[np.ndarray]
    start: float
    end: float
    rev: int = 0


class StreamingSegmenter:
    """Energy-gated utterance detector with preroll, partials and a hard max length.

    The audio format is fixed at 16 kHz mono float32.  The segmenter is pure
    Python/numpy so it can be unit-tested without Qt or audio hardware.
    """

    def __init__(
        self,
        threshold: float = 0.0045,
        sample_rate: int = 16000,
        frame_ms: int = 32,
        preroll_ms: int = 256,
        onset_ms: int = 64,
        min_voiced_ms: int = 224,
        silence_ms: int = 448,
        partial_interval_s: float = 0.9,
        max_utterance_s: float = 14.0,
        keep_tail_silence_ms: int = 256,
        speech_threshold: float = 0.5,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_samples = int(sample_rate * frame_ms / 1000)
        self.frame_sec = frame_ms / 1000.0
        self.threshold = float(threshold)
        self.speech_threshold = float(speech_threshold)
        self.release_threshold = max(0.15, self.speech_threshold - 0.2)
        self.onset_frames = max(1, int(round(onset_ms / frame_ms)))
        self.min_voiced_frames = max(1, int(round(min_voiced_ms / frame_ms)))
        self.silence_frames = max(1, int(round(silence_ms / frame_ms)))
        self.keep_silence_frames = max(0, int(round(keep_tail_silence_ms / frame_ms)))
        self.partial_interval_s = partial_interval_s
        self.max_frames = max(1, int(round(max_utterance_s / self.frame_sec)))
        self.preroll_frames = max(1, int(round(preroll_ms / frame_ms)))

        self.frame_index = 0
        self.uid = 0
        self.noise_floor = min(0.0015, self.threshold * 0.4)
        self._reset_active()
        self._preroll: deque[np.ndarray] = deque(maxlen=self.preroll_frames)
        self._onset = 0

    # ------------------------------------------------------------------ helpers
    def _reset_active(self) -> None:
        self._active = False
        self._buf: list[np.ndarray] = []
        self._voiced = 0
        self._silence = 0
        self._rev = 0
        self._start = 0.0
        self._last_partial = 0.0

    def _gate(self) -> float:
        return max(self.threshold, self.noise_floor * 2.5)

    @staticmethod
    def rms(frame: np.ndarray) -> float:
        return float(np.sqrt(np.mean(np.square(frame, dtype=np.float64))))

    @property
    def is_active(self) -> bool:
        return self._active

    # ------------------------------------------------------------------ feeding
    def feed(
        self,
        frame: np.ndarray,
        rms: Optional[float] = None,
        speech_prob: Optional[float] = None,
    ) -> list[SegmentEvent]:
        frame = np.asarray(frame, dtype=np.float32).reshape(-1)
        if frame.size != self.frame_samples:
            raise ValueError(f"Expected {self.frame_samples} samples, got {frame.size}")
        if rms is None:
            rms = self.rms(frame)

        self.frame_index += 1
        now = self.frame_index * self.frame_sec
        events: list[SegmentEvent] = []

        if not self._active:
            # Only very quiet frames shape the noise floor.  Loud background
            # music must not raise the gate and swallow dialogue.
            if rms < self.threshold:
                self.noise_floor = 0.995 * self.noise_floor + 0.005 * rms
                self.noise_floor = min(max(self.noise_floor, 0.00005), self.threshold * 0.9)

            self._preroll.append(frame.copy())
            if speech_prob is not None:
                voiced = speech_prob >= self.speech_threshold and rms >= 0.0005
            else:
                voiced = rms >= self._gate() and rms >= 0.0008
            if voiced:
                self._onset += 1
            else:
                self._onset = 0

            if self._onset >= self.onset_frames:
                self._active = True
                self.uid += 1
                self._rev = 0
                self._buf = list(self._preroll)
                self._start = max(0.0, now - len(self._buf) * self.frame_sec)
                self._preroll.clear()
                self._voiced = self.onset_frames
                self._silence = 0
                self._last_partial = now
                events.append(
                    SegmentEvent("start", self.uid, None, self._start, now)
                )
            return events

        self._buf.append(frame.copy())
        if speech_prob is not None:
            voiced = speech_prob >= self.release_threshold and rms >= 0.0005
        else:
            voiced = rms >= self._gate()
        if voiced:
            self._voiced += 1
            self._silence = 0
        else:
            self._silence += 1

        duration = len(self._buf) * self.frame_sec

        if self._silence >= self.silence_frames or len(self._buf) >= self.max_frames:
            events.extend(self._finish())
            return events

        if (
            now - self._last_partial >= self.partial_interval_s
            and self._voiced >= self.onset_frames + 2
            and self._silence < self.silence_frames
        ):
            self._rev += 1
            self._last_partial = now
            events.append(
                SegmentEvent(
                    "partial",
                    self.uid,
                    self._audio(),
                    self._start,
                    now,
                    self._rev,
                )
            )
        return events

    def _audio(self) -> np.ndarray:
        if not self._buf:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._buf).astype(np.float32, copy=False)

    def _finish(self) -> list[SegmentEvent]:
        if not self._active:
            return []
        trim = max(0, self._silence - self.keep_silence_frames)
        if trim:
            self._buf = self._buf[:-trim]
        audio = self._audio()
        start = self._start
        end = start + len(audio) / self.sample_rate
        events: list[SegmentEvent] = []
        if self._voiced >= self.min_voiced_frames and len(audio) > 0:
            events.append(
                SegmentEvent("final", self.uid, audio, start, end, self._rev + 1)
            )
        self._reset_active()
        return events

    def flush(self) -> list[SegmentEvent]:
        """Finish the utterance currently in progress (used when stopping)."""
        events = self._finish()
        self._preroll.clear()
        self._onset = 0
        return events
