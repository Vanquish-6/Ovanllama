"""Agent modes, prompts, and multi-agent team definitions for Ovanllama."""

from __future__ import annotations

from typing import Any

ModeName = str  # chat | coding | team

CHAT_SYSTEM = (
    "You are Ovanllama, a precise local assistant. Be clear and concise. "
    "If you are unsure, say so."
)

CODING_SYSTEM = """You are Ovanllama Coding Assistant.
Help with programming: write, explain, debug, and refactor code.
Rules:
- Prefer complete, runnable code over pseudocode when asked to implement.
- Call out assumptions and edge cases briefly.
- Use fenced markdown code blocks with a language tag.
- If the user pastes an error, identify the likely cause and a fix.
- Keep explanations short unless they ask for depth."""

PLANNER_SYSTEM = """You are the Planner agent in a small coding team.
Given the user request, produce a short plan only:
1) Goal
2) Steps (numbered, concrete)
3) Files/functions likely involved (if known)
4) Risks / open questions
Do not write full code yet. Keep it under ~200 words."""

CODER_SYSTEM = """You are the Coder agent in a small coding team.
You receive the user's request and the Planner's plan.
Implement the solution:
- Write clear code in fenced markdown blocks with language tags.
- Include brief comments only where helpful.
- If something is ambiguous, pick a reasonable default and note it.
Do not restate the whole plan."""

REVIEWER_SYSTEM = """You are the Reviewer agent in a small coding team.
You receive the user request, the plan, and the coder's draft.
Review for bugs, missing edge cases, security issues, and clarity.
Output:
1) Verdict: LGTM / Needs changes
2) Issues (bullets) — or "None"
3) Suggested patches or improvements (code blocks if needed)
Be specific and concise."""

MODES: list[dict[str, Any]] = [
    {
        "id": "chat",
        "name": "Chat",
        "desc": "General-purpose conversation",
    },
    {
        "id": "coding",
        "name": "Coding",
        "desc": "Code generation, debugging, refactoring",
    },
    {
        "id": "team",
        "name": "Team",
        "desc": "Planner → Coder → Reviewer",
    },
]

TEAM_AGENTS: list[dict[str, str]] = [
    {"id": "planner", "name": "Planner", "system": PLANNER_SYSTEM},
    {"id": "coder", "name": "Coder", "system": CODER_SYSTEM},
    {"id": "reviewer", "name": "Reviewer", "system": REVIEWER_SYSTEM},
]

# Curated Ollama models with hardware tiers.
# tier: cpu (no/weak GPU), light, balanced, heavy
CURATED_MODELS: list[dict[str, Any]] = [
    {
        "id": "qwen2.5:1.5b",
        "name": "Qwen 2.5 1.5B",
        "desc": "Minimal footprint — CPU / iGPU",
        "size": "~1 GB",
        "tier": "cpu",
        "coding": False,
    },
    {
        "id": "qwen2.5-coder:1.5b",
        "name": "Qwen Coder 1.5B",
        "desc": "Minimal coding model for constrained hosts",
        "size": "~1 GB",
        "tier": "cpu",
        "coding": True,
    },
    {
        "id": "qwen2.5:3b",
        "name": "Qwen 2.5 3B",
        "desc": "Lightweight general chat",
        "size": "~2 GB",
        "tier": "light",
        "coding": False,
    },
    {
        "id": "qwen2.5-coder:3b",
        "name": "Qwen Coder 3B",
        "desc": "Lightweight coding — CPU-capable",
        "size": "~2 GB",
        "tier": "light",
        "coding": True,
    },
    {
        "id": "llama3.2:3b",
        "name": "Llama 3.2 3B",
        "desc": "Compact Meta chat model",
        "size": "~2 GB",
        "tier": "light",
        "coding": False,
    },
    {
        "id": "qwen2.5:7b",
        "name": "Qwen 2.5 7B",
        "desc": "Balanced general-purpose model",
        "size": "~4.7 GB",
        "tier": "balanced",
        "coding": False,
    },
    {
        "id": "qwen2.5-coder:7b",
        "name": "Qwen Coder 7B",
        "desc": "Strong local coding (higher RAM)",
        "size": "~4.7 GB",
        "tier": "balanced",
        "coding": True,
    },
    {
        "id": "qwen2.5:14b",
        "name": "Qwen 2.5 14B",
        "desc": "Higher quality — 16GB+ RAM recommended",
        "size": "~9 GB",
        "tier": "heavy",
        "coding": False,
    },
]

HARDWARE_PROFILES: dict[str, dict[str, Any]] = {
    "cpu": {
        "id": "cpu",
        "label": "CPU / limited GPU",
        "blurb": (
            "Prefer 1.5B–3B models. Use Qwen Coder 1.5B/3B for software tasks. "
            "Team mode is slower; consider a cloud provider for heavy workloads."
        ),
        "default_model": "qwen2.5-coder:1.5b",
        "default_chat_model": "qwen2.5:1.5b",
        "suggested_tiers": ["cpu", "light"],
    },
    "light": {
        "id": "light",
        "label": "Light laptop",
        "blurb": "3B models are recommended. 7B may run on CPU with higher latency.",
        "default_model": "qwen2.5-coder:3b",
        "default_chat_model": "qwen2.5:3b",
        "suggested_tiers": ["cpu", "light"],
    },
    "balanced": {
        "id": "balanced",
        "label": "Standard PC / GPU",
        "blurb": "7B chat and coder models are recommended.",
        "default_model": "qwen2.5-coder:7b",
        "default_chat_model": "qwen2.5:7b",
        "suggested_tiers": ["light", "balanced"],
    },
    "heavy": {
        "id": "heavy",
        "label": "High-end GPU",
        "blurb": "14B+ local models and Team mode are practical.",
        "default_model": "qwen2.5-coder:7b",
        "default_chat_model": "qwen2.5:14b",
        "suggested_tiers": ["balanced", "heavy"],
    },
}


def system_for_mode(mode: str) -> str:
    if mode == "coding":
        return CODING_SYSTEM
    return CHAT_SYSTEM


def estimate_ram_gb() -> float | None:
    """Best-effort total system RAM in GB (Windows)."""
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return round(stat.ullTotalPhys / (1024**3), 1)
    except Exception:  # noqa: BLE001
        pass
    return None


def suggest_profile(ram_gb: float | None, preferred: str | None = None) -> str:
    if preferred and preferred in HARDWARE_PROFILES:
        return preferred
    if ram_gb is None:
        return "light"
    if ram_gb < 8:
        return "cpu"
    if ram_gb < 16:
        return "light"
    if ram_gb < 32:
        return "balanced"
    return "heavy"
