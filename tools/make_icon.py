"""Generate the application icon assets from the single brand drawing."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image
from PySide6.QtWidgets import QApplication

from livesub.widgets import brand_pixmap


def main() -> int:
    app = QApplication(sys.argv[:1])
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    png_path = assets / "livesub.png"
    ico_path = assets / "livesub.ico"
    if not brand_pixmap(256).save(str(png_path), "PNG"):
        raise RuntimeError("could not write PNG icon")
    with Image.open(png_path) as image:
        image.save(
            ico_path,
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    print(f"wrote {png_path} ({png_path.stat().st_size} bytes)")
    print(f"wrote {ico_path} ({ico_path.stat().st_size} bytes)")
    # Keep the QApplication alive until after the last painted pixmap is saved.
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
