from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import QWidget


@dataclass(frozen=True)
class Skin:
    """A small bundle of colour tokens and drawing flags.

    Widgets keep their drawing code, but every colour and the "flat" vs
    "paper" decisions come from the active skin.  ``__getattr__`` lets callers
    write ``skin.ink`` for tokens stored in the ``colors`` mapping.
    """

    key: str
    label: str
    colors: dict = field(default_factory=dict)
    tones: dict = field(default_factory=dict)
    flags: dict = field(default_factory=dict)

    def __getattr__(self, name: str):
        colors = object.__getattribute__(self, "colors")
        if name in colors:
            return colors[name]
        flags = object.__getattribute__(self, "flags")
        if name in flags:
            return flags[name]
        raise AttributeError(name)


def _skin(key: str, label: str, colors: dict, tones: dict, flags: dict) -> Skin:
    return Skin(key=key, label=label, colors=colors, tones=tones, flags=flags)


_PAPER_TONES = {
    "idle": ("#4A4D68", "#FFF3D6", "#2B2D42"),
    "info": ("#2F7E9E", "#D9F1FC", "#2B2D42"),
    "ok": ("#2F7D65", "#D5F4E8", "#2B2D42"),
    "live": ("#B23E5A", "#FFD1DC", "#2B2D42"),
    "warn": ("#8A6418", "#FFE9A9", "#2B2D42"),
    "error": ("#B23E5A", "#FFD9E1", "#2B2D42"),
}

_PAPER_COLORS = {
    "page": "#FFF7E8",
    "page_alt": "#FFECC9",
    "panel": "#FFFDF7",
    "panel_alt": "#FFF1DB",
    "field": "#FFFFFF",
    "ink": "#2B2D42",
    "ink_soft": "#4A4D68",
    "muted": "#6E6A82",
    "muted_2": "#928CA3",
    "border": "#2B2D42",
    "border_soft": "#DCC9AE",
    "accent": "#F27E9E",
    "accent_light": "#FFD1DC",
    "accent_dark": "#C75576",
    "stage_bg": "#C9ECFB",
    "stage_card": "#FFFCF5",
    "stage_ink": "#2B2D42",
    "stage_muted": "#6E6A82",
    "stage_partial": "#6B4A7A",
    "stage_kicker": "#C75576",
    "audio_bg": "#FFF3DD",
    "wave_base": "#B8DBD2",
    "wave_strong": "#3E9D7E",
    "wave_empty": "#E8D6BB",
    "hover_bg": "#FFF3DD",
    "ghost_hover_bg": "#FFE4EA",
    "control_border": "#2B2D42",
    "control_focus": "#C75576",
    "primary_bg": "#FFD66B",
    "primary_hover": "#FFE28C",
    "primary_pressed": "#F7C558",
    "primary_text": "#2B2D42",
    "primary_disabled_bg": "#EFE4CF",
    "primary_disabled_text": "#9B917F",
    "primary_disabled_border": "#B9AD9B",
    "secondary_bg": "#FFEFC2",
    "secondary_hover": "#FFE29A",
    "secondary_pressed": "#F2CB72",
    "secondary_disabled_bg": "#F5EBDC",
    "secondary_disabled_text": "#9B917F",
    "secondary_disabled_border": "#C5B9A6",
    "record_bg": "#FF9FB8",
    "record_hover": "#FFB3C8",
    "record_pressed": "#F58CA8",
    "record_text": "#2B2D42",
    "record_disabled_bg": "#F3D7DE",
    "record_disabled_text": "#9B7B85",
    "record_disabled_border": "#BFA8AE",
    "disabled_bg": "#F4EADB",
    "disabled_text": "#9B917F",
    "disabled_border": "#B9AD9B",
    "slider_groove": "#F1E0C7",
    "slider_fill": "#FFD66B",
    "slider_handle_hover": "#FFD1DC",
    "slider_handle_pressed": "#F27E9E",
    "scroll_handle": "#FFB8C7",
    "scroll_handle_hover": "#FF9FB5",
    "placeholder": "#A69DAD",
    "selection_bg": "#FFD1DC",
    "selection_text": "#2B2D42",
    "signature_bg": "#FFD66B",
    "signature_fg": "#2B2D42",
    "signature_border": "#2B2D42",
    "status_ok": "#2E7D65",
    "status_warn": "#95681B",
    "status_error": "#B93C5B",
    "logo_body": "#F27E9E",
    "logo_screen": "#FFF8E7",
    "toggle_off": "#E4D6C2",
    "toggle_off_disabled": "#EFE6D8",
    "toggle_on_disabled": "#F3B9C8",
    "knob": "#FFFDF7",
    "knob_disabled": "#F4EFE6",
    "overlay_bg_rgb": (255, 250, 240),
    "overlay_text": "#2B2D42",
    "overlay_prev": "#6E6A82",
    "overlay_partial": "#6B4A7A",
    "overlay_position": "#8B2F4B",
    "wave_baseline_alpha": 70,
}
_PAPER_FLAGS = {
    "flat": False,
    "grid": True,
    "grid_color": "#ECDCC3",
    "bubble_tail": True,
    "card_radius": 18.0,
    "panel_radius": 16.0,
    "stage_radius": 20.0,
    "border_w": 2.4,
    "shadow": 5.5,
    "panel_shadow": 4.5,
    "overlay_radius": 18,
    "control_radius": 11,
    "control_border_w": 2.0,
    "card_title_size": 16,
    "primary_radius": 12,
    "primary_pad": "8px 18px 10px 18px",
    "primary_pressed_pad": "10px 18px 8px 18px",
}

