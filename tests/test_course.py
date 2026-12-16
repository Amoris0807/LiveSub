from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QApplication

import livesub.config as config_module
from livesub.catalog import COURSE_PROMPT_EN, COURSE_PROMPT_ZH, course_prompt
from livesub.config import Settings, load_settings, save_settings
from livesub.transcriber import Transcriber
from livesub.ui import MainWindow
from livesub.widgets import HistoryPanel, SubtitleStage


def ensure_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class CourseConfigAndPromptTests(unittest.TestCase):
    def test_course_prompt_for_languages(self):
        zh = course_prompt("zh", "高等数学 傅里叶变换")
        self.assertIn(COURSE_PROMPT_ZH, zh)
        self.assertIn("课程主题：高等数学 傅里叶变换", zh)
        self.assertNotIn("课程主题", course_prompt("zh"))
        en = course_prompt("en", "Linear Algebra")
        self.assertIn(COURSE_PROMPT_EN, en)
        self.assertIn("Lecture topic: Linear Algebra", en)
        self.assertIsNone(course_prompt("ja", "数学"))
        self.assertIn("课程主题", course_prompt("yue", "算法"))
        self.assertIn("课程主题", course_prompt("auto", "编译原理"))

    def test_transcriber_builds_course_prompt_without_loading_model(self):
        transcriber = Transcriber(model_key="small", language="zh")
        self.assertIsNone(transcriber._prompt_for("zh"))
        transcriber.set_course_mode(True, "  线性代数   特征值  ")
        self.assertTrue(transcriber.course_mode)
        self.assertEqual(transcriber.course_topic, "线性代数 特征值")
        prompt = transcriber._prompt_for("zh")
        self.assertIn(COURSE_PROMPT_ZH, prompt)
        self.assertIn("课程主题：线性代数 特征值", prompt)
        mixed = transcriber._prompt_for("zh_mix")
        self.assertIn("中英混合", mixed)
        self.assertIn(COURSE_PROMPT_ZH, mixed)
        cantonese = transcriber._prompt_for("yue")
        self.assertIn("粤语", cantonese)
        self.assertIn(COURSE_PROMPT_ZH, cantonese)
        self.assertIn(COURSE_PROMPT_EN, transcriber._prompt_for("en"))
        self.assertIsNone(transcriber._prompt_for("ja"))
        transcriber.set_course_mode(False)
        self.assertIsNone(transcriber._prompt_for("zh"))

    def test_settings_sanitize_and_roundtrip_course_fields(self):
        settings = Settings(course_mode=True, course_topic="  高等数学   傅里叶变换  ").sanitized()
        self.assertTrue(settings.course_mode)
        self.assertEqual(settings.course_topic, "高等数学 傅里叶变换")
        long_topic = Settings(course_topic="课" * 80).sanitized().course_topic
        self.assertEqual(len(long_topic), 60)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save_settings(settings, path)
            loaded = load_settings(path)
            self.assertTrue(loaded.course_mode)
            self.assertEqual(loaded.course_topic, "高等数学 傅里叶变换")
            # Old configs without course fields stay in normal mode.
            old = Path(tmp) / "old.json"
            old.write_text('{"speed_percent": 100, "language": "zh"}', encoding="utf-8")
            migrated = load_settings(old)
            self.assertFalse(migrated.course_mode)
            self.assertEqual(migrated.course_topic, "")


class CourseWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = ensure_app()

    def test_stage_lecture_copy(self):
        stage = SubtitleStage()
        stage.set_course_mode(True)
        self.assertIn("网课模式", stage.kicker.text())
        self.assertIn("网课", stage.caption.text())
        stage.set_final("傅里叶变换把时域信号变成频域。", 3.0)
        self.assertIn("网课模式", stage.kicker.text())
        stage.set_course_mode(False)
        self.assertIn("实时字幕", stage.kicker.text())
        self.assertIn("傅里叶变换", stage.caption.text())
        stage.set_idle()
        self.assertIn("实时字幕", stage.kicker.text())

    def test_history_markdown_notes_and_export(self):
        panel = HistoryPanel()
        self.assertTrue(panel.markdown_notes() == "")
        self.assertTrue(panel.notes_button.isHidden())
        panel.append_entry(12.0, 20.0, "今天我们讲傅里叶变换。", "ZH")
        panel.append_entry(137.0, 140.0, "频域把卷积变成乘法。", "ZH")
        panel.set_course_mode(True)
        panel.set_notes_context("信号与系统 课堂笔记", "高等数学 · 傅里叶变换", ["傅里叶变换", "卷积"])
        self.assertFalse(panel.notes_button.isHidden())
        text = panel.markdown_notes(datetime(2026, 12, 16, 23, 5))
        self.assertTrue(text.startswith("# 信号与系统 课堂笔记\n"))
        self.assertIn("生成时间：2026-12-16 23:05 · 字幕：2 条 · 时长：02:08", text)
        self.assertIn("- **课程主题**：高等数学 · 傅里叶变换", text)
        self.assertIn("- **术语热词**：傅里叶变换、卷积", text)
        self.assertIn("## 课堂实录", text)
        self.assertIn("**[00:12]** 今天我们讲傅里叶变换。", text)
        self.assertIn("**[02:17]** 频域把卷积变成乘法。", text)
        with tempfile.TemporaryDirectory() as tmp:
            target = panel.export_notes_to(Path(tmp) / "lesson", datetime(2026, 12, 16, 23, 5))
            self.assertEqual(target.suffix, ".md")
            raw = target.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r\n", raw)
            self.assertEqual(raw.decode("utf-8"), text)
        panel.set_course_mode(False)
        self.assertTrue(panel.notes_button.isHidden())

    def test_course_mode_toggle_is_ready_to_study_preset(self):
        old_path = config_module.CONFIG_PATH
        with tempfile.TemporaryDirectory() as tmp:
            config_module.CONFIG_PATH = Path(tmp) / "config.json"
            window = None
            try:
                window = MainWindow(auto_init=False)
                window.course_mode_toggle.setChecked(True)
                self.app.processEvents()
                self.assertTrue(window.settings.course_mode)
                self.assertTrue(window.settings.speed_auto)
                self.assertTrue(window.settings.overlay_context)
                self.assertEqual(window.settings.language, "zh")
                self.assertEqual(window.speed_combo.currentData(), 0)
                self.assertTrue(window.overlay_context_toggle.isChecked())
                self.assertTrue(window.overlay._show_context)
                self.assertTrue(window.engine.transcriber.course_mode)
                self.assertFalse(window.course_context_box.isHidden())
                self.assertFalse(window.history.notes_button.isHidden())
                self.assertTrue(window.stage._course_mode)
                self.assertIn("网课模式", window.stage.kicker.text())
                window.course_topic_edit.setText("  信号与系统   采样定理 ")
                window._on_course_topic_changed()
                self.assertEqual(window.settings.course_topic, "信号与系统 采样定理")
                self.assertEqual(window.engine.transcriber.course_topic, "信号与系统 采样定理")
                self.assertEqual(window.history._notes_topic, "信号与系统 采样定理")
                window.course_mode_toggle.setChecked(False)
                self.app.processEvents()
                self.assertFalse(window.settings.course_mode)
                self.assertFalse(window.engine.transcriber.course_mode)
                self.assertFalse(window.course_context_box.isVisible())
            finally:
                if window is not None:
                    window.overlay.close()
                    window.engine.shutdown()
                    window.deleteLater()
                    self.app.processEvents()
                config_module.CONFIG_PATH = old_path


if __name__ == "__main__":
    unittest.main()
