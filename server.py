"""Ovanllama — local LLM workstation with chat, coding, and multi-agent modes."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, AsyncIterator, Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agents import (
    CURATED_MODELS,
    HARDWARE_PROFILES,
    MODES,
    TEAM_AGENTS,
    estimate_ram_gb,
    suggest_profile,
    system_for_mode,
)
from storage import (
    delete_conversation,
    export_conversation,
    get_conversation,
    list_conversations,
    save_conversation,
)

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"
load_dotenv(ENV_PATH)

app = FastAPI(title="Ovanllama", version="1.2.0")
static_dir = ROOT / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "qwen2.5:7b")

ProviderName = Literal["ollama", "openai", "anthropic", "google"]
ModeName = Literal["chat", "coding", "team"]


def _read_env_file() -> dict[str, str]:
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


def _write_env_file(updates: dict[str, str]) -> None:
    existing_lines: list[str] = []
    if ENV_PATH.exists():
        existing_lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
    else:
        example = ROOT / ".env.example"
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


def _mask(key: str | None) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "••••••••"
    return f"{key[:4]}…{key[-4:]}"


def _ollama_options(temperature: float) -> dict[str, Any]:
    """Adjust Ollama options for cpu/light hardware profiles."""
    env = _read_env_file()
    profile = env.get("HARDWARE_PROFILE") or os.getenv("HARDWARE_PROFILE") or "balanced"
    options: dict[str, Any] = {"temperature": temperature}
    # Lower context keeps weak machines responsive
    if profile in ("cpu", "light"):
        options["num_ctx"] = 4096 if profile == "light" else 2048
    return options


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    provider: ProviderName = "ollama"
    model: str
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float = 0.7
    mode: ModeName = "chat"


class PullRequest(BaseModel):
    model: str


class KeysUpdate(BaseModel):
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    default_model: str | None = None
    hardware_profile: str | None = None


class StoredMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str
    agent: str | None = None
    agent_name: str | None = None
    error: bool = False


class ConversationSave(BaseModel):
    id: str | None = None
    title: str | None = None
    mode: ModeName = "chat"
    provider: ProviderName = "ollama"
    model: str = ""
    messages: list[StoredMessage] = Field(default_factory=list)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/api/conversations")
async def conversations_list() -> dict[str, Any]:
    return {"conversations": list_conversations()}


@app.get("/api/conversations/{conv_id}")
async def conversations_get(conv_id: str) -> dict[str, Any]:
    try:
        data = get_conversation(conv_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not data:
        raise HTTPException(404, "Conversation not found")
    return data


@app.put("/api/conversations/{conv_id}")
async def conversations_put(conv_id: str, body: ConversationSave) -> dict[str, Any]:
    payload = body.model_dump()
    payload["id"] = conv_id
    try:
        return save_conversation(payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/conversations")
async def conversations_create(body: ConversationSave) -> dict[str, Any]:
    try:
        return save_conversation(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.delete("/api/conversations/{conv_id}")
async def conversations_delete(conv_id: str) -> dict[str, str]:
    try:
        ok = delete_conversation(conv_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not ok:
        raise HTTPException(404, "Conversation not found")
    return {"ok": "true"}


@app.post("/api/conversations/{conv_id}/export")
async def conversations_export(conv_id: str) -> dict[str, Any]:
    try:
        return export_conversation(conv_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, "Conversation not found") from exc


@app.get("/api/status")
async def status() -> dict[str, Any]:
    ollama_ok = False
    ollama_error: str | None = None
    models: list[str] = []
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{OLLAMA_HOST}/api/tags")
            r.raise_for_status()
            data = r.json()
            models = [m["name"] for m in data.get("models", [])]
            ollama_ok = True
    except Exception as exc:  # noqa: BLE001
        ollama_error = str(exc)

    env = _read_env_file()
    ram_gb = estimate_ram_gb()
    preferred = env.get("HARDWARE_PROFILE") or os.getenv("HARDWARE_PROFILE")
    profile_id = suggest_profile(ram_gb, preferred)
    profile = HARDWARE_PROFILES[profile_id]

    return {
        "ollama": {
            "online": ollama_ok,
            "host": OLLAMA_HOST,
            "error": ollama_error,
            "models": models,
        },
        "default_model": env.get("DEFAULT_MODEL", DEFAULT_MODEL),
        "providers": {
            "ollama": {"ready": ollama_ok, "label": "Ollama (local)"},
            "openai": {
                "ready": bool(env.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")),
                "label": "OpenAI",
            },
            "anthropic": {
                "ready": bool(env.get("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_API_KEY")),
                "label": "Anthropic",
            },
            "google": {
                "ready": bool(env.get("GOOGLE_API_KEY") or os.getenv("GOOGLE_API_KEY")),
                "label": "Google Gemini",
            },
        },
        "curated_models": CURATED_MODELS,
        "modes": MODES,
        "hardware": {
            "ram_gb": ram_gb,
            "profile": profile,
            "profiles": list(HARDWARE_PROFILES.values()),
            "tips": [
                "CPU-only hosts: prefer 1.5B–3B models.",
                "Coding on constrained hardware: qwen2.5-coder:1.5b or :3b.",
                "Use a cloud provider for larger or latency-sensitive workloads.",
                "Free RAM often matters more than GPU for small local models.",
            ],
        },
    }


@app.get("/api/keys")
async def get_keys() -> dict[str, Any]:
    env = _read_env_file()
    return {
        "openai_api_key": _mask(env.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")),
        "anthropic_api_key": _mask(env.get("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_API_KEY")),
        "google_api_key": _mask(env.get("GOOGLE_API_KEY") or os.getenv("GOOGLE_API_KEY")),
        "openai_set": bool(env.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")),
        "anthropic_set": bool(env.get("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_API_KEY")),
        "google_set": bool(env.get("GOOGLE_API_KEY") or os.getenv("GOOGLE_API_KEY")),
        "default_model": env.get("DEFAULT_MODEL", DEFAULT_MODEL),
        "hardware_profile": env.get("HARDWARE_PROFILE")
        or os.getenv("HARDWARE_PROFILE")
        or suggest_profile(estimate_ram_gb()),
    }


@app.post("/api/keys")
async def save_keys(body: KeysUpdate) -> dict[str, str]:
    updates: dict[str, str] = {}
    mapping = {
        "openai_api_key": "OPENAI_API_KEY",
        "anthropic_api_key": "ANTHROPIC_API_KEY",
        "google_api_key": "GOOGLE_API_KEY",
        "default_model": "DEFAULT_MODEL",
        "hardware_profile": "HARDWARE_PROFILE",
    }
    payload = body.model_dump(exclude_none=True)
    for field, env_key in mapping.items():
        if field not in payload:
            continue
        value = str(payload[field]).strip()
        if "…" in value or value.startswith("••••"):
            continue
        if env_key == "HARDWARE_PROFILE" and value not in HARDWARE_PROFILES:
            raise HTTPException(400, f"Unknown hardware profile: {value}")
        updates[env_key] = value

    if updates:
        _write_env_file(updates)
    return {"ok": "true"}


@app.post("/api/pull")
async def pull_model(body: PullRequest) -> StreamingResponse:
    model = body.model.strip()
    if not model:
        raise HTTPException(400, "Model name required")

    async def stream() -> AsyncIterator[bytes]:
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream(
                    "POST",
                    f"{OLLAMA_HOST}/api/pull",
                    json={"name": model},
                ) as response:
                    if response.status_code >= 400:
                        text = await response.aread()
                        yield (
                            json.dumps(
                                {
                                    "status": "error",
                                    "error": text.decode("utf-8", errors="replace"),
                                }
                            )
                            + "\n"
                        ).encode()
                        return
                    async for chunk in response.aiter_bytes():
                        yield chunk
        except Exception as exc:  # noqa: BLE001
            yield (json.dumps({"status": "error", "error": str(exc)}) + "\n").encode()

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.post("/api/chat")
async def chat(body: ChatRequest) -> StreamingResponse:
    if body.mode == "team":
        return StreamingResponse(_stream_team(body), media_type="text/event-stream")

    # Inject mode system prompt if the client didn't already send one
    messages = list(body.messages)
    if not any(m.role == "system" for m in messages):
        messages = [
            ChatMessage(role="system", content=system_for_mode(body.mode)),
            *messages,
        ]
        body = body.model_copy(update={"messages": messages})
    elif body.mode == "coding":
        # Ensure coding behavior even if a blank system exists
        pass

    return StreamingResponse(_stream_provider(body), media_type="text/event-stream")


def _sse(data: dict[str, Any]) -> bytes:
    return f"data: {json.dumps(data)}\n\n".encode()


async def _stream_provider(body: ChatRequest) -> AsyncIterator[bytes]:
    if body.provider == "ollama":
        async for chunk in _stream_ollama(body):
            yield chunk
    elif body.provider == "openai":
        async for chunk in _stream_openai(body):
            yield chunk
    elif body.provider == "anthropic":
        async for chunk in _stream_anthropic(body):
            yield chunk
    elif body.provider == "google":
        async for chunk in _stream_google(body):
            yield chunk
    else:
        yield _sse({"error": f"Unknown provider: {body.provider}"})


async def _stream_team(body: ChatRequest) -> AsyncIterator[bytes]:
    """Planner → Coder → Reviewer pipeline with labeled streaming."""
    user_bits = [m.content for m in body.messages if m.role == "user"]
    if not user_bits:
        yield _sse({"error": "Team mode needs a user message."})
        return
    user_request = user_bits[-1]

    plan = ""
    code = ""

    for agent in TEAM_AGENTS:
        agent_id = agent["id"]
        agent_name = agent["name"]
        yield _sse({"agent": agent_id, "agent_name": agent_name, "phase": "start"})

        if agent_id == "planner":
            prompt = user_request
        elif agent_id == "coder":
            prompt = (
                f"## User request\n{user_request}\n\n"
                f"## Planner output\n{plan}\n\n"
                "Implement according to the plan."
            )
        else:
            prompt = (
                f"## User request\n{user_request}\n\n"
                f"## Planner output\n{plan}\n\n"
                f"## Coder draft\n{code}\n\n"
                "Review the draft."
            )

        step = ChatRequest(
            provider=body.provider,
            model=body.model,
            temperature=0.4 if agent_id == "reviewer" else body.temperature,
            mode="chat",
            messages=[
                ChatMessage(role="system", content=agent["system"]),
                ChatMessage(role="user", content=prompt),
            ],
        )

        collected: list[str] = []
        try:
            async for raw in _stream_provider(step):
                text = raw.decode("utf-8", errors="replace")
                for block in text.split("\n\n"):
                    line = next(
                        (ln for ln in block.split("\n") if ln.startswith("data: ")),
                        None,
                    )
                    if not line:
                        continue
                    try:
                        data = json.loads(line[6:])
                    except json.JSONDecodeError:
                        continue
                    if err := data.get("error"):
                        yield _sse({"error": f"{agent_name}: {err}", "agent": agent_id})
                        return
                    if content := data.get("content"):
                        collected.append(content)
                        yield _sse(
                            {
                                "content": content,
                                "agent": agent_id,
                                "agent_name": agent_name,
                            }
                        )
        except Exception as exc:  # noqa: BLE001
            yield _sse({"error": f"{agent_name} failed: {exc}", "agent": agent_id})
            return

        full = "".join(collected)
        if agent_id == "planner":
            plan = full
        elif agent_id == "coder":
            code = full

        yield _sse({"agent": agent_id, "agent_name": agent_name, "phase": "done"})

    yield _sse({"done": True})


async def _stream_ollama(body: ChatRequest) -> AsyncIterator[bytes]:
    payload = {
        "model": body.model,
        "messages": [m.model_dump() for m in body.messages],
        "stream": True,
        "options": _ollama_options(body.temperature),
    }
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST", f"{OLLAMA_HOST}/api/chat", json=payload
            ) as response:
                if response.status_code >= 400:
                    text = await response.aread()
                    yield _sse(
                        {
                            "error": text.decode("utf-8", errors="replace")
                            or f"Ollama error {response.status_code}"
                        }
                    )
                    return
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if err := data.get("error"):
                        yield _sse({"error": err})
                        return
                    msg = data.get("message") or {}
                    if content := msg.get("content"):
                        yield _sse({"content": content})
                    if data.get("done"):
                        yield _sse({"done": True})
                        return
    except Exception as exc:  # noqa: BLE001
        yield _sse({"error": f"Cannot reach Ollama: {exc}"})


async def _stream_openai(body: ChatRequest) -> AsyncIterator[bytes]:
    api_key = os.getenv("OPENAI_API_KEY") or _read_env_file().get("OPENAI_API_KEY")
    if not api_key:
        yield _sse({"error": "OpenAI API key not set. Add it in Settings."})
        return

    payload = {
        "model": body.model or "gpt-4o-mini",
        "messages": [m.model_dump() for m in body.messages],
        "stream": True,
        "temperature": body.temperature,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json=payload,
            ) as response:
                if response.status_code >= 400:
                    text = await response.aread()
                    yield _sse({"error": text.decode("utf-8", errors="replace")})
                    return
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:].strip()
                    if data == "[DONE]":
                        yield _sse({"done": True})
                        return
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    delta = chunk["choices"][0].get("delta") or {}
                    if content := delta.get("content"):
                        yield _sse({"content": content})
    except Exception as exc:  # noqa: BLE001
        yield _sse({"error": str(exc)})


async def _stream_anthropic(body: ChatRequest) -> AsyncIterator[bytes]:
    api_key = os.getenv("ANTHROPIC_API_KEY") or _read_env_file().get(
        "ANTHROPIC_API_KEY"
    )
    if not api_key:
        yield _sse({"error": "Anthropic API key not set. Add it in Settings."})
        return

    system = "\n".join(m.content for m in body.messages if m.role == "system")
    messages = [
        {"role": m.role, "content": m.content}
        for m in body.messages
        if m.role in ("user", "assistant")
    ]
    payload: dict[str, Any] = {
        "model": body.model or "claude-sonnet-4-5",
        "max_tokens": 4096,
        "messages": messages,
        "temperature": body.temperature,
        "stream": True,
    }
    if system:
        payload["system"] = system

    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                "https://api.anthropic.com/v1/messages",
                headers=headers,
                json=payload,
            ) as response:
                if response.status_code >= 400:
                    text = await response.aread()
                    yield _sse({"error": text.decode("utf-8", errors="replace")})
                    return
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:].strip()
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if event.get("type") == "content_block_delta":
                        delta = event.get("delta") or {}
                        if content := delta.get("text"):
                            yield _sse({"content": content})
                    elif event.get("type") == "message_stop":
                        yield _sse({"done": True})
                        return
    except Exception as exc:  # noqa: BLE001
        yield _sse({"error": str(exc)})


async def _stream_google(body: ChatRequest) -> AsyncIterator[bytes]:
    api_key = os.getenv("GOOGLE_API_KEY") or _read_env_file().get("GOOGLE_API_KEY")
    if not api_key:
        yield _sse({"error": "Google API key not set. Add it in Settings."})
        return

    model = body.model or "gemini-2.0-flash"
    contents: list[dict[str, Any]] = []
    system_bits: list[str] = []
    for m in body.messages:
        if m.role == "system":
            system_bits.append(m.content)
            continue
        role = "user" if m.role == "user" else "model"
        contents.append({"role": role, "parts": [{"text": m.content}]})

    payload: dict[str, Any] = {
        "contents": contents,
        "generationConfig": {"temperature": body.temperature},
    }
    if system_bits:
        payload["system_instruction"] = {"parts": [{"text": "\n".join(system_bits)}]}

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:streamGenerateContent?alt=sse&key={api_key}"
    )
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream("POST", url, json=payload) as response:
                if response.status_code >= 400:
                    text = await response.aread()
                    yield _sse({"error": text.decode("utf-8", errors="replace")})
                    return
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:].strip()
                    if not data:
                        continue
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    candidates = event.get("candidates") or []
                    if not candidates:
                        continue
                    parts = (candidates[0].get("content") or {}).get("parts") or []
                    for part in parts:
                        if text := part.get("text"):
                            yield _sse({"content": text})
                yield _sse({"done": True})
    except Exception as exc:  # noqa: BLE001
        yield _sse({"error": str(exc)})


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "7860"))
    uvicorn.run("server:app", host=host, port=port, reload=False)