_SIMPLE_COLORS = {
    "page": "#F2F4F7",
    "page_alt": "#E7EBF0",
    "panel": "#FFFFFF",
    "panel_alt": "#F8FAFC",
    "field": "#FFFFFF",
    "ink": "#111827",
    "ink_soft": "#374151",
    "muted": "#6B7280",
    "muted_2": "#9CA3AF",
    "border": "#CBD5E1",
    "border_soft": "#E5E7EB",
    "accent": "#2563EB",
    "accent_light": "#DBEAFE",
    "accent_dark": "#1D4ED8",
    "stage_bg": "#EFF6FF",
    "stage_card": "#FFFFFF",
    "stage_ink": "#0F172A",
    "stage_muted": "#64748B",
    "stage_partial": "#475569",
    "stage_kicker": "#1D4ED8",
    "audio_bg": "#FFFFFF",
    "wave_base": "#93C5FD",
    "wave_strong": "#2563EB",
    "wave_empty": "#E5E7EB",
    "hover_bg": "#F8FAFC",
    "ghost_hover_bg": "#EFF6FF",
    "control_border": "#CBD5E1",
    "control_focus": "#2563EB",
    "primary_bg": "#2563EB",
    "primary_hover": "#1D4ED8",
    "primary_pressed": "#1E40AF",
    "primary_text": "#FFFFFF",
    "primary_disabled_bg": "#F3F4F6",
    "primary_disabled_text": "#9CA3AF",
    "primary_disabled_border": "#D1D5DB",
    "secondary_bg": "#F8FAFC",
    "secondary_hover": "#EFF6FF",
    "secondary_pressed": "#DBEAFE",
    "secondary_disabled_bg": "#F9FAFB",
    "secondary_disabled_text": "#9CA3AF",
    "secondary_disabled_border": "#E5E7EB",
    "record_bg": "#FEE2E2",
    "record_hover": "#FECACA",
    "record_pressed": "#FCA5A5",
    "record_text": "#B91C1C",
    "record_disabled_bg": "#F3F4F6",
    "record_disabled_text": "#9CA3AF",
    "record_disabled_border": "#E5E7EB",
    "disabled_bg": "#F3F4F6",
    "disabled_text": "#9CA3AF",
    "disabled_border": "#D1D5DB",
    "slider_groove": "#E5E7EB",
    "slider_fill": "#2563EB",
    "slider_handle_hover": "#93C5FD",
    "slider_handle_pressed": "#2563EB",
    "scroll_handle": "#CBD5E1",
    "scroll_handle_hover": "#94A3B8",
    "placeholder": "#9CA3AF",
    "selection_bg": "#DBEAFE",
    "selection_text": "#111827",
    "signature_bg": "#EFF6FF",
    "signature_fg": "#1D4ED8",
    "signature_border": "#BFDBFE",
    "status_ok": "#047857",
    "status_warn": "#B45309",
    "status_error": "#B91C1C",
    "logo_body": "#2563EB",
    "logo_screen": "#FFFFFF",
    "toggle_off": "#E5E7EB",
    "toggle_off_disabled": "#F3F4F6",
    "toggle_on_disabled": "#BFDBFE",
    "knob": "#FFFFFF",
    "knob_disabled": "#F9FAFB",
    "overlay_bg_rgb": (255, 255, 255),
    "overlay_text": "#111827",
    "overlay_prev": "#6B7280",
    "overlay_partial": "#4B5563",
    "overlay_position": "#1D4ED8",
    "wave_baseline_alpha": 40,
}
_SIMPLE_FLAGS = {
    "flat": True,
    "grid": False,
    "grid_color": "#E5E7EB",
    "bubble_tail": False,
    "card_radius": 12.0,
    "panel_radius": 12.0,
    "stage_radius": 14.0,
    "border_w": 1.2,
    "shadow": 2.0,
    "panel_shadow": 2.0,
    "overlay_radius": 12,
    "control_radius": 8,
    "control_border_w": 1.2,
    "card_title_size": 15,
    "primary_radius": 8,
    "primary_pad": "8px 18px",
    "primary_pressed_pad": "8px 18px",
}

