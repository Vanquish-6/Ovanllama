"""Plain-language errors for the chat stream."""

from __future__ import annotations

from typing import Any


def translate(raw: str, *, model: str | None = None, installed: bool = True) -> dict[str, Any]:
    text = (raw or "").strip()
    lower = text.lower()
    actions: list[dict[str, str]] = []
    message = text or "Something went wrong."

    if "cannot reach ollama" in lower or "connection refused" in lower or "actively refused" in lower:
        if installed:
            message = "Ollama isn't running."
            actions = [{"id": "start_ollama", "label": "Start Ollama"}]
        else:
            message = "Ollama isn't installed."
            actions = [{"id": "install_ollama", "label": "Install Ollama"}]
    elif "not found" in lower and model and ("model" in lower or "pull" in lower):
        message = "This model isn't downloaded yet."
        actions = [{"id": "pull", "label": "Download it", "model": model}]
    elif "api key" in lower or "401" in lower or "invalid api key" in lower:
        message = "Your cloud key is missing or was rejected."
        actions = [{"id": "open_settings", "label": "Open key settings"}]
    elif "429" in lower or "402" in lower or "rate limit" in lower or "insufficient" in lower:
        message = "The cloud provider declined the request. Switch to a local model."
        actions = [{"id": "use_mode", "label": "Use Ask", "mode": "ask_re_lookup"}]
    elif "out of memory" in lower or "cuda" in lower and "memory" in lower:
        message = "Your PC ran out of memory for this model."
        actions = [{"id": "use_mode", "label": "Use Fast Local", "mode": "ask_re_lookup", "slot": "primary"}]

    return {"message": message, "actions": actions, "raw": text}
