"""Ovanllama — local LLM workstation with chat, coding, and multi-agent modes."""

from __future__ import annotations

import json
import os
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
    suggest_profile,
    system_for_mode,
)
from ovanllama.envfile import (
    ENV_PATH,
    env_value,
    mask as _mask,
    ollama_base_url,
    read_env_file as _read_env_file,
    write_env_file as _write_env_file,
)
from ovanllama.hardware import probe_hardware
from ovanllama.errors import translate
from ovanllama.paths import bundle_root
from ovanllama.installer import ollama_executable
from ovanllama.models import hardware_tiers, profile_runtime, pull_decision
from ovanllama.router import resolve
from ovanllama.workspace import project_context
from ovanllama.providers import (
    load_providers,
    provider_config,
    provider_ready,
    resolve_model,
    stream_openai_compatible,
)
from ovanllama.routes import router as manager_router
from ovanllama.runtime import load_tuning
from storage import (
    delete_conversation,
    export_conversation,
    get_conversation,
    list_conversations,
    save_conversation,
)

load_dotenv(ENV_PATH)

app = FastAPI(title="Ovanllama", version="1.3.0")
static_dir = bundle_root() / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")
app.include_router(manager_router)

DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "qwen2.5:7b")

ProviderName = Literal[
    "ollama",
    "openai",
    "anthropic",
    "google",
    "deepseek",
    "zai",
    "openrouter",
]
ModeName = Literal["chat", "coding", "team"]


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


class EditorContext(BaseModel):
    file: str = ""
    selection: str = ""


class ChatRequest(BaseModel):
    provider: ProviderName = "ollama"
    model: str = ""
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float = 0.7
    mode: ModeName = "chat"
    agent_mode: str | None = None
    slot: Literal["primary", "secondary"] = "primary"
    think: bool | None = None
    num_ctx: int | None = None
    editor: EditorContext | None = None
    bot_id: str = ""


class PullRequest(BaseModel):
    model: str
    force: bool = False


class KeysUpdate(BaseModel):
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    deepseek_api_key: str | None = None
    zai_api_key: str | None = None
    openrouter_api_key: str | None = None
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
            r = await client.get(f"{ollama_base_url()}/api/tags")
            r.raise_for_status()
            data = r.json()
            models = [m["name"] for m in data.get("models", [])]
            ollama_ok = True
    except Exception as exc:  # noqa: BLE001
        ollama_error = str(exc)

    env = _read_env_file()
    host = ollama_base_url()
    probed = probe_hardware(hardware_tiers())
    ram_gb = probed.get("ram_gb")
    preferred = env.get("HARDWARE_PROFILE") or os.getenv("HARDWARE_PROFILE")
    profile_id = suggest_profile(ram_gb, preferred, probed.get("vram_gb"))
    profile = HARDWARE_PROFILES[profile_id]
    providers = {
        "ollama": {"ready": ollama_ok, "label": "Ollama (local)"},
        "openai": {
            "ready": bool(env_value("OPENAI_API_KEY")),
            "label": "OpenAI",
        },
        "anthropic": {
            "ready": bool(env_value("ANTHROPIC_API_KEY")),
            "label": "Anthropic",
        },
        "google": {
            "ready": bool(env_value("GOOGLE_API_KEY")),
            "label": "Google Gemini",
        },
    }
    for provider_id, config in load_providers().items():
        providers[provider_id] = {
            "ready": provider_ready(provider_id),
            "label": config.get("label") or provider_id,
        }

    return {
        "ollama": {
            "online": ollama_ok,
            "installed": ollama_executable() is not None,
            "host": host,
            "error": ollama_error,
            "models": models,
        },
        "default_model": env.get("DEFAULT_MODEL", DEFAULT_MODEL),
        "providers": providers,
        "curated_models": CURATED_MODELS,
        "modes": MODES,
        "hardware": {
            "ram_gb": ram_gb,
            "ram_free_gb": probed.get("ram_free_gb"),
            "vram_gb": probed.get("vram_gb"),
            "vram_free_gb": probed.get("vram_free_gb"),
            "gpu_name": probed.get("gpu_name"),
            "tier_id": probed.get("tier_id"),
            "profile": profile,
            "profiles": list(HARDWARE_PROFILES.values()),
            "tips": [
                "CPU-only hosts: prefer 1.5B–3B models.",
                "Coding on constrained hardware: qwen2.5-coder:1.5b or :3b.",
                "A 6 GB GPU cannot hold a 37 GB model. Use a smaller local model or a cloud one.",
                "Free RAM often matters more than GPU for small local models.",
            ],
        },
    }