_NIGHT_COLORS = {
    "page": "#0F172A",
    "page_alt": "#172033",
    "panel": "#182234",
    "panel_alt": "#1E2A3F",
    "field": "#0F172A",
    "ink": "#F1F5F9",
    "ink_soft": "#CBD5E1",
    "muted": "#94A3B8",
    "muted_2": "#64748B",
    "border": "#475569",
    "border_soft": "#334155",
    "accent": "#F59E0B",
    "accent_light": "#3A2C10",
    "accent_dark": "#FBBF24",
    "stage_bg": "#16243A",
    "stage_card": "#0F172A",
    "stage_ink": "#F8FAFC",
    "stage_muted": "#94A3B8",
    "stage_partial": "#CBD5E1",
    "stage_kicker": "#FBBF24",
    "audio_bg": "#182234",
    "wave_base": "#FBBF24",
    "wave_strong": "#F59E0B",
    "wave_empty": "#334155",
    "hover_bg": "#1E293B",
    "ghost_hover_bg": "#1E2A3F",
    "control_border": "#475569",
    "control_focus": "#FBBF24",
    "primary_bg": "#F59E0B",
    "primary_hover": "#FBBF24",
    "primary_pressed": "#D97706",
    "primary_text": "#1F1300",
    "primary_disabled_bg": "#1E293B",
    "primary_disabled_text": "#64748B",
    "primary_disabled_border": "#334155",
    "secondary_bg": "#1E2A3F",
    "secondary_hover": "#273549",
    "secondary_pressed": "#334155",
    "secondary_disabled_bg": "#172033",
    "secondary_disabled_text": "#64748B",
    "secondary_disabled_border": "#334155",
    "record_bg": "#3B1F2B",
    "record_hover": "#4C2435",
    "record_pressed": "#5B2A40",
    "record_text": "#F9A8D4",
    "record_disabled_bg": "#2A1A22",
    "record_disabled_text": "#7A6570",
    "record_disabled_border": "#3F2A33",
    "disabled_bg": "#172033",
    "disabled_text": "#64748B",
    "disabled_border": "#334155",
    "slider_groove": "#334155",
    "slider_fill": "#F59E0B",
    "slider_handle_hover": "#FBBF24",
    "slider_handle_pressed": "#F59E0B",
    "scroll_handle": "#475569",
    "scroll_handle_hover": "#64748B",
    "placeholder": "#64748B",
    "selection_bg": "#3A2C10",
    "selection_text": "#FDE68A",
    "signature_bg": "#3A2C10",
    "signature_fg": "#FBBF24",
    "signature_border": "#5A4515",
    "status_ok": "#4ADE80",
    "status_warn": "#FBBF24",
    "status_error": "#F87171",
    "logo_body": "#F59E0B",
    "logo_screen": "#0F172A",
    "toggle_off": "#334155",
    "toggle_off_disabled": "#1E293B",
    "toggle_on_disabled": "#5A4515",
    "knob": "#F1F5F9",
    "knob_disabled": "#64748B",
    "overlay_bg_rgb": (17, 24, 39),
    "overlay_text": "#F8FAFC",
    "overlay_prev": "#94A3B8",
    "overlay_partial": "#CBD5E1",
    "overlay_position": "#FBBF24",
    "wave_baseline_alpha": 45,
}
_NIGHT_FLAGS = {
    "flat": True,
    "grid": False,
    "grid_color": "#334155",
    "bubble_tail": False,
    "card_radius": 14.0,
    "panel_radius": 14.0,
    "stage_radius": 16.0,
    "border_w": 1.2,
    "shadow": 2.0,
    "panel_shadow": 2.0,
    "overlay_radius": 14,
    "control_radius": 8,
    "control_border_w": 1.2,
    "card_title_size": 15,
    "primary_radius": 8,
    "primary_pad": "8px 18px",
    "primary_pressed_pad": "8px 18px",
}

