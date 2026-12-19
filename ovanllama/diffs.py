"""Proposed file changes. The agent writes a patch; the person accepts or rejects it."""

from __future__ import annotations

import re
from typing import Any

from ovanllama.workspace import current_root, read_file, write_file

CHANGE_BLOCK = re.compile(
    r"```ovan-change\s*\nfile:\s*(?P<path>[^\n]+)\n<<<<<<< SEARCH\n(?P<old>.*?)=======\n(?P<new>.*?)>>>>>>> REPLACE\s*```",
    re.DOTALL,
)
SEARCH_BLOCK = re.compile(
    r"(?P<path>[^\n`]+\.[A-Za-z0-9]+)\n<<<<<<< SEARCH\n(?P<old>.*?)=======\n(?P<new>.*?)>>>>>>> REPLACE",
    re.DOTALL,
)
RUN_BLOCK = re.compile(r"```ovan-run\s*\n(?P<command>.*?)\n```", re.DOTALL)
FENCE = re.compile(r"```(?P<info>[^\n`]*)\n(?P<body>.*?)```", re.DOTALL)


def parse_reply(text: str, open_file: str = "", *, allow_full_file: bool = False) -> dict[str, Any]:
    """Pull file changes and commands out of an agent reply."""
    changes: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for match in CHANGE_BLOCK.finditer(text or ""):
        _add_change(changes, seen, match.group("path"), match.group("old"), match.group("new"))
    if not changes:
        for match in SEARCH_BLOCK.finditer(text or ""):
            _add_change(changes, seen, match.group("path"), match.group("old"), match.group("new"))
    if not changes and open_file and allow_full_file:
        fences = [item for item in FENCE.finditer(text or "") if not item.group("info").startswith("ovan-")]
        if len(fences) == 1:
            info = fences[0].group("info").strip().replace("\\", "/")
            name = open_file.replace("\\", "/").rsplit("/", 1)[-1]
            body = fences[0].group("body")
            named = name and name in info
            if body.strip() and named:
                try:
                    current = read_file(open_file)["content"]
                except ValueError:
                    current = ""
                if body.replace("\r\n", "\n") != current.replace("\r\n", "\n"):
                    _add_change(changes, seen, open_file, current, body)
    commands = []
    for match in RUN_BLOCK.finditer(text or ""):
        command = match.group("command").strip()
        if command and command not in commands:
            commands.append(command)
    return {"changes": changes, "commands": commands}


def preview(change: dict[str, str]) -> dict[str, Any]:
    """Build the old and new text that Accept would write."""
    path = _clean_path(change.get("path") or "")
    old = _normalize(change.get("old") or "")
    new = _normalize(change.get("new") or "")
    try:
        current = read_file(path)["content"]
        exists = True
    except ValueError:
        current = ""
        exists = False
    updated, error = apply_text(current, old, new, exists=exists)
    return {
        "path": path,
        "old": current if exists else old,
        "new": updated if not error else new,
        "error": error,
        "exists": exists,
    }


def apply_change(change: dict[str, str]) -> dict[str, str]:
    shown = preview(change)
    if shown["error"]:
        raise ValueError(shown["error"])
    write_file(shown["path"], shown["new"])
    return {"path": shown["path"], "saved": "true"}


def apply_text(current: str, old: str, new: str, *, exists: bool) -> tuple[str, str]:
    body = _normalize(current)
    needle = _normalize(old)
    replacement = _normalize(new)
    if not exists:
        if needle.strip():
            return "", "That file is not in the open folder."
        return replacement, ""
    if not needle:
        return replacement, ""
    count = body.count(needle)
    if count == 1:
        return body.replace(needle, replacement, 1), ""
    if count > 1:
        return "", "That old text appears more than once. Ask for a smaller change."
    loose = _loose_find(body, needle)
    if loose is None:
        return "", "The file changed, so this proposal no longer matches."
    start, end = loose
    return body[:start] + replacement + body[end:], ""


