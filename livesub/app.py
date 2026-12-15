from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
import traceback
from logging.handlers import RotatingFileHandler

from .config import APP_NAME, APP_TITLE, APP_VERSION, LOG_DIR
from .theme import BG, BG_SOFT, BRASS, FIELD, QSS, TEXT, TEXT_SOFT
from .widgets import make_app_icon


def _configure_logging() -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            LOG_DIR / "livesub.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"
        )
    except OSError:
        return
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="LiveSub",
        description="为电脑正在播放的视频实时生成 AI 字幕的 Windows 桌面软件。",
    )
    parser.add_argument("--version", action="version", version=f"LiveSub {APP_VERSION}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    # Reduce noisy native-library banners; keep the app's own logging tidy.
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "LiveSub.Subtitle.Desktop.1"
            )
        except Exception:
            pass

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .ui import MainWindow

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_TITLE)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("LiveSub")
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
    palette.setColor(QPalette.ColorRole.Button, QColor(BG_SOFT))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(BRASS))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#140E05"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#101A29"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    app.setPalette(palette)

    _configure_logging()

    def _excepthook(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logging.getLogger("livesub").error("Unhandled exception:\n%s", text)
        try:
            QMessageBox.critical(
                None,
                "LiveSub 遇到问题",
                f"程序遇到未处理的异常，详细信息已写入日志：\n{exc_value}",
            )
        except Exception:
            pass

    sys.excepthook = _excepthook

    window = MainWindow(auto_init=True)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