SKIN_ORDER: tuple[str, ...] = ("paper", "simple", "night")
SKINS: dict[str, Skin] = {
    "paper": _skin("paper", "手账纸", _PAPER_COLORS, _PAPER_TONES, _PAPER_FLAGS),
    "simple": _skin(
        "simple",
        "简洁模式",
        _SIMPLE_COLORS,
        {
            "idle": ("#374151", "#F8FAFC", "#CBD5E1"),
            "info": ("#1D4ED8", "#DBEAFE", "#BFDBFE"),
            "ok": ("#047857", "#D1FAE5", "#A7F3D0"),
            "live": ("#FFFFFF", "#2563EB", "#2563EB"),
            "warn": ("#B45309", "#FEF3C7", "#FDE68A"),
            "error": ("#B91C1C", "#FEE2E2", "#FECACA"),
        },
        _SIMPLE_FLAGS,
    ),
    "night": _skin(
        "night",
        "夜读",
        _NIGHT_COLORS,
        {
            "idle": ("#CBD5E1", "#1E293B", "#475569"),
            "info": ("#93C5FD", "#1E3A5F", "#3B82F6"),
            "ok": ("#86EFAC", "#143A2A", "#2F7D5B"),
            "live": ("#111827", "#F59E0B", "#F59E0B"),
            "warn": ("#FCD34D", "#3D3117", "#B58216"),
            "error": ("#FCA5A5", "#4A1D24", "#B93C5B"),
        },
        _NIGHT_FLAGS,
    ),
}
SKIN_LABELS = {key: skin.label for key, skin in SKINS.items()}
DEFAULT_SKIN = "paper"

_LEGACY_KEYS = {
    "PAPER": "page",
    "PAPER_DEEP": "page_alt",
    "PANEL": "panel",
    "PANEL_2": "panel_alt",
    "FIELD": "field",
    "INK": "ink",
    "INK_SOFT": "ink_soft",
    "MUTED": "muted",
    "MUTED_2": "muted_2",
    "BORDER_SOFT": "border_soft",
    "SAKURA": "accent",
    "SAKURA_LIGHT": "accent_light",
    "SAKURA_DARK": "accent_dark",
    "SKY": "accent",
    "SKY_LIGHT": "stage_bg",
    "SKY_DARK": "accent_dark",
    "BUTTER": "primary_bg",
    "BUTTER_LIGHT": "primary_hover",
    "BUTTER_DARK": "primary_pressed",
    "MINT": "wave_base",
    "MINT_LIGHT": "accent_light",
    "MINT_DARK": "wave_strong",
    "BG": "page",
    "BG_SOFT": "page_alt",
    "BORDER": "control_border",
    "TEXT": "ink",
    "TEXT_SOFT": "ink_soft",
    "BRASS": "accent",
    "BRASS_LIGHT": "accent_light",
    "BRASS_DARK": "accent_dark",
    "TEAL": "wave_strong",
    "ROSE": "accent_dark",
}


def _legacy_values(skin: Skin) -> dict[str, str]:
    return {name: getattr(skin, token) for name, token in _LEGACY_KEYS.items()}


