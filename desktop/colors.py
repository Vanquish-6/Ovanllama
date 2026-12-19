"""Color, format, and explain code for someone who is learning."""

from __future__ import annotations

import ast
import json

KEYWORDS = {
    "py": {
        "def", "class", "if", "else", "elif", "for", "while", "return", "import",
        "from", "as", "try", "except", "finally", "with", "True", "False", "None",
        "and", "or", "not", "in", "pass", "raise", "lambda", "yield", "async", "await",
        "break", "continue",
    },
    "js": {
        "function", "const", "let", "var", "if", "else", "for", "while", "return",
        "import", "from", "export", "class", "new", "true", "false", "null",
        "async", "await", "try", "catch", "throw",
    },
    "cs": {
        "class", "public", "private", "void", "int", "string", "if", "else", "for",
        "foreach", "while", "return", "new", "true", "false", "null", "using", "namespace",
    },
    "cpp": {
        "class", "struct", "if", "else", "for", "while", "return", "int", "void",
        "bool", "true", "false", "nullptr", "include", "public", "private",
    },
}

LEGEND = "Blue words are actions. Orange words are text in quotes. Green words are notes. Pale words are numbers."


def language_for(path: str) -> str:
    suffix = path.lower().rsplit(".", 1)[-1] if "." in path else ""
    return {
        "py": "py",
        "js": "js",
        "ts": "js",
        "json": "json",
        "uproject": "json",
        "uplugin": "json",
        "cs": "cs",
        "cpp": "cpp",
        "cc": "cpp",
        "h": "cpp",
        "hpp": "cpp",
        "ini": "ini",
        "css": "js",
        "html": "js",
        "xml": "js",
        "md": "md",
    }.get(suffix, "")


def tokens(text: str, language: str) -> list[tuple[int, int, str]]:
    """Return colored slices. Gaps are ordinary words."""
    keywords = KEYWORDS.get(language, set())
    comment = "#" if language == "py" else "//"
    found: list[tuple[int, int, str]] = []
    i = 0
    length = len(text)
    while i < length:
        if language != "json" and text.startswith(comment, i):
            end = text.find("\n", i)
            end = length if end < 0 else end
            found.append((i, end, "note"))
            i = end
            continue
        if text[i] in "\"'":
            quote = text[i]
            end = i + 1
            while end < length and text[end] != quote:
                if text[end] == "\\":
                    end += 2
                    continue
                if text[end] == "\n":
                    break
                end += 1
            end = min(length, end + 1)
            found.append((i, end, "text"))
            i = end
            continue
        if text[i].isdigit():
            end = i + 1
            while end < length and (text[end].isdigit() or text[end] == "."):
                end += 1
            found.append((i, end, "number"))
            i = end
            continue
        if text[i].isalpha() or text[i] == "_":
            end = i + 1
            while end < length and (text[end].isalnum() or text[end] == "_"):
                end += 1
            if text[i:end] in keywords:
                found.append((i, end, "action"))
            i = end
            continue
        i += 1
    return found


def find_error(text: str, language: str) -> str:
    if language == "py":
        try:
            ast.parse(text)
        except SyntaxError as exc:
            line = exc.lineno or 1
            return f"Line {line}: Python could not read this. {exc.msg}."
        return ""
    if language == "json":
        try:
            json.loads(text or "null")
        except json.JSONDecodeError as exc:
            return f"Line {exc.lineno}: this list of data is broken. {exc.msg}."
        return ""
    return ""


def format_code(text: str, language: str) -> str:
    if language == "json":
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            return text
        return json.dumps(value, indent=2) + "\n"
    lines = text.replace("\t", "    ").splitlines()
    cleaned = [line.rstrip() for line in lines]
    body = "\n".join(cleaned)
    if body and not body.endswith("\n"):
        body += "\n"
    return body
