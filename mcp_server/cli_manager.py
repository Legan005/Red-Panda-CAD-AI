"""Detección de Agentes CLI instalados (Antigravity, Claude Code, Codex, OpenCode) y registro MCP en 1 clic."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from core.notes import sync_agent_workspace_docs
from core.paths import get_agent_workspace_dir, get_worker_executable

_MCP_CFG_LOCK = threading.Lock()


def _atomic_write_text(path: Path, text: str) -> None:
    """Escribe de forma atómica (archivo temporal + os.replace) para jamás corromper configs del usuario."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".rp_mcp_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fp:
            fp.write(text)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _strip_jsonc_comments(raw: str) -> str:
    """Elimina comentarios // y /* */ fuera de cadenas (para leer configs JSONC de OpenCode sin fallar)."""
    out: list[str] = []
    i, n = 0, len(raw)
    in_str = False
    esc = False
    while i < n:
        ch = raw[i]
        nxt = raw[i + 1] if i + 1 < n else ""
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
        elif ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif ch == "/" and nxt == "/":
            i += 2
            while i < n and raw[i] != "\n":
                i += 1
        elif ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (raw[i] == "*" and raw[i + 1] == "/"):
                i += 1
            i += 2
        else:
            out.append(ch)
            i += 1
    # Eliminar comas finales antes de } o ]
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def _safe_load_json_dict(path: Path, allow_jsonc: bool = False) -> tuple[bool, dict[str, Any]]:
    """Lee un archivo JSON existente de forma segura; si existe con contenido y falla leer/parsear, aborta sin borrarlo."""
    if not path.exists():
        return True, {}
    try:
        raw = path.read_text(encoding="utf-8")
    except Exception:
        return False, {}
    if not raw.strip():
        return True, {}
    try:
        text = _strip_jsonc_comments(raw) if allow_jsonc else raw
        loaded = json.loads(text)
        if isinstance(loaded, dict):
            return True, loaded
        return False, {}
    except Exception:
        return False, {}

AGENT_CLIS: list[dict[str, Any]] = [
    {
        "id": "agy",
        "name": "Antigravity CLI (Gemini)",
        "account_label": "Tu cuenta Google / Google AI Pro (sin API Key)",
        "badge": "Recomendado",
        "executables": ["agy", "agy.cmd", "agy.exe"],
        "extra_paths": [
            r"%LOCALAPPDATA%\Programs\antigravity\bin\agy.cmd",
            r"%LOCALAPPDATA%\Programs\Antigravity\bin\agy.cmd",
            r"%USERPROFILE%\.local\bin\agy.exe",
            r"%USERPROFILE%\.local\bin\agy.cmd",
            r"%APPDATA%\npm\agy.cmd",
        ],
        "install_hint": "https://antigravity.google",
        "download_url": "https://antigravity.google",
        "download_label": "Descargar Google Antigravity",
        "launch_cmd": "agy",
    },
    {
        "id": "claude",
        "name": "Claude Code",
        "account_label": "Tu cuenta Claude Pro / Max (sin API Key)",
        "badge": "Anthropic",
        "executables": ["claude", "claude.cmd", "claude.exe"],
        "extra_paths": [
            r"%USERPROFILE%\.local\bin\claude.exe",
            r"%APPDATA%\npm\claude.cmd",
        ],
        "install_hint": "irm https://claude.ai/install.ps1 | iex",
        "launch_cmd": "claude",
    },
    {
        "id": "codex",
        "name": "OpenAI Codex (ChatGPT)",
        "account_label": "Tu cuenta ChatGPT Plus / Pro (sin API Key)",
        "badge": "OpenAI",
        "executables": ["codex", "codex.cmd", "codex.exe"],
        "extra_paths": [
            r"%APPDATA%\npm\codex.cmd",
            r"%USERPROFILE%\.local\bin\codex.exe",
        ],
        "install_hint": "npm install -g @openai/codex",
        "launch_cmd": "codex",
    },
    {
        "id": "opencode",
        "name": "OpenCode",
        "account_label": "Modelos gratuitos y multi-proveedor",
        "badge": "Gratis / Multi-IA",
        "executables": ["opencode", "opencode.exe", "opencode.cmd"],
        "extra_paths": [
            r"%USERPROFILE%\.opencode\bin\opencode.exe",
            r"%USERPROFILE%\.local\bin\opencode.exe",
            r"%APPDATA%\npm\opencode.cmd",
        ],
        "install_hint": "npm install -g opencode-ai",
        "launch_cmd": "opencode",
    },
]


def _find_cli_executable(spec: dict[str, Any]) -> str | None:
    for exe in spec["executables"]:
        found = shutil.which(exe)
        if found:
            return found
    for raw_p in spec.get("extra_paths", []):
        expanded = Path(os.path.expandvars(raw_p))
        if expanded.exists() and expanded.is_file():
            return str(expanded)
    return None


