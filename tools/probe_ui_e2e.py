"""Drive the real MainWindow through one isolated end-to-end subtitle session."""

from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEventLoop, QTimer, Qt
from PySide6.QtGui import QGuiApplication

import livesub.config as config

PROBE_CONFIG = ROOT / "data" / "probe_ui_config.json"
PROBE_CONFIG.unlink(missing_ok=True)
config.CONFIG_PATH = PROBE_CONFIG

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from livesub.theme import QSS
from livesub.ui import MainWindow
from livesub.widgets import make_app_icon
from tools.probe_iso_e2e import play_wav_to_device


def wait_until(predicate, timeout: float, label: str) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 80)
        if predicate():
            return
        time.sleep(0.03)
    raise TimeoutError(f"timeout waiting for {label}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wav", default=str(ROOT / "test_audio" / "long_dialogue.wav"))
    parser.add_argument("--speed", type=int, default=100)
    parser.add_argument("--auto", action="store_true", help="test automatic speed detection")
    parser.add_argument("--course", action="store_true", help="test the lecture/course mode preset")
    parser.add_argument("--expected", type=int, default=6)
    parser.add_argument(
        "--screenshot", default=str(ROOT / "docs" / "screenshot_live.png")
    )
    options = parser.parse_args()
    started = time.monotonic()

    def log(*parts) -> None:
        print(f"[{time.monotonic() - started:5.1f}s]", *parts, flush=True)

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setWindowIcon(make_app_icon())
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(13)
    app.setFont(font)

    window = MainWindow(auto_init=True)
    window._hotkeys_registered = True  # tests must not steal the user's hotkeys
    window.show()
    try:
        return _run_session(window, log, started, options)
    finally:
        if window.engine.state in ("starting", "listening"):
            window.engine.stop_listening()
            wait_until(lambda: window._state == "idle", 15, "idle before close")
        try:
            window.close()
        except Exception:
            pass
        QApplication.processEvents()


