"""Package files stay with the app. Settings and downloads stay with the user."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def user_root() -> Path:
    if getattr(sys, "frozen", False):
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Ovanllama"
        root.mkdir(parents=True, exist_ok=True)
        return root
    return bundle_root()
