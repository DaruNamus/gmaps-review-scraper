#!/usr/bin/env python3
"""Titik masuk utama.

Jalankan dari folder project:
    python run.py --help
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from gmaps_scraper.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
