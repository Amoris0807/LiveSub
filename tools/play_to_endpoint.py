"""Play a 16-bit WAV directly to a named Windows render endpoint (dev helper)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.probe_iso_e2e import play_wav_to_device


if __name__ == "__main__":
    play_wav_to_device(Path(sys.argv[1]), sys.argv[2])
