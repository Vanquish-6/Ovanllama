"""Resolve an agent mode and slot to a model, without choosing GPU layers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ovanllama.models import model_by_id, profile_by_name, profile_runtime
from ovanllama.providers import provider_config, provider_ready

from ovanllama.paths import user_root

MODES_PATH = Path(__file__).resolve().parent / "registry" / "modes.json"
OVERRIDE_PATH = user_root() / "data" / "modes.override.json"


def load_modes() -> dict[str, Any]:
    data = json.loads(MODES_PATH.read_text(encoding="utf-8"))
    overrides = _load_overrides()
    for mode_id, patch in (overrides.get("modes") or {}).items():
        mode = (data.get("modes") or {}).get(mode_id)
        if not mode or not isinstance(patch, dict):
            continue
        slots = dict(mode.get("slots") or {})
        slots.update(patch.get("slots") or {})
        mode["slots"] = slots
    return data


def save_slot(mode_id: str, slot: str, target: str) -> dict[str, Any]:
    if slot not in ("primary", "secondary"):
        raise ValueError("Slot must be primary or secondary.")
    modes = json.loads(MODES_PATH.read_text(encoding="utf-8"))
    if mode_id not in (modes.get("modes") or {}):
        raise ValueError("Unknown mode.")
    if profile_by_name(target) is None and model_by_id(target) is None:
        raise ValueError("Unknown profile or model.")
    overrides = _load_overrides()
    bucket = overrides.setdefault("modes", {}).setdefault(mode_id, {}).setdefault("slots", {})
    bucket[slot] = target
    OVERRIDE_PATH.parent.mkdir(parents=True, exist_ok=True)
    OVERRIDE_PATH.write_text(json.dumps(overrides, indent=2) + "\n", encoding="utf-8")
    return load_modes()


def resolve(
    mode_id: str,
    slot: str = "primary",
    *,
    installed: set[str] | None = None,
) -> dict[str, Any]:
    modes = load_modes()
    mode = (modes.get("modes") or {}).get(mode_id)
    if mode is None:
        return {"ok": False, "error": "Unknown mode.", "mode": mode_id}
    if slot not in ("primary", "secondary"):
        slot = "primary"
    target = (mode.get("slots") or {}).get(slot) or (mode.get("slots") or {}).get("primary")
    chosen = _describe_target(target)
    if installed is not None:
        chosen = _apply_installed(chosen, installed)
    notice = None
    used_slot = slot
    if not chosen["ready"] and installed is not None and slot == "primary":
        triggers = ((mode.get("escalation") or {}).get("triggers") or [])
        if "primary_unavailable" in triggers:
            secondary = _apply_installed(
                _describe_target((mode.get("slots") or {}).get("secondary")),
                installed or set(),
            )
            if secondary["ready"] and not secondary["cloud"]:
                chosen = secondary
                used_slot = "secondary"
                notice = f"{target} isn't available. Using {secondary['label']}."
            elif secondary["cloud"]:
                notice = "The local model isn't downloaded. A cloud model is available on the secondary slot."
    if not chosen["ready"] and installed is not None and not chosen.get("cloud"):
        stand_in = _apply_installed(_describe_target("ovan-daily"), installed)
        if stand_in["ready"]:
            missing = chosen.get("download") or chosen.get("model") or "The assigned model"
            notice = f"{missing} isn't downloaded. Using {stand_in['model']}."
            chosen = stand_in
            chosen["label"] = "Fast Local"
    if notice is None and chosen["cloud"] and slot == "secondary":
        notice = f"This reply uses {chosen['label']} in the cloud."
    return {
        "ok": chosen["ready"] or installed is None,
        "mode": mode_id,
        "mode_label": mode.get("label"),
        "simple_label": mode.get("simple_label"),
        "slot": used_slot,
        "target": target,
        "provider": chosen["provider"],
        "model": chosen["model"],
        "think": chosen["think"],
        "num_ctx": chosen["num_ctx"],
        "temperature": chosen["temperature"],
        "system": chosen["system"],
        "label": chosen["label"],
        "cloud": chosen["cloud"],
        "ready": chosen["ready"] if installed is not None else True,
        "reason": chosen["reason"],
        "notice": notice,
        "download": chosen["download"],
    }


def _describe_target(target: str | None) -> dict[str, Any]:
    if not target:
        return _missing("No model is assigned to this slot.")
    profile = profile_by_name(target)
    if profile:
        runtime = profile_runtime(target) or {}
        tag = runtime.get("base_tag") or ""
        return {
            "provider": "ollama",
            "model": tag,
            "think": runtime.get("think"),
            "num_ctx": (runtime.get("options") or {}).get("num_ctx"),
            "temperature": (runtime.get("options") or {}).get("temperature"),
            "system": runtime.get("system"),
            "label": target,
            "cloud": False,
            "ready": True,
            "reason": None,
            "download": tag,
            "installed_name": tag,
        }
    entry = model_by_id(target)
    if entry is None:
        return _missing(f"{target} isn't in the registry.")
    if entry.get("status") == "not_found":
        missing = _missing(entry.get("note") or "That model name doesn't exist.")
        missing["download"] = entry.get("replacement")
        return missing
    provider = entry.get("provider") or "ollama"
    cloud = provider != "ollama"
    ready = True
    reason = None
    if cloud and not provider_ready(provider):
        config = provider_config(provider) or {}
        ready = False
        reason = f"Add a {config.get('label') or provider} key in Settings."
    return {
        "provider": provider,
        "model": entry.get("tag") or "",
        "think": None,
        "num_ctx": None,
        "temperature": None,
        "system": None,
        "label": entry.get("simple_name") or entry.get("name") or target,
        "cloud": cloud,
        "ready": ready,
        "reason": reason,
        "download": None if cloud else entry.get("tag"),
        "installed_name": entry.get("tag") or "",
    }


def _apply_installed(chosen: dict[str, Any], installed: set[str]) -> dict[str, Any]:
    if chosen.get("cloud") or chosen.get("provider") != "ollama":
        return chosen
    names = {_bare(name) for name in installed}
    tag = _bare(str(chosen.get("installed_name") or chosen.get("model") or ""))
    if tag and tag in names:
        chosen["ready"] = True
        chosen["reason"] = None
        return chosen
    chosen["ready"] = False
    chosen["reason"] = "This model isn't downloaded yet."
    return chosen


def _missing(reason: str) -> dict[str, Any]:
    return {
        "provider": "ollama",
        "model": "",
        "think": None,
        "num_ctx": None,
        "temperature": None,
        "system": None,
        "label": "Unavailable",
        "cloud": False,
        "ready": False,
        "reason": reason,
        "download": None,
        "installed_name": "",
    }


def _load_overrides() -> dict[str, Any]:
    if not OVERRIDE_PATH.exists():
        return {}
    try:
        data = json.loads(OVERRIDE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _bare(value: str) -> str:
    text = value.strip()
    if text.endswith(":latest"):
        return text[: -len(":latest")]
    return text
