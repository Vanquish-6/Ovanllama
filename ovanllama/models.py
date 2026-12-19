"""Registry loader, fit ratings, and profile Modelfiles.

Profiles reference model ids. Think is stored here and sent per request;
it is not a Modelfile parameter.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

REGISTRY_DIR = Path(__file__).resolve().parent / "registry"
MODELS_PATH = REGISTRY_DIR / "models.json"
LABELS_PATH = REGISTRY_DIR / "labels.json"

GREEN = "fits_gpu"
YELLOW = "fits_ram"
RED = "too_large"
CLOUD = "cloud"
BLOCKED = "unavailable"


@lru_cache(maxsize=1)
def load_registry() -> dict[str, Any]:
    return json.loads(MODELS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_labels() -> dict[str, Any]:
    return json.loads(LABELS_PATH.read_text(encoding="utf-8"))


def registry_models() -> list[dict[str, Any]]:
    return list(load_registry().get("models") or [])


def registry_profiles() -> list[dict[str, Any]]:
    return list(load_registry().get("profiles") or [])


def hardware_tiers() -> dict[str, dict[str, Any]]:
    return dict(load_registry().get("hardware_tiers") or {})


def tracks() -> dict[str, dict[str, Any]]:
    return dict(load_registry().get("tracks") or {})


def model_by_id(model_id: str) -> dict[str, Any] | None:
    for model in registry_models():
        if model.get("id") == model_id:
            return model
    return None


def model_by_tag(tag: str) -> dict[str, Any] | None:
    wanted = _bare_tag(tag)
    for model in registry_models():
        if _bare_tag(str(model.get("tag") or "")) == wanted:
            return model
    return None


def profile_by_name(name: str) -> dict[str, Any] | None:
    wanted = _bare_tag(name)
    for profile in registry_profiles():
        if _bare_tag(profile.get("name") or "") == wanted:
            return profile
    return None


def curated_models() -> list[dict[str, Any]]:
    """Sidebar picker rows. Ids stay as Ollama tags so pull buttons keep working."""
    rows: list[dict[str, Any]] = []
    for model in registry_models():
        if not model.get("picker"):
            continue
        if model.get("status") == "not_found":
            continue
        rows.append(
            {
                "id": model.get("tag"),
                "name": model.get("name") or model.get("tag"),
                "desc": model.get("desc") or "",
                "size": model.get("size") or _size_label(model.get("size_gb")),
                "tier": model.get("tier") or "balanced",
                "coding": bool(model.get("coding")),
            }
        )
    return rows


def rate_fit(
    size_gb: float | None,
    ram_gb: float | None,
    vram_gb: float | None,
) -> str:
    """Green when the weights fit on the GPU, yellow when they fit in RAM, red otherwise."""
    if size_gb is None:
        return "unknown"
    gpu_budget = (vram_gb or 0) * 0.90
    ram_budget = (ram_gb or 0) * 0.85
    if vram_gb and vram_gb >= 4 and size_gb <= gpu_budget:
        return GREEN
    if (not vram_gb or vram_gb < 2) and size_gb <= 4:
        return GREEN
    if ram_gb and size_gb <= ram_budget:
        return YELLOW
    return RED


def fit_detail(model: dict[str, Any], hardware: dict[str, Any]) -> dict[str, Any]:
    provider = model.get("provider")
    status = model.get("status")
    if status == "not_found":
        rating = BLOCKED
        summary = "That model name doesn't exist."
    elif provider and provider != "ollama":
        rating = CLOUD
        summary = "Cloud model. Nothing is downloaded."
    else:
        memory_gb = model.get("resident_gb", model.get("size_gb"))
        rating = rate_fit(memory_gb, hardware.get("ram_gb"), hardware.get("vram_gb"))
        summary = {
            GREEN: "Runs fully on GPU" if hardware.get("vram_gb") else "Runs well on this PC",
            YELLOW: "Runs, partly in RAM",
            RED: "Too big for this PC",
            "unknown": "Size unknown",
        }.get(rating, rating)
        if model.get("resident_gb") and rating == YELLOW:
            summary = f"About {model['resident_gb']} GB in RAM. The rest stays on disk."
    labels = load_labels()
    simple = (labels.get("models") or {}).get(model.get("id")) or model.get("simple_name")
    return {
        "id": model.get("id"),
        "tag": model.get("tag"),
        "name": model.get("name") or model.get("tag"),
        "simple_name": simple or model.get("name") or model.get("tag"),
        "provider": provider,
        "size_gb": model.get("size_gb"),
        "resident_gb": model.get("resident_gb"),
        "size": model.get("size"),
        "status": status,
        "roles": model.get("roles") or [],
        "note": model.get("note"),
        "replacement": model.get("replacement"),
        "replacement_id": model.get("replacement_id"),
        "show_on_card": bool(model.get("show_on_card")),
        "rating": rating,
        "summary": summary,
        "selectable": status != "not_found" and rating != RED,
    }


def capability_cards(hardware: dict[str, Any]) -> list[dict[str, Any]]:
    cards = [
        fit_detail(model, hardware)
        for model in registry_models()
        if model.get("show_on_card")
    ]
    order = {GREEN: 0, YELLOW: 1, RED: 2, CLOUD: 3, BLOCKED: 4, "unknown": 5}
    cards.sort(key=lambda card: (order.get(card["rating"], 9), card.get("size_gb") or 0))
    return cards


def pull_decision(tag: str, hardware: dict[str, Any], *, force: bool = False) -> dict[str, Any] | None:
    """Return an error payload when a pull must be refused."""
    model = model_by_tag(tag) or model_by_id(tag)
    if model is None:
        return None
    if model.get("provider") not in (None, "ollama"):
        return {
            "error": "That entry is a cloud model. Add an API key instead of downloading it.",
            "model_id": model.get("id"),
        }
    if model.get("status") == "not_found":
        replacement = model.get("replacement")
        return {
            "error": "That model name doesn't exist.",
            "replacement": replacement,
            "replacement_id": model.get("replacement_id"),
            "note": model.get("note"),
            "model_id": model.get("id"),
        }
    detail = fit_detail(model, hardware)
    if detail["rating"] == RED and not force:
        return {
            "error": "This model is too big for this PC.",
            "rating": RED,
            "size_gb": model.get("size_gb"),
            "note": model.get("note"),
            "model_id": model.get("id"),
        }
    return None


def render_modelfile(profile: dict[str, Any], base_tag: str) -> str:
    lines = [f"FROM {base_tag}"]
    # num_gpu is omitted on purpose. Ollama 0.40 places experts in RAM when it is unset.
    for key in ("num_ctx", "temperature"):
        if profile.get(key) is not None:
            lines.append(f"PARAMETER {key} {profile[key]}")
    system = (profile.get("system") or "").strip()
    if system:
        escaped = system.replace('"""', '\\"\\"\\"')
        lines.append(f'SYSTEM """{escaped}"""')
    lines.append("# think is not a Modelfile parameter. The app sends it on each request.")
    return "\n".join(lines) + "\n"


