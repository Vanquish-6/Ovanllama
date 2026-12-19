"""Named agent routines stored inside the project folder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

MODES = {"ask_re_lookup", "code_server_repo", "architect_debug"}


def list_routines(root: Path | None) -> list[dict[str, str]]:
    return _read(root)


def save_routine(root: Path, name: str, prompt: str, mode: str, bot_id: str = "") -> dict[str, str]:
    title = " ".join(name.split()).strip()[:80]
    text = prompt.strip()
    if not title:
        raise ValueError("Name the routine.")
    if not text:
        raise ValueError("Write what the routine should do.")
    if mode not in MODES:
        mode = "ask_re_lookup"
    rows = _read(root)
    record = {
        "id": uuid4().hex,
        "name": title,
        "prompt": text[:4000],
        "mode": mode,
        "bot_id": bot_id.strip(),
    }
    rows.append(record)
    _write(root, rows)
    return record


def delete_routine(root: Path, routine_id: str) -> None:
    rows = [row for row in _read(root) if row.get("id") != routine_id]
    _write(root, rows)


def _file(root: Path | None) -> Path | None:
    if root is None or not root.is_dir():
        return None
    return root / ".ovanllama" / "routines.json"


def _read(root: Path | None) -> list[dict[str, str]]:
    path = _file(root)
    if path is None or not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = data.get("routines") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []
    clean = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id") or not row.get("prompt"):
            continue
        mode = row.get("mode") if row.get("mode") in MODES else "ask_re_lookup"
        clean.append(
            {
                "id": str(row["id"]),
                "name": str(row.get("name") or "Routine"),
                "prompt": str(row["prompt"]),
                "mode": str(mode),
                "bot_id": str(row.get("bot_id") or ""),
            }
        )
    return clean


def _write(root: Path, rows: list[dict[str, Any]]) -> None:
    path = _file(root)
    if path is None:
        raise ValueError("Open a folder first.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"routines": rows}, indent=2) + "\n", encoding="utf-8")
