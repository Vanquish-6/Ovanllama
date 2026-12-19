"""MCP servers declared by a project folder. A different folder has a different set."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SOURCES = (
    Path(".mcp.json"),
    Path(".cursor") / "mcp.json",
    Path("mcp.json"),
)


def project_servers(root: Path | None) -> list[dict[str, str]]:
    if root is None or not root.is_dir():
        return []
    found: dict[str, dict[str, str]] = {}
    for relative in SOURCES:
        path = root / relative
        if not path.is_file():
            continue
        for server in _read(path, relative.as_posix()):
            found[server["name"]] = server
    return list(found.values())


def _read(path: Path, source: str) -> list[dict[str, str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return []
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        return []
    rows = []
    for name, spec in servers.items():
        if not isinstance(spec, dict):
            continue
        transport = str(spec.get("type") or ("http" if spec.get("url") else "stdio"))
        target = str(spec.get("url") or spec.get("command") or "")
        rows.append(
            {
                "name": str(name),
                "transport": transport,
                "target": target,
                "source": source,
            }
        )
    return rows