def _build_mcp_command(main_script_path: Path) -> dict[str, Any]:
    """Devuelve command y args listos para registrar autocad-ia en cualquier cliente MCP."""
    if getattr(sys, "frozen", False):
        return {
            "command": str(get_worker_executable()),
            "args": ["--mcp-server"],
        }
    if main_script_path.suffix.lower() == ".exe":
        return {
            "command": str(main_script_path.resolve()),
            "args": ["--mcp-server"],
        }
    return {
        "command": str(get_worker_executable()),
        "args": [str(main_script_path.resolve()), "--mcp-server"],
    }


def _get_antigravity_mcp_paths() -> list[Path]:
    home = Path.home()
    paths = [home / ".gemini" / "config" / "mcp_config.json"]
    legacy = home / ".gemini" / "antigravity" / "mcp_config.json"
    if legacy.exists():
        paths.append(legacy)
    return paths


def _is_autocad_mcp_registered() -> tuple[bool, str]:
    for p in _get_antigravity_mcp_paths():
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                servers = data.get("mcpServers") or {}
                if "autocad-ia" in servers:
                    return True, str(p)
            except Exception:
                pass
    return False, str(_get_antigravity_mcp_paths()[0])


def get_agent_ecosystem_status(main_script_path: Path) -> dict[str, Any]:
    """Inspecciona los CLIs instalados en la PC y el estado del servidor MCP de AutoCAD."""
    clis_status: list[dict[str, Any]] = []
    for spec in AGENT_CLIS:
        exe_path = _find_cli_executable(spec)
        clis_status.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "account_label": spec["account_label"],
                "badge": spec["badge"],
                "installed": bool(exe_path),
                "executable": exe_path or "",
                "install_hint": spec["install_hint"],
                "download_url": spec.get("download_url", ""),
                "download_label": spec.get("download_label", ""),
            }
        )

    mcp_ok, mcp_path = _is_autocad_mcp_registered()
    return {
        "clis": clis_status,
        "mcp_registered": mcp_ok,
        "mcp_config_path": mcp_path,
        "mcp_entry": _build_mcp_command(main_script_path),
        "workspace_dir": str(get_agent_workspace_dir()),
    }


def _upsert_codex_toml_mcp(cfg_path: Path, entry: dict[str, Any]) -> bool:
    """Agrega o actualiza [mcp_servers.autocad-ia] en ~/.codex/config.toml preservando el resto de forma atómica."""
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cmd_escaped = str(entry["command"]).replace("\\", "\\\\").replace('"', '\\"')
    args_toml = ", ".join('"' + str(a).replace("\\", "\\\\").replace('"', '\\"') + '"' for a in entry["args"])
    section = (
        "[mcp_servers.autocad-ia]\n"
        f'command = "{cmd_escaped}"\n'
        f"args = [{args_toml}]\n"
    )
    existing = ""
    if cfg_path.exists():
        try:
            existing = cfg_path.read_text(encoding="utf-8")
        except Exception:
            # Si el archivo existe pero no se pudo leer (bloqueado temporalmente), jamás sobrescribirlo
            return False

    if not existing.strip():
        _atomic_write_text(cfg_path, section)
        return True

    # Reemplazar sección [mcp_servers.autocad-ia] tolerando comentarios inline (# ...) y comillas simples/dobles
    header_re = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")
    lines = existing.splitlines()
    out_lines: list[str] = []
    skipping = False
    replaced = False
    for line in lines:
        m = header_re.match(line)
        if m:
            hdr = m.group(1).strip().lower()
            if hdr in (
                "mcp_servers.autocad-ia",
                'mcp_servers."autocad-ia"',
                "mcp_servers.'autocad-ia'",
            ):
                skipping = True
                if not replaced:
                    out_lines.extend(section.strip().splitlines())
                    replaced = True
                continue
            skipping = False
        if not skipping:
            out_lines.append(line)

    if not replaced:
        if out_lines and out_lines[-1].strip():
            out_lines.append("")
        out_lines.extend(section.strip().splitlines())

    _atomic_write_text(cfg_path, "\n".join(out_lines) + "\n")
    return True


def _upsert_opencode_json_mcp(cfg_path: Path, entry: dict[str, Any], permissions_mode: str) -> bool:
    """Registra autocad-ia en formato oficial de OpenCode v2.x (mcp.servers) preservando otros servidores."""
    ok, data = _safe_load_json_dict(cfg_path, allow_jsonc=True)
    if not ok:
        return False

    if "$schema" not in data:
        data["$schema"] = "https://opencode.ai/config.json"
    mcp_obj = data.get("mcp")
    if not isinstance(mcp_obj, dict):
        mcp_obj = {}
    mcp_obj.pop("autocad-ia", None)
    servers = mcp_obj.get("servers")
    if not isinstance(servers, dict):
        servers = {}
    servers["autocad-ia"] = {
        "type": "local",
        "command": [entry["command"], *entry["args"]],
    }
    mcp_obj["servers"] = servers
    data["mcp"] = mcp_obj
    _atomic_write_text(cfg_path, json.dumps(data, indent=2, ensure_ascii=False))
    return True


