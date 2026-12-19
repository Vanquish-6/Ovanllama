"""Searchable index of a workspace, the way Cursor uses a codebase index.

The whole folder is the project. Text files are indexed, generated and binary
files are skipped, and a question pulls the matching excerpts instead of
pasting every file into the prompt.
"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path
from typing import Any

from ovanllama.workspace import SKIP, UNREAL_GENERATED

TEXT_SUFFIXES = {
    ".cpp", ".h", ".hpp", ".inl", ".cs", ".py", ".ini", ".json", ".md", ".txt",
    ".lua", ".js", ".ts", ".xml", ".yml", ".yaml", ".usf", ".ush", ".uproject",
    ".uplugin", ".mdc", ".cmd", ".ps1", ".html", ".css",
}
MAX_FILES = 4000
MAX_BYTES = 200_000
SAMPLE_CHARS = 2500
_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {"root": "", "files": []}


def index_summary(root: Path | None) -> dict[str, int]:
    if root is None:
        return {"files": 0}
    return {"files": len(_index(root)["files"])}


def retrieve(root: Path, query: str, *, skip: set[str] | None = None, limit: int = 3) -> list[dict[str, str]]:
    words = _words(query)
    if not words:
        return []
    ignored = {item.replace("\\", "/") for item in (skip or set())}
    scored: list[tuple[int, str, str]] = []
    for item in _index(root)["files"]:
        path = item["path"]
        if path in ignored:
            continue
        haystack = item["text"].lower()
        score = 0
        path_l = path.lower()
        for word in words:
            if word in path_l:
                score += 5
            score += haystack.count(word)
        if score:
            scored.append((score, path, item["text"]))
    scored.sort(key=lambda row: (-row[0], row[1]))
    hits = []
    for _score, path, text in scored[:limit]:
        hits.append({"path": path, "excerpt": _excerpt(text, words)})
    return hits


def source_map(root: Path, limit: int = 40) -> str:
    dirs: set[str] = set()
    for item in _index(root)["files"]:
        parent = str(Path(item["path"]).parent).replace("\\", "/")
        if parent == ".":
            continue
        parts = parent.split("/")
        dirs.add("/".join(parts[:3]))
    lines = sorted(dirs)
    if len(lines) > limit:
        lines = lines[:limit] + ["…"]
    return "\n".join(lines)


def rules_text(root: Path, limit: int = 900) -> str:
    chunks: list[str] = []
    rules = root / ".cursor" / "rules"
    files: list[Path] = []
    if rules.is_dir():
        files.extend(sorted(path for path in rules.iterdir() if path.is_file()))
    legacy = root / ".cursorrules"
    if legacy.is_file():
        files.append(legacy)
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        body = re.sub(r"^---\n.*?\n---\n", "", text, count=1, flags=re.DOTALL).strip()
        if not body:
            continue
        chunks.append(f"{path.name}\n{body}")
        if sum(len(part) for part in chunks) >= limit:
            break
    text = "\n\n".join(chunks).strip()
    if len(text) > limit:
        text = text[:limit] + "\n…(truncated)"
    return text


def _index(root: Path) -> dict[str, Any]:
    key = str(root.resolve())
    with _LOCK:
        if _CACHE["root"] == key and _CACHE["files"]:
            return _CACHE
        files = _scan(root)
        _CACHE["root"] = key
        _CACHE["files"] = files
        return _CACHE


def _scan(root: Path) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    skip = set(SKIP) | {"target"}
    if any(path.suffix.lower() == ".uproject" for path in root.iterdir() if path.is_file()):
        skip |= UNREAL_GENERATED | {"Content"}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in skip and not name.startswith(".")]
        for name in filenames:
            if len(found) >= MAX_FILES:
                return found
            path = Path(dirpath) / name
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if path.stat().st_size > MAX_BYTES:
                    continue
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            relative = path.relative_to(root).as_posix()
            found.append({"path": relative, "text": text[:SAMPLE_CHARS]})
    return found


def _words(query: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9_]{3,}", query.lower())][:12]


def _excerpt(text: str, words: list[str], size: int = 500) -> str:
    lower = text.lower()
    at = -1
    for word in words:
        at = lower.find(word)
        if at >= 0:
            break
    if at < 0:
        clip = text[:size]
    else:
        start = max(0, at - 120)
        clip = text[start : start + size]
    clip = clip.strip()
    if len(text) > len(clip):
        clip += "\n…"
    return clip
