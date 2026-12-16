from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from livesub.config import (
    AUTO_SPEED,
    SPEED_OPTIONS,
    Settings,
    load_settings,
    parse_hotwords,
    save_settings,
    speed_label,
    speed_to_float,
)
from livesub.config import (
    sensitivity_to_speech_threshold,
    sensitivity_to_threshold,
)
from livesub.transcriber import (
    clean_text,
    installed_models,
    looks_degenerate,
    model_ready,
    strip_prompt_echo,
    to_simplified,
)
from livesub.vad import StreamingSegmenter

ROOT = Path(__file__).resolve().parents[1]


def tone_frames(count: int, amplitude: float = 0.1, frequency: float = 440.0) -> np.ndarray:
    total = count * 512
    t = np.arange(total, dtype=np.float32) / 16000.0
    wave = amplitude * np.sin(2.0 * np.pi * frequency * t)
    return wave.astype(np.float32).reshape(count, 512)


def silence_frames(count: int) -> np.ndarray:
    return np.zeros((count, 512), dtype=np.float32)


class StreamingSegmenterTests(unittest.TestCase):
    def _collect(self, segmenter: StreamingSegmenter, frames: np.ndarray, **extra):
        events = []
        for frame in frames:
            events.extend(segmenter.feed(frame, **extra))
        return events

    def test_energy_utterance_emits_partial_and_single_final(self) -> None:
        segmenter = StreamingSegmenter(
            preroll_ms=256,
            onset_ms=64,
            min_voiced_ms=224,
            silence_ms=448,
            keep_tail_silence_ms=256,
            partial_interval_s=0.9,
            max_utterance_s=14.0,
        )
        frames = np.concatenate(
            (silence_frames(10), tone_frames(44), silence_frames(20))
        )
        events = self._collect(segmenter, frames)
        kinds = [event.kind for event in events]
        self.assertEqual(kinds[0], "start")
        self.assertIn("partial", kinds)
        self.assertEqual(kinds.count("start"), 1)
        self.assertEqual(kinds.count("final"), 1)

        start = events[0]
        final = next(event for event in events if event.kind == "final")
        self.assertEqual(final.uid, start.uid)
        self.assertGreaterEqual(final.start, 0.0)
        self.assertGreater(final.end, final.start)
        self.assertIsNotNone(final.audio)
        self.assertAlmostEqual(
            final.end - final.start, len(final.audio) / 16000.0, places=5
        )
        duration = len(final.audio) / 16000.0
        self.assertGreater(duration, 1.2)
        self.assertLess(duration, 2.1)
        self.assertEqual(segmenter.flush(), [])
        self.assertFalse(segmenter.is_active)

        # Further silence must not re-emit the finished utterance.
        more = self._collect(segmenter, silence_frames(10))
        self.assertEqual([event for event in more if event.kind == "final"], [])

    def test_short_blip_is_discarded(self) -> None:
        segmenter = StreamingSegmenter(preroll_ms=64, onset_ms=64, min_voiced_ms=224)
        frames = np.concatenate((silence_frames(8), tone_frames(2), silence_frames(24)))
        events = self._collect(segmenter, frames)
        self.assertEqual([event for event in events if event.kind == "final"], [])
        self.assertEqual(segmenter.flush(), [])
        self.assertFalse(segmenter.is_active)

    def test_silence_only_produces_nothing(self) -> None:
        segmenter = StreamingSegmenter()
        events = self._collect(segmenter, silence_frames(160))
        self.assertEqual(events, [])
        self.assertEqual(segmenter.flush(), [])

    def test_long_speech_is_cut_at_max_utterance(self) -> None:
        segmenter = StreamingSegmenter(
            preroll_ms=64,
            onset_ms=64,
            min_voiced_ms=64,
            max_utterance_s=1.0,
            partial_interval_s=10.0,
        )
        events = self._collect(segmenter, tone_frames(70))
        finals = [event for event in events if event.kind == "final"]
        self.assertGreaterEqual(len(finals), 1)
        for final in finals:
            self.assertLessEqual(len(final.audio) / 16000.0, 1.05)
        self.assertEqual(len({event.uid for event in finals}), len(finals))

    def test_speech_probability_gate_is_independent_from_energy(self) -> None:
        segmenter = StreamingSegmenter(
            preroll_ms=64,
            onset_ms=64,
            min_voiced_ms=64,
            silence_ms=128,
            speech_threshold=0.5,
            partial_interval_s=10.0,
        )
        events = self._collect(segmenter, tone_frames(12), speech_prob=0.9)
        self.assertTrue(any(event.kind == "start" for event in events))
        events += self._collect(segmenter, tone_frames(6), speech_prob=0.1)
        finals = [event for event in events if event.kind == "final"]
        self.assertEqual(len(finals), 1)

        silent_segmenter = StreamingSegmenter(
            preroll_ms=64, onset_ms=64, min_voiced_ms=64, silence_ms=128
        )
        events = self._collect(silent_segmenter, silence_frames(20), speech_prob=0.99)
        self.assertEqual(events, [])

    def test_flush_finalizes_active_speech(self) -> None:
        segmenter = StreamingSegmenter(preroll_ms=64, onset_ms=64, min_voiced_ms=64)
        events = self._collect(segmenter, tone_frames(15))
        self.assertTrue(segmenter.is_active)
        self.assertEqual([event for event in events if event.kind == "final"], [])
        flushed = segmenter.flush()
        self.assertEqual(len(flushed), 1)
        self.assertEqual(flushed[0].kind, "final")
        self.assertEqual(segmenter.flush(), [])


