from __future__ import annotations

import numpy as np


class TimeStretchNormalizer:
    """Streaming WSOLA time-stretch that turns sped-up speech back to ~1x.

    Players that run a video at 1.5x or 2x also speed up the dialogue, which
    makes streaming recognisers drop words.  This class lengthens the captured
    16 kHz mono audio by ``speed`` while keeping the pitch, using waveform
    similarity overlap-add (WSOLA), and works on small chunks without needing
    the whole utterance up front.
    """

    SAMPLE_RATE = 16000
    MIN_SPEED = 1.0
    MAX_SPEED = 3.0
    ENABLE_THRESHOLD = 1.02

    HOP = 160  # 10 ms
    FRAME = 320  # 20 ms Hann analysis/synthesis frame
    DELTA = 80  # +/-5 ms search for the best continuation

    def __init__(self, speed: float = 1.0) -> None:
        self._speed = self.clamp_speed(speed)
        self._enabled = self._speed > self.ENABLE_THRESHOLD
        self._input_step = self.HOP / self._speed

        index = np.arange(self.FRAME, dtype=np.float32)
        self._window_first = (
            0.5 * (1.0 - np.cos(2.0 * np.pi * index / self.FRAME))
        ).astype(np.float32)
        self._window_second = (1.0 - self._window_first).astype(np.float32)

        self._tail = np.zeros(self.HOP, dtype=np.float32)
        self._buffer = np.zeros(0, dtype=np.float32)
        self._input_base = 0
        self._total_input = 0
        self._total_output = 0
        self._frame_index = 0
        self._previous_start = -1
        self._flushed = False
        self._target_output = 0

    # ------------------------------------------------------------------ public
    @property
    def speed(self) -> float:
        return self._speed

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def total_input(self) -> int:
        return self._total_input

    @property
    def total_output(self) -> int:
        return self._total_output

    @classmethod
    def is_enabled(cls, speed: float) -> bool:
        return cls.clamp_speed(speed) > cls.ENABLE_THRESHOLD

    @classmethod
    def clamp_speed(cls, speed: float) -> float:
        try:
            value = float(speed)
        except (TypeError, ValueError):
            return cls.MIN_SPEED
        if not np.isfinite(value):
            return cls.MIN_SPEED
        return max(cls.MIN_SPEED, min(cls.MAX_SPEED, value))

    def process(self, audio: np.ndarray) -> np.ndarray:
        """Feed 16 kHz mono float32 samples and return available 1x samples."""
        if self._flushed:
            raise RuntimeError("TimeStretchNormalizer 已刷新，不能继续处理音频")
        chunk = np.asarray(audio, dtype=np.float32).reshape(-1)
        if not self._enabled:
            self._total_input += int(chunk.size)
            self._total_output += int(chunk.size)
            return chunk.copy()
        if chunk.size == 0:
            return np.zeros(0, dtype=np.float32)
        if self._buffer.size:
            self._buffer = np.concatenate((self._buffer, chunk))
        else:
            self._buffer = chunk.copy()
        self._total_input += int(chunk.size)
        return self._process_available()

    def flush(self) -> np.ndarray:
        """Return the final stretched samples and make the instance reusable no more."""
        if self._flushed:
            return np.zeros(0, dtype=np.float32)
        self._flushed = True
        if not self._enabled:
            return np.zeros(0, dtype=np.float32)
        self._target_output = int(round(self._total_input * self._speed))
        return self._process_available()

    # ----------------------------------------------------------------- helpers
    def _segment(self, absolute_start: int, length: int) -> np.ndarray:
        """Samples at absolute indices; indices outside the buffer are zeros."""
        out = np.zeros(length, dtype=np.float32)
        if length <= 0:
            return out
        base = self._input_base
        end = base + int(self._buffer.size)
        lo = max(absolute_start, base)
        hi = min(absolute_start + length, end)
        if lo < hi:
            out[lo - absolute_start : hi - absolute_start] = self._buffer[
                lo - base : hi - base
            ]
        return out

    def _choose_start(self, nominal: int, p_min: int, p_max: int) -> int:
        reference = self._segment(self._previous_start + self.HOP, self.HOP)
        reference_energy = float(np.dot(reference, reference))
        if reference_energy <= 1e-9:
            return nominal
        region = self._segment(p_min, (p_max - p_min) + self.HOP)
        windows = np.lib.stride_tricks.sliding_window_view(region, self.HOP)
        windows = windows[: p_max - p_min + 1]
        dots = windows @ reference
        energies = np.einsum("ij,ij->i", windows, windows)
        valid = energies > 1e-9
        if not np.any(valid):
            return nominal
        scores = np.full(p_max - p_min + 1, -np.inf, dtype=np.float64)
        scores[valid] = dots[valid] / np.sqrt(energies[valid] * reference_energy)
        best_index = int(np.argmax(scores))
        if scores[best_index] > -2.0:
            return p_min + best_index
        return nominal

    def _process_available(self) -> np.ndarray:
        chunks: list[np.ndarray] = []
        while True:
            nominal = int(round(self._frame_index * self._input_step))
            output_start = self._frame_index * self.HOP
            if self._flushed:
                if output_start >= self._target_output:
                    break
            elif nominal + self.DELTA + self.FRAME > self._total_input:
                break

            if self._previous_start < 0:
                chosen = nominal
            else:
                p_min = max(0, nominal - self.DELTA)
                p_max = nominal + self.DELTA
                chosen = self._choose_start(nominal, p_min, p_max)

            current = self._segment(chosen, self.HOP)
            out = self._tail + self._window_first[: self.HOP] * current
            if self._flushed:
                remaining = self._target_output - output_start
                if remaining <= 0:
                    break
                if remaining < self.HOP:
                    out = out[:remaining]
            chunks.append(out.astype(np.float32, copy=False))
            self._total_output += int(out.size)
            self._tail = self._window_second[: self.HOP] * self._segment(
                chosen + self.HOP, self.HOP
            )
            self._previous_start = chosen
            self._frame_index += 1

        self._compact()
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks)

    def _compact(self) -> None:
        next_nominal = int(round(self._frame_index * self._input_step))
        keep_from = next_nominal - self.DELTA - 8
        if self._previous_start >= 0:
            keep_from = min(keep_from, self._previous_start + self.HOP - 8)
        keep_from = max(0, keep_from)
        drop = keep_from - self._input_base
        if drop <= 0:
            return
        drop = min(drop, int(self._buffer.size))
        if drop > 0:
            self._buffer = self._buffer[drop:].copy()
            self._input_base += drop
