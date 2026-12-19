# Ovanllama

**Free local AI coding IDE for Windows. Ollama-powered. Private by default.**

Ovanllama is an open-source desktop coding assistant that runs large language models on your PC. Open a project folder, chat with a local LLM, get AI autocomplete, review proposed diffs, and keep your code on your machine.

No account. No API bill. No cloud upload required.

**[Download the Windows app](https://github.com/Vanquish-6/Ovanllama/releases)** · MIT license · Windows 10/11

![Ovanllama local AI coding IDE with project files, colored editor, agent chat, and terminal](docs/screenshots/editor.png)

## Why try it

- **Local LLM coding**, not a hosted chatbot in a browser tab
- **Ollama** models such as Qwen, running offline after download
- **AI pair programmer** that can explain a file in plain language
- **Accept / reject diffs** before anything is written to disk
- **Project-aware agent** that searches the open folder, not just one file
- **MCP servers** read from `.mcp.json` and `.cursor/mcp.json`
- **Bots and routines** for repeatable local AI workflows
- **Beginner Simple mode** and **Pro shortcuts** in the same Windows IDE

If you want a private Cursor-style workflow with local models, this is the app to try.

## Benefits

- **Your code stays on your PC.** The model reads the open folder locally. Project files are not uploaded to a hosted coding service.
- **No monthly seat.** After Ollama and the models are downloaded, chat, explain, autocomplete, and diffs run without an API bill.
- **Works offline.** Once the models are on disk, you can keep coding with the network unplugged.
- **You approve every edit.** The agent proposes a patch. Accept writes it. Reject leaves the file alone.
- **The whole folder is the project.** Answers come from matching source files, project rules, and the open editor, not from one pasted snippet.
- **Useful on day one for beginners.** Simple mode explains a file in plain language and names what the colors mean.
- **Fast enough for daily use.** A small local coder model handles Tab autocomplete while the larger chat model handles questions and patches.
- **One Windows window.** Files, agent, terminal, projects, bots, and MCP servers live in the same desktop app.

## See it work

**Local autocomplete.** A small Qwen Coder model suggests the next code. Tab keeps it.

![Local AI autocomplete suggestion in the Ovanllama editor](docs/screenshots/autocomplete.png)

**AI code review before save.** The agent proposes a change. You compare the current lines and the new lines, then Accept or Reject.

![Side-by-side AI diff review with Accept and Reject](docs/screenshots/changes.png)

**Multi-project Windows IDE.** Switch folders, keep per-project MCP servers, and stay inside one native window.

![Project switcher and MCP servers for the open folder](docs/screenshots/projects.png)

## Download and try it

1. Download the latest Windows zip from [Releases](https://github.com/Vanquish-6/Ovanllama/releases).
2. Unzip it and run `Ovanllama.exe`.
3. Leave the window open. Ovanllama sets up the local LLM for you.

Python is not required for the Windows app.

Windows SmartScreen may warn because the build is not signed yet. Choose **More info**, then **Run anyway**.

## Set up the local LLM

Ovanllama sets up the local LLM on first launch. The zip does not include the model files, because those are several gigabytes. The app installs the runtime and downloads the models.

### What happens when you open it

1. If Ollama is missing, Ovanllama downloads the official Ollama installer and opens it. Approve that installer window.
2. Ovanllama starts Ollama.
3. It downloads the chat model, then the autocomplete model.
4. The setup banner hides when the local LLM is ready.

Leave the window open. The first setup needs the network and several gigabytes of disk space.

| Model | Size | What it is for |
|---|---|---|
| `qwen3:8b` | about 5 GB | Chat, Explain, Fix, and proposed edits |
| `qwen2.5-coder:1.5b-base` | about 1 GB | Tab suggestions while you type |

If setup stops, press **Set up local AI**. The other banner buttons can start Ollama or download one model again.

### Ask it something

Open a folder, click a file, and send a question. The first reply can take a little longer while Ollama loads the model into memory. Later replies are faster.

### Which machine is enough?

| Machine | What to expect |
|---|---|
| 8 GB RAM, no discrete GPU | Autocomplete is fine. `qwen3:8b` can run on CPU, slowly. |
| 16 GB RAM or a small GPU | The starter chat model is usable for everyday questions and patches. |
| 8 GB+ VRAM | Faster replies. A larger coder model can be pulled later with `ollama pull`. |

Ovanllama talks to Ollama at `http://127.0.0.1:11434` unless `OLLAMA_HOST` is set. You do not need an OpenAI, Anthropic, or Gemini key for this local setup.

### If the local LLM does not answer

| What you see | What to do |
|---|---|
| Setup banner is still showing | Press **Set up local AI** and leave the window open. |
| Ollama installer is open | Approve it. Ovanllama waits, then downloads the models. |
| No Tab suggestions | Press **Get autocomplete**. |
| `Ollama isn't available` in chat | Press **Start Ollama**, then send the question again. |
| Download fails | Check disk space and the network, then press **Set up local AI**. |

## First session

1. **File → Open Folder** and pick a repo.
2. Click a file. Blue words are actions, orange words are quoted text, green words are notes, pale words are numbers.
3. Press **Explain this file** to learn the code before generating more of it.
4. Ask for a fix or a change. Review the patch under **Changes**.
5. Use the built-in terminal to run the project and feed the error back to the agent.

**Simple** mode teaches. **Pro** mode keeps find and shortcuts close.

| Shortcut | Action |
|---|---|
| `Ctrl+O` | Open a project folder |
| `Ctrl+S` | Save |
| `Ctrl+F` | Find in the open file |
| `Ctrl+E` | Explain the open file |
| `Ctrl+\`` | Terminal |
| `Tab` | Accept local autocomplete |
| `Esc` | Dismiss the suggestion |

## Features

**Local AI coding assistant**
Chat with an on-device model about the open project. The agent gets folder context, matching source files, and the current editor contents.

**AI code editor**
Syntax highlighting, format, and readable error lines for Python and JSON. Built for people learning to code and for people who just want the shortcut.

**Project indexing**
Each folder is its own workspace. Generated and binary directories stay out of the tree. Unreal Engine projects hide `Binaries`, `Intermediate`, `Saved`, and similar folders.

**Agent diffs**
Edits arrive as proposed patches. Nothing lands on disk until you accept it.

**Integrated terminal**
Run PowerShell in the project root. Failed commands can go straight back to Fix.

**MCP support**
Project MCP config stays with the folder. Open a different repo, get a different server list.

**Custom bots**
Save a named bot with its own instructions. Add routines for jobs you run more than once.

## Privacy

Ovanllama is a private local AI IDE. Inference goes through Ollama on your machine. Chats, bots, and the project list stay in local app data. A cloud API key is optional for the older web tools and is not required to try the desktop app.

## Keywords

local AI, local LLM, Ollama GUI, Ollama IDE, offline AI coding assistant, private AI code editor, Windows AI IDE, open source coding assistant, Qwen, Qwen Coder, AI autocomplete, local copilot alternative, MCP, AI pair programmer, on-device LLM, self-hosted coding agent

## Build from source

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

`start.ps1` opens the desktop window.

```powershell
.\.venv\Scripts\pyinstaller.exe --noconfirm Ovanllama.spec
```

Share `dist\Ovanllama\Ovanllama.exe` with the rest of that folder.

## Requirements

- Windows 10 or 11
- [Ollama](https://ollama.com/download)
- About 1–9 GB disk space for models
- Python 3.11+ only when building from source

## License

MIT. Free to use, inspect, and share.

**Try Ovanllama:** [download the Windows zip](https://github.com/Vanquish-6/Ovanllama/releases), open a folder, and ask it about your code.