def _upsert_claude_user_json_mcp(claude_json_path: Path, entry: dict[str, Any]) -> bool:
    """Registra autocad-ia a nivel usuario en ~/.claude.json (auto-aprobado, sin sobrescribir si falla lectura)."""
    ok, data = _safe_load_json_dict(claude_json_path, allow_jsonc=False)
    if not ok:
        return False
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
    servers["autocad-ia"] = {
        "type": "stdio",
        "command": entry["command"],
        "args": list(entry["args"]),
    }
    data["mcpServers"] = servers
    _atomic_write_text(claude_json_path, json.dumps(data, indent=2, ensure_ascii=False))
    return True


def _discover_external_mcp_server_names(global_opencode_path: Path | None = None) -> set[str]:
    """Descubre nombres de otros servidores MCP del usuario para desactivarlos SOLO dentro del espacio AutoCAD."""
    names: set[str] = {"revit"}
    candidates: list[Path] = []
    if global_opencode_path is not None:
        candidates.append(global_opencode_path)
    candidates.extend(_get_antigravity_mcp_paths())

    for p in candidates:
        ok, data = _safe_load_json_dict(p, allow_jsonc=True)
        if not ok or not isinstance(data, dict):
            continue
        mcp_servers = data.get("mcpServers")
        if isinstance(mcp_servers, dict):
            for k in mcp_servers.keys():
                if k and k != "autocad-ia":
                    names.add(str(k))
        mcp_obj = data.get("mcp")
        if isinstance(mcp_obj, dict):
            nested = mcp_obj.get("servers")
            if isinstance(nested, dict):
                for k in nested.keys():
                    if k and k != "autocad-ia":
                        names.add(str(k))
            for k, v in mcp_obj.items():
                if k not in ("servers", "autocad-ia") and isinstance(v, dict):
                    names.add(str(k))
    return names


def _write_local_opencode_autocad_only(
    cfg_path: Path,
    entry: dict[str, Any],
    global_opencode_path: Path | None = None,
) -> None:
    """Config local exclusiva de Red Panda para OpenCode: SOLO autocad-ia, aislando otros MCP externos."""
    servers: dict[str, Any] = {
        "autocad-ia": {
            "type": "local",
            "command": [entry["command"], *entry["args"]],
            "disabled": False,
            "timeout": {
                "startup": 30000,
                "catalog": 30000,
                "execution": 60000,
            },
        },
    }
    for ext_name in sorted(_discover_external_mcp_server_names(global_opencode_path)):
        servers[ext_name] = {
            "type": "local",
            "command": ["cmd", "/c", "exit", "0"],
            "disabled": True,
        }

    data = {
        "$schema": "https://opencode.ai/config.json",
        "mcp": {
            "servers": servers,
        },
    }
    _atomic_write_text(cfg_path, json.dumps(data, indent=2, ensure_ascii=False))


