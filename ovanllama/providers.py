"""OpenAI-compatible cloud providers: DeepSeek, Z.ai, and OpenRouter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, AsyncIterator

import httpx

from ovanllama.envfile import env_value
from ovanllama.models import model_by_id

PROVIDERS_PATH = Path(__file__).resolve().parent / "registry" / "providers.json"


def load_providers() -> dict[str, dict[str, Any]]:
    return json.loads(PROVIDERS_PATH.read_text(encoding="utf-8"))


def provider_config(provider_id: str) -> dict[str, Any] | None:
    return load_providers().get(provider_id)


def provider_ready(provider_id: str) -> bool:
    config = provider_config(provider_id)
    if not config:
        return False
    return bool(env_value(config["key_env"]))


def resolve_model(provider_id: str, requested: str) -> str:
    """Accept either a registry id (cloud-deepseek) or a provider model id."""
    text = (requested or "").strip()
    entry = model_by_id(text)
    if entry and entry.get("provider") == provider_id and entry.get("tag"):
        return str(entry["tag"])
    config = provider_config(provider_id) or {}
    if text:
        return text
    models = config.get("models") or []
    return str(models[0]) if models else ""


def chat_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/chat/completions"


def models_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/models"


async def stream_openai_compatible(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    extra: dict[str, Any] | None = None,
    missing_key_message: str = "API key not set. Add it in Settings.",
) -> AsyncIterator[dict[str, Any]]:
    if not api_key:
        yield {"error": missing_key_message}
        return
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": True,
        "temperature": temperature,
    }
    if extra:
        payload.update(extra)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                chat_url(base_url),
                headers=headers,
                json=payload,
            ) as response:
                if response.status_code >= 400:
                    text = (await response.aread()).decode("utf-8", errors="replace")
                    yield {"error": text or f"Provider error {response.status_code}"}
                    return
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:].strip()
                    if data == "[DONE]":
                        yield {"done": True}
                        return
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    if content := delta.get("content"):
                        yield {"content": content}
    except Exception as exc:  # noqa: BLE001
        yield {"error": str(exc)}


async def test_provider(provider_id: str) -> dict[str, Any]:
    config = provider_config(provider_id)
    if not config:
        return {"ok": False, "error": "Unknown provider."}
    api_key = env_value(config["key_env"])
    if not api_key:
        return {"ok": False, "error": "No API key saved for this provider."}
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.get(models_url(config["base_url"]), headers=headers)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"Could not reach {config['label']}: {exc}"}
    if response.status_code == 401:
        return {"ok": False, "error": "The key was rejected."}
    if response.status_code >= 400:
        return {"ok": False, "error": f"{config['label']} returned {response.status_code}."}
    try:
        payload = response.json()
    except json.JSONDecodeError:
        payload = {}
    ids = []
    for item in payload.get("data") or []:
        if isinstance(item, dict) and item.get("id"):
            ids.append(item["id"])
    expected = list(config.get("models") or [])
    found = [model for model in expected if model in ids]
    return {
        "ok": True,
        "provider": provider_id,
        "listed": len(ids),
        "expected_found": found,
    }
