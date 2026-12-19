"""Phase 1 model-manager routes."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, AsyncIterator

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ovanllama.envfile import ollama_base_url, write_env_file
from ovanllama.hardware import probe_hardware
from ovanllama.router import load_modes, resolve, save_slot
from ovanllama.models import (
    capability_cards,
    create_payload,
    fit_detail,
    hardware_tiers,
    load_labels,
    load_registry,
    model_by_id,
    profile_by_name,
    profile_runtime,
    pull_decision,
    registry_models,
    registry_profiles,
    render_modelfile,
    tracks,
)
from ovanllama.preferences import load_preferences, save_preferences
from ovanllama.providers import load_providers, provider_ready, test_provider
from ovanllama.codebase import index_summary
from ovanllama.workspace import current_root, inspect_project, list_dir, read_file, set_root, write_file
from ovanllama.bots import delete_bot, delete_routine as delete_bot_routine, list_bots, save_bot, save_routine as save_bot_routine
from ovanllama.installer import install_events, ollama_executable
from ovanllama.mcpconfig import project_servers
from ovanllama.projects import list_projects, remember_project
from ovanllama.routines import delete_routine, list_routines, save_routine
from ovanllama.paths import user_root
from ovanllama.runtime import (
    MANAGED_URL,
    load_tuning,
    port_open,
    remember_tuning,
    runtime_status,
    save_state,
    save_tuning,
    start_managed,
    stop_managed,
    persist_user_env,
)

router = APIRouter()

MODELFILES = user_root() / "data" / "modelfiles"

TOOLTIPS = {
    "num_ctx": "How much of the conversation the model can see at once. Lower it if replies slow down or the PC runs out of memory.",
    "num_gpu": "Ollama 0.40 places experts in RAM by itself. Setting a layer count turns that off, so this app no longer sends one.",
    "OLLAMA_KV_CACHE_TYPE": "Stores conversation memory in a smaller format so more context fits on the GPU. This only applies when Flash Attention is on.",
    "OLLAMA_FLASH_ATTENTION": "A faster attention mode. Ollama reads it at startup, so changing it needs a restart.",
    "think": "Asks the model to reason before answering. Ovanllama sends this with each request. It is not stored in the model file.",
    "keep_alive": "How long a model stays loaded after you stop talking to it.",
}


class RuntimeApply(BaseModel):
    mode: str = Field(pattern="^(managed|persist|off)$")


class UnloadRequest(BaseModel):
    model: str


class TuneRequest(BaseModel):
    profile: str
    apply: bool = False


class PreferenceUpdate(BaseModel):
    experience_tier: str | None = None
    onboarding_completed: bool | None = None
    track: str | None = None


class SlotUpdate(BaseModel):
    mode: str
    slot: str
    target: str


class RoutineWrite(BaseModel):
    name: str
    prompt: str
    mode: str = "ask_re_lookup"
    bot_id: str = ""


class BotWrite(BaseModel):
    name: str
    instructions: str
    mode: str = "ask_re_lookup"


class WorkspaceOpen(BaseModel):
    path: str


class WorkspaceWrite(BaseModel):
    path: str
    content: str


class SetupRequest(BaseModel):
    track: str


class ValidateRequest(BaseModel):
    online: bool = False


def _hardware() -> dict[str, Any]:
    return probe_hardware(hardware_tiers())


def _ndjson(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload) + "\n").encode()


def _names_match(left: str, right: str) -> bool:
    def bare(value: str) -> str:
        text = value.strip()
        return text[: -len(":latest")] if text.endswith(":latest") else text

    return bare(left) == bare(right)


async def _ollama_tags() -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.get(f"{ollama_base_url()}/api/tags")
            response.raise_for_status()
            data = response.json()
    except Exception:  # noqa: BLE001
        return []
    return [item.get("name", "") for item in data.get("models") or [] if item.get("name")]


def _is_installed(tag: str, installed: list[str]) -> bool:
    return any(_names_match(tag, name) for name in installed)


async def _ollama_json(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.request(method, f"{ollama_base_url()}{path}", json=payload)
        if response.status_code >= 400:
            detail = response.text or f"Ollama error {response.status_code}"
            raise HTTPException(response.status_code, detail)
        if not response.content:
            return {}
        return response.json()


@router.get("/api/hardware")
async def hardware() -> dict[str, Any]:
    probed = _hardware()
    return {
        "hardware": probed,
        "cards": capability_cards(probed),
        "labels": load_labels(),
        "tooltips": TOOLTIPS,
    }


@router.get("/api/runtime")
async def runtime() -> dict[str, Any]:
    status = await runtime_status()
    status["tooltips"] = TOOLTIPS
    status["hardware_tier"] = _hardware().get("tier_id")
    return status


@router.post("/api/runtime/apply")
async def runtime_apply(body: RuntimeApply) -> dict[str, Any]:
    if body.mode == "managed":
        result = start_managed()
        if result.get("started") or result.get("already_running"):
            write_env_file({"OLLAMA_HOST": MANAGED_URL})
        return result
    if body.mode == "persist":
        return persist_user_env()
    stopped = stop_managed()
    write_env_file({"OLLAMA_HOST": "http://127.0.0.1:11434"})
    save_state({"mode": "off", "pid": None})
    return {"mode": "off", **stopped}


@router.post("/api/runtime/install")
async def runtime_install() -> StreamingResponse:
    async def stream() -> AsyncIterator[bytes]:
        async for event in install_events():
            yield _ndjson(event)

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@router.post("/api/runtime/restart")
async def runtime_restart() -> dict[str, Any]:
    stop_managed()
    result = start_managed()
    if result.get("error"):
        raise HTTPException(400, result["error"])
    write_env_file({"OLLAMA_HOST": MANAGED_URL})
    ready = False
    for _ in range(20):
        if await port_open(MANAGED_URL):
            ready = True
            break
        await asyncio.sleep(0.5)
    result["ready"] = ready
    return result


@router.get("/api/registry")
async def registry() -> dict[str, Any]:
    probed = _hardware()
    models = [fit_detail(model, probed) for model in registry_models()]
    return {
        "schema": load_registry().get("schema"),
        "verified_at": load_registry().get("verified_at"),
        "hardware": probed,
        "models": models,
        "profiles": registry_profiles(),
        "tracks": tracks(),
        "labels": load_labels(),
    }


@router.post("/api/registry/validate")
async def registry_validate(body: ValidateRequest) -> dict[str, Any]:
    installed = await _ollama_tags()
    rows: list[dict[str, Any]] = []
    online_cache: dict[str, str] = {}
    async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
        for model in registry_models():
            if model.get("provider") != "ollama":
                rows.append(
                    {
                        "id": model.get("id"),
                        "tag": model.get("tag"),
                        "status": model.get("status"),
                        "installed": False,
                        "online": "cloud",
                    }
                )
                continue
            tag = str(model.get("tag") or "")
            family = tag.split(":", 1)[0]
            online = "skipped"
            if body.online and family:
                online = online_cache.get(family) or await _family_online(client, family)
                online_cache[family] = online
            rows.append(
                {
                    "id": model.get("id"),
                    "tag": tag,
                    "status": model.get("status"),
                    "installed": _is_installed(tag, installed),
                    "selectable": model.get("status") != "not_found",
                    "replacement": model.get("replacement"),
                    "online": online,
                }
            )
    blocked = [row for row in rows if row.get("status") == "not_found"]
    return {"installed": installed, "models": rows, "blocked": blocked}


@router.get("/api/profiles")
async def profiles() -> dict[str, Any]:
    installed = await _ollama_tags()
    tuning = load_tuning()
    labels = (load_labels().get("profiles") or {})
    rows = []
    for profile in registry_profiles():
        base = model_by_id(profile.get("base") or "") or {}
        runtime = profile_runtime(profile["name"], tuning) or {}
        rows.append(
            {
                **profile,
                "simple_name": labels.get(profile["name"], profile["name"]),
                "base_tag": base.get("tag"),
                "base_size": base.get("size"),
                "base_installed": _is_installed(str(base.get("tag") or ""), installed),
                "created": _is_installed(profile["name"], installed),
                "effective_num_gpu": (runtime.get("options") or {}).get("num_gpu"),
            }
        )
    return {"profiles": rows}


@router.post("/api/profiles/{name}/create")
async def profile_create(name: str) -> StreamingResponse:
    profile = profile_by_name(name)
    if profile is None:
        raise HTTPException(404, "Unknown profile")
    base = model_by_id(profile.get("base") or "")
    if not base or not base.get("tag"):
        raise HTTPException(400, "Profile base is missing from the registry.")
    if base.get("status") == "not_found":
        raise HTTPException(400, "That base model name doesn't exist.")
    installed = await _ollama_tags()
    if not _is_installed(str(base["tag"]), installed):
        raise HTTPException(
            400,
            detail={
                "error": "This model isn't downloaded yet.",
                "tag": base["tag"],
                "size": base.get("size"),
            },
        )
    tuned = (load_tuning().get("profiles") or {}).get(name) or {}
    num_gpu = tuned.get("num_gpu") if isinstance(tuned.get("num_gpu"), int) else None
    payload = create_payload(profile, str(base["tag"]), num_gpu)
    if isinstance(tuned.get("num_ctx"), int):
        payload["parameters"]["num_ctx"] = tuned["num_ctx"]
    _write_modelfile(profile, str(base["tag"]))

    async def stream() -> AsyncIterator[bytes]:
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream(
                    "POST",
                    f"{ollama_base_url()}/api/create",
                    json=payload,
                ) as response:
                    if response.status_code >= 400:
                        text = (await response.aread()).decode("utf-8", errors="replace")
                        yield _ndjson({"status": "error", "error": text or "Could not create the profile."})
                        return
                    async for chunk in response.aiter_bytes():
                        yield chunk
        except Exception as exc:  # noqa: BLE001
            yield _ndjson({"status": "error", "error": str(exc)})

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@router.delete("/api/profiles/{name}")
async def profile_delete(name: str) -> dict[str, Any]:
    if profile_by_name(name) is None:
        raise HTTPException(404, "Unknown profile")
    await _ollama_json("POST", "/api/delete", {"model": name})
    return {"ok": True, "model": name}


@router.get("/api/models/ps")
async def models_ps() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.get(f"{ollama_base_url()}/api/ps")
            if response.status_code >= 400:
                return {"models": [], "online": False, "error": response.text}
            data = response.json()
    except Exception as exc:  # noqa: BLE001
        return {"models": [], "online": False, "error": str(exc)}
    probed = _hardware()
    rows = []
    for entry in data.get("models") or []:
        rows.append(_decorate_ps(entry, probed))
    return {
        "online": True,
        "models": rows,
        "vram_free_gb": probed.get("vram_free_gb"),
        "vram_gb": probed.get("vram_gb"),
    }


@router.post("/api/models/unload")
async def models_unload(body: UnloadRequest) -> dict[str, Any]:
    name = body.model.strip()
    if not name:
        raise HTTPException(400, "Model name required")
    await _ollama_json("POST", "/api/generate", {"model": name, "keep_alive": 0, "prompt": ""})
    return {"ok": True, "model": name}


@router.post("/api/models/tune")
async def models_tune(body: TuneRequest) -> dict[str, Any]:
    profile = profile_by_name(body.profile)
    if profile is None:
        raise HTTPException(404, "Unknown profile")
    suggestion = _next_tune(profile)
    if not body.apply:
        return {"profile": profile["name"], "suggestion": suggestion, "applied": False}
    base = model_by_id(profile.get("base") or "")
    if not base:
        raise HTTPException(400, "Profile base is missing from the registry.")
    num_gpu = suggestion.get("num_gpu", profile.get("num_gpu"))
    payload = create_payload(profile, str(base.get("tag")), num_gpu if isinstance(num_gpu, int) else None)
    if suggestion.get("num_ctx"):
        payload["parameters"]["num_ctx"] = suggestion["num_ctx"]
    async with httpx.AsyncClient(timeout=None) as client:
        response = await client.post(f"{ollama_base_url()}/api/create", json=payload)
        if response.status_code >= 400:
            raise HTTPException(response.status_code, response.text or "Could not retune the profile.")
        await client.post(
            f"{ollama_base_url()}/api/generate",
            json={"model": profile["name"], "keep_alive": 0, "prompt": ""},
        )
    remember_tuning(
        profile["name"],
        num_gpu=suggestion.get("num_gpu"),
        num_ctx=suggestion.get("num_ctx"),
    )
    return {"profile": profile["name"], "suggestion": suggestion, "applied": True}


@router.get("/api/providers")
async def providers() -> dict[str, Any]:
    rows = []
    for provider_id, config in load_providers().items():
        rows.append(
            {
                "id": provider_id,
                "label": config.get("label"),
                "ready": provider_ready(provider_id),
                "models": config.get("models") or [],
                "base_url": config.get("base_url"),
            }
        )
    return {"providers": rows}


@router.post("/api/providers/{provider_id}/test")
async def providers_test(provider_id: str) -> dict[str, Any]:
    if provider_id not in load_providers():
        raise HTTPException(404, "Unknown provider")
    return await test_provider(provider_id)


@router.get("/api/preferences")
async def preferences() -> dict[str, Any]:
    return {"preferences": load_preferences(), "labels": load_labels(), "tracks": tracks()}


@router.post("/api/preferences")
async def preferences_save(body: PreferenceUpdate) -> dict[str, Any]:
    updates = body.model_dump(exclude_none=True)
    saved = save_preferences(updates)
    return {"preferences": saved}


async def _installed_names() -> set[str]:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.get(f"{ollama_base_url()}/api/tags")
            response.raise_for_status()
            return {item["name"] for item in response.json().get("models", []) if item.get("name")}
    except Exception:  # noqa: BLE001
        return set()


@router.get("/api/modes")
async def modes() -> dict[str, Any]:
    data = load_modes()
    friendly = load_labels().get("profiles") or {}
    installed = await _installed_names()
    rows = []
    for mode_id, mode in (data.get("modes") or {}).items():
        slots = {}
        for name, target in (mode.get("slots") or {}).items():
            route = resolve(mode_id, name, installed=installed)
            slots[name] = {
                "target": target,
                "label": friendly.get(target) or route.get("label"),
                "model": route.get("model"),
                "provider": route.get("provider"),
                "think": route.get("think"),
                "cloud": route.get("cloud"),
                "ready": route.get("ready"),
                "notice": route.get("notice"),
            }
        rows.append(
            {
                "id": mode_id,
                "label": mode.get("label"),
                "simple_label": mode.get("simple_label"),
                "slots": slots,
                "allow_edits": mode.get("allow_edits"),
            }
        )
    return {"default_mode": data.get("default_mode"), "modes": rows}


@router.post("/api/modes")
async def modes_save(body: SlotUpdate) -> dict[str, Any]:
    try:
        save_slot(body.mode, body.slot, body.target)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await modes()


@router.get("/api/workspace")
async def workspace_root() -> dict[str, Any]:
    folder = current_root()
    return {
        "root": "" if folder is None else str(folder),
        "project": inspect_project(folder),
    }


@router.get("/api/workspace/index")
async def workspace_index() -> dict[str, int]:
    return await asyncio.to_thread(index_summary, current_root())


@router.get("/api/bots")
async def bots() -> dict[str, Any]:
    return {"bots": list_bots()}


@router.post("/api/bots")
async def bots_save(body: BotWrite) -> dict[str, Any]:
    try:
        record = save_bot(body.name, body.instructions, body.mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"bot": record, "bots": list_bots()}


@router.delete("/api/bots/{bot_id}")
async def bots_delete(bot_id: str) -> dict[str, Any]:
    delete_bot(bot_id)
    return {"bots": list_bots()}


@router.post("/api/bots/{bot_id}/routines")
async def bot_routines_save(bot_id: str, body: RoutineWrite) -> dict[str, Any]:
    try:
        record = save_bot_routine(bot_id, body.name, body.prompt, body.mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"routine": record, "bots": list_bots()}


@router.delete("/api/bots/{bot_id}/routines/{routine_id}")
async def bot_routines_delete(bot_id: str, routine_id: str) -> dict[str, Any]:
    delete_bot_routine(bot_id, routine_id)
    return {"bots": list_bots()}


@router.get("/api/projects")
async def projects() -> dict[str, Any]:
    folder = current_root()
    if folder is not None:
        remember_project(folder)
    active = "" if folder is None else str(folder)
    return {"active": active, "projects": list_projects()}


@router.get("/api/mcp")
async def mcp_servers() -> dict[str, Any]:
    return {"servers": project_servers(current_root())}


@router.get("/api/routines")
async def routines() -> dict[str, Any]:
    return {"routines": list_routines(current_root())}


@router.post("/api/routines")
async def routines_save(body: RoutineWrite) -> dict[str, Any]:
    folder = current_root()
    if folder is None:
        raise HTTPException(400, "Open a folder first.")
    try:
        record = save_routine(folder, body.name, body.prompt, body.mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"routine": record, "routines": list_routines(folder)}


@router.delete("/api/routines/{routine_id}")
async def routines_delete(routine_id: str) -> dict[str, Any]:
    folder = current_root()
    if folder is None:
        raise HTTPException(400, "Open a folder first.")
    delete_routine(folder, routine_id)
    return {"routines": list_routines(folder)}


@router.post("/api/workspace")
async def workspace_open(body: WorkspaceOpen) -> dict[str, str]:
    try:
        folder = set_root(body.path)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    remember_project(folder)
    return {"root": str(folder)}


@router.get("/api/workspace/tree")
async def workspace_tree(path: str = "") -> dict[str, Any]:
    try:
        return list_dir(path)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/api/workspace/file")
async def workspace_read(path: str) -> dict[str, Any]:
    try:
        return read_file(path)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.put("/api/workspace/file")
async def workspace_write(body: WorkspaceWrite) -> dict[str, str]:
    try:
        return write_file(body.path, body.content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/api/setup/recommended")
async def setup_recommended(body: SetupRequest) -> StreamingResponse:
    track = tracks().get(body.track)
    if track is None:
        raise HTTPException(400, "Unknown track")

    async def stream() -> AsyncIterator[bytes]:
        if ollama_executable() is None:
            yield _ndjson({"step": "install", "status": "starting"})
            async for event in install_events():
                yield _ndjson(event)
                if event.get("status") == "error":
                    return
        yield _ndjson({"step": "runtime", "status": "starting"})
        started = start_managed()
        if started.get("error"):
            yield _ndjson({"step": "runtime", "status": "error", "error": started["error"]})
            return
        write_env_file({"OLLAMA_HOST": MANAGED_URL})
        ready = False
        for _ in range(25):
            if await port_open(MANAGED_URL):
                ready = True
                break
            await asyncio.sleep(1)
        if not ready:
            yield _ndjson(
                {
                    "step": "runtime",
                    "status": "error",
                    "error": "Ollama didn't start. If the tray app is open, leave it running and try again.",
                }
            )
            return
        yield _ndjson({"step": "runtime", "status": "ready", "host": MANAGED_URL})

        hardware = _hardware()
        for model_id in track.get("models") or []:
            model = model_by_id(model_id)
            if not model:
                yield _ndjson({"step": "pull", "status": "error", "error": f"Missing registry model {model_id}"})
                continue
            tag = str(model.get("tag") or "")
            decision = pull_decision(tag, hardware)
            if decision:
                yield _ndjson({"step": "pull", "model": tag, "status": "blocked", **decision})
                continue
            installed = await _ollama_tags()
            if _is_installed(tag, installed):
                yield _ndjson({"step": "pull", "model": tag, "status": "already-installed"})
                continue
            yield _ndjson({"step": "pull", "model": tag, "status": "pulling", "size": model.get("size")})
            async for piece in _pull_tag(tag):
                yield _ndjson({"step": "pull", "model": tag, **piece})

        for profile_name in track.get("profiles") or []:
            profile = profile_by_name(profile_name)
            base = model_by_id((profile or {}).get("base") or "") if profile else None
            if not profile or not base:
                yield _ndjson({"step": "profile", "profile": profile_name, "status": "error", "error": "Unknown profile"})
                continue
            installed = await _ollama_tags()
            if _is_installed(profile_name, installed):
                yield _ndjson({"step": "profile", "profile": profile_name, "status": "already-created"})
                continue
            if not _is_installed(str(base.get("tag") or ""), installed):
                yield _ndjson(
                    {
                        "step": "profile",
                        "profile": profile_name,
                        "status": "error",
                        "error": f"{base.get('tag')} isn't downloaded, so the profile was not created.",
                    }
                )
                continue
            _write_modelfile(profile, str(base["tag"]))
            payload = create_payload(profile, str(base["tag"]))
            yield _ndjson({"step": "profile", "profile": profile_name, "status": "creating"})
            ok = True
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("POST", f"{ollama_base_url()}/api/create", json=payload) as response:
                    if response.status_code >= 400:
                        text = (await response.aread()).decode("utf-8", errors="replace")
                        ok = False
                        yield _ndjson({"step": "profile", "profile": profile_name, "status": "error", "error": text})
                    else:
                        async for line in response.aiter_lines():
                            if line.strip():
                                yield _ndjson({"step": "profile", "profile": profile_name, "status": "creating", "detail": line})
            if ok:
                yield _ndjson({"step": "profile", "profile": profile_name, "status": "ready"})

        saved = save_preferences(
            {
                "track": body.track,
                "experience_tier": track.get("experience_tier") or "simple",
                "onboarding_completed": True,
            }
        )
        yield _ndjson({"step": "done", "status": "ok", "preferences": saved})

    return StreamingResponse(stream(), media_type="application/x-ndjson")


async def _pull_tag(tag: str) -> AsyncIterator[dict[str, Any]]:
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                f"{ollama_base_url()}/api/pull",
                json={"name": tag},
            ) as response:
                if response.status_code >= 400:
                    text = (await response.aread()).decode("utf-8", errors="replace")
                    yield {"status": "error", "error": text or "Download failed."}
                    return
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        payload = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if payload.get("error"):
                        yield {"status": "error", "error": payload["error"]}
                        return
                    yield {
                        "status": payload.get("status") or "pulling",
                        "completed": payload.get("completed"),
                        "total": payload.get("total"),
                    }
    except Exception as exc:  # noqa: BLE001
        yield {"status": "error", "error": str(exc)}


async def _family_online(client: httpx.AsyncClient, family: str) -> str:
    try:
        response = await client.get(f"https://ollama.com/library/{family}")
    except Exception:  # noqa: BLE001
        return "offline"
    if response.status_code == 404:
        return "missing"
    if response.status_code < 400:
        return "ok"
    return "offline"


def _write_modelfile(profile: dict[str, Any], base_tag: str) -> None:
    MODELFILES.mkdir(parents=True, exist_ok=True)
    path = MODELFILES / f"{profile['name']}.Modelfile"
    path.write_text(render_modelfile(profile, base_tag), encoding="utf-8")


def _decorate_ps(entry: dict[str, Any], hardware: dict[str, Any]) -> dict[str, Any]:
    size = float(entry.get("size") or 0)
    size_vram = float(entry.get("size_vram") or 0)
    share = (size_vram / size) if size else None
    name = str(entry.get("name") or entry.get("model") or "")
    runtime = profile_runtime(name, load_tuning())
    spill = False
    reason = ""
    if share is not None and runtime:
        if runtime.get("full_gpu") and share < 0.98:
            spill = True
            reason = "This model is supposed to stay on the GPU, and part of it is in RAM."
        elif not runtime.get("full_gpu"):
            spill = _moe_spill(runtime["name"], share)
            if spill:
                reason = "Less of this model is on the GPU than the last time it loaded."
    suggestion = None
    if spill and runtime:
        profile = profile_by_name(runtime["name"])
        if profile:
            suggestion = _next_tune(profile)
    return {
        "name": name,
        "size": size,
        "size_vram": size_vram,
        "gpu_share": round(share, 3) if share is not None else None,
        "expires_at": entry.get("expires_at"),
        "spill": spill,
        "spill_reason": reason,
        "suggestion": suggestion,
        "vram_free_gb": hardware.get("vram_free_gb"),
    }


def _moe_spill(profile_name: str, share: float) -> bool:
    tuning = load_tuning()
    slot = dict((tuning.get("profiles") or {}).get(profile_name) or {})
    previous = slot.get("vram_share")
    spill = previous is not None and share < float(previous) * 0.85
    if previous is None or share > float(previous or 0):
        slot["vram_share"] = round(share, 3)
        profiles = tuning.setdefault("profiles", {})
        profiles[profile_name] = slot
        save_tuning(tuning)
    return spill


def _next_tune(profile: dict[str, Any]) -> dict[str, Any]:
    tuning = (load_tuning().get("profiles") or {}).get(profile["name"]) or {}
    current = int(tuning.get("num_gpu", profile.get("num_gpu") or 0))
    ladder = [12, 10, 8]
    if current in ladder:
        index = ladder.index(current)
        if index + 1 < len(ladder):
            return {
                "num_gpu": ladder[index + 1],
                "message": f"Lower GPU layers from {current} to {ladder[index + 1]}.",
            }
    current_ctx = int(profile.get("num_ctx") or 8192)
    reduced = max(2048, current_ctx // 2)
    return {
        "num_ctx": reduced,
        "message": f"Lower context from {current_ctx} to {reduced}.",
    }