class SettingsAndTextTests(unittest.TestCase):
    def test_settings_are_sanitized(self) -> None:
        settings = Settings(
            sensitivity=99,
            model_key="unknown",
            language="xx",
            font_size=1,
            opacity=1000,
            width_percent=0,
            overlay_x=2.5,
            overlay_y=-1.0,
            speed_percent=999,
            speed_auto=0,  # type: ignore[arg-type]
            prefer_gpu=0,  # type: ignore[arg-type]
        ).sanitized()
        self.assertEqual(settings.sensitivity, 10)
        self.assertEqual(settings.model_key, "small")
        self.assertEqual(settings.language, "auto")
        self.assertEqual(settings.font_size, 20)
        self.assertEqual(settings.opacity, 95)
        self.assertEqual(settings.width_percent, 35)
        self.assertEqual(settings.overlay_x, 1.0)
        self.assertEqual(settings.overlay_y, 0.0)
        self.assertEqual(settings.speed_percent, 100)
        self.assertFalse(settings.speed_auto)
        self.assertTrue(settings.overlay_context)
        self.assertFalse(settings.prefer_gpu)

    def test_settings_roundtrip_unicode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "config.json"
            original = Settings(
                device_id="扬声器 (测试)",
                device_name="扬声器 (测试)",
                model_key="base",
                language="zh",
                overlay_screen="DISPLAY-2",
                sensitivity=7,
                speed_percent=175,
                overlay_context=False,
            ).sanitized()
            save_settings(original, path)
            loaded = load_settings(path)
            self.assertEqual(loaded, original)
            self.assertIn("扬声器 (测试)", path.read_text(encoding="utf-8"))
            path.write_text("{not valid json", encoding="utf-8")
            self.assertEqual(load_settings(path), Settings())

    def test_speed_options_and_labels(self) -> None:
        self.assertEqual(SPEED_OPTIONS, (100, 125, 150, 175, 200, 250, 300))
        self.assertEqual(AUTO_SPEED, 0)
        for percent in SPEED_OPTIONS:
            self.assertEqual(Settings(speed_percent=percent).sanitized().speed_percent, percent)
        self.assertEqual(speed_label(100), "1×")
        self.assertEqual(speed_label(175), "1.75×")
        self.assertEqual(speed_label(200), "2×")
        self.assertEqual(speed_label(AUTO_SPEED), "自动")
        self.assertAlmostEqual(speed_to_float(125), 1.25)
        self.assertAlmostEqual(speed_to_float(300), 3.0)
        self.assertAlmostEqual(speed_to_float(AUTO_SPEED), 1.0)

    def test_old_config_migrates_one_x_to_auto_speed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(
                '{"speed_percent": 100, "model_key": "small"}', encoding="utf-8"
            )
            migrated = load_settings(path)
            self.assertTrue(migrated.speed_auto)
            # An explicit legacy fast choice must stay manual instead of being
            # silently overridden by the new automatic detector.
            path.write_text(
                '{"speed_percent": 200, "model_key": "small"}', encoding="utf-8"
            )
            manual = load_settings(path)
            self.assertFalse(manual.speed_auto)
            self.assertEqual(manual.speed_percent, 200)

    def test_hotword_parsing_and_prompt_echo_guard(self) -> None:
        self.assertEqual(
            parse_hotwords("DeepSeek，LiveSub, deepseek；WSOLA\n项目X"),
            ["DeepSeek", "LiveSub", "WSOLA", "项目X"],
        )
        self.assertEqual(parse_hotwords(""), [])
        many = parse_hotwords(",".join(f"术语{i}" for i in range(40)))
        self.assertEqual(len(many), 24)
        long_terms = parse_hotwords(",".join("字" * 40 for _ in range(8)))
        self.assertLessEqual(sum(len(term) for term in long_terms), 200)
        self.assertLessEqual(len(long_terms), 5)
        self.assertEqual(Settings(hotwords=["DeepSeek"]).sanitized().hotwords, ["DeepSeek"])
        prompt = "以下是带有方言口音的对话，请结合语境准确转写为简体中文。"
        self.assertEqual(strip_prompt_echo(prompt, prompt, []), "")
        self.assertEqual(
            strip_prompt_echo("以下是带有方言口音的对话", prompt, []), ""
        )
        self.assertEqual(
            strip_prompt_echo("正好在电影院门口见面", prompt, ["电影院"]),
            "正好在电影院门口见面",
        )
        self.assertEqual(strip_prompt_echo("DeepSeek, LiveSub", None, ["DeepSeek", "LiveSub"]), "")

    def test_sensitivity_mapping(self) -> None:
        self.assertAlmostEqual(sensitivity_to_threshold(5), 0.0045)
        self.assertLess(
            sensitivity_to_threshold(8), sensitivity_to_threshold(5)
        )
        self.assertAlmostEqual(sensitivity_to_speech_threshold(5), 0.50)
        self.assertAlmostEqual(sensitivity_to_speech_threshold(10), 0.30)
        self.assertAlmostEqual(sensitivity_to_speech_threshold(1), 0.66)

    def test_clean_text(self) -> None:
        raw = "你 好  世 界\n hello  world!!!\n\n再 见"
        self.assertEqual(clean_text(raw), "你好世界 hello world! 再见")
        self.assertEqual(clean_text("真的吗！！！"), "真的吗！")
        self.assertEqual(clean_text("等等..."), "等等.")
        self.assertEqual(clean_text("  \n "), "")

    def test_degenerate_detection(self) -> None:
        self.assertTrue(looks_degenerate("哈" * 12))
        self.assertTrue(looks_degenerate("我们下期再见" * 8))
        self.assertTrue(looks_degenerate("字" * 201))
        self.assertFalse(looks_degenerate("大家好，欢迎来到本期视频。今天我们聊聊人工智能字幕。"))
        self.assertFalse(looks_degenerate(""))
        self.assertFalse(looks_degenerate("好的好的，我们马上开始。"))

    def test_simplified_chinese_conversion(self) -> None:
        self.assertEqual(to_simplified("歡迎來到這個世界，語音識別。"), "欢迎来到这个世界，语音识别。")

    def test_model_catalog_matches_disk_state(self) -> None:
        self.assertIn("small", installed_models())
        self.assertTrue(model_ready("small"))
        self.assertFalse(model_ready("not-a-model"))


