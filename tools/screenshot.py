"""Render the main window with sample content for visual verification."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from livesub.theme import BG, BG_SOFT, BRASS, FIELD, QSS, TEXT, TEXT_SOFT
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

    window = MainWindow(auto_init=False)
    window.settings.model_key = "small"
    window.model_combo.blockSignals(True)
    window.model_combo.setCurrentIndex(window.model_combo.findData("small"))
    window.model_combo.blockSignals(False)
    window.settings.speed_percent = 200
    window.settings.overlay_context = True
    window.speed_combo.setCurrentIndex(window.speed_combo.findData(200))
    window.audio_panel.set_speed(200)
    window.overlay.set_context_enabled(True)
    window._model_phase = "ready"
    window._loaded_device = "CUDA · float16"
    window._update_model_panel()
    window._update_status_pill()
    window._sync_controls()
    window._set_status("语音模型已就绪（CUDA · float16），已选择 2× 倍速适配，可以开始配字幕", "ok")
    window.history.append_entry(12.4, 15.8, "我们今晚要去看看那部新上映的电影。", "zh")
    window.history.append_entry(16.2, 19.5, "听说它的配乐和画面都很惊艳。", "zh")
    window.history.append_entry(20.1, 23.6, "那就买晚场，看完正好散步回家。", "zh")
    window.stage.set_final("听说它的配乐和画面都很惊艳。", 16.2)
    window.overlay.set_final(
        "听说它的配乐和画面都很惊艳。",
        "我们今晚要去看看那部新上映的电影。",
    )
    window.audio_panel.set_elapsed(132)
    for level in (
        0.18, 0.32, 0.56, 0.74, 0.48, 0.22, 0.12, 0.25, 0.62, 0.86, 0.7, 0.44,
        0.3, 0.5, 0.38, 0.2, 0.34, 0.66, 0.58, 0.4, 0.28, 0.16, 0.3, 0.52,
    ):
        window.audio_panel.set_level(level)
    window.show()

    def _finish() -> None:
        window.grab().save(str(out))
        window.close()
        app.quit()

    QTimer.singleShot(900, _finish)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
