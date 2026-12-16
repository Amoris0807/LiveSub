"""Estimate a video's playback speed from speech rhythm alone.

The detector looks at how quickly syllables alternate (the modulation
spectrum of the speech envelope).  A 2x video keeps every syllable, just
twice as fast, so the rhythm doubles as well.  The estimate is deliberately
conservative: natural voices vary a lot, so we quantise to a small set of
common player speeds and only trust an estimate after two consecutive
analyses agree.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Optional

import numpy as np

from .config import SPEED_OPTIONS

# Typical Mandarin syllable rhythm measured with this envelope/autocorrelation
# pipeline.  Used as the 1x anchor.
BASE_SYLLABLE_HZ = 5.85

_WINDOW_S = 10.0
_MIN_AUDIO_S = 4.0
_ANALYSIS_INTERVAL_S = 1.2
_ENVELOPE_HZ = 100.0
_MIN_RMS = 0.006
_MIN_CONFIDENCE = 0.045
_LOG_TOLERANCE = 0.22

SAMPLE_RATE = 16_000
_WINDOW = int(SAMPLE_RATE * _WINDOW_S)
_MIN_AUDIO = int(SAMPLE_RATE * _MIN_AUDIO_S)
_ANALYSIS_INTERVAL = int(SAMPLE_RATE * _ANALYSIS_INTERVAL_S)


class PlaybackSpeedDetector:
    """Feed raw 16 kHz mono PCM and occasionally receive a speed suggestion.

    ``feed`` returns ``(percent, confidence, syllable_hz)`` after the most
    recent analyses have been median-filtered, otherwise ``None``.  Callers
    should still require the same suggestion twice before switching speed.
    """

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        baseline_hz: float = BASE_SYLLABLE_HZ,
        min_confidence: float = _MIN_CONFIDENCE,
    ) -> None:
        if sample_rate != SAMPLE_RATE:
            raise ValueError(f"PlaybackSpeedDetector expects {SAMPLE_RATE} Hz audio")
        self.sample_rate = sample_rate
        self.baseline_hz = float(baseline_hz)
        self.min_confidence = float(min_confidence)
        self._buffer = np.zeros(0, dtype=np.float32)
        self._since_analysis = 0
        self._pending: Optional[tuple[int, float, float]] = None
        self._recent_rates: deque[float] = deque(maxlen=3)
        self._recent_confidence: deque[float] = deque(maxlen=3)

    def reset(self) -> None:
        self._buffer = np.zeros(0, dtype=np.float32)
        self._since_analysis = 0
        self._pending = None
        self._recent_rates.clear()
        self._recent_confidence.clear()

    @property
    def buffered_seconds(self) -> float:
        return self._buffer.size / self.sample_rate

    def feed(self, audio: np.ndarray) -> Optional[tuple[int, float, float]]:
        """Append raw audio; return a confirmed speed suggestion when ready."""
        chunk = np.asarray(audio, dtype=np.float32).reshape(-1)
        if chunk.size == 0:
            return None
        if self._buffer.size:
            self._buffer = np.concatenate((self._buffer, chunk))
        else:
            self._buffer = chunk.copy()
        if self._buffer.size > _WINDOW:
            self._buffer = self._buffer[-_WINDOW:].copy()
        self._since_analysis += chunk.size
        if self._buffer.size < _MIN_AUDIO or self._since_analysis < _ANALYSIS_INTERVAL:
            return None
        self._since_analysis = 0
        estimate = self._estimate(self._buffer, median_filter=False)
        if estimate is None:
            self._recent_rates.clear()
            self._recent_confidence.clear()
            return None
        _percent, confidence, syllable_hz = estimate
        self._recent_rates.append(syllable_hz)
        self._recent_confidence.append(confidence)
        if len(self._recent_rates) < 3:
            return None
        median_rate = float(np.median(self._recent_rates))
        median_confidence = float(np.median(self._recent_confidence))
        if median_confidence < self.min_confidence:
            return None
        percent = self._quantise(median_rate)
        if percent is None:
            return None
        return percent, median_confidence, median_rate

    # ------------------------------------------------------------------ analysis
    def _quantise(self, rate: float) -> Optional[int]:
        ratio = rate / self.baseline_hz
        # Small speed-ups (1.25x) are too close to natural speaker variation
        # for an acoustic estimate to be trustworthy, so keep them at 1x and
        # leave the finest speed as a manual choice.
        if ratio < 1.38:
            return 100
        candidates = tuple(option for option in SPEED_OPTIONS if option >= 150)
        percent = min(
            candidates,
            key=lambda option: abs(math.log(max(1.01, ratio) / (option / 100.0))),
        )
        if percent == 100:
            return None
        if abs(math.log(ratio / (percent / 100.0))) > _LOG_TOLERANCE:
            return None
        return percent

    def _estimate(
        self, audio: np.ndarray, median_filter: bool = True
    ) -> Optional[tuple[int, float, float]]:
        rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
        if rms < _MIN_RMS:
            return None

        samples = audio.astype(np.float64)
        samples -= samples.mean()
        n = samples.size
        if n < 2048:
            return None
        spectrum = np.fft.rfft(samples)
        freqs = np.fft.rfftfreq(n, d=1.0 / self.sample_rate)
        # Speech band: keep syllables, drop rumble and hiss.
        spectrum[(freqs < 250.0) | (freqs > 3600.0)] = 0.0
        band = np.fft.irfft(spectrum, n=n)
        envelope = np.abs(band)
        # Smooth the envelope at ~25 Hz before decimating to 100 Hz.
        env_spectrum = np.fft.rfft(envelope)
        env_freqs = np.fft.rfftfreq(n, d=1.0 / self.sample_rate)
        env_spectrum[env_freqs > 25.0] = 0.0
        env_low = np.fft.irfft(env_spectrum, n=n)
        hop = self.sample_rate // 100
        env = env_low[::hop]
        env -= env.mean()
        energy = float(np.dot(env, env))
        if energy <= 1e-12 or env.size < 80:
            return None
        env /= math.sqrt(energy)

        # Autocorrelation via FFT (fast) instead of O(n^2) correlate.
        size = 1 << (2 * env.size - 1).bit_length()
        spec = np.fft.rfft(env, n=size)
        autocorr = np.fft.irfft(spec * np.conj(spec), n=size)[: env.size]
        if autocorr[0] <= 0:
            return None
        autocorr = autocorr / autocorr[0]

        lag_low = max(2, int(round(_ENVELOPE_HZ / 22.0)))  # 22 Hz
        lag_high = min(autocorr.size - 2, int(round(_ENVELOPE_HZ / 2.4)))  # 2.4 Hz
        candidates = [
            lag
            for lag in range(max(2, lag_low), lag_high + 1)
            if autocorr[lag] >= autocorr[lag - 1]
            and autocorr[lag] >= autocorr[lag + 1]
            and autocorr[lag] > 0.02
        ]
        if not candidates:
            return None
        # Prefer a strong peak in the plausible syllable-rate region.  A tiny
        # preference for slower lags avoids locking onto the double-rate peak
        # of a slow speaker.
        lag = max(candidates, key=lambda value: autocorr[value] * (1.0 + 0.15 / value))
        left, mid, right = autocorr[lag - 1], autocorr[lag], autocorr[lag + 1]
        denominator = left - 2.0 * mid + right
        shift = 0.5 * (left - right) / denominator if abs(denominator) > 1e-12 else 0.0
        shift = max(-0.5, min(0.5, shift))
        rate = _ENVELOPE_HZ / (lag + shift)
        confidence = float(mid)

        percent = self._quantise(rate)
        if percent is None:
            return None
        return percent, confidence, rate


__all__ = ["PlaybackSpeedDetector", "BASE_SYLLABLE_HZ"]
