"""Workspace files for the desktop editor. Paths cannot escape the chosen folder."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ovanllama.preferences import load_preferences, save_preferences

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache", "dist", "build"}
UNREAL_GENERATED = {"Binaries", "Build", "DerivedDataCache", "Intermediate", "Saved"}


def current_root() -> Path | None:
    stored = load_preferences().get("workspace_path")
    if isinstance(stored, str) and stored:
        path = Path(stored)
        if path.is_dir():
            return path.resolve()
    return None


def set_root(path: str) -> Path:
    folder = Path(path).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError("Choose a folder that exists.")
    save_preferences({"workspace_path": str(folder)})
    return folder


def resolve_inside(relative: str, root: Path | None = None) -> Path:
    base = (root or current_root()).resolve()
    raw = (relative or "").replace("\\", "/").lstrip("/")
    target = (base / raw).resolve()
    if os.path.commonpath([str(base), str(target)]) != str(base):
        raise ValueError("That path is outside the workspace.")
    return target


def _hidden_names(root: Path) -> set[str]:
    hidden = set(SKIP)
    if any(path.suffix.lower() == ".uproject" for path in root.iterdir() if path.is_file()):
        hidden |= UNREAL_GENERATED
    return hidden


def inspect_project(root: Path | None = None) -> dict[str, Any]:
    """Name the open folder the way an IDE would: engine, module, and git branch."""
    folder = root if root is not None else current_root()
    empty: dict[str, Any] = {
        "name": "",
        "kind": "",
        "label": "",
        "engine": "",
        "branch": "",
        "modules": [],
        "markers": [],
        "root": "",
    }
    if folder is None or not folder.is_dir():
        return empty
    detected = _detect_kind(folder)
    return {
        "name": folder.name,
        "kind": detected["kind"],
        "label": detected["label"],
        "engine": detected.get("engine") or "",
        "branch": _git_branch(folder),
        "modules": detected.get("modules") or [],
        "markers": detected.get("markers") or [],
        "root": str(folder),
    }


def project_context(file: str = "", selection: str = "", query: str = "") -> str:
    """Project identity, rules, and the files that match this question."""
    from ovanllama.codebase import index_summary, retrieve, rules_text, source_map

    info = inspect_project()
    if not info["name"]:
        return ""
    lines = [
        f"Open project: {info['name']}",
        f"Kind: {info['label']}",
        f"Root: {info['root']}",
        "The workspace is the whole project folder. Answer from the indexed files, not from the single open editor.",
    ]
    if info["engine"]:
        lines.append(f"Engine: {info['engine']}")
    if info["modules"]:
        lines.append("Modules: " + ", ".join(info["modules"]))
    if info["branch"]:
        lines.append(f"Git branch: {info['branch']}")
    root = current_root()
    if root is not None:
        from ovanllama.mcpconfig import project_servers

        servers = project_servers(root)
        if servers:
            lines.append(
                "MCP servers for this folder: "
                + ", ".join(f"{item['name']} [{item['transport']}] {item['target']}" for item in servers)
            )
        count = index_summary(root)["files"]
        lines.append(f"Indexed text files: {count}")
        rules = rules_text(root)
        if rules:
            lines.append("Project rules:\n" + rules)
        relative = (file or "").strip().replace("\\", "/")
        hits = retrieve(root, query, skip={relative} if relative else set())
        if hits:
            lines.append("Files matching this question:")
            for hit in hits:
                lines.append(f"\n## {hit['path']}\n{hit['excerpt']}")
        layout = source_map(root)
    else:
        relative = (file or "").strip().replace("\\", "/")
        layout = ""
    if relative:
        lines.append(f"Active file: {relative}")
        try:
            content = read_file(relative)["content"]
        except ValueError:
            content = ""
        if content:
            if len(content) > 2500:
                content = content[:2500] + "\n…(truncated)"
            lines.append("Active file contents:\n" + content)
    picked = (selection or "").strip()
    if picked:
        if len(picked) > 1200:
            picked = picked[:1200] + "\n…(truncated)"
        lines.append("Selection:\n" + picked)
    if layout:
        lines.append("Project folders:\n" + layout)
    return "\n".join(lines)[:8000]


def _detect_kind(root: Path) -> dict[str, Any]:
    uprojects = [path for path in root.iterdir() if path.is_file() and path.suffix.lower() == ".uproject"]
    if uprojects:
        engine = ""
        modules: list[str] = []
        try:
            data = json.loads(uprojects[0].read_text(encoding="utf-8-sig"))
            engine = str(data.get("EngineAssociation") or "")
            modules = [
                str(item.get("Name"))
                for item in (data.get("Modules") or [])
                if isinstance(item, dict) and item.get("Name")
            ][:8]
        except (OSError, json.JSONDecodeError, TypeError):
            pass
        label = f"Unreal Engine {engine}" if engine else "Unreal Engine"
        return {
            "kind": "unreal",
            "label": label,
            "engine": engine,
            "modules": modules,
            "markers": [path.name for path in uprojects[:3]],
        }
    named = (
        ("package.json", "node", "Node"),
        ("pyproject.toml", "python", "Python"),
        ("requirements.txt", "python", "Python"),
        ("Cargo.toml", "rust", "Rust"),
        ("go.mod", "go", "Go"),
    )
    for filename, kind, label in named:
        if (root / filename).is_file():
            return {"kind": kind, "label": label, "markers": [filename]}
    solutions = [path.name for path in root.iterdir() if path.is_file() and path.suffix.lower() == ".sln"]
    if solutions:
        return {"kind": "dotnet", "label": "Visual Studio", "markers": solutions[:3]}
    return {"kind": "folder", "label": "Folder", "markers": []}


def _git_branch(root: Path) -> str:
    git = root / ".git"
    if git.is_file():
        text = git.read_text(encoding="utf-8", errors="replace").strip()
        if text.lower().startswith("gitdir:"):
            git = Path(text.split(":", 1)[1].strip())
    head = git / "HEAD"
    if not head.is_file():
        return ""
    text = head.read_text(encoding="utf-8", errors="replace").strip()
    if text.startswith("ref:"):
        return text.rsplit("/", 1)[-1]
    return text[:7]


def list_dir(relative: str = "") -> dict[str, Any]:
    root = current_root()
    if root is None:
        return {"root": "", "path": "", "dirs": [], "files": []}
    folder = resolve_inside(relative, root)
    if not folder.is_dir():
        raise ValueError("Not a folder.")
    hidden = _hidden_names(root)
    dirs: list[dict[str, str]] = []
    files: list[dict[str, str]] = []
    for entry in sorted(folder.iterdir(), key=lambda item: item.name.lower()):
        if entry.name in hidden or entry.name.startswith("."):
            continue
        rel = entry.relative_to(root).as_posix()
        if entry.is_dir():
            dirs.append({"name": entry.name, "path": rel})
        elif entry.is_file():
            files.append({"name": entry.name, "path": rel})
    return {
        "root": str(root),
        "path": folder.relative_to(root).as_posix() if folder != root else "",
        "dirs": dirs,
        "files": files,
    }


def read_file(relative: str) -> dict[str, Any]:
    root = current_root()
    if root is None:
        raise ValueError("Open a folder first.")
    path = resolve_inside(relative, root)
    if not path.is_file():
        raise ValueError("Not a file.")
    if path.stat().st_size > 1_000_000:
        raise ValueError("That file is too large to open in the editor.")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("That file is not UTF-8 text.") from exc
    return {"path": path.relative_to(root).as_posix(), "content": text}


def write_file(relative: str, content: str) -> dict[str, str]:
    root = current_root()
    if root is None:
        raise ValueError("Open a folder first.")
    path = resolve_inside(relative, root)
    if path.exists() and not path.is_file():
        raise ValueError("Not a file.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return {"path": path.relative_to(root).as_posix(), "saved": "true"}
