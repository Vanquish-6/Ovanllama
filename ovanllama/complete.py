"""Local fill-in-the-middle autocomplete on the small coder model."""

from __future__ import annotations

from typing import Any

import httpx

from ovanllama.envfile import ollama_base_url

FIM_MODELS = ("qwen2.5-coder:1.5b-base", "qwen2.5-coder:0.5b-base", "ovan-fim")
PREFIX_CHARS = 1800
SUFFIX_CHARS = 800
MAX_TOKENS = 48


def installed_fim_model() -> str:
    try:
        with httpx.Client(timeout=3) as client:
            response = client.get(f"{ollama_base_url()}/api/tags")
            response.raise_for_status()
            names = {str(item.get("name") or "") for item in (response.json().get("models") or [])}
    except Exception:
        return ""
    for model in FIM_MODELS:
        if model in names or f"{model}:latest" in names:
            return model
    return ""


def complete(prefix: str, suffix: str, model: str = "") -> dict[str, Any]:
    chosen = model or installed_fim_model()
    if not chosen:
        return {"ok": False, "text": "", "error": "Download the autocomplete model first."}
    head = (prefix or "")[-PREFIX_CHARS:]
    tail = (suffix or "")[:SUFFIX_CHARS]
    try:
        with httpx.Client(timeout=20) as client:
            response = client.post(
                f"{ollama_base_url()}/api/generate",
                json={
                    "model": chosen,
                    "prompt": head,
                    "suffix": tail,
                    "stream": False,
                    "keep_alive": "10m",
                    "options": {
                        "temperature": 0.1,
                        "num_predict": MAX_TOKENS,
                        "stop": ["\n\n", "<|endoftext|>", "<|fim_pad|>", "<|file_sep|>"],
                    },
                },
            )
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "text": "", "error": str(exc)}
    if payload.get("error"):
        return {"ok": False, "text": "", "error": str(payload["error"])}
    text = _clean(str(payload.get("response") or ""), head, tail)
    return {"ok": bool(text), "text": text, "model": chosen, "error": ""}


def explain(suggestion: str) -> str:
    piece = " ".join((suggestion or "").split())
    if not piece:
        return ""
    if len(piece) > 80:
        piece = piece[:77] + "…"
    return f"Suggestion: {piece}    Tab keeps it. Esc dismisses it."


def _clean(text: str, prefix: str, suffix: str) -> str:
    body = (text or "").replace("\r\n", "\n")
    for token in ("<|fim_middle|>", "<|fim_prefix|>", "<|fim_suffix|>", "<|endoftext|>", "<|file_sep|>"):
        body = body.replace(token, "")
    if body.startswith(prefix[-40:]) and prefix:
        body = body[len(prefix[-40:]) :]
    if suffix and body.endswith(suffix[:40]):
        body = body[: -len(suffix[:40])]
    body = body.strip("\n")
    if not body.strip():
        return ""
    lines = body.splitlines()
    if len(lines) > 4:
        body = "\n".join(lines[:4])
    return body
