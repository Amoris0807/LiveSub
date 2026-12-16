from __future__ import annotations

import unittest

import numpy as np

from livesub.timescale import TimeStretchNormalizer

SAMPLE_RATE = 16000


def make_tone(seconds: float, frequency: float = 440.0, amplitude: float = 0.6) -> np.ndarray:
    t = np.arange(int(round(seconds * SAMPLE_RATE)), dtype=np.float64) / SAMPLE_RATE
    return (amplitude * np.sin(2.0 * np.pi * frequency * t)).astype(np.float32)


def make_speechlike(seconds: float = 2.5) -> np.ndarray:
    t = np.arange(int(round(seconds * SAMPLE_RATE)), dtype=np.float64) / SAMPLE_RATE
    envelope = 0.35 + 0.35 * np.sin(2.0 * np.pi * 2.3 * t) ** 2
    wave = (
        np.sin(2.0 * np.pi * 180.0 * t)
        + 0.45 * np.sin(2.0 * np.pi * 370.0 * t)
        + 0.2 * np.sin(2.0 * np.pi * 610.0 * t)
    )
    return (0.35 * envelope * wave).astype(np.float32)


def run_chunked(normalizer: TimeStretchNormalizer, audio: np.ndarray, chunk_size: int) -> np.ndarray:
    outputs: list[np.ndarray] = []
    for start in range(0, int(audio.size), chunk_size):
        outputs.append(normalizer.process(audio[start : start + chunk_size]))
    outputs.append(normalizer.flush())
    return np.concatenate(outputs) if outputs else np.zeros(0, dtype=np.float32)


def zero_crossing_frequency(audio: np.ndarray) -> float:
    crossings = int(np.count_nonzero(np.diff(np.signbit(audio))))
    duration = audio.size / SAMPLE_RATE
    return crossings / (2.0 * duration)


class TimeStretchNormalizerTests(unittest.TestCase):
    def test_passthrough_when_disabled(self) -> None:
        normalizer = TimeStretchNormalizer(1.0)
        self.assertFalse(normalizer.enabled)
        audio = make_tone(0.25)
        output = normalizer.process(audio)
        np.testing.assert_array_equal(output, audio)
        self.assertIsNot(output, audio)
        self.assertEqual(normalizer.flush().size, 0)
        self.assertEqual(normalizer.total_input, audio.size)
        self.assertEqual(normalizer.total_output, audio.size)
        with self.assertRaises(RuntimeError):
            normalizer.process(audio)
        self.assertEqual(normalizer.flush().size, 0)

    def test_speed_is_clamped_and_invalid_values_fall_back(self) -> None:
        self.assertEqual(TimeStretchNormalizer.clamp_speed(0.2), 1.0)
        self.assertEqual(TimeStretchNormalizer.clamp_speed(9.0), 3.0)
        self.assertEqual(TimeStretchNormalizer.clamp_speed(float("nan")), 1.0)
        self.assertEqual(TimeStretchNormalizer.clamp_speed("fast"), 1.0)
        self.assertFalse(TimeStretchNormalizer.is_enabled(1.02))
        self.assertTrue(TimeStretchNormalizer.is_enabled(1.03))
        self.assertEqual(TimeStretchNormalizer(9.0).speed, 3.0)
        self.assertEqual(TimeStretchNormalizer(float("inf")).speed, 1.0)

    def test_length_pitch_and_level_for_every_speed(self) -> None:
        audio = make_tone(3.0)
        for percent in (125, 150, 175, 200, 250, 300):
            speed = percent / 100.0
            with self.subTest(speed=speed):
                normalizer = TimeStretchNormalizer(speed)
                output = run_chunked(normalizer, audio, 1003)
                self.assertEqual(output.size, int(round(audio.size * speed)))
                self.assertEqual(normalizer.total_input, audio.size)
                self.assertEqual(normalizer.total_output, output.size)
                self.assertTrue(np.all(np.isfinite(output)))
                self.assertAlmostEqual(
                    zero_crossing_frequency(output[2000:-2000]), 440.0, delta=1.5
                )
                self.assertAlmostEqual(
                    float(np.sqrt(np.mean(output[2000:-2000] ** 2))),
                    0.6 / np.sqrt(2.0),
                    delta=0.035,
                )

    def test_output_is_independent_of_chunk_size(self) -> None:
        audio = make_speechlike(2.2)
        for speed in (1.5, 2.0, 3.0):
            with self.subTest(speed=speed):
                whole = run_chunked(TimeStretchNormalizer(speed), audio, audio.size)
                small = run_chunked(TimeStretchNormalizer(speed), audio, 337)
                odd = run_chunked(TimeStretchNormalizer(speed), audio, 1003)
                self.assertEqual(whole.size, small.size)
                self.assertEqual(whole.size, odd.size)
                np.testing.assert_allclose(whole, small, atol=1e-5)
                np.testing.assert_allclose(whole, odd, atol=1e-5)

    def test_flush_handles_tiny_and_empty_input(self) -> None:
        empty = TimeStretchNormalizer(2.0)
        self.assertEqual(empty.process(np.zeros(0, dtype=np.float32)).size, 0)
        self.assertEqual(empty.flush().size, 0)

        tiny = TimeStretchNormalizer(2.0)
        audio = np.linspace(-0.2, 0.2, 17, dtype=np.float32)
        self.assertEqual(tiny.process(audio).size, 0)
        output = tiny.flush()
        self.assertEqual(output.size, 34)
        self.assertTrue(np.all(np.isfinite(output)))
        self.assertGreater(float(np.max(np.abs(output))), 0.0)

        normalizer = TimeStretchNormalizer(1.5)
        audio = make_tone(1.0)
        first = np.concatenate([normalizer.process(audio), normalizer.flush()])
        second = normalizer.flush()
        self.assertEqual(first.size, int(round(audio.size * 1.5)))
        self.assertEqual(second.size, 0)

    def test_buffer_stays_bounded_on_long_stream(self) -> None:
        normalizer = TimeStretchNormalizer(2.0)
        chunk = make_tone(0.1)
        sizes: list[int] = []
        produced = 0
        for _ in range(600):
            produced += int(normalizer.process(chunk).size)
            sizes.append(int(normalizer._buffer.size))
        output = normalizer.flush()
        produced += int(output.size)
        self.assertEqual(normalizer.total_input, 960000)
        self.assertEqual(produced, 1920000)
        self.assertEqual(normalizer.total_output, 1920000)
        self.assertLess(max(sizes), 5000)


if __name__ == "__main__":
    unittest.main()
