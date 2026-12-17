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

from . import theme as _theme
from .config import AUTO_SPEED, DATA_DIR, ROOT, speed_label
from .theme import (
    BG,
    BORDER,
    BORDER_SOFT,
    BRASS,
    BRASS_DARK,
    BRASS_LIGHT,
    BUTTER,
    BUTTER_DARK,
    BUTTER_LIGHT,
    FIELD,
    INK,
    INK_SOFT,
    MINT,
    MINT_DARK,
    MINT_LIGHT,
    MUTED,
    MUTED_2,
    PANEL,
    PAPER,
    PAPER_DEEP,
    ROSE,
    SAKURA,
    SAKURA_DARK,
    SAKURA_LIGHT,
    SKY,
    SKY_DARK,
    SKY_LIGHT,
    TEAL,
    TEXT,
    TEXT_SOFT,
    repolish,
)


def refresh_skin() -> None:
    """Pull the active skin's colours into this module's globals.

    Paint methods and inline rich-text read these globals at draw time, so a
    skin switch only needs a repaint after this refresh.
    """
    s = _theme.current_skin()
    global BG, BORDER, BORDER_SOFT, BRASS, BRASS_DARK, BRASS_LIGHT
    global BUTTER, BUTTER_DARK, BUTTER_LIGHT, FIELD, INK, INK_SOFT
    global MINT, MINT_DARK, MINT_LIGHT, MUTED, MUTED_2, PANEL, PANEL_2
    global PAPER, PAPER_DEEP, ROSE, SAKURA, SAKURA_DARK, SAKURA_LIGHT
    global SKY, SKY_DARK, SKY_LIGHT, TEAL, TEXT, TEXT_SOFT
    BG = s.page
    BORDER = s.control_border
    BORDER_SOFT = s.border_soft
    BRASS = s.accent
    BRASS_DARK = s.accent_dark
    BRASS_LIGHT = s.accent_light
    BUTTER = s.primary_bg
    BUTTER_DARK = s.primary_pressed
    BUTTER_LIGHT = s.primary_hover
    FIELD = s.field
    INK = s.ink
    INK_SOFT = s.ink_soft
    MINT = s.wave_base
    MINT_DARK = s.wave_strong
    MINT_LIGHT = s.accent_light
    MUTED = s.muted
    MUTED_2 = s.muted_2
    PANEL = s.panel
    PANEL_2 = s.panel_alt
    PAPER = s.page
    PAPER_DEEP = s.page_alt
    ROSE = s.accent_dark
    SAKURA = s.accent
    SAKURA_DARK = s.accent_dark
    SAKURA_LIGHT = s.accent_light
    SKY = s.accent
    SKY_DARK = s.accent_dark
    SKY_LIGHT = s.stage_bg
    TEAL = s.wave_strong
    TEXT = s.ink
    TEXT_SOFT = s.ink_soft


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def _card_rect(widget: QWidget, shadow: float = 6.0) -> QRectF:
    return QRectF(
        1.5,
        1.5,
        max(2.0, widget.width() - shadow - 2.5),
        max(2.0, widget.height() - shadow - 2.5),
    )


def _draw_hard_card(
    painter: QPainter,
    card: QRectF,
    radius: float,
    fill: str,
    shadow: float = 5.0,
    border_width: float = 2.4,
) -> None:
    """Card painter that follows the active skin.

    Paper keeps the hard ink shadow; flat skins drop the shadow and use a
    single calm outline.
    """
    skin = _theme.current_skin()
    shadow = 0.0 if skin.flat else shadow
    border_width = float(border_width if skin.border_w >= 2.0 else min(border_width, 1.2))
    painter.setPen(Qt.PenStyle.NoPen)
    if shadow > 0:
        painter.setBrush(QColor(skin.ink))
        painter.drawRoundedRect(card.translated(shadow, shadow), radius, radius)
    border_color = QColor(skin.ink) if not skin.flat else QColor(skin.control_border)
    painter.setPen(QPen(border_color, border_width))
    painter.setBrush(QColor(fill))
    painter.drawRoundedRect(card, radius, radius)