class SileroDetectorTests(unittest.TestCase):
    def test_matches_batched_vad_on_recorded_speech(self) -> None:
        from faster_whisper.audio import decode_audio

        from livesub.speech_vad import SileroSpeechDetector

        fixture = ROOT / "test_audio" / "line_01.wav"
        if not fixture.exists():
            self.skipTest("test_audio/line_01.wav fixture is absent")

        audio = decode_audio(str(fixture), sampling_rate=16000).astype(np.float32)
        audio = np.concatenate(
            (np.zeros(16000, dtype=np.float32), audio, np.zeros(16000, dtype=np.float32))
        )
        audio = audio[: (len(audio) // 512) * 512]
        det = SileroSpeechDetector()
        probs = []
        for offset in range(0, len(audio) - 511, 512):
            probs.append(det(audio[offset : offset + 512]))
        self.assertTrue(all(0.0 <= value <= 1.0 for value in probs))
        self.assertLess(float(np.mean(probs[:8])), 0.3)
        self.assertGreater(max(probs[31:]), 0.7)

        # Streaming state must match the bundled batched Silero pass exactly.
        from faster_whisper.vad import get_vad_model

        batched = np.asarray(get_vad_model()(audio), dtype=np.float32).reshape(-1)
        self.assertEqual(len(batched), len(probs))
        np.testing.assert_allclose(np.asarray(probs), batched, atol=1e-4, rtol=1e-4)


if __name__ == "__main__":
    unittest.main()