def side_by_side(old: str, new: str, limit: int = 80) -> list[dict[str, str]]:
    """Line pairs for the review pane. Unchanged lines stay unmarked."""
    import difflib

    left = _normalize(old).splitlines()
    right = _normalize(new).splitlines()
    rows: list[dict[str, str]] = []
    matcher = difflib.SequenceMatcher(a=left, b=right)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for line in left[i1:i2]:
                rows.append({"kind": "same", "old": line, "new": line})
        elif tag == "replace":
            span = max(i2 - i1, j2 - j1)
            for offset in range(span):
                rows.append(
                    {
                        "kind": "change",
                        "old": left[i1 + offset] if i1 + offset < i2 else "",
                        "new": right[j1 + offset] if j1 + offset < j2 else "",
                    }
                )
        elif tag == "delete":
            for line in left[i1:i2]:
                rows.append({"kind": "delete", "old": line, "new": ""})
        elif tag == "insert":
            for line in right[j1:j2]:
                rows.append({"kind": "insert", "old": "", "new": line})
        if len(rows) >= limit:
            rows.append({"kind": "same", "old": "…", "new": "…"})
            break
    return rows


def review_rows(old: str, new: str, context: int = 2, limit: int = 80) -> list[dict[str, str]]:
    """Keep the changed lines, plus a little surrounding context."""
    rows = side_by_side(old, new, limit=400)
    changed = [index for index, row in enumerate(rows) if row["kind"] != "same"]
    if not changed:
        return rows[:limit]
    keep: set[int] = set()
    for index in changed:
        start = max(0, index - context)
        end = min(len(rows), index + context + 1)
        keep.update(range(start, end))
    shown: list[dict[str, str]] = []
    previous = -2
    for index in sorted(keep):
        if index > previous + 1 and shown:
            shown.append({"kind": "same", "old": "…", "new": "…"})
        shown.append(rows[index])
        previous = index
        if len(shown) >= limit:
            break
    return shown


def instruction() -> str:
    return (
        "When you change a file, do not rewrite it only in chat. Emit one block per change:\n"
        "```ovan-change\n"
        "file: relative/path\n"
        "<<<<<<< SEARCH\n"
        "exact text from the file\n"
        "=======\n"
        "replacement text\n"
        ">>>>>>> REPLACE\n"
        "```\n"
        "When a command should be run in the project folder, emit:\n"
        "```ovan-run\n"
        "the command\n"
        "```\n"
        "The person accepts a change or runs a command. Do not claim the file is already saved."
    )


def _add_change(
    changes: list[dict[str, str]],
    seen: set[tuple[str, str, str]],
    path: str,
    old: str,
    new: str,
) -> None:
    clean = _clean_path(path)
    if not clean:
        return
    key = (clean, _normalize(old), _normalize(new))
    if key in seen:
        return
    seen.add(key)
    changes.append({"path": clean, "old": key[1], "new": key[2]})


def _clean_path(path: str) -> str:
    text = path.strip().strip("`").replace("\\", "/").lstrip("/")
    if text.startswith("a/") or text.startswith("b/"):
        text = text[2:]
    if not text or ".." in text.split("/"):
        return ""
    root = current_root()
    if root is None:
        return text
    return text


def _normalize(text: str) -> str:
    return (text or "").replace("\r\n", "\n")


def _loose_find(body: str, needle: str) -> tuple[int, int] | None:
    compact_body = "\n".join(line.rstrip() for line in body.splitlines())
    compact_needle = "\n".join(line.rstrip() for line in needle.splitlines())
    if not compact_needle:
        return None
    at = compact_body.find(compact_needle)
    if at < 0 or compact_body.find(compact_needle, at + 1) >= 0:
        return None
    # Map the compacted offset back by walking original lines.
    target_line = compact_body[:at].count("\n")
    lines = body.splitlines(keepends=True)
    start = sum(len(line) for line in lines[:target_line])
    taken = compact_needle.count("\n") + 1
    end = start + sum(len(line) for line in lines[target_line : target_line + taken])
    if body[start:end].endswith("\n") and not needle.endswith("\n"):
        end -= 1
    return start, end
