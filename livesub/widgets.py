from __future__ import annotations

import html
import re
from collections import deque
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .config import AUTO_SPEED, DATA_DIR, ROOT, speed_label
from .theme import (
    BG,
    BORDER,
    BRASS,
    BRASS_DARK,
    BRASS_LIGHT,
    INK,
    MUTED,
    MUTED_2,
    PANEL,
    ROSE,
    TEAL,
    TEXT,
    TEXT_SOFT,
    repolish,
)


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def draw_brand(painter: QPainter, rect: QRectF) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    w, h = rect.width(), rect.height()
    path = QPainterPath()
    path.addRoundedRect(rect, w * 0.27, w * 0.27)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor("#FFE6AE"))
    gradient.setColorAt(0.45, QColor("#ECB650"))
    gradient.setColorAt(1.0, QColor("#BD8228"))
    painter.fillPath(path, gradient)

    # Soft highlight in the upper-left corner.
    highlight = QRadialGradient(
        QPointF(rect.left() + w * 0.25, rect.top() + h * 0.18), w * 0.6
    )
    highlight.setColorAt(0.0, QColor(255, 255, 255, 70))
    highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setClipPath(path)
    painter.fillRect(rect, highlight)

    ink = QColor(INK)
    # Play triangle, nudged upward to leave room for the caption bars.
    triangle = QPolygonF(
        [
            QPointF(rect.left() + w * 0.37, rect.top() + h * 0.23),
            QPointF(rect.left() + w * 0.37, rect.top() + h * 0.62),
            QPointF(rect.left() + w * 0.68, rect.top() + h * 0.425),
        ]
    )
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(ink)
    painter.drawPolygon(triangle)

    bar_pen = QPen(QColor(INK), max(2.0, h * 0.075))
    bar_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(bar_pen)
    painter.drawLine(
        QPointF(rect.left() + w * 0.27, rect.top() + h * 0.78),
        QPointF(rect.left() + w * 0.73, rect.top() + h * 0.78),
    )
    painter.restore()


def brand_pixmap(size: int = 128) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    margin = max(1.0, size * 0.045)
    draw_brand(painter, QRectF(margin, margin, size - 2 * margin, size - 2 * margin))
    painter.end()
    return pixmap


def make_app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(brand_pixmap(size))
    return icon


class BrandMark(QWidget):
    def __init__(self, size: int = 42, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        draw_brand(painter, QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))


class ChevronComboBox(QComboBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(36)
        self.setMaxVisibleItems(12)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(8)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor("#91A2BA") if self.isEnabled() else QColor("#48566B")
        pen = QPen(color, 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        cx = self.width() - 17
        cy = self.height() / 2.0
        path = QPainterPath()
        path.moveTo(cx - 4, cy - 2)
        path.lineTo(cx, cy + 2)
        path.lineTo(cx + 4, cy - 2)
        painter.drawPath(path)


class ToggleSwitch(QAbstractButton):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(44, 24)
        self._offset = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(140)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_animated)
        self.toggled.connect(self._animate)

    def sizeHint(self) -> QSize:
        return QSize(44, 24)

    def _on_animated(self, value) -> None:
        self._offset = float(value)
        self.update()

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._offset)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def set_checked_silent(self, checked: bool) -> None:
        self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(False)
        self._animation.stop()
        self._offset = 1.0 if checked else 0.0
        self.update()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track = QRectF(1, 2, self.width() - 2, self.height() - 4)
        off_color = QColor("#26364C")
        on_color = QColor(BRASS)
        if not self.isEnabled():
            off_color = QColor("#19222F")
            on_color = QColor("#6D5A34")
        track_color = _blend(off_color, on_color, self._offset)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track_color)
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)

        knob_d = self.height() - 8
        left = 4 + self._offset * (self.width() - knob_d - 8)
        knob = QRectF(left, 4, knob_d, knob_d)
        knob_color = QColor("#F8F0DD") if self.isEnabled() else QColor("#7B8492")
        painter.setBrush(knob_color)
        painter.drawEllipse(knob)