def _run_session(window: MainWindow, log, started: float, options) -> int:
    if options.course:
        window.course_mode_toggle.setChecked(True)
        QApplication.processEvents()
        window.course_topic_edit.setText("信号与系统 · 傅里叶变换")
        window._on_course_topic_changed()
        window.hotword_edit.setText("傅里叶变换，卷积，采样定理")
        window._on_hotwords_changed()
        QApplication.processEvents()
        assert window.settings.course_mode and window.settings.speed_auto
        assert window.settings.language == "zh"
        assert window.engine.transcriber.course_mode
        log(
            "course mode:",
            window.settings.course_mode,
            "| topic:",
            window.settings.course_topic,
            "| hotwords:",
            window.settings.hotwords,
        )

    wait_until(lambda: window._model_phase == "ready", 90, "model ready")
    log("model ready:", window._loaded_device, "| status:", window.status_text.toolTip())

    # Pick the isolated endpoint so any audio on the default speaker is ignored.
    target_index = next(
        (
            i
            for i in range(window.device_combo.count())
            if "H25T7" in window.device_combo.itemText(i)
        ),
        -1,
    )
    if target_index < 0:
        raise RuntimeError("H25T7-3 loopback endpoint not found")
    window.device_combo.setCurrentIndex(target_index)
    QApplication.processEvents()
    device = window._selected_device()
    assert device is not None and "H25T7" in device.name
    window.language_combo.setCurrentIndex(window.language_combo.findData("zh"))
    requested_speed = 0 if (options.auto or options.course) else options.speed
    speed_index = window.speed_combo.findData(requested_speed)
    if speed_index < 0:
        raise RuntimeError(f"speed option not found: {requested_speed}")
    window.speed_combo.setCurrentIndex(speed_index)
    QApplication.processEvents()
    log(
        "endpoint:",
        device.name,
        "| speed:",
        "auto" if (options.auto or options.course) else window.settings.speed_percent,
    )

    # Overlay positioning mode should toggle input transparency cleanly.
    window.position_button.click()
    QApplication.processEvents()
    assert window.overlay.positioning, "overlay did not enter positioning mode"
    window.overlay.set_positioning(False)
    QApplication.processEvents()
    assert not window.overlay.positioning

    window.audio_panel.start_button.click()
    wait_until(lambda: window._state == "listening", 8, "listening state")
    log("listening started, button:", window.audio_panel.start_button.text())

    wav = Path(options.wav)
    thread = threading.Thread(
        target=play_wav_to_device, args=(wav, device.name), daemon=True
    )
    thread.start()
    if options.auto or options.course:
        wait_until(
            lambda: window._detected_speed_percent == 200,
            20,
            "automatic 2x speed detection",
        )
        log("auto-detected speed:", window._detected_speed_percent)
        assert "ADAPT 2×" in window.audio_panel.track_tag.text()
        assert "自动检测到 2×" in window.status_text.toolTip()
        deadline = time.monotonic() + 30
        while thread.is_alive() and time.monotonic() < deadline:
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 80)
            time.sleep(0.03)
        # Let the last utterance flush while still listening.
        deadline = time.monotonic() + 2.4
        while time.monotonic() < deadline:
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 80)
            time.sleep(0.03)
        QApplication.processEvents()
    else:
        wait_until(
            lambda: len(window.history.entries) >= options.expected,
            60,
            f"{options.expected} final captions",
        )
    QApplication.processEvents()
    log("captions:", len(window.history.entries))
    for entry in window.history.entries:
        log(f"  > [{entry[0]:6.2f}-{entry[1]:6.2f}]", entry[2])
    starts = [entry[0] for entry in window.history.entries]
    assert all(
        later >= earlier - 0.02 for earlier, later in zip(starts, starts[1:])
    ), f"caption timeline went backwards: {starts}"

    last_text = window.history.entries[-1][2]
    assert window.overlay.isVisible(), "overlay should be visible while recording"
    assert (
        window.overlay._label.text().replace("\n", "") == last_text
    ), "overlay should show the latest final"
    if (
        window.settings.overlay_context
        and len(window.history.entries) >= 2
        and "\n" not in window.overlay._label.text()
    ):
        previous_text = window.history.entries[-2][2]
        assert window.overlay._prev_label.text() == previous_text, "previous line not shown"
        assert window.overlay._prev_label.isVisible(), "previous line label hidden"
        log("overlay previous line:", previous_text)
    if options.auto or options.course:
        assert "ADAPT 2×" in window.audio_panel.track_tag.text(), "auto speed tag not updated"
        assert max(starts) >= 6.0, f"timeline did not advance past speed switch: {starts}"
        joined = " ".join(entry[2] for entry in window.history.entries)
        assert "电影院" in joined and "配乐" in joined and "感谢观看" in joined
    elif options.speed > 100:
        assert "ADAPT" in window.audio_panel.track_tag.text(), "speed tag not updated"
        assert "倍速适配" in window.status_text.toolTip()
    assert "停止" in window.audio_panel.start_button.text()
    if options.course:
        assert "网课模式" in window.stage.kicker.text(), "stage should show lecture kicker"
        assert not window.history.notes_button.isHidden(), "notes button should be available"
        assert window.history.markdown_notes(), "course notes should render"
    window.grab().save(str(options.screenshot))

    window.audio_panel.start_button.click()
    wait_until(lambda: window._state == "idle", 15, "idle after stop")
    log("stopped; status:", window.status_text.toolTip())
    assert not window.overlay.isVisible(), "overlay should hide after the session ends"
    if options.auto or options.course:
        assert len(window.history.entries) >= max(3, options.expected - 2)
        if options.course:
            notes_path = ROOT / "docs" / "sample_notes.md"
            window.history.export_notes_to(notes_path)
            notes = notes_path.read_text(encoding="utf-8")
            assert "信号与系统 · 傅里叶变换" in notes
            assert "傅里叶变换、卷积、采样定理" in notes
            assert "## 课堂实录" in notes
            log("course notes exported:", notes_path.stat().st_size, "bytes")
            assert "网课结束" in window.status_text.toolTip()
    else:
        assert len(window.history.entries) == options.expected
        srt_path = ROOT / "docs" / "sample_output.srt"
        window.history.export_to(srt_path)
        assert srt_path.exists() and srt_path.stat().st_size > 100
        log("SRT exported:", srt_path.stat().st_size, "bytes")

    thread.join(timeout=2)
    log("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