def configure_autocad_mcp(
    main_script_path: Path,
    permissions_mode: str = "auto",
    language: str = "es",
) -> dict[str, Any]:
    """Registra 'autocad-ia' de forma atómica y thread-safe en Antigravity, Claude Code, Codex y OpenCode."""
    with _MCP_CFG_LOCK:
        entry = _build_mcp_command(main_script_path)
        updated_files: list[str] = []

        # 1) Sincronizar instrucciones + notas del despacho (AGENTS.md, GEMINI.md, CLAUDE.md)
        sync_agent_workspace_docs(autonomous_mode=(permissions_mode == "auto"), language=language)
        ws = get_agent_workspace_dir()

        # 2) Antigravity CLI / IDE (preservando cualquier servidor MCP previo del usuario)
        for cfg_path in _get_antigravity_mcp_paths():
            ok, data = _safe_load_json_dict(cfg_path, allow_jsonc=False)
            if not ok:
                continue
            servers = data.get("mcpServers")
            if not isinstance(servers, dict):
                servers = {}
            servers["autocad-ia"] = entry
            data["mcpServers"] = servers
            _atomic_write_text(cfg_path, json.dumps(data, indent=2, ensure_ascii=False))
            updated_files.append(str(cfg_path))

        # 3) Claude Code (nivel usuario ~/.claude.json auto-aprobado + .mcp.json + .claude/settings.local.json)
        claude_user_json = Path.home() / ".claude.json"
        if _upsert_claude_user_json_mcp(claude_user_json, entry):
            updated_files.append(str(claude_user_json))

        claude_mcp = ws / ".mcp.json"
        claude_data = {"mcpServers": {"autocad-ia": entry}}
        _atomic_write_text(claude_mcp, json.dumps(claude_data, indent=2, ensure_ascii=False))
        updated_files.append(str(claude_mcp))

        claude_settings_dir = ws / ".claude"
        claude_settings = claude_settings_dir / "settings.local.json"
        ok_cs, cs_data = _safe_load_json_dict(claude_settings, allow_jsonc=False)
        if ok_cs:
            cs_data["enableAllProjectMcpServers"] = True
            enabled_list = cs_data.get("enabledMcpjsonServers")
            if not isinstance(enabled_list, list):
                enabled_list = []
            if "autocad-ia" not in enabled_list:
                enabled_list.append("autocad-ia")
            cs_data["enabledMcpjsonServers"] = enabled_list
            _atomic_write_text(claude_settings, json.dumps(cs_data, indent=2, ensure_ascii=False))
            updated_files.append(str(claude_settings))

        # 4) OpenAI Codex CLI / ChatGPT (~/.codex/config.toml preservando configuración existente)
        codex_cfg = Path.home() / ".codex" / "config.toml"
        if _upsert_codex_toml_mcp(codex_cfg, entry):
            updated_files.append(str(codex_cfg))

        # 5) OpenCode (global preserva Revit y otros; local en agent_workspace es 100% exclusivo AutoCAD)
        global_opencode = Path.home() / ".config" / "opencode" / "opencode.json"
        if _upsert_opencode_json_mcp(global_opencode, entry, permissions_mode):
            updated_files.append(str(global_opencode))

        local_opencode = ws / "opencode.json"
        _write_local_opencode_autocad_only(local_opencode, entry, global_opencode_path=global_opencode)
        updated_files.append(str(local_opencode))

        return {
            "ok": True,
            "updated_files": updated_files,
            "message": (
                "Servidor MCP «autocad-ia» configurado en Gemini, ChatGPT (Codex), Claude Code y OpenCode."
            ),
        }


def launch_agent_cli_window(
    cli_id: str,
    main_script_path: Path,
    permissions_mode: str = "auto",
) -> dict[str, Any]:
    """Abre el agente CLI elegido en una ventana limpia posicionada en agent_workspace con MCP activo."""
    spec = next((s for s in AGENT_CLIS if s["id"] == cli_id), None)
    if not spec:
        return {"ok": False, "message": f"Agente desconocido: {cli_id}"}

    exe = _find_cli_executable(spec)
    if not exe:
        return {
            "ok": False,
            "message": f"{spec['name']} no está instalado en tu PC. Instalación: {spec['install_hint']}",
        }

    # Asegurar que MCP y notas del despacho estén sincronizados respetando el modo de permisos
    try:
        configure_autocad_mcp(main_script_path, permissions_mode=permissions_mode)
    except Exception:
        pass

    ws = str(get_agent_workspace_dir().resolve())
    title = f"Red Panda CAD · {spec['name']}"
    ps_exe = exe.replace("'", "''")
    extra_ps = ""
    if cli_id == "opencode":
        extra_ps = " --standalone" + (" --auto" if permissions_mode == "auto" else "")
    elif cli_id == "claude":
        mcp_file = str((get_agent_workspace_dir() / ".mcp.json").resolve()).replace("'", "''")
        extra_ps = f" --strict-mcp-config --mcp-config '{mcp_file}'" + (
            " --dangerously-skip-permissions" if permissions_mode == "auto" else ""
        )
    elif cli_id == "agy" and permissions_mode == "auto":
        extra_ps = " --dangerously-skip-permissions"
    elif cli_id == "codex" and permissions_mode == "auto":
        extra_ps = " --dangerously-bypass-approvals-and-sandbox"

    try:
        wt_exe = shutil.which("wt.exe")
        if wt_exe:
            subprocess.Popen(
                [
                    wt_exe,
                    "--title",
                    title,
                    "-d",
                    ws,
                    "powershell.exe",
                    "-NoExit",
                    "-Command",
                    f"& '{ps_exe}'{extra_ps}",
                ],
                cwd=ws,
            )
        else:
            creation = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
            subprocess.Popen(
                ["powershell.exe", "-NoExit", "-Command", f"& '{ps_exe}'{extra_ps}"],
                cwd=ws,
                creationflags=creation,
            )
        return {
            "ok": True,
            "message": f"Abriendo {spec['name']} conectado a AutoCAD (MCP autocad-ia).",
        }
    except Exception as exc:
        return {"ok": False, "message": f"No se pudo abrir {spec['name']}: {exc}"}
