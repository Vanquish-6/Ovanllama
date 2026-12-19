"""Local conversation persistence for Ovanllama."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ovanllama.paths import user_root

ROOT = user_root()
DATA_DIR = ROOT / "data"
CONV_DIR = DATA_DIR / "conversations"
EXPORT_DIR = DATA_DIR / "exports"


def ensure_dirs() -> None:
    CONV_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_id(conv_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", conv_id):
        raise ValueError("Invalid conversation id")
    return conv_id


def _path(conv_id: str) -> Path:
    return CONV_DIR / f"{_safe_id(conv_id)}.json"


def _title_from_messages(messages: list[dict[str, Any]], fallback: str = "New conversation") -> str:
    for msg in messages:
        if msg.get("role") == "user" and str(msg.get("content") or "").strip():
            text = " ".join(str(msg["content"]).split())
            return text[:72] + ("…" if len(text) > 72 else "")
    return fallback


def list_conversations() -> list[dict[str, Any]]:
    ensure_dirs()
    items: list[dict[str, Any]] = []
    for path in CONV_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        messages = data.get("messages") or []
        preview = ""
        for msg in reversed(messages):
            content = str(msg.get("content") or "").strip()
            if content:
                preview = " ".join(content.split())[:100]
                break
        items.append(
            {
                "id": data.get("id") or path.stem,
                "title": data.get("title") or _title_from_messages(messages),
                "mode": data.get("mode") or "chat",
                "provider": data.get("provider") or "ollama",
                "model": data.get("model") or "",
                "created_at": data.get("created_at"),
                "updated_at": data.get("updated_at") or data.get("created_at"),
                "message_count": len(messages),
                "preview": preview,
            }
        )
    items.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    return items


def get_conversation(conv_id: str) -> dict[str, Any] | None:
    ensure_dirs()
    path = _path(conv_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_conversation(payload: dict[str, Any]) -> dict[str, Any]:
    ensure_dirs()
    conv_id = payload.get("id") or uuid.uuid4().hex
    conv_id = _safe_id(str(conv_id))
    existing = get_conversation(conv_id)
    now = _now()
    messages = payload.get("messages") or []
    title = (payload.get("title") or "").strip() or _title_from_messages(messages)

    data = {
        "id": conv_id,
        "title": title,
        "mode": payload.get("mode") or "chat",
        "provider": payload.get("provider") or "ollama",
        "model": payload.get("model") or "",
        "created_at": (existing or {}).get("created_at") or payload.get("created_at") or now,
        "updated_at": now,
        "messages": messages,
    }
    _path(conv_id).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return data


def delete_conversation(conv_id: str) -> bool:
    ensure_dirs()
    path = _path(conv_id)
    if not path.exists():
        return False
    path.unlink()
    return True


def export_conversation(conv_id: str) -> dict[str, Any]:
    """Write a markdown export of plans/builds/chat to data/exports/."""
    data = get_conversation(conv_id)
    if not data:
        raise FileNotFoundError(conv_id)

    ensure_dirs()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe_title = re.sub(r"[^\w\-]+", "_", (data.get("title") or "conversation"))[:40].strip("_")
    filename = f"{stamp}_{safe_title or data['id']}.md"
    path = EXPORT_DIR / filename

    lines = [
        f"# {data.get('title') or 'Conversation'}",
        "",
        f"- **ID:** `{data['id']}`",
        f"- **Mode:** {data.get('mode')}",
        f"- **Provider:** {data.get('provider')}",
        f"- **Model:** {data.get('model')}",
        f"- **Updated:** {data.get('updated_at')}",
        "",
        "---",
        "",
    ]

    for msg in data.get("messages") or []:
        role = msg.get("agent_name") or msg.get("role") or "message"
        if msg.get("error"):
            role = f"Error ({role})"
        lines.append(f"## {role}")
        lines.append("")
        lines.append(str(msg.get("content") or "").rstrip())
        lines.append("")

    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return {
        "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "absolute_path": str(path),
        "filename": filename,
    }