@app.get("/api/keys")
async def get_keys() -> dict[str, Any]:
    env = _read_env_file()
    probed = probe_hardware(hardware_tiers())
    key_fields = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GOOGLE_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
        "zai": "ZAI_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
    }
    payload: dict[str, Any] = {
        "default_model": env.get("DEFAULT_MODEL", DEFAULT_MODEL),
        "hardware_profile": env.get("HARDWARE_PROFILE")
        or os.getenv("HARDWARE_PROFILE")
        or suggest_profile(probed.get("ram_gb"), None, probed.get("vram_gb")),
    }
    for name, env_key in key_fields.items():
        secret = env_value(env_key)
        payload[f"{name}_api_key"] = _mask(secret)
        payload[f"{name}_set"] = bool(secret)
    return payload


@app.post("/api/keys")
async def save_keys(body: KeysUpdate) -> dict[str, str]:
    updates: dict[str, str] = {}
    mapping = {
        "openai_api_key": "OPENAI_API_KEY",
        "anthropic_api_key": "ANTHROPIC_API_KEY",
        "google_api_key": "GOOGLE_API_KEY",
        "deepseek_api_key": "DEEPSEEK_API_KEY",
        "zai_api_key": "ZAI_API_KEY",
        "openrouter_api_key": "OPENROUTER_API_KEY",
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
    decision = pull_decision(model, probe_hardware(hardware_tiers()), force=body.force)
    if decision:
        raise HTTPException(400, detail=decision)

    async def stream() -> AsyncIterator[bytes]:
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream(
                    "POST",
                    f"{ollama_base_url()}/api/pull",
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
    route: dict[str, Any] | None = None
    if body.agent_mode and body.mode != "team":
        installed = await _installed_models()
        route = resolve(body.agent_mode, body.slot, installed=installed)
        if not route.get("ready"):
            return StreamingResponse(_route_error(route), media_type="text/event-stream")
        provider = route.get("provider") or body.provider
        if provider not in ("ollama", "openai", "anthropic", "google", "deepseek", "zai", "openrouter"):
            provider = body.provider
        messages = [m for m in body.messages if m.role != "system"]
        if route.get("system"):
            messages = [ChatMessage(role="system", content=route["system"]), *messages]
        body = body.model_copy(
            update={
                "provider": provider,
                "model": route.get("model") or body.model,
                "temperature": route["temperature"] if route.get("temperature") is not None else body.temperature,
                "think": route.get("think"),
                "num_ctx": route.get("num_ctx"),
                "messages": messages,
            }
        )
    elif body.mode == "team":
        return StreamingResponse(_stream_team(_attach_project(body)), media_type="text/event-stream")
    else:
        messages = list(body.messages)
        if not any(m.role == "system" for m in messages):
            messages = [
                ChatMessage(role="system", content=system_for_mode(body.mode)),
                *messages,
            ]
            body = body.model_copy(update={"messages": messages})

    return StreamingResponse(_stream_with_route(_attach_project(body), route), media_type="text/event-stream")


def _bot_instructions(bot_id: str) -> str:
    if not bot_id:
        return ""
    from ovanllama.bots import find_bot

    bot = find_bot(bot_id)
    if bot is None:
        return ""
    return f"You are {bot['name']}. You are not tied to one folder.\n{bot['instructions']}".strip()


def _attach_project(body: ChatRequest) -> ChatRequest:
    editor = body.editor
    question = ""
    for message in reversed(body.messages):
        if message.role == "user":
            question = message.content
            break
    brief = project_context(
        file=editor.file if editor else "",
        selection=editor.selection if editor else "",
        query=question,
    )
    persona = _bot_instructions(body.bot_id)
    combined = "\n\n".join(part for part in (brief, persona) if part)
    if not combined:
        return body
    messages = list(body.messages)
    if messages and messages[0].role == "system":
        messages[0] = messages[0].model_copy(
            update={"content": messages[0].content.rstrip() + "\n\n" + combined}
        )
    else:
        messages.insert(0, ChatMessage(role="system", content=combined))
    return body.model_copy(update={"messages": messages})


async def _installed_models() -> set[str]:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.get(f"{ollama_base_url()}/api/tags")
            response.raise_for_status()
            return {item["name"] for item in response.json().get("models", []) if item.get("name")}
    except Exception:  # noqa: BLE001
        return set()


async def _route_error(route: dict[str, Any]) -> AsyncIterator[bytes]:
    actions: list[dict[str, str]] = []
    if route.get("download"):
        actions.append({"id": "pull", "label": "Download it", "model": str(route["download"])})
    if route.get("reason") and "key" in str(route["reason"]).lower():
        actions.append({"id": "open_settings", "label": "Open key settings"})
    yield _sse(
        {
            "error": route.get("reason") or route.get("notice") or "That model isn't ready.",
            "actions": actions,
            "route": _public_route(route),
        }
    )


def _public_route(route: dict[str, Any]) -> dict[str, Any]:
    return {
        "mode": route.get("mode"),
        "mode_label": route.get("mode_label"),
        "simple_label": route.get("simple_label"),
        "slot": route.get("slot"),
        "label": route.get("label"),
        "model": route.get("model"),
        "provider": route.get("provider"),
        "think": route.get("think"),
        "cloud": route.get("cloud"),
        "notice": route.get("notice"),
    }


async def _stream_with_route(body: ChatRequest, route: dict[str, Any] | None) -> AsyncIterator[bytes]:
    if route:
        yield _sse({"route": _public_route(route)})
    async for chunk in _stream_provider(body):
        yield chunk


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
    elif body.provider in ("deepseek", "zai", "openrouter"):
        async for chunk in _stream_compatible(body):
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


def _same_model(left: str, right: str) -> bool:
    def bare(value: str) -> str:
        text = value.strip()
        return text[: -len(":latest")] if text.endswith(":latest") else text

    return bare(left) == bare(right)


async def _release_other_large_models(keep: str, size_gb: float | None) -> None:
    """Keep two 19–22 GB models from sitting in RAM at the same time."""
    if not size_gb or size_gb < 16:
        return
    host = ollama_base_url()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(f"{host}/api/ps")
            if response.status_code >= 400:
                return
            for entry in response.json().get("models") or []:
                name = str(entry.get("name") or "")
                if not name or _same_model(name, keep):
                    continue
                if float(entry.get("size") or 0) < 16 * (1024**3):
                    continue
                await client.post(
                    f"{host}/api/generate",
                    json={"model": name, "keep_alive": 0, "prompt": ""},
                )
    except Exception:  # noqa: BLE001
        return


async def _stream_ollama(body: ChatRequest) -> AsyncIterator[bytes]:
    runtime = profile_runtime(body.model, load_tuning())
    options = _ollama_options(body.temperature)
    payload: dict[str, Any] = {
        "model": body.model,
        "messages": [m.model_dump() for m in body.messages],
        "stream": True,
        "options": options,
    }
    if body.num_ctx:
        options["num_ctx"] = body.num_ctx
    if runtime:
        options.update({key: value for key, value in runtime["options"].items() if key != "num_gpu"})
        await _release_other_large_models(runtime["name"], runtime.get("size_gb"))
    if body.think is not None:
        payload["think"] = body.think
    elif runtime and runtime.get("think") is not None:
        payload["think"] = runtime["think"]
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST", f"{ollama_base_url()}/api/chat", json=payload
            ) as response:
                if response.status_code >= 400:
                    text = await response.aread()
                    info = translate(
                        text.decode("utf-8", errors="replace") or f"Ollama error {response.status_code}",
                        model=body.model,
                        installed=ollama_executable() is not None,
                    )
                    yield _sse({"error": info["message"], "actions": info["actions"], "raw": info["raw"]})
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
        info = translate(
            f"Cannot reach Ollama: {exc}",
            model=body.model,
            installed=ollama_executable() is not None,
        )
        yield _sse({"error": info["message"], "actions": info["actions"], "raw": info["raw"]})


async def _emit_compatible(
    body: ChatRequest,
    *,
    base_url: str,
    api_key: str,
    model: str,
    extra: dict[str, Any] | None = None,
    missing_key_message: str,
) -> AsyncIterator[bytes]:
    async for event in stream_openai_compatible(
        base_url=base_url,
        api_key=api_key,
        model=model,
        messages=[m.model_dump() for m in body.messages],
        temperature=body.temperature,
        extra=extra,
        missing_key_message=missing_key_message,
    ):
        yield _sse(event)


async def _stream_openai(body: ChatRequest) -> AsyncIterator[bytes]:
    async for chunk in _emit_compatible(
        body,
        base_url="https://api.openai.com/v1",
        api_key=env_value("OPENAI_API_KEY"),
        model=body.model or "gpt-4o-mini",
        missing_key_message="OpenAI API key not set. Add it in Settings.",
    ):
        yield chunk


async def _stream_compatible(body: ChatRequest) -> AsyncIterator[bytes]:
    config = provider_config(body.provider) or {}
    label = config.get("label") or body.provider
    async for chunk in _emit_compatible(
        body,
        base_url=str(config.get("base_url") or ""),
        api_key=env_value(str(config.get("key_env") or "")),
        model=resolve_model(body.provider, body.model),
        extra=config.get("extra") if isinstance(config.get("extra"), dict) else None,
        missing_key_message=f"{label} API key not set. Add it in Settings.",
    ):
        yield chunk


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
