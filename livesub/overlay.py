from __future__ import annotations

import ctypes
import sys
from typing import Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QFontMetrics, QGuiApplication, QScreen
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme as _theme

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = ctypes.c_long
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    _user32.SetWindowLongW.restype = ctypes.c_long
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL

    GWL_EXSTYLE = -20
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_LAYERED = 0x00080000
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOZORDER = 0x0004
    SWP_NOACTIVATE = 0x0010
    SWP_FRAMECHANGED = 0x0020
    SWP_SHOWWINDOW = 0x0040

_CARD_QSS = """
QFrame#subtitleCard {{
    background-color: rgba({bg_r}, {bg_g}, {bg_b}, {alpha});
    border: {border_w}px solid {border_color};
    border-radius: {radius}px;
}}
"""

_BREAK_AFTER = set("，。！？、；：,.!?;: ")
_NO_LINE_START = set("，。！？、；：,.!?;:）)】》」』”’")


def _rgba(hex_color: str, alpha: int) -> str:
    value = str(hex_color).strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    except (ValueError, IndexError):
        r, g, b = 255, 250, 240
    return f"rgba({r}, {g}, {b}, {alpha})"


def _wrap_caption_lines(
    text: str, metrics: QFontMetrics, max_width: int
) -> list[str]:
    """Return one or two balanced display lines that fit ``max_width``.

    KTV-style captions keep a strict two-line budget: a short current sentence
    sits under the dimmed previous sentence, while a longer sentence takes
    both lines itself instead of growing the overlay without bound.
    """
    text = " ".join(str(text).split())
    max_width = max(40, int(max_width) - 4)
    if not text:
        return [""]
    if metrics.horizontalAdvance(text) <= max_width:
        return [text]

    best_fit: Optional[tuple[float, str, str]] = None
    best_any: Optional[tuple[float, str, str]] = None
    for i in range(1, len(text)):
        left = text[:i].rstrip()
        right = text[i:].lstrip()
        if not left or not right or right[0] in _NO_LINE_START:
            continue
        w_left = metrics.horizontalAdvance(left)
        w_right = metrics.horizontalAdvance(right)
        mid_split = (
            text[i - 1].isascii()
            and text[i].isascii()
            and text[i - 1].isalnum()
            and text[i].isalnum()
        )
        boundary_bonus = 0.0 if text[i - 1] in _BREAK_AFTER else 60.0
        score = max(w_left, w_right) + boundary_bonus + abs(w_left - w_right) * 0.12
        if mid_split:
            score += 400.0
        candidate = (score, left, right)
        if best_any is None or score < best_any[0]:
            best_any = candidate
        if w_left <= max_width and w_right <= max_width:
            if best_fit is None or score < best_fit[0]:
                best_fit = candidate

    if best_fit is not None:
        return [best_fit[1], best_fit[2]]
    if best_any is not None:
        _, left, right = best_any
        return [left, metrics.elidedText(right, Qt.TextElideMode.ElideRight, max_width)]
    # Single unbreakable glyph run wider than the card: keep it to one line.
    return [metrics.elidedText(text, Qt.TextElideMode.ElideRight, max_width)]


