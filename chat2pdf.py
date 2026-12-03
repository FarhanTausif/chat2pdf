#!/usr/bin/env python3
"""Back-compat launcher. The real app lives in src/chat2pdf/."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from chat2pdf.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
