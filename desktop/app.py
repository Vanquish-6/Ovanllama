"""Ovanllama desktop window. This is a Windows form, not a browser page."""

from __future__ import annotations

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    root = Path(__file__).resolve().parent.parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

from desktop.native import run  # noqa: E402


def main() -> None:
    run()


if __name__ == "__main__":
    main()
