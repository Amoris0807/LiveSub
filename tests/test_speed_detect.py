from __future__ import annotations

import unittest

import numpy as np

from livesub.speed_detect import PlaybackSpeedDetector, SAMPLE_RATE


def syllable_train(rate_hz: float, seconds: float = 8.0) -> np.ndarray:
    """Speech-like amplitude bursts at ``rate_hz`` for detector tests."""
    count = int(SAMPLE_RATE * seconds)
    t = np.arange(count, dtype=np.float32) / SAMPLE_RATE
    carrier = np.sin(2 * np.pi * 440.0 * t) + 0.35 * np.sin(2 * np.pi * 880.0 * t)
    centers = np.arange(0.0, seconds, 1.0 / rate_hz)
    # Random loudness pairs: neighbouring syllables share an amplitude while
    # syllables two periods apart do not.  This keeps the autocorrelation peak
    # at the syllable period instead of locking onto twice the period.
    rng = np.random.default_rng(11)
    pair_levels = rng.uniform(0.5, 1.0, int(np.ceil(centers.size / 2)))
    amplitudes = np.repeat(pair_levels, 2)[: centers.size]
    pulse = np.zeros(count, dtype=np.float32)
    for center, amplitude in zip(centers, amplitudes):
        pulse += amplitude * np.exp(
            -0.5 * ((t - center) / 0.022) ** 2
        ).astype(np.float32)
    return (0.28 * carrier * pulse).astype(np.float32)


class PlaybackSpeedDetectorTests(unittest.TestCase):
    def test_quantise_prefers_common_speeds(self) -> None:
        detector = PlaybackSpeedDetector()
        self.assertEqual(detector._quantise(5.8), 100)
        # Natural speaker variation around 1.25x is deliberately left on 1x.
        self.assertEqual(detector._quantise(8.0), 100)
        self.assertEqual(detector._quantise(8.9), 150)
        self.assertEqual(detector._quantise(10.3), 175)
        self.assertEqual(detector._quantise(11.7), 200)
        self.assertEqual(detector._quantise(14.7), 250)
        self.assertEqual(detector._quantise(17.6), 300)
        self.assertIsNone(detector._quantise(24.0))

    def test_feed_returns_a_confirmed_fast_speed(self) -> None:
        audio = syllable_train(11.7, 8.0)
        detector = PlaybackSpeedDetector()
        suggestions = []
        for offset in range(0, audio.size, SAMPLE_RATE // 10):
            result = detector.feed(audio[offset : offset + SAMPLE_RATE // 10])
            if result is not None:
                suggestions.append(result)
        self.assertTrue(suggestions, "detector should report a speed after 3 analyses")
        percent, confidence, syllable_hz = suggestions[-1]
        self.assertEqual(percent, 200)
        self.assertGreater(confidence, 0.045)
        self.assertGreater(syllable_hz, 8.0)

    def test_feed_keeps_normal_speech_at_one_x(self) -> None:
        audio = syllable_train(5.85, 8.0)
        detector = PlaybackSpeedDetector()
        suggestions = []
        for offset in range(0, audio.size, SAMPLE_RATE // 10):
            result = detector.feed(audio[offset : offset + SAMPLE_RATE // 10])
            if result is not None:
                suggestions.append(result)
        self.assertTrue(suggestions)
        self.assertEqual(suggestions[-1][0], 100)

    def test_silence_and_reset(self) -> None:
        detector = PlaybackSpeedDetector()
        for _ in range(30):
            self.assertIsNone(detector.feed(np.zeros(SAMPLE_RATE // 10, dtype=np.float32)))
        self.assertLessEqual(detector.buffered_seconds, 10.0)
        detector.reset()
        self.assertEqual(detector.buffered_seconds, 0.0)
        with self.assertRaises(ValueError):
            PlaybackSpeedDetector(sample_rate=8000)


if __name__ == "__main__":
    unittest.main()
