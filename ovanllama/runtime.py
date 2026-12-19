"""Managed Ollama process. Never stops an Ollama the user started themselves."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from typing import Any

import httpx

from ovanllama.envfile import ollama_base_url, write_env_file
from ovanllama.hardware import probe_hardware
from ovanllama.models import hardware_tiers

from ovanllama.paths import user_root

DATA = user_root() / "data"
STATE_PATH = DATA / "runtime.json"
TUNING_PATH = DATA / "tuning.json"
LOG_PATH = DATA / "logs" / "ollama.log"
MANAGED_HOST = "127.0.0.1:11435"
MANAGED_URL = f"http://{MANAGED_HOST}"
TRAY_URL = "http://127.0.0.1:11434"


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"mode": "off"}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"mode": "off"}
    return data if isinstance(data, dict) else {"mode": "off"}


def save_state(state: dict[str, Any]) -> dict[str, Any]:
    DATA.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return state


def load_tuning() -> dict[str, Any]:
    if not TUNING_PATH.exists():
        return {"profiles": {}}
    try:
        data = json.loads(TUNING_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"profiles": {}}
    if not isinstance(data, dict):
        return {"profiles": {}}
    data.setdefault("profiles", {})
    return data


def save_tuning(tuning: dict[str, Any]) -> dict[str, Any]:
    DATA.mkdir(parents=True, exist_ok=True)
    TUNING_PATH.write_text(json.dumps(tuning, indent=2) + "\n", encoding="utf-8")
    return tuning


def remember_tuning(profile: str, **fields: Any) -> None:
    tuning = load_tuning()
    profiles = tuning.setdefault("profiles", {})
    current = dict(profiles.get(profile) or {})
    for key, value in fields.items():
        if value is not None:
            current[key] = value
    current["measured_at"] = _now()
    profiles[profile] = current
    save_tuning(tuning)


def record_gpu_layers(profile: str, num_gpu: int) -> None:
    remember_tuning(profile, num_gpu=num_gpu)


def managed_environment(tier: dict[str, Any] | None) -> dict[str, str]:
    env = dict(os.environ)
    for key, value in (tier or {}).get("runtime_env", {}).items():
        env[key] = str(value)
    env["OLLAMA_HOST"] = MANAGED_HOST
    env.setdefault("OLLAMA_NUM_PARALLEL", "1")
    env.setdefault("OLLAMA_KEEP_ALIVE", "10m")
    return env


def intended_settings() -> dict[str, str]:
    tiers = hardware_tiers()
    hardware = probe_hardware(tiers)
    tier = hardware.get("tier") or {}
    env = managed_environment(tier)
    keys = (
        "OLLAMA_FLASH_ATTENTION",
        "OLLAMA_KV_CACHE_TYPE",
        "OLLAMA_MAX_LOADED_MODELS",
        "OLLAMA_NUM_PARALLEL",
        "OLLAMA_KEEP_ALIVE",
        "OLLAMA_HOST",
    )
    return {key: env[key] for key in keys if key in env}


async def port_open(base_url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(f"{base_url.rstrip('/')}/api/tags")
            return response.status_code < 500
    except Exception:  # noqa: BLE001
        return False


def _pid_is_ollama(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        completed = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "ollama" in completed.stdout.lower()


def stop_managed() -> dict[str, Any]:
    state = load_state()
    pid = int(state.get("pid") or 0)
    stopped = False
    if pid and _pid_is_ollama(pid):
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        stopped = True
    state["pid"] = None
    state["stopped_at"] = _now()
    save_state(state)
    return {"stopped": stopped, "pid": pid or None}


def start_managed() -> dict[str, Any]:
    """Start ollama serve on 11435. Leaves a tray app on 11434 alone."""
    state = load_state()
    pid = int(state.get("pid") or 0)
    if pid and _pid_is_ollama(pid):
        return {"started": False, "already_running": True, "pid": pid, "host": MANAGED_URL}

    tiers = hardware_tiers()
    hardware = probe_hardware(tiers)
    env = managed_environment(hardware.get("tier"))
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log = LOG_PATH.open("a", encoding="utf-8")
    log.write(f"\n# starting managed ollama {_now()}\n")
    from ovanllama.installer import ollama_executable

    executable = ollama_executable()
    command = [str(executable), "serve"] if executable else ["ollama", "serve"]
    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        process = subprocess.Popen(  # noqa: S603
            command,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=creation,
        )
    except FileNotFoundError:
        log.close()
        return {
            "started": False,
            "error": "Ollama isn't installed. Choose Install Ollama in the app.",
        }
    state.update(
        {
            "mode": "managed",
            "pid": process.pid,
            "host": MANAGED_URL,
            "started_at": _now(),
            "tier_id": hardware.get("tier_id"),
        }
    )
    save_state(state)
    write_env_file({"OLLAMA_HOST": MANAGED_URL})
    return {"started": True, "pid": process.pid, "host": MANAGED_URL, "tier_id": hardware.get("tier_id")}


def persist_user_env() -> dict[str, Any]:
    """Save runtime variables for the installed Ollama. Does not restart it."""
    settings = intended_settings()
    persisted = {key: value for key, value in settings.items() if key != "OLLAMA_HOST"}
    if os.name != "nt":
        return {
            "applied": False,
            "restart_pending": False,
            "error": "Persisting Ollama settings is implemented for Windows user variables.",
            "settings": persisted,
        }
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
            for name, value in persisted.items():
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
    except OSError as exc:
        return {"applied": False, "error": f"Could not save user variables: {exc}"}
    save_state({"mode": "persist", "restart_pending": True, "settings": persisted, "applied_at": _now()})
    return {
        "applied": True,
        "restart_pending": True,
        "settings": persisted,
        "message": "Saved for your user account. Restart the Ollama tray app before they take effect.",
    }


async def runtime_status() -> dict[str, Any]:
    state = load_state()
    tray = await port_open(TRAY_URL)
    managed_port = await port_open(MANAGED_URL)
    pid = int(state.get("pid") or 0)
    ours = bool(pid and _pid_is_ollama(pid))
    version = None
    active = ollama_base_url()
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(f"{active}/api/version")
            if response.status_code < 400:
                version = (response.json() or {}).get("version")
    except Exception:  # noqa: BLE001
        version = None
    return {
        "mode": state.get("mode") or "off",
        "active_host": active,
        "managed_host": MANAGED_URL,
        "tray_online": tray,
        "managed_online": managed_port,
        "managed_pid": pid if ours else None,
        "restart_pending": bool(state.get("restart_pending")),
        "intended": intended_settings(),
        "ollama_version": version,
        "installed": _ollama_installed(),
        "log": str(LOG_PATH),
    }


def _ollama_installed() -> bool:
    from ovanllama.installer import ollama_executable

    return ollama_executable() is not None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
