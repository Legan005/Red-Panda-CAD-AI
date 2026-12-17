"""Rutas seguras de datos de usuario (%APPDATA%) y recursos (compatible con PyInstaller)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_FOLDER_NAME = "AutoCAD_AI_Assistant"


def get_app_data_dir() -> Path:
    """Devuelve %APPDATA%\\AutoCAD_AI_Assistant y asegura que exista."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata)
    else:
        base = Path.home() / "AppData" / "Roaming"
    data_dir = base / APP_FOLDER_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_config_path() -> Path:
    """Ruta al archivo de configuración local."""
    return get_app_data_dir() / "config.json"


def get_history_db_path() -> Path:
    """Ruta a la base de datos SQLite del historial."""
    return get_app_data_dir() / "historial.db"


def get_temp_lisp_dir() -> Path:
    """Carpeta para scripts .lsp temporales ejecutados en AutoCAD."""
    lisp_dir = get_app_data_dir() / "temp_lisp"
    lisp_dir.mkdir(parents=True, exist_ok=True)
    return lisp_dir


def get_studio_notes_path() -> Path:
    """Ruta al archivo de notas y estándares del despacho (notas_ia.md)."""
    return get_app_data_dir() / "notas_ia.md"


def get_captures_dir() -> Path:
    """Carpeta para capturas temporales de la vista de AutoCAD."""
    cap_dir = get_app_data_dir() / "captures"
    cap_dir.mkdir(parents=True, exist_ok=True)
    return cap_dir


def get_agent_workspace_dir() -> Path:
    """Espacio de trabajo dedicado para agentes CLI (Antigravity, Claude Code, Codex, OpenCode)."""
    ws_dir = get_app_data_dir() / "agent_workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    return ws_dir


def get_backups_dir() -> Path:
    """Carpeta de respaldos rápidos .dwg creados antes de cambios grandes."""
    bdir = get_app_data_dir() / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    return bdir


def get_worker_executable() -> Path:
    """Devuelve el binario de consola fiable para subprocesos stdio (--cad-worker, --pick-files, --mcp-server)."""
    exe = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        helper = exe.with_name("RedPandaWorker.exe")
        return helper if helper.exists() else exe
    py_console = exe.with_name("python.exe")
    return py_console if py_console.exists() else exe


def get_resource_path(relative_path: str) -> Path:
    """Resuelve rutas de recursos (ui/, etc.) tanto en desarrollo como empaquetado con PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    else:
        base_path = Path(__file__).resolve().parent.parent
    return base_path / relative_path
