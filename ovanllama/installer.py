"""Download and launch the official Windows Ollama installer."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, AsyncIterator

import httpx

from ovanllama.paths import user_root
from ovanllama.runtime import port_open

INSTALLER_URL = "https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe"
INSTALLER_PATH = user_root() / "data" / "installers" / "OllamaSetup.exe"
# The current setup executable is about 2 GB. Anything smaller is a partial download.
MIN_INSTALLER_BYTES = 1_000_000_000


def ollama_executable() -> Path | None:
    found = shutil.which("ollama")
    if found:
        path = Path(found)
        if path.is_file():
            return path
    for path in _candidate_paths():
        if path.is_file():
            return path
    return None


async def install_events() -> AsyncIterator[dict[str, Any]]:
    """Yield progress for a download, then open the official installer for approval."""
    existing = ollama_executable()
    if existing is not None:
        yield {"step": "install", "status": "already-installed", "path": str(existing)}
        return
    if os.name != "nt":
        yield {
            "step": "install",
            "status": "error",
            "error": "Installing Ollama from the app is available on Windows.",
        }
        return

    if not _installer_ready():
        async for event in _download():
            yield event
            if event.get("status") == "error":
                return
    else:
        yield {"step": "install", "status": "downloaded", "path": str(INSTALLER_PATH)}

    yield {
        "step": "install",
        "status": "launching",
        "message": "Approve the Ollama installer window.",
    }
    try:
        subprocess.Popen([str(INSTALLER_PATH)])  # noqa: S603
    except OSError as exc:
        yield {"step": "install", "status": "error", "error": f"Could not open the installer: {exc}"}
        return

    yield {
        "step": "install",
        "status": "waiting",
        "message": "Waiting for the Ollama installer to finish.",
    }
    for _ in range(450):
        await asyncio.sleep(2)
        installed = ollama_executable()
        if installed is None:
            continue
        if await port_open("http://127.0.0.1:11434"):
            yield {"step": "install", "status": "ready", "path": str(installed)}
            return
    installed = ollama_executable()
    if installed is not None:
        yield {"step": "install", "status": "ready", "path": str(installed)}
        return
    yield {
        "step": "install",
        "status": "error",
        "error": "The installer did not finish. Run Ollama Setup, then try again.",
    }


def ensure_ollama(progress=None) -> dict[str, Any]:
    """Install Ollama if needed, opening the official installer for approval."""

    def report(event: dict[str, Any]) -> None:
        if progress is not None:
            progress(event)

    existing = ollama_executable()
    if existing is not None:
        event = {"step": "install", "status": "already-installed", "path": str(existing)}
        report(event)
        return event
    if os.name != "nt":
        event = {
            "step": "install",
            "status": "error",
            "error": "Installing Ollama from the app is available on Windows.",
        }
        report(event)
        return event

    if not _installer_ready():
        error = _download_sync(progress)
        if error:
            event = {"step": "install", "status": "error", "error": error}
            report(event)
            return event
    else:
        report({"step": "install", "status": "downloaded", "path": str(INSTALLER_PATH)})

    report(
        {
            "step": "install",
            "status": "launching",
            "message": "Approve the Ollama installer window.",
        }
    )
    try:
        subprocess.Popen([str(INSTALLER_PATH)])  # noqa: S603
    except OSError as exc:
        event = {"step": "install", "status": "error", "error": f"Could not open the installer: {exc}"}
        report(event)
        return event

    report(
        {
            "step": "install",
            "status": "waiting",
            "message": "Waiting for the Ollama installer to finish.",
        }
    )
    import time

    for _ in range(450):
        time.sleep(2)
        installed = ollama_executable()
        if installed is None:
            continue
        event = {"step": "install", "status": "ready", "path": str(installed)}
        report(event)
        return event
    event = {
        "step": "install",
        "status": "error",
        "error": "The installer did not finish. Approve Ollama Setup, then try again.",
    }
    report(event)
    return event


def _download_sync(progress=None) -> str:
    INSTALLER_PATH.parent.mkdir(parents=True, exist_ok=True)
    partial = INSTALLER_PATH.with_suffix(".exe.part")
    if progress is not None:
        progress({"step": "install", "status": "downloading", "url": INSTALLER_URL})
    try:
        with httpx.Client(timeout=None, follow_redirects=True) as client:
            with client.stream(
                "GET",
                INSTALLER_URL,
                headers={"User-Agent": "Ovanllama", "Accept": "application/octet-stream"},
            ) as response:
                if response.status_code >= 400:
                    return f"Could not download Ollama ({response.status_code})."
                total = int(response.headers.get("content-length") or 0)
                done = 0
                with partial.open("wb") as handle:
                    for chunk in response.iter_bytes(256 * 1024):
                        handle.write(chunk)
                        done += len(chunk)
                        if progress is not None and total and done % (8 * 1024 * 1024) < len(chunk):
                            progress(
                                {
                                    "step": "install",
                                    "status": "downloading",
                                    "completed": done,
                                    "total": total,
                                }
                            )
        partial.replace(INSTALLER_PATH)
    except Exception as exc:  # noqa: BLE001
        partial.unlink(missing_ok=True)
        return f"Could not download Ollama: {exc}"
    if not _installer_ready():
        return "The Ollama installer download was incomplete."
    if progress is not None:
        progress({"step": "install", "status": "downloaded", "path": str(INSTALLER_PATH)})
    return ""


def _candidate_paths() -> list[Path]:
    paths: list[Path] = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        paths.append(Path(local) / "Programs" / "Ollama" / "ollama.exe")
    paths.append(Path(r"C:\Program Files\Ollama\ollama.exe"))
    return paths


def _installer_ready() -> bool:
    try:
        return INSTALLER_PATH.is_file() and INSTALLER_PATH.stat().st_size >= MIN_INSTALLER_BYTES
    except OSError:
        return False


async def _download() -> AsyncIterator[dict[str, Any]]:
    INSTALLER_PATH.parent.mkdir(parents=True, exist_ok=True)
    partial = INSTALLER_PATH.with_suffix(".exe.part")
    yield {"step": "install", "status": "downloading", "url": INSTALLER_URL}
    try:
        async with httpx.AsyncClient(timeout=None, follow_redirects=True) as client:
            async with client.stream(
                "GET",
                INSTALLER_URL,
                headers={"User-Agent": "Ovanllama", "Accept": "application/octet-stream"},
            ) as response:
                if response.status_code >= 400:
                    yield {
                        "step": "install",
                        "status": "error",
                        "error": f"Could not download Ollama ({response.status_code}).",
                    }
                    return
                total = int(response.headers.get("content-length") or 0)
                done = 0
                with partial.open("wb") as handle:
                    async for chunk in response.aiter_bytes(256 * 1024):
                        handle.write(chunk)
                        done += len(chunk)
                        if total and done % (8 * 1024 * 1024) < len(chunk):
                            yield {
                                "step": "install",
                                "status": "downloading",
                                "completed": done,
                                "total": total,
                            }
        partial.replace(INSTALLER_PATH)
    except Exception as exc:  # noqa: BLE001
        partial.unlink(missing_ok=True)
        yield {"step": "install", "status": "error", "error": f"Could not download Ollama: {exc}"}
        return
    yield {"step": "install", "status": "downloaded", "path": str(INSTALLER_PATH)}