def build_qss(skin: Skin) -> str:
    c = skin.colors
    flat = bool(skin.flat)
    title_size = int(skin.card_title_size)
    ctl_border_w = "1.2px" if flat else "2px"

    if flat:
        primary_border = f"1px solid {c['primary_pressed']}"
        primary_pressed_border = f"1px solid {c['primary_pressed']}"
        record_border = f"1px solid {c['record_pressed']}"
        rec_pressed_border = f"1px solid {c['record_pressed']}"
        ghost_border = "1.2px dashed transparent"
        ghost_hover_border = f"1.2px solid {c['control_border']}"
    else:
        primary_border = (
            f"2px solid {c['ink']}; border-bottom: 3px solid {c['ink']}"
        )
        primary_pressed_border = f"2px solid {c['ink']}"
        record_border = f"2px solid {c['ink']}"
        rec_pressed_border = f"2px solid {c['ink']}"
        ghost_border = "1.5px dashed transparent"
        ghost_hover_border = f"1.5px solid {c['ink']}"

    return f"""
* {{
    font-family: "Microsoft YaHei UI";
    outline: none;
}}
QWidget#root {{
    background-color: transparent;
    color: {c['ink']};
}}
QLabel {{
    color: {c['ink']};
    background: transparent;
}}
QFrame#header, QFrame#statusBar {{
    background: transparent;
    border: none;
}}
QLabel#brandTitle {{
    color: {c['ink']};
    font-family: "Microsoft YaHei UI";
    font-size: {26 if not flat else 24}px;
    font-weight: 800;
}}
QLabel#brandTag {{
    color: {c['ink_soft']};
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
}}
QLabel#versionTag {{
    color: {c['muted']};
    background-color: transparent;
    border: none;
    padding: 0 0 0 2px;
    font-family: "Microsoft YaHei UI";
    font-size: 10px;
    font-weight: 600;
}}
QLabel#signatureTag {{
    color: {c['signature_fg']};
    background-color: {c['signature_bg']};
    border: 1.5px solid {c['signature_border']};
    border-radius: 7px;
    padding: 1px 8px;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: 700;
}}
QLabel#footerSignature {{
    color: {c['ink_soft']};
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: 700;
    padding-right: 4px;
}}
QFrame#panel, QFrame#audioPanel, QFrame#historyPanel, QFrame#stage {{
    background: transparent;
    border: none;
}}
QLabel#cardTitle {{
    color: {c['ink']};
    font-family: "Microsoft YaHei UI";
    font-size: {title_size}px;
    font-weight: 700;
}}
QLabel#cardSub {{
    color: {c['muted']};
    font-family: "Microsoft YaHei UI";
    font-size: 10px;
    font-weight: 500;
}}
QLabel#fieldLabel {{
    color: {c['ink_soft']};
    font-size: 12px;
    font-weight: 600;
}}
QLabel#valueLabel {{
    color: {c['accent_dark']};
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: 700;
}}
QLabel#hintLabel {{
    color: {c['muted']};
    font-size: 11px;
}}
QLabel#modelBlurb {{
    color: {c['ink_soft']};
    font-size: 12px;
}}
QLabel#modelDetail {{
    color: {c['ink_soft']};
    font-size: 12px;
}}
QLabel#progressLabel {{
    color: {c['muted']};
    font-family: "Microsoft YaHei UI";
    font-size: 10px;
}}
QLabel#timeCode {{
    color: {c['accent_dark']};
    font-family: "Microsoft YaHei UI";
    font-size: 13px;
    font-weight: 700;
}}
QLabel#trackTag {{
    color: {c['muted']};
    font-family: "Microsoft YaHei UI";
    font-size: 10px;
    font-weight: 600;
}}
QComboBox {{
    background-color: {c['field']};
    color: {c['ink']};
    border: {ctl_border_w} solid {c['control_border']};
    border-radius: {int(skin.control_radius)}px;
    padding: 5px 28px 5px 10px;
    min-height: 18px;
    font-size: 12px;
    font-weight: 600;
    selection-background-color: {c['selection_bg']};
    selection-color: {c['selection_text']};
}}
QComboBox:hover {{
    background-color: {c['hover_bg']};
}}
QComboBox:focus {{
    border-color: {c['control_focus']};
    background-color: {c['field']};
}}
QComboBox:disabled {{
    color: {c['disabled_text']};
    background-color: {c['disabled_bg']};
    border-color: {c['disabled_border']};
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
    background-color: {c['panel']};
    color: {c['ink']};
    border: {ctl_border_w} solid {c['control_border']};
    padding: 5px;
    outline: none;
    selection-background-color: {c['selection_bg']};
    selection-color: {c['selection_text']};
}}
QComboBox QAbstractItemView::item {{
    min-height: 28px;
    padding: 2px 8px;
    border-radius: 6px;
}}
QLineEdit#hotwordEdit, QLineEdit#courseEdit {{
    min-height: 28px;
    padding: 0 10px;
    color: {c['ink']};
    background-color: {c['field']};
    border: {ctl_border_w} solid {c['control_border']};
    border-radius: {int(skin.control_radius)}px;
    selection-background-color: {c['selection_bg']};
    selection-color: {c['selection_text']};
    placeholder-text-color: {c['placeholder']};
}}
QLineEdit#hotwordEdit:focus, QLineEdit#courseEdit:focus {{
    border-color: {c['control_focus']};
    background-color: {c['field']};
}}
QFrame#courseBadge {{
    background-color: {c['panel']};
    border: 1.5px solid {c['border_soft']};
    border-radius: 14px;
}}
QFrame#courseBadge[active="true"] {{
    background-color: {c['accent_light']};
    border: 1.5px solid {c['accent'] if flat else c['ink']};
}}
QLabel#courseTitle {{
    color: {c['ink_soft']};
    font-family: "Microsoft YaHei UI";
    font-size: 13px;
    font-weight: 700;
    background: transparent;
}}
QLabel#courseTitle[active="true"] {{
    color: {c['accent_dark']};
}}
QLabel#courseSub {{
    color: {c['muted']};
    font-family: "Microsoft YaHei UI";
    font-size: 11px;
    font-weight: 600;
    background: transparent;
}}
QPushButton {{
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: 600;
    border-radius: {8 if flat else 8}px;
    padding: 6px 10px;
}}
QPushButton#secondaryButton {{
    color: {c['ink']};
    background-color: {c['secondary_bg']};
    border: {ctl_border_w} solid {c['control_border'] if flat else c['ink']};
}}
QPushButton#secondaryButton:hover {{
    background-color: {c['secondary_hover']};
}}
QPushButton#secondaryButton:pressed {{
    background-color: {c['secondary_pressed']};
}}
QPushButton#secondaryButton:disabled {{
    color: {c['secondary_disabled_text']};
    background-color: {c['secondary_disabled_bg']};
    border-color: {c['secondary_disabled_border']};
}}
QPushButton#ghostButton {{
    color: {c['ink_soft']};
    background: transparent;
    border: {ghost_border};
    padding: 6px 9px;
    font-weight: 600;
}}
QPushButton#ghostButton:hover {{
    color: {c['ink']};
    background-color: {c['ghost_hover_bg']};
    border: {ghost_hover_border if not flat else ghost_border};
    border-color: {c['control_border'] if flat else c['ink']};
}}
QPushButton#ghostButton:disabled {{
    color: {c['disabled_text']};
}}
QPushButton#primaryButton {{
    color: {c['primary_text']};
    background-color: {c['primary_bg']};
    border: {primary_border};
    border-radius: {int(skin.primary_radius)}px;
    padding: {skin.primary_pad};
    font-size: 17px;
    font-weight: 700;
}}
QPushButton#primaryButton:hover {{
    background-color: {c['primary_hover']};
}}
QPushButton#primaryButton:pressed {{
    background-color: {c['primary_pressed']};
    border: {primary_pressed_border};
    padding: {skin.primary_pressed_pad};
}}
QPushButton#primaryButton:disabled {{
    color: {c['primary_disabled_text']};
    background-color: {c['primary_disabled_bg']};
    border: 1px solid {c['primary_disabled_border']};
    padding: {skin.primary_pressed_pad};
}}
QPushButton#primaryButton[recording="true"] {{
    color: {c['record_text']};
    background-color: {c['record_bg']};
    border: {record_border};
}}
QPushButton#primaryButton[recording="true"]:hover {{
    background-color: {c['record_hover']};
}}
QPushButton#primaryButton[recording="true"]:pressed {{
    background-color: {c['record_pressed']};
    border: {rec_pressed_border};
}}
QPushButton#primaryButton[recording="true"]:disabled {{
    color: {c['record_disabled_text']};
    background-color: {c['record_disabled_bg']};
    border-color: {c['record_disabled_border']};
}}
QSlider::groove:horizontal {{
    height: 6px;
    background: {c['slider_groove']};
    border: {ctl_border_w} solid {c['control_border']};
    border-radius: 4px;
    margin: 0 2px;
}}
QSlider::sub-page:horizontal {{
    background: {c['slider_fill']};
    border: {ctl_border_w} solid {c['control_border']};
    border-radius: 4px;
    height: 6px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
    background: {c['panel']};
    border: {ctl_border_w} solid {c['control_border']};
}}
QSlider::handle:horizontal:hover {{
    background: {c['slider_handle_hover']};
}}
QSlider::handle:horizontal:pressed {{
    background: {c['slider_handle_pressed']};
}}
QSlider::handle:horizontal:disabled {{
    background: {c['disabled_bg']};
    border-color: {c['disabled_border']};
}}
QSlider::sub-page:horizontal:disabled {{
    background: {c['disabled_bg']};
    border-color: {c['disabled_border']};
}}
QProgressBar {{
    background-color: {c['slider_groove']};
    border: {ctl_border_w} solid {c['control_border']};
    border-radius: 7px;
    height: 10px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    border-radius: 4px;
    background-color: {c['accent']};
    margin: 1px;
}}
QTextBrowser#historyView {{
    background: transparent;
    border: none;
    color: {c['ink']};
    selection-background-color: {c['selection_bg']};
    selection-color: {c['selection_text']};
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
    width: 10px;
    margin: 2px 0 2px 0;
}}
QScrollBar::handle:vertical {{
    background: {c['scroll_handle']};
    border: {ctl_border_w} solid {c['control_border'] if not flat else c['border_soft']};
    min-height: 28px;
    border-radius: 6px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['scroll_handle_hover']};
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
    height: 10px;
}}
QScrollBar::handle:horizontal {{
    background: {c['scroll_handle']};
    border: {ctl_border_w} solid {c['control_border'] if not flat else c['border_soft']};
    min-width: 28px;
    border-radius: 6px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {c['scroll_handle_hover']};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: none;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
QToolTip {{
    background-color: {c['panel']};
    color: {c['ink']};
    border: {ctl_border_w} solid {c['control_border']};
    padding: 5px 7px;
    font-size: 12px;
}}
QLabel#statusBarText {{
    color: {c['ink_soft']};
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: 600;
}}
QLabel#statusBarText[tone="ok"] {{ color: {c['status_ok']}; }}
QLabel#statusBarText[tone="warn"] {{ color: {c['status_warn']}; }}
QLabel#statusBarText[tone="error"] {{ color: {c['status_error']}; }}
QLabel#shortcutHint {{
    color: {c['ink_soft']};
    font-family: "Microsoft YaHei UI";
    font-size: 10px;
    font-weight: 600;
}}
"""


