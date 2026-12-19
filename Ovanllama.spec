# -*- mode: python ; coding: utf-8 -*-
"""Windows app folder. The file to double-click is dist/Ovanllama/Ovanllama.exe."""

from PyInstaller.utils.hooks import collect_all

datas = [
    ("static", "static"),
    ("ovanllama/registry", "ovanllama/registry"),
    (".env.example", "."),
]
binaries = []
hiddenimports = [
    "agents",
    "storage",
    "dotenv",
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "webview",
    "clr",
    "httpx",
    "anyio",
    "desktop.colors",
    "ovanllama.diffs",
    "ovanllama.shell",
    "ovanllama.complete",
    "ovanllama.bots",
    "ovanllama.routines",
    "ovanllama.projects",
    "ovanllama.mcpconfig",
]
for package in ("webview", "pythonnet"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

a = Analysis(
    ["desktop/app.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Ovanllama",
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="Ovanllama",
)
