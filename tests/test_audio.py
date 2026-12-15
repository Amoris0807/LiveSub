from __future__ import annotations

import sys
import time
import unittest

import numpy as np

from livesub.audio_capture import (
    AudioDeviceError,
    list_loopback_devices,
    mix_to_mono,
    open_loopback,
    resolve_loopback,
)


@unittest.skipUnless(sys.platform == "win32", "WASAPI loopback requires Windows")
class AudioCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.devices = list_loopback_devices()
        except AudioDeviceError as exc:
            raise unittest.SkipTest(f"no loopback audio available: {exc}")

    def test_device_listing_marks_default(self) -> None:
        if not self.devices:
            self.skipTest("no output device present")
        self.assertTrue(any(device.is_default for device in self.devices))
        self.assertTrue(all(device.id and device.name for device in self.devices))
        self.assertEqual(len({device.id for device in self.devices}), len(self.devices))

    def test_missing_device_falls_back_with_warning(self) -> None:
        if not self.devices:
            self.skipTest("no output device present")
        device, warning = resolve_loopback("missing-id", "missing-name")
        self.assertTrue(device.is_default)
        self.assertIsNotNone(warning)
        self.assertIn("已切换到", warning or "")
        exact, no_warning = resolve_loopback(self.devices[0].id, "")
        self.assertEqual(exact.id, self.devices[0].id)
        self.assertIsNone(no_warning)

    def test_record_returns_fixed_shape_without_hanging_on_silence(self) -> None:
        if not self.devices:
            self.skipTest("no output device present")
        device = self.devices[0]
        started = time.monotonic()
        deadline = started + 0.55
        with open_loopback(device.id, device.name, block_frames=960) as (
            recorder,
            selected,
            _warning,
        ):
            self.assertEqual(selected.id, device.id)
            self.assertEqual(recorder.out_rate, 16000)
            data = recorder.record(16000, should_stop=lambda: time.monotonic() >= deadline)
        elapsed = time.monotonic() - started
        self.assertEqual(data.shape, (16000, 1))
        self.assertEqual(data.dtype, np.float32)
        self.assertTrue(np.isfinite(data).all())
        self.assertLess(elapsed, 4.0)
        self.assertGreaterEqual(elapsed, 0.5)

    def test_mix_to_mono_clips_and_averages(self) -> None:
        stereo = np.array([[0.8, -0.8], [2.0, 2.0], [-3.0, 0.0]], dtype=np.float32)
        mono = mix_to_mono(stereo)
        self.assertEqual(mono.dtype, np.float32)
        self.assertEqual(mono.shape, (3,))
        np.testing.assert_allclose(mono, np.array([0.0, 1.0, -1.0], dtype=np.float32))
        already_mono = mix_to_mono(np.array([0.25, -0.5], dtype=np.float32))
        np.testing.assert_allclose(already_mono, np.array([0.25, -0.5], dtype=np.float32))


if __name__ == "__main__":
    unittest.main()
