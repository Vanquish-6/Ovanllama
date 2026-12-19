"""Read and write the local .env file without printing secrets."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from ovanllama.paths import bundle_root, user_root

ROOT = user_root()
ENV_PATH = ROOT / ".env"


def read_env_file() -> dict[str, str]:
    values: dict[str, str] = {}
    if not ENV_PATH.exists():
        return values
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def write_env_file(updates: dict[str, str]) -> None:
    existing_lines: list[str] = []
    if ENV_PATH.exists():
        existing_lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
    else:
        example = bundle_root() / ".env.example"
        if example.exists():
            existing_lines = example.read_text(encoding="utf-8").splitlines()

    seen: set[str] = set()
    out: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                out.append(f"{key}={updates[key]}")
                seen.add(key)
                continue
        out.append(line)

    for key, value in updates.items():
        if key not in seen:
            out.append(f"{key}={value}")

    ENV_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")
    load_dotenv(ENV_PATH, override=True)


def mask(key: str | None) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "••••••••"
    return f"{key[:4]}…{key[-4:]}"


def env_value(name: str, default: str = "") -> str:
    return read_env_file().get(name) or os.getenv(name) or default


def ollama_base_url() -> str:
    return env_value("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