def draw_brand(painter: QPainter, rect: QRectF) -> None:
    """A tiny retro TV mascot: coral body, cream screen, one ink play triangle."""
    skin = _theme.current_skin()
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    w, h = rect.width(), rect.height()
    ink = QColor(INK)
    x0, y0 = rect.left(), rect.top()

    def px(t: float) -> float:
        return x0 + w * t

    def py(t: float) -> float:
        return y0 + h * t

    # Antenna ears.
    antenna_pen = QPen(ink, max(2.0, w * 0.052))
    antenna_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    antenna_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(antenna_pen)
    painter.drawLine(QPointF(px(0.50), py(0.27)), QPointF(px(0.34), py(0.08)))
    painter.drawLine(QPointF(px(0.50), py(0.27)), QPointF(px(0.65), py(0.08)))

    # Two little feet.
    foot_pen = QPen(ink, max(2.2, w * 0.075))
    foot_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(foot_pen)
    painter.drawLine(QPointF(px(0.29), py(0.85)), QPointF(px(0.29), py(0.92)))
    painter.drawLine(QPointF(px(0.71), py(0.85)), QPointF(px(0.71), py(0.92)))

    # TV body with hard shadow.
    body = QRectF(px(0.11), py(0.24), w * 0.78, h * 0.62)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(ink)
    painter.drawRoundedRect(body.translated(w * 0.045, h * 0.05), w * 0.18, w * 0.18)
    painter.setPen(QPen(ink, max(1.4, w * 0.048)))
    painter.setBrush(QColor(skin.logo_body))
    painter.drawRoundedRect(body, w * 0.18, w * 0.18)

    # Cream screen.
    screen = QRectF(px(0.19), py(0.32), w * 0.62, h * 0.38)
    painter.setPen(QPen(ink, max(1.2, w * 0.04)))
    painter.setBrush(QColor(skin.logo_screen))
    painter.drawRoundedRect(screen, w * 0.09, w * 0.09)

    # Play triangle.
    triangle = QPolygonF(
        [
            QPointF(px(0.42), py(0.39)),
            QPointF(px(0.42), py(0.63)),
            QPointF(px(0.63), py(0.51)),
        ]
    )
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(ink)
    painter.drawPolygon(triangle)

    # Speaker/caption line under the screen.
    bar_pen = QPen(ink, max(1.8, h * 0.058))
    bar_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(bar_pen)
    painter.drawLine(QPointF(px(0.38), py(0.78)), QPointF(px(0.62), py(0.78)))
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
        skin = _theme.current_skin()
        color = QColor(skin.ink) if self.isEnabled() else QColor(skin.disabled_text)
        pen = QPen(color, 1.5 if skin.flat else 2.0)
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
        skin = _theme.current_skin()
        track = QRectF(2, 3, self.width() - 4, self.height() - 6)
        off_color = QColor(skin.toggle_off)
        on_color = QColor(skin.accent)
        if not self.isEnabled():
            off_color = QColor(skin.toggle_off_disabled)
            on_color = QColor(skin.toggle_on_disabled)
        track_color = _blend(off_color, on_color, self._offset)
        border_w = 1.4 if skin.flat else 2.0
        painter.setPen(QPen(QColor(skin.control_border), border_w))
        painter.setBrush(track_color)
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)

        knob_d = self.height() - 10
        left = 5 + self._offset * (self.width() - knob_d - 10)
        knob = QRectF(left, 5, knob_d, knob_d)
        knob_color = QColor(skin.knob) if self.isEnabled() else QColor(skin.knob_disabled)
        painter.setPen(QPen(QColor(skin.control_border), border_w))
        painter.setBrush(knob_color)
        painter.drawEllipse(knob)
        # tiny paper highlight on the knob
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 110 if skin.flat else 190))
        painter.drawEllipse(QPointF(left + knob_d * 0.34, 5 + knob_d * 0.32), 1.3, 1.3)


