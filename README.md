# Ovanllama

Local LLM workstation for Windows: Ollama-backed models, a lightweight web UI, coding assistance, and a multi-agent pipeline. Optional OpenAI, Anthropic, and Google Gemini providers for cloud fallback.

## Features

- **Chat**, **Coding**, and **Team** modes (Planner → Coder → Reviewer)
- Hardware profiles for CPU-only through high-end GPU hosts
- Curated Qwen / Qwen Coder model catalog with one-click pull
- Optional OpenAI, Anthropic, and Google Gemini providers
- Windows setup and launch scripts (`setup.ps1` / `start.ps1`)
- **Conversation history** — auto-saved chats, plans, and builds in the sidebar
- **Markdown export** of conversations to `data/exports/`

## Requirements

- Windows 10/11
- Python 3.11+
- [Ollama](https://ollama.com/download) (installed automatically by setup when `winget` is available)
- Disk space for models (approximately 1–9 GB depending on selection)

## Quick start

```powershell
# Install dependencies, configure hardware profile, pull a starter model
powershell -ExecutionPolicy Bypass -File .\setup.ps1

# Launch the API + UI (default http://127.0.0.1:7860)
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Convenience launchers: `setup.bat`, `start.bat`.

## Hardware guidance

Ollama runs on CPU; a discrete GPU is optional.

| Profile | Typical hardware | Recommended models |
|---------|------------------|--------------------|
| `cpu` | Integrated graphics / limited RAM | `qwen2.5:1.5b`, `qwen2.5-coder:1.5b` |
| `light` | 8–16 GB RAM laptop | `qwen2.5:3b`, `qwen2.5-coder:3b` |
| `balanced` | Mid-range PC or GPU | `qwen2.5:7b`, `qwen2.5-coder:7b` |
| `heavy` | High VRAM / 32 GB+ RAM | `qwen2.5:14b` and larger |

On constrained hosts:

1. Prefer 1.5B–3B models (Qwen Coder for software tasks).
2. Prefer Chat/Coding modes; Team issues three sequential model calls.
3. Use a cloud provider for larger or latency-sensitive workloads.
4. Ensure sufficient free RAM while models load.

`setup.ps1` writes `HARDWARE_PROFILE` and `DEFAULT_MODEL` to `.env`.

## Modes

| Mode | Description |
|------|-------------|
| **Chat** | General assistant |
| **Coding** | Coding-oriented system prompt; fenced code rendering in the UI |
| **Team** | Planner drafts a plan, Coder implements, Reviewer critiques |

## Configuration

Copy `.env.example` to `.env` (created automatically by setup):

```env
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
GOOGLE_API_KEY=
OLLAMA_HOST=http://127.0.0.1:11434
DEFAULT_MODEL=qwen2.5-coder:3b
HARDWARE_PROFILE=light
HOST=127.0.0.1
PORT=7860
```

API keys can also be managed from the Settings panel. Values are stored only in the local `.env` file.

## Conversations

Chats, coding sessions, and Team runs (Planner / Coder / Reviewer) are auto-saved under:

```
data/conversations/   # JSON session files
data/exports/         # Markdown exports from the Export button
```

Use **History** in the sidebar to reopen, delete, or start a new conversation. Rename sessions via the title field above the chat.

## Project layout

```
Ovanllama/
├── setup.ps1 / setup.bat    # First-time setup
├── start.ps1 / start.bat    # Runtime launcher
├── server.py                # FastAPI application
├── agents.py                # Modes, team prompts, model catalog
├── storage.py               # Conversation persistence
├── static/                  # Web UI
├── data/                    # Local conversations + exports (gitignored contents)
├── requirements.txt
└── .env.example
```

## Troubleshooting

| Issue | Resolution |
|-------|------------|
| Ollama offline in UI | Start the Ollama app, or run `ollama serve`, then refresh |
| No models listed | Pull from the UI, or `ollama pull qwen2.5-coder:3b` |
| Python not found | Install Python 3.11+ and enable PATH, then re-run setup |
| Port in use | Change `PORT` in `.env` |

## License

MIT
