from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from .catalog import LANGUAGE_LABELS, MODEL_SPECS

APP_NAME = "LiveSub"
APP_TITLE = "LiveSub · AI 视频字幕"
APP_VERSION = "1.1.0"

# Playback speeds offered by the UI.  Values are percentages so they survive
# JSON round-trips without floating point surprises.
SPEED_OPTIONS: tuple[int, ...] = (100, 125, 150, 175, 200, 250, 300)

if getattr(sys, "frozen", False):
    # PyInstaller bundle: keep models, settings and logs next to LiveSub.exe
    # so the whole folder can be moved or zipped for another computer.
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"
LOG_DIR = ROOT / "logs"
CONFIG_PATH = DATA_DIR / "config.json"


@dataclass
class Settings:
    # Audio
    device_id: str = ""
    device_name: str = ""
    sensitivity: int = 5
    speed_percent: int = 100

    # Recognition
    model_key: str = "small"
    language: str = "auto"
    prefer_gpu: bool = True

    # Overlay
    font_size: int = 38
    opacity: int = 74
    width_percent: int = 78
    overlay_x: float = 0.5
    overlay_y: float = 0.9
    overlay_screen: str = ""
    show_overlay: bool = True
    overlay_context: bool = True

    def sanitized(self) -> "Settings":
        data = asdict(self)
        data["device_id"] = str(data.get("device_id") or "")
        data["device_name"] = str(data.get("device_name") or "")
        data["sensitivity"] = _clamp_int(data.get("sensitivity"), 1, 10, 5)
        try:
            speed = int(data.get("speed_percent", 100))
        except (TypeError, ValueError):
            speed = 100
        data["speed_percent"] = speed if speed in SPEED_OPTIONS else 100

        if data.get("model_key") not in MODEL_SPECS:
            data["model_key"] = "small"
        if data.get("language") not in LANGUAGE_LABELS:
            data["language"] = "auto"
        data["prefer_gpu"] = bool(data.get("prefer_gpu", True))

        data["font_size"] = _clamp_int(data.get("font_size"), 20, 84, 38)
        data["opacity"] = _clamp_int(data.get("opacity"), 25, 95, 74)
        data["width_percent"] = _clamp_int(data.get("width_percent"), 35, 98, 78)
        data["overlay_x"] = _clamp_float(data.get("overlay_x"), 0.0, 1.0, 0.5)
        data["overlay_y"] = _clamp_float(data.get("overlay_y"), 0.0, 1.0, 0.9)
        data["overlay_screen"] = str(data.get("overlay_screen") or "")
        data["show_overlay"] = bool(data.get("show_overlay", True))
        data["overlay_context"] = bool(data.get("overlay_context", True))
        return Settings(**data)


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def _clamp_float(value: Any, low: float, high: float, default: float) -> float:
    try:
        return max(low, min(high, float(value)))
    except (TypeError, ValueError):
        return default


def load_settings(path: Path | None = None) -> Settings:
    path = path or CONFIG_PATH
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return Settings()
        allowed = {f.name for f in fields(Settings)}
        return Settings(**{k: v for k, v in raw.items() if k in allowed}).sanitized()
    except (OSError, ValueError, TypeError):
        return Settings()


def save_settings(settings: Settings, path: Path | None = None) -> None:
    path = path or CONFIG_PATH
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        payload = json.dumps(settings.sanitized().__dict__, ensure_ascii=False, indent=2)
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        # Settings persistence should never take the app down.
        pass


def sensitivity_to_threshold(sensitivity: int) -> float:
    """Map 1..10 sensitivity to an RMS gate; 5 ~= 0.0045."""
    sensitivity = max(1, min(10, int(sensitivity)))
    return 0.0045 * (0.8 ** (sensitivity - 5))


def sensitivity_to_speech_threshold(sensitivity: int) -> float:
    """Map 1..10 sensitivity to a Silero speech probability threshold.

    5 -> 0.50, 10 -> 0.30, 1 -> 0.66.
    """
    sensitivity = max(1, min(10, int(sensitivity)))
    return max(0.30, min(0.66, 0.50 - 0.04 * (sensitivity - 5)))


def speed_label(percent: int) -> str:
    """Human friendly label for a playback speed percentage."""
    value = max(100, int(percent)) / 100.0
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{text}×"


def speed_to_float(percent: int) -> float:
    return max(100, min(300, int(percent))) / 100.0
