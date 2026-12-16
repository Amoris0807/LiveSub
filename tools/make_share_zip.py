"""Create the distributable zip with UTF-8 file names (Windows tar.exe mangles CJK names)."""

from __future__ import annotations

import os
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from livesub.config import APP_VERSION


def build_zip(dist_dir: Path, zip_path: Path) -> None:
    if zip_path.exists():
        zip_path.unlink()
    started = time.monotonic()
    files = 0
    total = 0
    with zipfile.ZipFile(
        zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True
    ) as archive:
        for root, _dirs, names in os.walk(dist_dir):
            root_path = Path(root)
            for name in sorted(names):
                source = root_path / name
                arcname = Path("LiveSub") / source.relative_to(dist_dir)
                archive.write(source, arcname.as_posix())
                files += 1
                total += source.stat().st_size
    elapsed = time.monotonic() - started
    print(
        f"zip_ok files={files} source_mb={total / 1048576:.1f} "
        f"zip_mb={zip_path.stat().st_size / 1048576:.1f} seconds={elapsed:.1f}"
    )


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    dist = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "dist" / "LiveSub"
    output = (
        Path(sys.argv[2])
        if len(sys.argv) > 2
        else root / "dist" / f"LiveSub-{APP_VERSION}-win64.zip"
    )
    build_zip(dist, output)