class StatusPill(QFrame):
    TONES = {
        "idle": ("#8494AA", "#101A29", "#24344B"),
        "info": ("#9DB6D8", "#101D2F", "#293C55"),
        "ok": ("#7ED8C8", "#0D2222", "#1F4542"),
        "live": ("#FFD277", "#2A2011", "#5B431D"),
        "warn": ("#E7B968", "#261D10", "#4E3D20"),
        "error": ("#F48E98", "#2B141A", "#5D2B35"),
    }

    def __init__(self, text: str = "待机", tone: str = "idle", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statusPill")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 4, 12, 4)
        layout.setSpacing(7)
        self._dot = QLabel("●")
        self._dot.setStyleSheet("font-size: 9px; background: transparent;")
        self._text = QLabel(text)
        self._text.setStyleSheet("font-size: 12px; font-weight: 600; background: transparent;")
        layout.addWidget(self._dot)
        layout.addWidget(self._text)
        self.set_status(text, tone)

    def set_status(self, text: str, tone: str = "idle") -> None:
        if tone not in self.TONES:
            tone = "idle"
        fg, bg, border = self.TONES[tone]
        self.setStyleSheet(
            f"QFrame#statusPill {{ background-color: {bg}; border: 1px solid {border}; border-radius: 14px; }}"
        )
        self._dot.setStyleSheet(f"color: {fg}; font-size: 9px; background: transparent;")
        self._text.setStyleSheet(
            f"color: {fg}; font-size: 12px; font-weight: 600; background: transparent;"
        )
        self._text.setText(text)

    def text(self) -> str:
        return self._text.text()


class WaveformWidget(QWidget):
    """Rolling system-audio trace with a soft teal-to-brass level ramp."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._levels: deque[float] = deque([0.0] * 88, maxlen=88)
        self._active = False
        self.setMinimumHeight(62)
        self.setMaximumHeight(82)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    def push_level(self, level: float) -> None:
        try:
            value = float(level)
        except (TypeError, ValueError):
            value = 0.0
        self._levels.append(max(0.0, min(1.0, value)))
        if self._active:
            # Two visual slots per 60 ms audio block gives a denser trace.
            self._levels.append(max(0.0, min(1.0, value * 0.82)))

    def set_active(self, active: bool) -> None:
        self._active = bool(active)

    def clear(self) -> None:
        self._levels = deque([0.0] * 88, maxlen=88)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        mid = h / 2.0

        # baseline
        painter.setPen(QPen(QColor(38, 55, 80, 190), 1))
        painter.drawLine(0, int(mid), w, int(mid))

        levels = list(self._levels)
        n = len(levels)
        if n == 0 or w <= 0:
            return
        slot = w / n
        bar_w = max(2.0, slot * 0.46)
        base = QColor("#2A4759")
        mid_color = QColor("#51C7B7")
        peak = QColor(BRASS)

        for i, value in enumerate(levels):
            x = i * slot + (slot - bar_w) / 2.0
            if value <= 0.0005:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#24364B"))
                bar_h = 2.0
                color = QColor("#24364B")
            else:
                shaped = value ** 0.62
                bar_h = max(3.0, shaped * (h * 0.82))
                if value < 0.55:
                    color = _blend(base, mid_color, value / 0.55)
                else:
                    color = _blend(mid_color, peak, (value - 0.55) / 0.45)
                color.setAlpha(150 + int(105 * min(1.0, value * 1.8)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
            painter.drawRoundedRect(
                QRectF(x, mid - bar_h / 2.0, bar_w, bar_h), bar_w / 2.0, bar_w / 2.0
            )


class SubtitleStage(QFrame):
    """Editorial hero panel that mirrors the live subtitle in the app."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("stage")
        self.setMinimumHeight(228)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 21, 28, 19)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.kicker = QLabel("●  实时字幕  /  LIVE CAPTION")
        self.kicker.setObjectName("trackTag")
        self.time_label = QLabel("00:00")
        self.time_label.setObjectName("timeCode")
        header.addWidget(self.kicker)
        header.addStretch(1)
        header.addWidget(self.time_label)
        layout.addLayout(header)

        layout.addStretch(1)
        self.caption = QLabel("")
        self.caption.setWordWrap(True)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        self.caption.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        caption_font = QFont("Microsoft YaHei UI")
        caption_font.setPixelSize(25)
        caption_font.setWeight(QFont.Weight.DemiBold)
        self.caption.setFont(caption_font)
        self.caption.setMinimumHeight(82)
        layout.addWidget(self.caption)
        layout.addStretch(1)

        self.hint = QLabel("字幕只在本机生成，音频不会上传。")
        self.hint.setObjectName("hintLabel")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self._course_mode = False
        self._active = False
        self._kicker_idle = "●  实时字幕  /  LIVE CAPTION"
        self.set_idle()

    def _caption_kicker(self) -> str:
        return (
            "●  网课模式  /  LECTURE"
            if self._course_mode
            else "●  实时字幕  /  LIVE CAPTION"
        )

    def set_course_mode(self, enabled: bool) -> None:
        """Switch the editorial stage between home viewing and lecture mode."""
        self._course_mode = bool(enabled)
        self._kicker_idle = (
            "●  网课模式  /  LECTURE MODE"
            if self._course_mode
            else "●  实时字幕  /  LIVE CAPTION"
        )
        if self._active:
            self.kicker.setText(self._caption_kicker())
        else:
            self.set_idle()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg.setColorAt(0.0, QColor("#162336"))
        bg.setColorAt(0.48, QColor("#0C1524"))
        bg.setColorAt(1.0, QColor("#09101A"))
        painter.fillPath(path, bg)

        painter.save()
        painter.setClipPath(path)
        glow = QRadialGradient(
            QPointF(rect.width() * 0.82, rect.height() * 0.02), rect.width() * 0.58
        )
        glow.setColorAt(0.0, QColor(232, 178, 76, 54))
        glow.setColorAt(0.45, QColor(232, 178, 76, 16))
        glow.setColorAt(1.0, QColor(232, 178, 76, 0))
        painter.fillRect(rect, glow)

        # "CC" watermark at lower right.
        wm_font = QFont("Bahnschrift")
        wm_font.setPixelSize(108)
        wm_font.setWeight(QFont.Weight.Bold)
        painter.setFont(wm_font)
        painter.setPen(QColor(255, 255, 255, 9))
        painter.drawText(
            QRectF(rect.width() - 190, rect.height() - 135, 160, 108),
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom),
            "CC",
        )

        # Vertical brass registration mark at the left edge.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(232, 178, 76, 185))
        painter.drawRoundedRect(QRectF(0, 58, 4, self.height() - 116), 2, 2)
        painter.restore()

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#2B3D56"), 1))
        painter.drawRoundedRect(rect, 18, 18)

    @staticmethod
    def _mmss(start: float) -> str:
        seconds = max(0, int(start))
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    def _set_caption(self, text: str, color: str) -> None:
        self.caption.setStyleSheet(f"color: {color}; background: transparent; border: none;")
        self.caption.setText(text)

    def set_idle(self) -> None:
        self._active = False
        self.kicker.setText(self._kicker_idle)
        self.kicker.setStyleSheet(f"color: {MUTED_2};")
        if self._course_mode:
            self._set_caption("网课精听，倍速也能跟上。", "#C6D2E2")
        else:
            self._set_caption("为正在播放的视频，配上实时字幕。", "#A9B6C9")
        self.time_label.setText("00:00")
        if self._course_mode:
            self.hint.setText(
                "网课模式：自动还原倍速、保留课堂术语和重点；结束后可在左下角导出课堂笔记。"
            )
        else:
            self.hint.setText("点击下方「开始配字幕」，播放器里放什么就识别什么，无需导入视频文件。")
        self.update()

    def set_listening(self) -> None:
        self._active = True
        self.kicker.setText(
            "●  网课模式  /  LISTENING"
            if self._course_mode
            else "●  实时字幕  /  LISTENING"
        )
        self.kicker.setStyleSheet(f"color: {TEAL};")
        self._set_caption(
            "正在聆听网课讲解…" if self._course_mode else "正在聆听系统声音…", "#B9C7DA"
        )
        self.time_label.setText("00:00")
        if self._course_mode:
            self.hint.setText("倍速播放也可以：检测到倍速后自动还原；术语和课堂主题下一句生效。")
        else:
            self.hint.setText("现在播放视频即可，字幕会在识别完成后自动出现。")
        self.update()

    def set_partial(self, text: str, start: float) -> None:
        self._active = True
        self.kicker.setText(self._caption_kicker())
        self.kicker.setStyleSheet(f"color: {BRASS};")
        self._set_caption(text + "…", "#D6DFEC")
        self.time_label.setText(self._mmss(start))

    def set_final(self, text: str, start: float) -> None:
        self._active = True
        self.kicker.setText(self._caption_kicker())
        self.kicker.setStyleSheet(f"color: {BRASS};")
        self._set_caption(text, "#FBF8F1")
        self.time_label.setText(self._mmss(start))