def profile_runtime(name: str, tuning: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Options and think value to send with a chat request for a created profile."""
    profile = profile_by_name(name)
    if profile is None:
        return None
    tuned = ((tuning or {}).get("profiles") or {}).get(profile["name"]) or {}
    num_ctx = tuned.get("num_ctx", profile.get("num_ctx"))
    options: dict[str, Any] = {}
    if profile.get("temperature") is not None:
        options["temperature"] = profile["temperature"]
    if num_ctx is not None:
        options["num_ctx"] = num_ctx
    base = model_by_id(profile.get("base") or "")
    return {
        "name": profile["name"],
        "base": profile.get("base"),
        "base_tag": (base or {}).get("tag"),
        "size_gb": (base or {}).get("size_gb"),
        "think": profile.get("think"),
        "system": profile.get("system"),
        "options": options,
        "full_gpu": profile.get("num_gpu") == 99,
    }


def create_payload(profile: dict[str, Any], base_tag: str, num_gpu: int | None = None) -> dict[str, Any]:
    del num_gpu  # Kept so older callers still import. Ollama places experts itself.
    parameters: dict[str, Any] = {}
    for key in ("num_ctx", "temperature"):
        if profile.get(key) is not None:
            parameters[key] = profile[key]
    payload: dict[str, Any] = {
        "model": profile["name"],
        "from": base_tag,
        "parameters": parameters,
        "stream": True,
    }
    if profile.get("system"):
        payload["system"] = profile["system"]
    return payload


def _bare_tag(value: str) -> str:
    text = value.strip()
    if text.endswith(":latest"):
        return text[: -len(":latest")]
    return text


def _size_label(size_gb: Any) -> str:
    if size_gb is None:
        return ""
    return f"~{size_gb} GB"
