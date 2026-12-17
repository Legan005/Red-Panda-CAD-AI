# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec para Red Panda CAD AI Assistant (GUI + Worker stdio compartiendo _internal)."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "ui"), "ui"),
    (str(ROOT / "assets"), "assets"),
]
binaries = []
hiddenimports = [
    "win32com",
    "win32com.client",
    "win32com.gen_py",
    "pythoncom",
    "pywintypes",
    "websockets",
    "websockets.asyncio",
    "websockets.asyncio.server",
    "google.genai",
    "openai",
    "anthropic",
    "httpx",
    "PIL",
    "PIL.Image",
    "PIL.ImageGrab",
    "pypdf",
    "openpyxl",
    "docx",
    "cad.com_worker",
    "cad.autocad_client",
    "cad.lisp_runner",
    "cad.bridge",
    "mcp_server.autocad_mcp",
    "mcp_server.cli_manager",
    "core.api_server",
    "core.pty_manager",
    "core.version",
    "providers.factory",
    "providers.gemini_provider",
    "providers.openai_compat",
    "providers.anthropic_provider",
]

for pkg in ("webview", "winpty", "pythonnet", "clr_loader"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

block_cipher = None

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "numpy", "scipy", "pandas", "pytest", "IPython"],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# 1) Aplicación principal GUI (sin consola negra al abrir desde AutoCAD)
exe_gui = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RedPandaCADAI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT / "assets" / "red_panda.ico"),
)

# 2) Worker stdio de consola oculto (100% fiable para --cad-worker, --pick-files y --mcp-server)
exe_worker = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RedPandaWorker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    icon=str(ROOT / "assets" / "red_panda.ico"),
)

coll = COLLECT(
    exe_gui,
    exe_worker,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="RedPandaCADAI",
)
