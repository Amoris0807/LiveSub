"""Render the main window with sample content for visual verification."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from livesub.theme import BG, BG_SOFT, BRASS, FIELD, QSS, TEXT, TEXT_SOFT
import livesub.config as config_module
from livesub.ui import MainWindow
from livesub.widgets import make_app_icon


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "screenshot.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setWindowIcon(make_app_icon())
    app.setStyleSheet(QSS)
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(13)
    app.setFont(font)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(FIELD))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(BG_SOFT))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT_SOFT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(BRASS))
    app.setPalette(palette)

    temp_dir = tempfile.TemporaryDirectory()
    config_module.CONFIG_PATH = Path(temp_dir.name) / "config.json"
    window = MainWindow(auto_init=False)
    window.course_mode_toggle.setChecked(True)
    window.course_topic_edit.setText("信号与系统 · 傅里叶变换")
    window._on_course_topic_changed()
    window.hotword_edit.setText("傅里叶变换，卷积，采样定理")
    window._on_hotwords_changed()
    window.settings.model_key = "small"
    window.model_combo.blockSignals(True)
    window.model_combo.setCurrentIndex(window.model_combo.findData("small"))
    window.model_combo.blockSignals(False)
    window._detected_speed_percent = 200
    window.audio_panel.set_speed(200)
    window._model_phase = "ready"
    window._loaded_device = "CUDA · float16"
    window._update_model_panel()
    window._update_status_pill()
    window._sync_controls()
    window._set_status("网课模式已开启 · 自动检测到 2× 倍速；模型已就绪（CUDA · float16）", "ok")
    window.history.append_entry(12.4, 15.8, "大家好，欢迎来到本节信号与系统课程。", "zh")
    window.history.append_entry(16.2, 19.5, "今天我们从傅里叶变换的物理意义讲起。", "zh")
    window.history.append_entry(20.1, 23.6, "记住：时域里的卷积，在频域里会变成乘法。", "zh")
    window.stage.set_final("记住：时域里的卷积，在频域里会变成乘法。", 20.1)
    window.stage.hint.setText("自动检测到约 2× 倍速，已还原语速；继续听讲，术语与重点会自动记录。")
    window.overlay.set_final(
        "记住：时域里的卷积，在频域里会变成乘法。",
        "今天我们从傅里叶变换的物理意义讲起。",
    )
    window.audio_panel.set_elapsed(132)
    for level in (
        0.18, 0.32, 0.56, 0.74, 0.48, 0.22, 0.12, 0.25, 0.62, 0.86, 0.7, 0.44,
        0.3, 0.5, 0.38, 0.2, 0.34, 0.66, 0.58, 0.4, 0.28, 0.16, 0.3, 0.52,
    ):
        window.audio_panel.set_level(level)
    window._hotkeys_registered = True  # preview only: do not grab global hotkeys
    window.show()

    def _finish() -> None:
        window.grab().save(str(out))
        window.close()
        app.quit()

    QTimer.singleShot(900, _finish)
    code = app.exec()
    temp_dir.cleanup()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
