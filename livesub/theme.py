from __future__ import annotations

from PySide6.QtWidgets import QWidget

BG = "#070B12"
BG_SOFT = "#0A101B"
PANEL = "#0E1624"
PANEL_2 = "#121C2C"
FIELD = "#0A111C"
BORDER = "#1E2B3F"
BORDER_SOFT = "#182436"
TEXT = "#F1ECE2"
TEXT_SOFT = "#D6DEEB"
MUTED = "#8494AA"
MUTED_2 = "#627289"
BRASS = "#E8B24C"
BRASS_LIGHT = "#F7D993"
BRASS_DARK = "#B9862C"
TEAL = "#5BD3C3"
ROSE = "#F07F8B"
INK = "#140E05"

QSS = f"""
* {{
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    outline: none;
}}
QWidget#root {{
    background-color: {BG};
    color: {TEXT};
}}
QLabel {{
    color: {TEXT};
    background: transparent;
}}
QFrame#header {{
    background: transparent;
    border: none;
}}
QLabel#brandTitle {{
    color: {TEXT};
    font-family: "Bahnschrift", "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 25px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QLabel#brandTag {{
    color: {MUTED};
    font-size: 12px;
    letter-spacing: 1px;
}}
QLabel#versionTag {{
    color: {MUTED_2};
    font-size: 11px;
    letter-spacing: 1px;
}}
QFrame#panel, QFrame#audioPanel, QFrame#historyPanel {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 16px;
}}
QLabel#cardTitle {{
    color: {TEXT};
    font-size: 15px;
    font-weight: 700;
}}
QLabel#cardSub {{
    color: {MUTED_2};
    font-size: 11px;
}}
QLabel#fieldLabel {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#valueLabel {{
    color: {BRASS_LIGHT};
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 12px;
    font-weight: 600;
}}
QLabel#hintLabel {{
    color: {MUTED_2};
    font-size: 11px;
}}
QLabel#modelBlurb {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#modelDetail {{
    color: {TEXT_SOFT};
    font-size: 12px;
}}
QLabel#progressLabel {{
    color: {MUTED};
    font-family: "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 11px;
}}
QLabel#timeCode {{
    color: {BRASS_LIGHT};
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 1px;
}}
QLabel#trackTag {{
    color: {MUTED_2};
    font-family: "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 11px;
    letter-spacing: 1px;
}}
QComboBox {{
    background-color: {FIELD};
    color: {TEXT_SOFT};
    border: 1px solid #24344B;
    border-radius: 9px;
    padding: 7px 30px 7px 11px;
    min-height: 19px;
    font-size: 12px;
    selection-background-color: #263852;
    selection-color: #FFFFFF;
}}
QComboBox:hover {{
    border-color: #3B506E;
    background-color: #0D1624;
}}
QComboBox:focus {{
    border-color: {BRASS_DARK};
}}
QComboBox:disabled {{
    color: {MUTED_2};
    background-color: #0A0F18;
    border-color: #192434;
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
}}
QComboBox QAbstractItemView {{
    background-color: #0C1421;
    color: {TEXT_SOFT};
    border: 1px solid #2B3D57;
    border-radius: 8px;
    padding: 5px;
    outline: none;
    selection-background-color: #203149;
    selection-color: #FFFFFF;
}}
QComboBox QAbstractItemView::item {{
    min-height: 28px;
    padding: 2px 8px;
    border-radius: 5px;
}}
QLineEdit#hotwordEdit, QLineEdit#courseEdit {{
    min-height: 34px;
    padding: 0 10px;
    color: {TEXT};
    background-color: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 9px;
    selection-background-color: #315684;
    selection-color: #FFFFFF;
    placeholder-text-color: {MUTED_2};
}}
QLineEdit#hotwordEdit:focus, QLineEdit#courseEdit:focus {{
    border-color: {BRASS_DARK};
    background-color: #0B1320;
}}
QFrame#courseBadge {{
    background-color: #0E1727;
    border: 1px solid #2B3D56;
    border-radius: 17px;
}}
QFrame#courseBadge[active="true"] {{
    background-color: #1C1A10;
    border: 1px solid #8C6A2D;
}}
QLabel#courseTitle {{
    color: #D7DEE9;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}}
QLabel#courseTitle[active="true"] {{
    color: #F4D08A;
}}
QLabel#courseSub {{
    color: #7F91AA;
    font-size: 10px;
    background: transparent;
}}
QPushButton {{
    font-size: 12px;
    font-weight: 600;
    border-radius: 9px;
    padding: 7px 12px;
}}
QPushButton#secondaryButton {{
    color: {TEXT_SOFT};
    background-color: #111C2C;
    border: 1px solid #2B3D56;
}}
QPushButton#secondaryButton:hover {{
    background-color: #17253A;
    border-color: #415877;
    color: #FFFFFF;
}}
QPushButton#secondaryButton:pressed {{
    background-color: #0D1725;
}}
QPushButton#secondaryButton:disabled {{
    color: {MUTED_2};
    background-color: #0C131E;
    border-color: #1A2638;
}}
QPushButton#ghostButton {{
    color: {MUTED};
    background: transparent;
    border: 1px solid transparent;
    padding: 6px 9px;
    font-weight: 500;
}}
QPushButton#ghostButton:hover {{
    color: {TEXT};
    background-color: #121D2D;
}}
QPushButton#ghostButton:disabled {{
    color: #3C4A5E;
}}
QPushButton#primaryButton {{
    color: {INK};
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {BRASS_LIGHT}, stop:0.5 {BRASS}, stop:1 #D59A35);
    border: 1px solid #F8DFA2;
    border-radius: 12px;
    padding: 11px 22px;
    font-size: 14px;
    font-weight: 800;
    letter-spacing: 1px;
}}
QPushButton#primaryButton:hover {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FFE7B4, stop:0.5 #F2BF5E, stop:1 #E0A63F);
}}
QPushButton#primaryButton:pressed {{
    background-color: #CE9532;
}}
QPushButton#primaryButton:disabled {{
    color: #5D533F;
    background-color: #2B2A27;
    border-color: #3A372F;
}}
QPushButton#primaryButton[recording="true"] {{
    color: #FFE3E7;
    background-color: #2B161C;
    border: 1px solid #7A3340;
}}
QPushButton#primaryButton[recording="true"]:hover {{
    background-color: #391A22;
    border-color: #A54453;
}}
QPushButton#primaryButton[recording="true"]:disabled {{
    color: #8B5962;
    background-color: #1E1419;
    border-color: #3B252C;
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: #223149;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {BRASS_DARK}, stop:1 {BRASS});
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
    background: #FBF2DC;
    border: 2px solid {BRASS};
}}
QSlider::handle:horizontal:hover {{
    background: #FFFFFF;
    border-color: {BRASS_LIGHT};
}}
QSlider::handle:horizontal:disabled {{
    background: #4F5765;
    border-color: #3B4658;
}}
QSlider::sub-page:horizontal:disabled {{
    background: #314056;
}}
QProgressBar {{
    background-color: #09111C;
    border: 1px solid #1E2D43;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    border-radius: 3px;
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #B7842F, stop:1 {BRASS_LIGHT});
}}
QTextBrowser#historyView {{
    background: transparent;
    border: none;
    color: {TEXT_SOFT};
    selection-background-color: #2A3D59;
    selection-color: #FFFFFF;
    padding: 2px 2px 2px 0;
}}
QScrollArea#rightScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#rightScroll > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #263750;
    min-height: 26px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: #3A506F;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: none;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
}}
QScrollBar::handle:horizontal {{
    background: #263750;
    min-width: 26px;
    border-radius: 4px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: none;
}}
QToolTip {{
    background-color: #101A29;
    color: {TEXT};
    border: 1px solid #334963;
    padding: 5px 7px;
    font-size: 12px;
}}
QFrame#statusBar {{
    background: transparent;
    border: none;
}}
QLabel#statusBarText {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#statusBarText[tone="ok"] {{ color: #8FA79B; }}
QLabel#statusBarText[tone="warn"] {{ color: #D6B477; }}
QLabel#statusBarText[tone="error"] {{ color: #E68E98; }}
QLabel#shortcutHint {{
    color: {MUTED_2};
    font-size: 11px;
}}
"""


def repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()