class StatusPill(QFrame):
    TONES = {
        "idle": (INK_SOFT, "#FFF3D6", INK),
        "info": ("#2F7E9E", "#D9F1FC", INK),
        "ok": ("#2F7D65", "#D5F4E8", INK),
        "live": ("#B23E5A", "#FFD1DC", INK),
        "warn": ("#8A6418", "#FFE9A9", INK),
        "error": ("#B23E5A", "#FFD9E1", INK),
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
        tones = _theme.current_skin().tones
        if tone not in tones:
            tone = "idle"
        self._tone = tone
        fg, bg, border = tones[tone]
        border_w = 1.4 if _theme.current_skin().flat else 2
        self.setStyleSheet(
            f"QFrame#statusPill {{ background-color: {bg}; border: {border_w}px solid {border}; border-radius: 13px; }}"
        )
        self._dot.setStyleSheet(f"color: {fg}; font-size: 8px; background: transparent;")
        self._text.setStyleSheet(
            f"color: {fg}; font-size: 12px; font-weight: 700; background: transparent;"
        )
        self._text.setText(text)

    def apply_skin(self) -> None:
        self.set_status(self._text.text(), getattr(self, "_tone", "idle"))

    def text(self) -> str:
        return self._text.text()


class WaveformWidget(QWidget):
    """Rolling system-audio trace with a soft teal-to-brass level ramp."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._levels: deque[float] = deque([0.0] * 88, maxlen=88)
        self._active = False
        self.setMinimumHeight(54)
        self.setMaximumHeight(72)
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
        skin = _theme.current_skin()

        baseline = QColor(skin.ink)
        baseline.setAlpha(int(skin.wave_baseline_alpha))
        baseline_pen = QPen(baseline, 1.2)
        baseline_pen.setStyle(Qt.PenStyle.DotLine)
        painter.setPen(baseline_pen)
        painter.drawLine(0, int(mid), w, int(mid))

        levels = list(self._levels)
        n = len(levels)
        if n == 0 or w <= 0:
            return
        slot = w / n
        bar_w = max(2.2, slot * 0.50)

        for i, value in enumerate(levels):
            x = i * slot + (slot - bar_w) / 2.0
            if value <= 0.0005:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(skin.wave_empty))
                bar_h = 3.0
            else:
                shaped = value ** 0.62
                bar_h = max(4.0, shaped * (h * 0.80))
                color = _blend(
                    QColor(skin.wave_base),
                    QColor(skin.wave_strong),
                    min(1.0, value * 1.15),
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
            painter.drawRoundedRect(
                QRectF(x, mid - bar_h / 2.0, bar_w, bar_h), bar_w / 2.0, bar_w / 2.0
            )


class SubtitleStage(QFrame):
    """Paper speech-bubble panel for the live caption."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("stage")
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 16, 30, 16)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.kicker = QLabel("实时字幕")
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
        caption_font.setWeight(QFont.Weight.Bold)
        self.caption.setFont(caption_font)
        self.caption.setMinimumHeight(80)
        layout.addWidget(self.caption)
        layout.addStretch(1)

        # 保留对象供既有调用方设置文本，但不再占用界面空间。
        self.hint = QLabel("")
        self.hint.setObjectName("hintLabel")
        self.hint.hide()

        self._course_mode = False
        self._active = False
        self._kicker_idle = "实时字幕"
        self._state = "idle"
        self._live_text = ""
        self._live_start = 0.0
        self.set_idle()

    def _caption_kicker(self) -> str:
        return "网课模式" if self._course_mode else "实时字幕"

    def set_course_mode(self, enabled: bool) -> None:
        """Switch the editorial stage between home viewing and lecture mode."""
        self._course_mode = bool(enabled)
        self._kicker_idle = "网课模式" if self._course_mode else "实时字幕"
        if self._active:
            self.kicker.setText(self._caption_kicker())
        else:
            self.set_idle()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        skin = _theme.current_skin()
        radius = float(skin.stage_radius)
        rect = _card_rect(self, 6.0 if not skin.flat else 2.0)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        if not skin.flat:
            painter.setBrush(QColor(skin.ink))
            painter.drawRoundedRect(
                rect.translated(skin.shadow, skin.shadow), radius, radius
            )
        painter.fillPath(path, QColor(skin.stage_bg))

        # Little speech-bubble tail under the caption label.
        geom = self.caption.geometry()
        if skin.bubble_tail and geom.width() > 20:
            tail = QPolygonF(
                [
                    QPointF(geom.left() + 30, geom.bottom() - 2),
                    QPointF(geom.left() + 58, geom.bottom() - 2),
                    QPointF(geom.left() + 38, geom.bottom() + 12),
                ]
            )
            painter.setPen(QPen(QColor(skin.control_border), 2.0))
            painter.setBrush(QColor(skin.stage_card))
            painter.drawPolygon(tail)
            # hide the short stretch of bubble outline the tail grows out of
            painter.setPen(QPen(QColor(skin.stage_card), 2.5))
            painter.drawLine(
                QPointF(geom.left() + 32, geom.bottom() - 1),
                QPointF(geom.left() + 56, geom.bottom() - 1),
            )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(skin.control_border), float(skin.border_w)))
        painter.drawRoundedRect(rect, radius, radius)

    @staticmethod
    def _mmss(start: float) -> str:
        seconds = max(0, int(start))
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    def _set_caption(self, text: str, color: str) -> None:
        skin = _theme.current_skin()
        border_w = "1.2" if skin.flat else "2"
        radius = max(8.0, float(skin.stage_radius) - 2.0)
        self.caption.setStyleSheet(
            f"color: {color};"
            f"background-color: {skin.stage_card};"
            f"border: {border_w}px solid {skin.control_border};"
            f"border-radius: {radius:.0f}px;"
            "padding: 12px 18px;"
        )
        self.caption.setText(text)

    def set_idle(self) -> None:
        s = _theme.current_skin()
        self._state = "idle"
        self._active = False
        self.kicker.setText(self._kicker_idle)
        self.kicker.setStyleSheet(f"color: {s.muted};")
        if self._course_mode:
            self._set_caption("网课精听，倍速也能跟上。", s.stage_muted)
        else:
            self._set_caption("为正在播放的视频配上字幕。", s.stage_muted)
        self.time_label.setText("00:00")
        self.update()

    def set_listening(self) -> None:
        s = _theme.current_skin()
        self._state = "listening"
        self._active = True
        self.kicker.setText(self._caption_kicker())
        self.kicker.setStyleSheet(f"color: {s.wave_strong};")
        self._set_caption("正在聆听…", s.stage_muted)
        self.time_label.setText("00:00")
        self.update()

    def set_partial(self, text: str, start: float) -> None:
        s = _theme.current_skin()
        self._state = "partial"
        self._live_text = text
        self._live_start = start
        self._active = True
        self.kicker.setText(self._caption_kicker())
        self.kicker.setStyleSheet(f"color: {s.stage_kicker};")
        self._set_caption(text + "…", s.stage_partial)
        self.time_label.setText(self._mmss(start))

    def set_final(self, text: str, start: float) -> None:
        s = _theme.current_skin()
        self._state = "final"
        self._live_text = text
        self._live_start = start
        self._active = True
        self.kicker.setText(self._caption_kicker())
        self.kicker.setStyleSheet(f"color: {s.stage_kicker};")
        self._set_caption(text, s.stage_ink)
        self.time_label.setText(self._mmss(start))

    def apply_skin(self) -> None:
        if self._state == "partial":
            self.set_partial(self._live_text, self._live_start)
        elif self._state == "final":
            self.set_final(self._live_text, self._live_start)
        elif self._state == "listening":
            self.set_listening()
        else:
            self.set_idle()


