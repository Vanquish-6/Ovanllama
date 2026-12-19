"""Dedicated bots. They belong to the app, not to one project folder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from ovanllama.paths import user_root

LIBRARY_PATH = user_root() / "data" / "bots.json"
MODES = {"ask_re_lookup", "code_server_repo", "architect_debug"}


def list_bots() -> list[dict[str, Any]]:
    return _read()


def find_bot(bot_id: str) -> dict[str, Any] | None:
    for bot in _read():
        if bot["id"] == bot_id:
            return bot
    return None


def save_bot(name: str, instructions: str, mode: str) -> dict[str, Any]:
    title = " ".join(name.split()).strip()[:40]
    text = instructions.strip()
    if not title:
        raise ValueError("Name the bot.")
    if not text:
        raise ValueError("Write what this bot is for.")
    rows = _read()
    record = {
        "id": uuid4().hex,
        "name": title,
        "instructions": text[:4000],
        "mode": mode if mode in MODES else "ask_re_lookup",
        "routines": [],
    }
    rows.append(record)
    _write(rows)
    return record


def delete_bot(bot_id: str) -> None:
    _write([bot for bot in _read() if bot["id"] != bot_id])


def save_routine(bot_id: str, name: str, prompt: str, mode: str) -> dict[str, str]:
    title = " ".join(name.split()).strip()[:80]
    text = prompt.strip()
    if not title:
        raise ValueError("Name the routine.")
    if not text:
        raise ValueError("Write what the routine should do.")
    rows = _read()
    bot = next((item for item in rows if item["id"] == bot_id), None)
    if bot is None:
        raise ValueError("That bot is not on this app.")
    record = {
        "id": uuid4().hex,
        "name": title,
        "prompt": text[:4000],
        "mode": mode if mode in MODES else bot["mode"],
    }
    bot["routines"].append(record)
    _write(rows)
    return record


def delete_routine(bot_id: str, routine_id: str) -> None:
    rows = _read()
    for bot in rows:
        if bot["id"] == bot_id:
            bot["routines"] = [item for item in bot["routines"] if item["id"] != routine_id]
    _write(rows)


def _read() -> list[dict[str, Any]]:
    if not LIBRARY_PATH.exists():
        return []
    try:
        data = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = data.get("bots") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []
    clean = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id") or not row.get("name"):
            continue
        mode = row.get("mode") if row.get("mode") in MODES else "ask_re_lookup"
        routines = []
        for routine in row.get("routines") or []:
            if not isinstance(routine, dict) or not routine.get("id") or not routine.get("prompt"):
                continue
            routines.append(
                {
                    "id": str(routine["id"]),
                    "name": str(routine.get("name") or "Routine"),
                    "prompt": str(routine["prompt"]),
                    "mode": routine.get("mode") if routine.get("mode") in MODES else mode,
                }
            )
        clean.append(
            {
                "id": str(row["id"]),
                "name": str(row["name"]),
                "instructions": str(row.get("instructions") or ""),
                "mode": str(mode),
                "routines": routines,
            }
        )
    return clean


def _write(rows: list[dict[str, Any]]) -> None:
    LIBRARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    LIBRARY_PATH.write_text(json.dumps({"bots": rows}, indent=2) + "\n", encoding="utf-8")
