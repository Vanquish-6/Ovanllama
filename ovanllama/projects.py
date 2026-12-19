"""Folders the user has opened. Each folder is its own project."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from ovanllama.paths import user_root

LIBRARY_PATH = user_root() / "data" / "projects.json"


def list_projects() -> list[dict[str, Any]]:
    items = []
    for item in _load():
        path = Path(str(item.get("path") or ""))
        if path.is_dir():
            items.append(item)
    items.sort(key=lambda item: str(item.get("opened_at") or ""), reverse=True)
    return items


def remember_project(folder: Path) -> dict[str, Any]:
    folder = folder.resolve()
    items = [item for item in _load() if Path(str(item.get("path") or "")).resolve() != folder]
    record = {
        "id": uuid4().hex,
        "name": folder.name,
        "path": str(folder),
        "opened_at": datetime.now(timezone.utc).isoformat(),
    }
    items.insert(0, record)
    _save(items[:30])
    return record


def _load() -> list[dict[str, Any]]:
    if not LIBRARY_PATH.exists():
        return []
    try:
        data = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    rows = data.get("projects") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get("path")]


def _save(items: list[dict[str, Any]]) -> None:
    LIBRARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    LIBRARY_PATH.write_text(json.dumps({"projects": items}, indent=2) + "\n", encoding="utf-8")
