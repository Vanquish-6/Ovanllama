"""Simple/Pro preference and onboarding state. Stored only on this machine."""

from __future__ import annotations

import json
from typing import Any

from ovanllama.paths import user_root

PREFS_PATH = user_root() / "data" / "preferences.json"

DEFAULTS: dict[str, Any] = {
    "experience_tier": "simple",
    "onboarding_completed": False,
    "track": None,
    "workspace_path": None,
}


def load_preferences() -> dict[str, Any]:
    data = dict(DEFAULTS)
    if PREFS_PATH.exists():
        try:
            stored = json.loads(PREFS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            stored = {}
        if isinstance(stored, dict):
            data.update(stored)
    if data.get("experience_tier") not in ("simple", "pro"):
        data["experience_tier"] = "simple"
    return data


def save_preferences(updates: dict[str, Any]) -> dict[str, Any]:
    current = load_preferences()
    allowed = {"experience_tier", "onboarding_completed", "track", "workspace_path"}
    for key, value in updates.items():
        if key not in allowed:
            continue
        current[key] = value
    if current.get("experience_tier") not in ("simple", "pro"):
        current["experience_tier"] = "simple"
    if current.get("track") not in (None, "learn", "coding_pro", "reverse_engineering"):
        current["track"] = None
    current["onboarding_completed"] = bool(current.get("onboarding_completed"))
    PREFS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PREFS_PATH.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    return current
