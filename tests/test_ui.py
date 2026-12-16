from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from livesub import overlay as overlay_module
from livesub.overlay import SubtitleOverlay
from livesub.widgets import HistoryPanel, srt_timestamp

_APP: QApplication | None = None


def ensure_app() -> QApplication:
    global _APP
    app = QApplication.instance()
    if app is None:
        app = QApplication(["livesub-tests"])
    _APP = app
    return app


class OverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = ensure_app()

    def _pump(self, ms: int = 40) -> None:
        deadline = time.monotonic() + ms / 1000.0
        while time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)

    def _exstyle(self, overlay: SubtitleOverlay) -> int:
        return int(
            overlay_module._user32.GetWindowLongW(
                int(overlay.winId()), overlay_module.GWL_EXSTYLE
            )
        )

    def test_caption_visibility_and_click_through(self) -> None:
        overlay = SubtitleOverlay(font_size=30, opacity=70, width_percent=70)
        try:
            overlay.set_session_active(True)
            self.assertFalse(overlay.isVisible())
            overlay.set_final("第一句字幕。")
            overlay.set_partial("正在识别")
            self._pump(80)
            self.assertTrue(overlay.isVisible())
            self.assertEqual(overlay._label.text(), "正在识别…")
            self.assertEqual(overlay._text, "正在识别…")
            if overlay_module.IS_WINDOWS:
                self.assertTrue(self._exstyle(overlay) & overlay_module.WS_EX_TRANSPARENT)

            # A quiet caption bar hides itself after the timeout but comes back
            # as soon as a new line arrives.
            overlay._hide_timer.setInterval(30)
            overlay.set_final("第二句字幕。")
            self._pump(90)
            self.assertFalse(overlay.isVisible())
            overlay._hide_timer.setInterval(5000)
            overlay.set_final("第三句字幕。")
            self._pump(40)
            self.assertTrue(overlay.isVisible())
            self.assertEqual(overlay._label.text(), "第三句字幕。")

            overlay.set_session_active(False)
            self._pump(30)
            self.assertFalse(overlay.isVisible())
            self.assertEqual(overlay._label.text(), "")
        finally:
            overlay.close()

    def test_positioning_mode_drag_saves_anchor(self) -> None:
        overlay = SubtitleOverlay(font_size=28, opacity=70, width_percent=60)
        anchors: list[tuple[float, float, str]] = []
        overlay.anchor_changed.connect(lambda x, y, name: anchors.append((x, y, name)))
        try:
            overlay.set_session_active(True)
            overlay.set_final("定位前的字幕")
            self._pump(40)
            overlay.set_positioning(True)
            self._pump(40)
            self.assertTrue(overlay._positioning)
            self.assertEqual(overlay._label.text(), "拖动到视频字幕的位置，松开即可保存")
            self.assertIsNot(overlay.cursor().shape(), Qt.CursorShape.ArrowCursor)
            if overlay_module.IS_WINDOWS:
                self.assertFalse(self._exstyle(overlay) & overlay_module.WS_EX_TRANSPARENT)

            start = overlay.frameGeometry().center()
            start_global = QPointF(start.x(), start.y())
            end_global = QPointF(start_global.x() + 24.0, start_global.y() - 26.0)
            local = QPointF(8.0, 8.0)
            press = QMouseEvent(
                QEvent.Type.MouseButtonPress,
                local,
                start_global,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            overlay.mousePressEvent(press)
            self.assertTrue(overlay._dragging)
            move = QMouseEvent(
                QEvent.Type.MouseMove,
                local,
                end_global,
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            overlay.mouseMoveEvent(move)
            release = QMouseEvent(
                QEvent.Type.MouseButtonRelease,
                local,
                end_global,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
            overlay.mouseReleaseEvent(release)
            self._pump(40)
            self.assertFalse(overlay._dragging)
            self.assertEqual(len(anchors), 1)
            x, y, _screen_name = anchors[0]
            self.assertTrue(0.0 <= x <= 1.0)
            self.assertTrue(0.0 <= y <= 1.0)
            self.assertAlmostEqual(overlay._anchor_x, x, places=6)
            self.assertAlmostEqual(overlay._anchor_y, y, places=6)

            overlay.set_positioning(False)
            self._pump(30)
            self.assertFalse(overlay._positioning)
            self.assertFalse(overlay.isVisible())
            if overlay_module.IS_WINDOWS:
                self.assertTrue(self._exstyle(overlay) & overlay_module.WS_EX_TRANSPARENT)
        finally:
            overlay.set_positioning(False)
            overlay.close()

    def test_style_changes_update_geometry(self) -> None:
        overlay = SubtitleOverlay(font_size=24, opacity=60, width_percent=50)
        try:
            overlay.set_session_active(True)
            overlay.set_final("字幕样式会实时更新。")
            self._pump(30)
            small_width = overlay.width()
            overlay.apply_style(font_size=48, opacity=90, width_percent=80)
            self._pump(30)
            self.assertGreater(overlay.width(), small_width)
            self.assertEqual(overlay._label.font().pixelSize(), 48)
            self.assertEqual(overlay._label.text(), "字幕样式会实时更新。")
        finally:
            overlay.close()

    def test_previous_line_context_can_be_toggled(self) -> None:
        overlay = SubtitleOverlay(font_size=30, opacity=70, width_percent=70)
        try:
            overlay.set_session_active(True)
            overlay.set_final("第一句字幕。")
            self._pump(30)
            self.assertFalse(overlay._prev_label.isVisible())
            height_without_context = overlay.height()

            overlay.set_final("第二句字幕。", "第一句字幕。")
            self._pump(30)
            self.assertEqual(overlay._label.text(), "第二句字幕。")
            self.assertEqual(overlay._prev_label.text(), "第一句字幕。")
            self.assertTrue(overlay._prev_label.isVisible())
            self.assertGreater(overlay.height(), height_without_context)

            overlay.set_context_enabled(False)
            self._pump(30)
            self.assertFalse(overlay._prev_label.isVisible())
            self.assertEqual(overlay.height(), height_without_context)

            overlay.set_context_enabled(True)
            self._pump(30)
            self.assertTrue(overlay._prev_label.isVisible())
            self.assertEqual(overlay._prev_label.text(), "第一句字幕。")

            overlay.set_partial("下一句")
            self._pump(30)
            self.assertEqual(overlay._label.text(), "下一句…")
            self.assertEqual(overlay._prev_label.text(), "第一句字幕。")

            overlay.set_positioning(True)
            self._pump(20)
            self.assertFalse(overlay._prev_label.isVisible())
            overlay.set_positioning(False)
            self._pump(20)
            overlay.set_final("第三句字幕。", "第三句字幕。")
            self._pump(20)
            self.assertFalse(overlay._prev_label.isVisible())

            overlay.set_session_active(False)
            self._pump(20)
            self.assertEqual(overlay._prev_label.text(), "")
        finally:
            overlay.set_positioning(False)
            overlay.close()

    def test_long_caption_uses_two_balanced_lines(self) -> None:
        overlay = SubtitleOverlay(font_size=34, opacity=70, width_percent=60)
        try:
            overlay.set_session_active(True)
            overlay.set_final("第一句。")
            self._pump(30)
            single_line_height = overlay.height()

            long_text = (
                "这是一段故意写得很长的测试字幕用来检查字幕会不会把画面撑成很多行"
                "同时保持整句内容完整"
            )
            overlay.set_final(long_text, "上一句已经退位。")
            self._pump(30)
            # A two-line current sentence owns both KTV lines; the previous
            # sentence steps aside instead of producing a third line.
            self.assertFalse(overlay._prev_label.isVisible())
            self.assertEqual(overlay._label.text().count("\n"), 1)
            self.assertEqual(len(overlay._label.text().splitlines()), 2)
            self.assertEqual(
                overlay._label.text().replace("\n", ""), long_text
            )
            self.assertGreater(overlay.height(), single_line_height)

            very_long = "超长字幕" * 120
            overlay.set_final(very_long, "上一句。")
            self._pump(30)
            self.assertEqual(overlay._label.text().count("\n"), 1)
            self.assertFalse(overlay._prev_label.isVisible())
        finally:
            overlay.close()


class HistoryPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = ensure_app()

    def test_srt_format_and_export(self) -> None:
        self.assertEqual(srt_timestamp(0.0), "00:00:00,000")
        self.assertEqual(srt_timestamp(1.2344), "00:00:01,234")
        self.assertEqual(srt_timestamp(3661.25), "01:01:01,250")
        self.assertEqual(srt_timestamp(-5.0), "00:00:00,000")

        panel = HistoryPanel()
        self.assertFalse(panel.export_button.isEnabled())
        panel.append_entry(0.125, 1.5, "大家好\n欢迎收看", "zh")
        panel.append_entry(3661.0, 3662.25, "小于号 < 和 & 结束", "ZH")
        self.assertTrue(panel.export_button.isEnabled())
        self.assertEqual(panel.count_label.text(), "2 条")
        expected = (
            "1\n"
            "00:00:00,125 --> 00:00:01,500\n"
            "大家好\n欢迎收看\n"
            "\n"
            "2\n"
            "01:01:01,000 --> 01:01:02,250\n"
            "小于号 < 和 & 结束\n"
        )
        self.assertEqual(panel.srt_text(), expected)
        self.assertIn("&lt;", panel.view.toHtml())
        self.assertIn("&amp;", panel.view.toHtml())

        with tempfile.TemporaryDirectory() as tmp:
            written = panel.export_to(Path(tmp) / "字幕导出.txt")
            self.assertEqual(written.suffix, ".srt")
            raw = written.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertEqual(raw.decode("utf-8-sig"), expected)

        panel.clear_history()
        self.assertEqual(panel.entries, [])
        self.assertEqual(panel.srt_text(), "")
        self.assertFalse(panel.export_button.isEnabled())

    def test_zero_length_entry_gets_readable_duration(self) -> None:
        panel = HistoryPanel()
        panel.append_entry(3.0, 3.0, "这一句", "zh")
        self.assertIn("00:00:03,000 --> 00:00:03,800", panel.srt_text())


if __name__ == "__main__":
    unittest.main()