class SubtitleOverlay(QWidget):
    """Borderless, always-on-top, click-through subtitle bar.

    Position is stored as screen-normalized (center-x, bottom-y).  In
    positioning mode the bar accepts mouse input and can be dragged across
    monitors; otherwise clicks pass straight through to the video beneath.
    """

    anchor_changed = Signal(float, float, str)
    positioning_changed = Signal(bool)

    AUTO_HIDE_MS = 7000
    PAD_X = 24
    PAD_Y = 11

    def __init__(
        self,
        font_size: int = 38,
        opacity: int = 74,
        width_percent: int = 78,
        anchor_x: float = 0.5,
        anchor_y: float = 0.9,
        screen_name: str = "",
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("LiveSub 字幕")

        self._font_size = int(font_size)
        self._opacity = int(opacity)
        self._width_percent = int(width_percent)
        self._anchor_x = float(anchor_x)
        self._anchor_y = float(anchor_y)
        self._screen: Optional[QScreen] = None
        self._pick_screen(screen_name)

        self._font = QFont("Microsoft YaHei UI")
        self._font.setPixelSize(self._font_size)
        self._font.setWeight(QFont.Weight.DemiBold)
        self._prev_font = QFont("Microsoft YaHei UI")
        self._prev_font.setWeight(QFont.Weight.Medium)
        self._set_fonts()

        self._card = QFrame(self)
        self._card.setObjectName("subtitleCard")
        self._card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(
            self.PAD_X + 1, self.PAD_Y + 1, self.PAD_X + 1, self.PAD_Y + 1
        )
        layout.setSpacing(0)
        self._layout = layout

        self._prev_label = QLabel("", self._card)
        self._prev_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._prev_label.setWordWrap(False)
        self._prev_label.setTextFormat(Qt.TextFormat.PlainText)
        self._prev_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._prev_label.setFont(self._prev_font)
        self._prev_label.hide()
        layout.addWidget(self._prev_label)

        self._label = QLabel("", self._card)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setWordWrap(False)
        self._label.setTextFormat(Qt.TextFormat.PlainText)
        self._label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._label.setFont(self._font)
        layout.addWidget(self._label)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._card)

        self._text = ""
        self._previous_text = ""
        self._show_context = True
        self._color = _theme.current_skin().overlay_text
        self._display_role = "idle"
        self._placeholder = False
        self._session_active = False
        self._visible_enabled = True
        self._positioning = False
        self._dragging = False
        self._drag_offset = QPoint()

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(self.AUTO_HIDE_MS)
        self._hide_timer.timeout.connect(self._auto_hide)

        self._top_timer = QTimer(self)
        self._top_timer.setInterval(1800)
        self._top_timer.timeout.connect(self._raise_topmost)

        self._update_card_style()
        self.hide()

    # ------------------------------------------------------------------ screen
    def _pick_screen(self, name: str = "") -> QScreen:
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        chosen: Optional[QScreen] = None
        if name:
            for screen in screens:
                if screen.name() == name:
                    chosen = screen
                    break
        if chosen is None and self._screen is not None and self._screen in screens:
            chosen = self._screen
        self._screen = chosen or primary or (screens[0] if screens else None)
        return self._screen  # type: ignore[return-value]

    def set_screen(self, name: str) -> None:
        self._pick_screen(name)
        if self._text:
            self._reflow()

    def refresh_geometry(self) -> None:
        if self._screen is None or self._screen not in QGuiApplication.screens():
            self._pick_screen("")
        if self._text:
            self._reflow()

    def _geometry_rect(self) -> QRect:
        if self._screen is None or self._screen not in QGuiApplication.screens():
            self._pick_screen("")
        return self._screen.geometry()

    # ------------------------------------------------------------------ styling
    def _set_fonts(self) -> None:
        self._font.setPixelSize(self._font_size)
        self._prev_font.setPixelSize(max(14, min(52, int(round(self._font_size * 0.58)))))

    def apply_style(self, font_size: int, opacity: int, width_percent: int) -> None:
        self._font_size = max(20, min(84, int(font_size)))
        self._opacity = max(25, min(95, int(opacity)))
        self._width_percent = max(35, min(98, int(width_percent)))
        self._set_fonts()
        self._label.setFont(self._font)
        self._prev_label.setFont(self._prev_font)
        self._update_card_style()
        if self._text:
            self._reflow()

    def set_context_enabled(self, enabled: bool) -> None:
        """Show or hide the previous final sentence above the live caption."""
        self._show_context = bool(enabled)
        if self._text:
            self._reflow()

    def _update_card_style(self) -> None:
        skin = _theme.current_skin()
        alpha = int(round(255 * self._opacity / 100.0))
        bg_r, bg_g, bg_b = skin.overlay_bg_rgb
        if self._positioning:
            border_w = 2.0
            border_color = _rgba(skin.overlay_position, 255)
            alpha = max(alpha, 225)
        elif skin.flat:
            border_w = 1.4
            border_color = _rgba(skin.control_border, 245)
        else:
            border_w = 2.0
            border_color = _rgba(skin.control_border, 235)
        self._card.setStyleSheet(
            _CARD_QSS.format(
                bg_r=bg_r,
                bg_g=bg_g,
                bg_b=bg_b,
                alpha=alpha,
                border_w=border_w,
                border_color=border_color,
                radius=int(skin.overlay_radius),
            )
        )
        self._prev_label.setStyleSheet(
            f"color: {_rgba(skin.overlay_prev, 232)}; background: transparent; border: none;"
        )

    def _set_text_style(self) -> None:
        self._label.setStyleSheet(
            f"color: {self._color}; background: transparent; border: none;"
        )

    def apply_skin(self) -> None:
        skin = _theme.current_skin()
        if self._positioning:
            self._display_role = "position"
            self._color = skin.overlay_position
        elif self._display_role == "partial":
            self._color = skin.overlay_partial
        else:
            self._color = skin.overlay_text
        self._update_card_style()
        self._set_text_style()
        if self._text:
            self._reflow()

    # ------------------------------------------------------------------ layout
    def _reflow(self) -> None:
        text = self._text or " "
        geo = self._geometry_rect()
        metrics = QFontMetrics(self._font)
        max_content_w = max(120, int(geo.width() * self._width_percent / 100.0) - 2 * (self.PAD_X + 1))
        previous = self._previous_text.strip() if self._show_context else ""
        if previous == text.strip():
            previous = ""
        prev_metrics = QFontMetrics(self._prev_font)
        lines = _wrap_caption_lines(text, metrics, max_content_w)
        show_previous = bool(previous) and len(lines) == 1

        if show_previous:
            natural_w = max(
                metrics.horizontalAdvance(text),
                prev_metrics.horizontalAdvance(previous),
            ) + 4
            content_w = max(56, min(max_content_w, natural_w))
            # One KTV-style context line + one generous caption line.
            shown_current = metrics.elidedText(
                text, Qt.TextElideMode.ElideRight, max(40, content_w - 4)
            )
            shown_previous = prev_metrics.elidedText(
                previous, Qt.TextElideMode.ElideRight, max(40, content_w - 4)
            )
            self._label.setText(shown_current)
            line_h = metrics.height() + 2
            self._label.setFixedSize(content_w, line_h)
            prev_h = prev_metrics.height() + 2
            self._prev_label.setText(shown_previous)
            self._prev_label.setFixedSize(content_w, prev_h)
            self._prev_label.show()
            self._layout.setSpacing(4)
            content_h = line_h + 4 + prev_h
        else:
            # A long sentence takes both lines, balanced around the middle.
            display = "\n".join(lines)
            natural_w = max(metrics.horizontalAdvance(line) for line in lines) + 4
            content_w = max(56, min(max_content_w, natural_w))
            self._label.setText(display)
            line_h = metrics.lineSpacing() if len(lines) > 1 else metrics.height()
            content_h = max(metrics.height(), line_h * len(lines) + 2)
            self._label.setFixedSize(content_w, content_h)
            self._prev_label.clear()
            self._prev_label.hide()
            self._layout.setSpacing(0)

        card_w = content_w + 2 * (self.PAD_X + 1)
        card_h = content_h + 2 * (self.PAD_Y + 1)
        self.setFixedSize(card_w + 2, card_h + 2)
        self._place_anchor()

    def _place_anchor(self) -> None:
        geo = self._geometry_rect()
        size = self.size()
        local_x = int(round(self._anchor_x * geo.width() - size.width() / 2.0))
        bottom = int(round(self._anchor_y * geo.height()))
        local_y = bottom - size.height()
        local_x = max(0, min(max(0, geo.width() - size.width()), local_x))
        local_y = max(0, min(max(0, geo.height() - size.height()), local_y))
        self.move(geo.x() + local_x, geo.y() + local_y)

    # ------------------------------------------------------------------ captions
    def _display_caption(self, text: str, role: str, keep_timer: bool) -> None:
        if not self._visible_enabled or self._positioning:
            return
        text = text.strip()
        if not text:
            return
        skin = _theme.current_skin()
        self._text = text
        self._display_role = role
        self._color = (
            skin.overlay_partial if role == "partial" else skin.overlay_text
        )
        self._label.setText(text)
        self._set_text_style()
        self._reflow()
        self._show_click_through()
        if keep_timer:
            self._hide_timer.start()

    def set_partial(self, text: str) -> None:
        text = text.strip()
        if text:
            if not text.endswith(("…", "...")):
                text += "…"
            self._display_caption(text, "partial", keep_timer=True)

    def set_final(self, text: str, previous: str = "") -> None:
        """Show a final caption; ``previous`` is an optional context line."""
        text = text.strip()
        previous = previous.strip()
        if text:
            self._previous_text = previous if previous != text else ""
            self._display_caption(text, "final", keep_timer=True)

    def set_session_active(self, active: bool) -> None:
        self._session_active = bool(active)
        if active:
            self._hide_timer.stop()
        else:
            self._hide_timer.stop()
            if not self._positioning:
                self._clear_caption()

    def set_overlay_enabled(self, enabled: bool) -> None:
        self._visible_enabled = bool(enabled)
        if not enabled:
            if self._positioning:
                self.set_positioning(False)
            self._hide_timer.stop()
            self._clear_caption()

    def _clear_caption(self) -> None:
        self._text = ""
        self._previous_text = ""
        self._label.clear()
        self._prev_label.clear()
        self._prev_label.hide()
        self._layout.setSpacing(0)
        self._hide_timer.stop()
        if not self._positioning:
            self.hide()

    def _auto_hide(self) -> None:
        if self._session_active and not self._positioning:
            self.hide()

    # ------------------------------------------------------------------ visibility
    def _show_click_through(self) -> None:
        if not self.isVisible():
            self.show()
        self._apply_click_through(True)
        self._raise_topmost()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().showEvent(event)
        self._top_timer.start()
        if not self._positioning:
            self._apply_click_through(True)
        QTimer.singleShot(0, self._raise_topmost)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._top_timer.stop()
        super().hideEvent(event)

    def _apply_click_through(self, enabled: bool) -> None:
        if not IS_WINDOWS:
            self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, enabled)
            return
        hwnd = int(self.winId())
        style = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enabled:
            style |= (
                WS_EX_TRANSPARENT
                | WS_EX_LAYERED
                | WS_EX_TOOLWINDOW
                | WS_EX_NOACTIVATE
            )
        else:
            style &= ~WS_EX_TRANSPARENT
        _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        _user32.SetWindowPos(
            hwnd,
            0,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )

    def _raise_topmost(self) -> None:
        if not self.isVisible():
            return
        if IS_WINDOWS:
            hwnd = int(self.winId())
            _user32.SetWindowPos(
                hwnd,
                wintypes.HWND(-1),
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
            )

    # ------------------------------------------------------------------ positioning
    @property
    def positioning(self) -> bool:
        return self._positioning

    def set_positioning(self, active: bool) -> None:
        active = bool(active)
        if active == self._positioning:
            return
        self._positioning = active
        self._hide_timer.stop()
        if active:
            self._text = "拖动到视频字幕的位置，松开即可保存"
            self._previous_text = ""
            self._display_role = "position"
            self._color = _theme.current_skin().overlay_position
            self._label.setText(self._text)
            self._set_text_style()
            self._update_card_style()
            self._reflow()
            if not self.isVisible():
                self.show()
            self._apply_click_through(False)
            self._raise_topmost()
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self._dragging = False
            self.unsetCursor()
            self._update_card_style()
            self._text = ""
            self._previous_text = ""
            self._label.clear()
            if self._visible_enabled and self._session_active:
                # Wait for the next caption rather than showing a stale line.
                self.hide()
            else:
                self.hide()
            self._apply_click_through(True)
        self.positioning_changed.emit(active)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._positioning and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._positioning and self._dragging:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._positioning and self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            geo = self.frameGeometry()
            center = geo.center()
            target = QGuiApplication.screenAt(center) or self._screen or QGuiApplication.primaryScreen()
            if target is not None:
                self._screen = target
            screen_geo = self._geometry_rect()
            self._anchor_x = max(0.0, min(1.0, (center.x() - screen_geo.x()) / max(1, screen_geo.width())))
            self._anchor_y = max(
                0.0, min(1.0, (geo.bottom() + 1 - screen_geo.y()) / max(1, screen_geo.height()))
            )
            self._reflow()
            self.anchor_changed.emit(
                self._anchor_x, self._anchor_y, target.name() if target is not None else ""
            )
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.size()