class AudioPanel(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("audioPanel")
        self.setMinimumHeight(206)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 15, 20, 15)
        root.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("系统声轨")
        title.setObjectName("cardTitle")
        self.track_tag = QLabel("SYSTEM AUDIO  /  16 kHz")
        self.track_tag.setObjectName("trackTag")
        self._base_tag = "SYSTEM AUDIO  /  16 kHz"
        self.elapsed_label = QLabel("00:00")
        self.elapsed_label.setObjectName("timeCode")
        header.addWidget(title)
        header.addSpacing(8)
        header.addWidget(self.track_tag)
        header.addStretch(1)
        header.addWidget(self.elapsed_label)
        root.addLayout(header)

        self.waveform = WaveformWidget()
        root.addWidget(self.waveform)

        controls = QHBoxLayout()
        controls.setSpacing(12)
        self.start_button = QPushButton("开始配字幕")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_button.setMinimumHeight(46)
        self.start_button.setMinimumWidth(188)
        self.start_button.setProperty("recording", False)
        self.hotkey_hint = QLabel("Ctrl+Alt+S  开始 / 停止")
        self.hotkey_hint.setObjectName("shortcutHint")
        self.hotkey_hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        controls.addWidget(self.start_button)
        controls.addStretch(1)
        controls.addWidget(self.hotkey_hint)
        root.addLayout(controls)

        self.set_recording(False)

    def set_elapsed(self, seconds: int) -> None:
        seconds = max(0, int(seconds))
        self.elapsed_label.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")

    def set_recording(self, recording: bool) -> None:
        self.start_button.setProperty("recording", bool(recording))
        repolish(self.start_button)
        self.waveform.set_active(bool(recording))

    def set_button(self, text: str, enabled: bool = True, recording: bool | None = None) -> None:
        self.start_button.setText(text)
        self.start_button.setEnabled(enabled)
        if recording is not None:
            self.set_recording(recording)

    def set_level(self, level: float) -> None:
        self.waveform.push_level(level)

    def set_speed(self, percent: int) -> None:
        """Reflect an active playback-speed adaptation in the track label."""
        if int(percent) == AUTO_SPEED:
            self.track_tag.setText(f"{self._base_tag}  /  AUTO SPEED")
            return
        if int(percent) > 100:
            self.track_tag.setText(f"{self._base_tag}  /  ADAPT {speed_label(percent)}")
        else:
            self.track_tag.setText(self._base_tag)


def srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


class HistoryPanel(QFrame):
    EMPTY_HTML = (
        '<div style="color:#5F7088; font-size:13px; margin-top:16px;">'
        "字幕记录会出现在这里。结束后可以一键导出 SRT 字幕文件。"
        "</div>"
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("historyPanel")
        self.setMinimumHeight(160)
        self.entries: list[tuple[float, float, str, str]] = []
        self._course_mode = False
        self._notes_title = "LiveSub 网课笔记"
        self._notes_topic = ""
        self._notes_hotwords: list[str] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 16, 12)
        root.setSpacing(7)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("字幕记录")
        title.setObjectName("cardTitle")
        self.count_label = QLabel("0 条")
        self.count_label.setObjectName("cardSub")
        self.notes_button = QPushButton("导出笔记")
        self.notes_button.setObjectName("secondaryButton")
        self.notes_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.notes_button.setStyleSheet("padding: 5px 10px; font-size: 11px;")
        self.notes_button.setToolTip("导出 Markdown 课堂笔记：课程主题、术语热词与完整字幕实录")
        self.notes_button.setVisible(False)
        self.export_button = QPushButton("导出 SRT")
        self.export_button.setObjectName("secondaryButton")
        self.export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_button.setStyleSheet("padding: 5px 10px; font-size: 11px;")
        self.clear_button = QPushButton("清空")
        self.clear_button.setObjectName("ghostButton")
        self.clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_button.setStyleSheet("padding: 5px 8px; font-size: 11px;")
        header.addWidget(title)
        header.addWidget(self.count_label)
        header.addStretch(1)
        header.addWidget(self.notes_button)
        header.addWidget(self.export_button)
        header.addWidget(self.clear_button)
        root.addLayout(header)

        self.view = QTextBrowser()
        self.view.setObjectName("historyView")
        self.view.setOpenExternalLinks(False)
        self.view.setReadOnly(True)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(self.view, 1)

        self.export_button.clicked.connect(self._on_export_clicked)
        self.notes_button.clicked.connect(self._on_notes_clicked)
        self.clear_button.clicked.connect(self.clear_history)
        self._refresh_placeholder()

    def set_course_mode(self, enabled: bool) -> None:
        self._course_mode = bool(enabled)
        self.notes_button.setVisible(self._course_mode)
        self._refresh_placeholder()

    def set_notes_context(self, title: str, topic: str, hotwords: list[str]) -> None:
        self._notes_title = (title or "LiveSub 网课笔记").strip() or "LiveSub 网课笔记"
        self._notes_topic = " ".join(str(topic or "").split())[:60]
        self._notes_hotwords = [str(term) for term in (hotwords or []) if term]

    def _refresh_placeholder(self) -> None:
        has_entries = bool(self.entries)
        self.notes_button.setEnabled(has_entries)
        self.export_button.setEnabled(has_entries)
        self.clear_button.setEnabled(has_entries)
        self.count_label.setText(f"{len(self.entries)} 条")
        if not has_entries:
            self.view.setHtml(self.EMPTY_HTML)

    def clear_history(self) -> None:
        self.entries.clear()
        self.view.clear()
        self._refresh_placeholder()

    @staticmethod
    def _entry_html(index: int, item: tuple[float, float, str, str]) -> str:
        start, _end, text, language = item
        seconds = max(0, int(start))
        stamp = f"{seconds // 60:02d}:{seconds % 60:02d}"
        lang = (language or "").upper()
        safe_text = html.escape(text).replace("\n", "<br/>")
        meta = f"<span style='color:#E8B24C; font-family:Consolas; font-size:11px;'>[{stamp}]</span>"
        if lang:
            meta += f"&nbsp;&nbsp;<span style='color:#70829B; font-family:Consolas; font-size:10px;'>{html.escape(lang)}</span>"
        return (
            "<div style='margin:0 0 11px 0;'>"
            f"{meta}<br/>"
            f"<span style='color:#EEF1F6; font-size:14px;'>{safe_text}</span>"
            "</div>"
        )

    def append_entry(self, start: float, end: float, text: str, language: str = "") -> None:
        text = text.strip()
        if not text:
            return
        item = (float(start), float(end), text, language or "")
        self.entries.append(item)
        if len(self.entries) == 1:
            self.view.clear()
        self.view.append(self._entry_html(len(self.entries), item))
        self._refresh_placeholder()
        QTimer.singleShot(0, self._scroll_to_bottom)

    def _scroll_to_bottom(self) -> None:
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def srt_text(self) -> str:
        blocks: list[str] = []
        for index, (start, end, text, _lang) in enumerate(self.entries, start=1):
            if end <= start:
                end = start + max(0.8, min(3.0, len(text) * 0.12))
            blocks.append(f"{index}\n{srt_timestamp(start)} --> {srt_timestamp(end)}\n{text}\n")
        return "\n".join(blocks)

    def export_to(self, path: str | Path) -> Path:
        target = Path(path)
        if target.suffix.lower() != ".srt":
            target = target.with_suffix(".srt")
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8-sig", newline="\n") as handle:
            handle.write(self.srt_text())
        return target

    @staticmethod
    def _note_stamp(seconds: float) -> str:
        seconds = max(0, int(seconds))
        hours, rem = divmod(seconds, 3600)
        minutes, secs = divmod(rem, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"

    def markdown_notes(
        self,
        generated_at: datetime | None = None,
        title: str | None = None,
        topic: str | None = None,
        hotwords: list[str] | None = None,
    ) -> str:
        """Render a lecture note: metadata, glossary and timed transcript."""
        if not self.entries:
            return ""
        heading = (title if title is not None else self._notes_title).strip() or "LiveSub 网课笔记"
        clean_topic = " ".join(
            str(topic if topic is not None else self._notes_topic or "").split()
        )[:60]
        terms = hotwords if hotwords is not None else self._notes_hotwords
        terms = [str(term) for term in terms if term]
        when = generated_at or datetime.now()
        first_start = min(item[0] for item in self.entries)
        last_end = max(item[1] if item[1] > item[0] else item[0] for item in self.entries)
        lines = [
            f"# {heading}",
            "",
            f"> 生成时间：{when.strftime('%Y-%m-%d %H:%M')} · 字幕：{len(self.entries)} 条 · "
            f"时长：{self._note_stamp(last_end - first_start)}",
        ]
        if clean_topic:
            lines.append(f"- **课程主题**：{clean_topic}")
        if terms:
            lines.append(f"- **术语热词**：{'、'.join(terms)}")
        lines += ["", "## 课堂实录", ""]
        for start, _end, text, _lang in self.entries:
            lines.append(f"**[{self._note_stamp(start)}]** {text}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    def export_notes_to(
        self,
        path: str | Path,
        generated_at: datetime | None = None,
        title: str | None = None,
        topic: str | None = None,
        hotwords: list[str] | None = None,
    ) -> Path:
        target = Path(path)
        if target.suffix.lower() not in (".md", ".markdown"):
            target = target.with_suffix(".md")
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(self.markdown_notes(generated_at, title, topic, hotwords))
        return target

    def _default_notes_path(self) -> Path:
        videos = Path.home() / "Videos"
        folder = videos if videos.is_dir() else ROOT
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return folder / f"LiveSub网课笔记_{stamp}.md"

    def _on_notes_clicked(self) -> None:
        if not self.entries:
            return
        path, _selected = QFileDialog.getSaveFileName(
            self,
            "导出课堂笔记",
            str(self._default_notes_path()),
            "Markdown 课堂笔记 (*.md)",
        )
        if not path:
            return
        try:
            target = self.export_notes_to(path)
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", f"课堂笔记没有写入：{exc}")
            return
        QMessageBox.information(self, "导出完成", f"课堂笔记已保存到：\n{target}")

    def _default_export_path(self) -> Path:
        videos = Path.home() / "Videos"
        folder = videos if videos.is_dir() else ROOT
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return folder / f"LiveSub字幕_{stamp}.srt"

    def _on_export_clicked(self) -> None:
        if not self.entries:
            return
        path, _selected = QFileDialog.getSaveFileName(
            self,
            "导出 SRT 字幕",
            str(self._default_export_path()),
            "SRT 字幕 (*.srt)",
        )
        if not path:
            return
        try:
            target = self.export_to(path)
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", f"字幕文件没有写入：{exc}")
            return
        QMessageBox.information(self, "导出完成", f"SRT 字幕已保存到：\n{target}")


class PanelCard(QFrame):
    def __init__(
        self, title: str, subtitle: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(16, 13, 16, 14)
        self.root.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(6)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("cardSub")
        header.addWidget(self.title_label)
        header.addStretch(1)
        if subtitle:
            header.addWidget(self.subtitle_label)
        self.root.addLayout(header)
