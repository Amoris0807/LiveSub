from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PySide6.QtTest import QTest

from livesub import theme
from livesub.config import Settings, load_settings, save_settings
from livesub.ui import MainWindow

from tests.test_ui import ensure_app


def _rgba(hex_color: str, alpha: int) -> str:
    value = hex_color.lstrip("#")
    r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


class SkinSettingsTests(unittest.TestCase):
    def tearDown(self) -> None:
        theme.set_skin("paper")

    def test_default_sanitize_and_roundtrip(self) -> None:
        self.assertEqual(Settings().skin, "paper")
        self.assertEqual(Settings(skin="simple").sanitized().skin, "simple")
        self.assertEqual(Settings(skin="neon").sanitized().skin, "paper")
        self.assertEqual(Settings(skin="").sanitized().skin, "paper")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save_settings(Settings(skin="night", hotwords=["卷积"]), path)
            loaded = load_settings(path)
            self.assertEqual(loaded.skin, "night")
            self.assertEqual(loaded.hotwords, ["卷积"])
            path.write_text(json.dumps({"skin": "unknown"}), encoding="utf-8")
            self.assertEqual(load_settings(path).skin, "paper")


class SkinThemeTests(unittest.TestCase):
    def tearDown(self) -> None:
        theme.set_skin("paper")

    def test_skin_registry_and_globals(self) -> None:
        self.assertEqual(theme.SKIN_ORDER, ("paper", "simple", "night"))
        paper = theme.set_skin("paper")
        self.assertEqual(paper.key, "paper")
        paper_qss = theme.QSS
        simple = theme.set_skin("simple")
        self.assertEqual(simple.key, "simple")
        self.assertTrue(simple.flat)
        self.assertNotEqual(paper_qss, theme.QSS)
        self.assertIn(simple.accent, theme.QSS)
        self.assertEqual(theme.BG, simple.page)
        night = theme.set_skin("night")
        self.assertEqual(night.key, "night")
        self.assertEqual(theme.set_skin("does-not-exist").key, "paper")


class SkinWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = ensure_app()

    def test_switch_skin_updates_widgets_and_persists(self) -> None:
        from livesub import config as config_module

        original_path = config_module.CONFIG_PATH
        theme.set_skin("paper")
        with tempfile.TemporaryDirectory() as tmp:
            config_module.CONFIG_PATH = Path(tmp) / "config.json"
            window = None
            try:
                window = MainWindow(auto_init=False)
                window._hotkeys_registered = True
                self.assertEqual(window.settings.skin, "paper")
                self.assertEqual(window.skin_combo.currentData(), "paper")

                index = window.skin_combo.findData("simple")
                window.skin_combo.setCurrentIndex(index)
                self.app.processEvents()
                self.assertEqual(window.settings.skin, "simple")
                self.assertEqual(theme.current_skin().key, "simple")
                self.assertEqual(theme.current_skin().flat, True)
                self.assertIn(
                    _rgba(theme.SKINS["simple"].overlay_prev, 232),
                    window.overlay._prev_label.styleSheet(),
                )
                saved = json.loads(config_module.CONFIG_PATH.read_text(encoding="utf-8"))
                self.assertEqual(saved["skin"], "simple")

                # A second switch still works at runtime (night is not flat).
                window.skin_combo.setCurrentIndex(window.skin_combo.findData("night"))
                self.app.processEvents()
                self.assertEqual(window.settings.skin, "night")
                self.assertEqual(theme.current_skin().key, "night")
                self.assertTrue(theme.current_skin().flat)
                self.assertEqual(
                    window.overlay._label.styleSheet(),
                    f"color: {theme.SKINS['night'].overlay_text}; background: transparent; border: none;",
                )
            finally:
                if window is not None:
                    window.overlay.close()
                    window.engine.shutdown()
                    window.deleteLater()
                    self.app.processEvents()
                config_module.CONFIG_PATH = original_path
                theme.set_skin("paper")

    def test_window_starts_with_saved_skin(self) -> None:
        from livesub import config as config_module

        original_path = config_module.CONFIG_PATH
        theme.set_skin("paper")
        with tempfile.TemporaryDirectory() as tmp:
            config_module.CONFIG_PATH = Path(tmp) / "config.json"
            config_module.save_settings(Settings(skin="night"), config_module.CONFIG_PATH)
            window = None
            try:
                window = MainWindow(auto_init=False)
                window._hotkeys_registered = True
                self.assertEqual(window.settings.skin, "night")
                self.assertEqual(theme.current_skin().key, "night")
                self.assertEqual(window.skin_combo.currentData(), "night")
                self.assertEqual(
                    window.overlay._label.styleSheet(),
                    f"color: {theme.SKINS['night'].overlay_text}; background: transparent; border: none;",
                )
            finally:
                if window is not None:
                    window.overlay.close()
                    window.engine.shutdown()
                    window.deleteLater()
                    self.app.processEvents()
                config_module.CONFIG_PATH = original_path
                theme.set_skin("paper")

    def test_position_button_is_fully_visible_without_scrolling(self) -> None:
        from livesub import config as config_module

        original_path = config_module.CONFIG_PATH
        theme.set_skin("paper")
        with tempfile.TemporaryDirectory() as tmp:
            config_module.CONFIG_PATH = Path(tmp) / "config.json"
            window = None
            try:
                window = MainWindow(auto_init=False)
                window._hotkeys_registered = True
                window.show()
                QTest.qWait(120)
                self.assertEqual(window.height(), 880)
                scrollbar = window.right_scroll.verticalScrollBar()
                self.assertEqual(scrollbar.maximum(), 0)
                button = window.position_button
                self.assertEqual(button.text(), "调整字幕位置")
                visible = button.visibleRegion().boundingRect()
                self.assertEqual(visible.height(), button.height())
                self.assertEqual(visible.width(), button.width())
            finally:
                if window is not None:
                    window.overlay.close()
                    window.engine.shutdown()
                    window.close()
                    window.deleteLater()
                    self.app.processEvents()
                config_module.CONFIG_PATH = original_path
                theme.set_skin("paper")


if __name__ == "__main__":
    unittest.main()
