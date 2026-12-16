"""Render a preview of the click-through subtitle bar over a sample video frame."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from PySide6.QtWidgets import QApplication

from livesub.overlay import SubtitleOverlay


def build_background(width: int = 1600, height: int = 620) -> Image.Image:
    base = Image.new("RGB", (width, height))
    pixels = base.load()
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(8 + 24 * t)
        g = int(14 + 28 * t)
        b = int(25 + 38 * t)
        for x in range(width):
            pixels[x, y] = (r, g, b)
    base = base.convert("RGBA")

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow)
    draw.ellipse((880, -260, 1760, 480), fill=(232, 178, 76, 44))
    draw.ellipse((-260, 240, 420, 900), fill=(65, 174, 190, 34))
    draw.polygon([(0, 470), (1600, 130), (1600, 230), (0, 570)], fill=(255, 255, 255, 10))
    glow = glow.filter(ImageFilter.GaussianBlur(42))
    base = Image.alpha_composite(base, glow)

    draw = ImageDraw.Draw(base)
    draw.rectangle((0, 0, width, 54), fill=(5, 9, 16, 150))
    draw.ellipse((28, 18, 44, 34), fill=(232, 178, 76, 255))
    small_font = None
    for name in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        try:
            small_font = ImageFont.truetype(name, 20)
            break
        except OSError:
            continue
    if small_font is None:
        small_font = ImageFont.load_default()
    draw.text((56, 14), "正在播放 · 网课示例画面", font=small_font, fill=(241, 236, 226, 220))
    draw.text(
        (width - 196, 14),
        "LiveSub 网课模式",
        font=small_font,
        fill=(247, 217, 147, 220),
    )
    return base


def main() -> int:
    app = QApplication(sys.argv[:1])
    overlay = SubtitleOverlay(
        font_size=38,
        opacity=80,
        width_percent=78,
        anchor_x=0.5,
        anchor_y=0.93,
    )
    overlay.set_context_enabled(True)
    raw_path = ROOT / "docs" / "_overlay_raw.png"
    try:
        overlay.set_session_active(True)
        overlay.set_final(
            "记住：时域里的卷积，在频域里会变成乘法。",
            "今天我们从傅里叶变换的物理意义讲起。",
        )
        overlay.show()
        for _ in range(12):
            app.processEvents()
            time.sleep(0.02)
        if not overlay.grab().save(str(raw_path), "PNG"):
            raise RuntimeError("could not save overlay snapshot")
    finally:
        overlay.set_session_active(False)
        overlay.close()
        app.processEvents()

    with Image.open(raw_path).convert("RGBA") as raw:
        alpha = raw.getchannel("A")
        if alpha.getextrema()[0] == 255:
            # Defensive fallback: a compositor may hand back an opaque backdrop.
            raise RuntimeError("overlay snapshot has no transparency")
        background = build_background()
        x = (background.width - raw.width) // 2
        y = background.height - raw.height - 46
        background.alpha_composite(raw, (max(0, x), max(0, y)))
        background.convert("RGB").save(ROOT / "docs" / "overlay_preview.png", "PNG")
    raw_path.unlink(missing_ok=True)
    print(f"wrote {ROOT / 'docs' / 'overlay_preview.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