class AudioPanel(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("audioPanel")
        self.setMinimumHeight(188)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("系统声音")
        title.setObjectName("cardTitle")
        self.track_tag = QLabel("16 kHz")
        self.track_tag.setObjectName("trackTag")
        self._base_tag = "16 kHz"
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
        self.start_button.setMinimumHeight(44)
        self.start_button.setMinimumWidth(168)
        self.start_button.setToolTip("快捷键 Ctrl+Alt+S")
        self.start_button.setProperty("recording", False)
        controls.addWidget(self.start_button)
        controls.addStretch(1)
        root.addLayout(controls)

        self.set_recording(False)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        skin = _theme.current_skin()
        card = _card_rect(self, 5.5 if not skin.flat else 2.0)
        _draw_hard_card(
            painter,
            card,
            float(skin.card_radius),
            skin.audio_bg,
            shadow=float(skin.shadow),
            border_width=float(skin.border_w),
        )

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
            self.track_tag.setText(f"{self._base_tag} · 自动倍速")
            return
        if int(percent) > 100:
            self.track_tag.setText(f"{self._base_tag} · 倍速适配 {speed_label(percent)}")
        else:
            self.track_tag.setText(self._base_tag)


def srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


class HistoryPanel(QFrame):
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

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        skin = _theme.current_skin()
        card = _card_rect(self, 5.5 if not skin.flat else 2.0)
        _draw_hard_card(
            painter,
            card,
            float(skin.card_radius),
            skin.panel,
            shadow=float(skin.shadow),
            border_width=float(skin.border_w),
        )

    @staticmethod
    def _empty_html() -> str:
        return (
            f'<div style="color:{MUTED}; font-family:Microsoft YaHei UI; font-size:13px; margin-top:12px;">'
            "字幕会显示在这里。"
            "</div>"
        )

    def apply_skin(self) -> None:
        if self.entries:
            self.view.setHtml("".join(
                self._entry_html(index, item)
                for index, item in enumerate(self.entries, start=1)
            ))
            QTimer.singleShot(0, self._scroll_to_bottom)
        else:
            self.view.setHtml(self._empty_html())
        self.update()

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
            self.view.setHtml(self._empty_html())

    def clear_history(self) -> None:
        self.entries.clear()
        self.view.clear()
        self._refresh_placeholder()

    @staticmethod
    def _entry_html(index: int, item: tuple[float, float, str, str]) -> str:
        start, _end, text, language = item
        seconds = max(0, int(start))
        stamp = f"{seconds // 60:02d}:{seconds % 60:02d}"
        safe_text = html.escape(text).replace("\n", "<br/>")
        meta = (
            f"<span style='color:{SAKURA_DARK}; font-family:Microsoft YaHei UI; "
            f"font-size:11px; font-weight:600;'>[{stamp}]</span>"
        )
        return (
            "<div style='margin:0 0 11px 0;'>"
            f"{meta}<br/>"
            f"<span style='color:{INK}; font-family:Microsoft YaHei UI; font-size:14px;'>{safe_text}</span>"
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
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(12, 8, 12, 8)
        self.root.setSpacing(5)

        header = QHBoxLayout()
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        header.addWidget(self.title_label)
        header.addStretch(1)
        self.root.addLayout(header)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        skin = _theme.current_skin()
        card = _card_rect(self, 4.5 if not skin.flat else 2.0)
        _draw_hard_card(
            painter,
            card,
            float(skin.panel_radius),
            skin.panel,
            shadow=float(skin.panel_shadow),
            border_width=min(2.2, float(skin.border_w)) if skin.flat else 2.2,
        )


class PaperBackdrop(QWidget):
    """Warm graph-paper background (the app's sketchbook page)."""

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        skin = _theme.current_skin()
        painter.fillRect(self.rect(), QColor(skin.page))
        if not skin.grid:
            return
        w, h = self.width(), self.height()
        grid_pen = QPen(QColor(skin.grid_color), 1.0)
        painter.setPen(grid_pen)
        step = 30
        for x in range(0, w + step, step):
            painter.drawLine(x, 0, x, h)
        for y in range(0, h + step, step):
            painter.drawLine(0, y, w, y)