CURRENT: Skin = SKINS[DEFAULT_SKIN]
QSS: str = build_qss(CURRENT)
globals().update(_legacy_values(CURRENT))


def current_skin() -> Skin:
    return CURRENT


def set_skin(key: str | None) -> Skin:
    """Activate a skin and refresh legacy module constants + QSS."""
    global CURRENT, QSS
    CURRENT = SKINS.get(str(key or ""), SKINS[DEFAULT_SKIN])
    globals().update(_legacy_values(CURRENT))
    QSS = build_qss(CURRENT)
    return CURRENT


def apply_app_style(app, skin: Skin | None = None) -> Skin:
    """Apply QSS, font and palette to the QApplication for ``skin``."""
    if app is None:
        return CURRENT
    skin = skin or CURRENT
    app.setStyleSheet(build_qss(skin))
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(13)
    app.setFont(font)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, _qcolor(skin.page))
    palette.setColor(QPalette.ColorRole.WindowText, _qcolor(skin.ink))
    palette.setColor(QPalette.ColorRole.Base, _qcolor(skin.field))
    palette.setColor(QPalette.ColorRole.AlternateBase, _qcolor(skin.page_alt))
    palette.setColor(QPalette.ColorRole.Text, _qcolor(skin.ink_soft))
    palette.setColor(QPalette.ColorRole.Button, _qcolor(skin.panel_alt))
    palette.setColor(QPalette.ColorRole.ButtonText, _qcolor(skin.ink))
    palette.setColor(QPalette.ColorRole.Highlight, _qcolor(skin.accent))
    palette.setColor(QPalette.ColorRole.HighlightedText, _qcolor(skin.selection_text))
    palette.setColor(QPalette.ColorRole.ToolTipBase, _qcolor(skin.panel))
    palette.setColor(QPalette.ColorRole.ToolTipText, _qcolor(skin.ink))
    app.setPalette(palette)
    return skin


def _qcolor(value: str):
    from PySide6.QtGui import QColor

    return QColor(value)


def repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()
