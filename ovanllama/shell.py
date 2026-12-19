"""Run a command in the open project folder and keep the output."""

from __future__ import annotations

import os
import subprocess
from typing import Any

from ovanllama.workspace import current_root

TIMEOUT_SECONDS = 60
MAX_OUTPUT = 20_000


def run_command(command: str, timeout: int = TIMEOUT_SECONDS) -> dict[str, Any]:
    text = (command or "").strip()
    if not text:
        raise ValueError("Type a command first.")
    folder = current_root()
    if folder is None:
        raise ValueError("Open a folder first.")
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        completed = subprocess.run(  # noqa: S603
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", text],
            cwd=str(folder),
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=flags,
        )
    except subprocess.TimeoutExpired as exc:
        output = _clip((exc.stdout or "") + (exc.stderr or ""))
        return {
            "command": text,
            "code": -1,
            "output": output or f"Stopped after {timeout} seconds.",
            "ok": False,
        }
    except OSError as exc:
        raise ValueError(f"Could not start the command. {exc}") from exc
    output = _clip((completed.stdout or "") + (completed.stderr or ""))
    return {
        "command": text,
        "code": completed.returncode,
        "output": output,
        "ok": completed.returncode == 0,
    }


def _clip(text: str) -> str:
    cleaned = (text or "").replace("\r\n", "\n")
    if len(cleaned) <= MAX_OUTPUT:
        return cleaned
    return cleaned[:MAX_OUTPUT] + "\n…(truncated)"
