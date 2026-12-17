"""Servidor HTTP local en 127.0.0.1 para servir la UI y la API sin bloqueos de pythonnet/evaluate_js."""

from __future__ import annotations

import base64
import json
import mimetypes
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cad.bridge import AutoCADWorkerBridge
from core.attachments import process_file_from_base64, process_file_from_path
from core.config import ConfigManager, detect_system_language
from core.history import HistoryStore
from core.notes import read_studio_notes, save_studio_notes, sync_agent_workspace_docs
from core.paths import (
    get_app_data_dir,
    get_backups_dir,
    get_captures_dir,
    get_resource_path,
    get_studio_notes_path,
    get_worker_executable,
)
from core.version import APP_VERSION, check_latest_release, get_github_repo_url
from core.prompts import (
    SYSTEM_PROMPT,
    build_cad_context_block,
    build_studio_notes_block,
    get_system_prompt,
)
from core.pty_manager import PtyWebSocketManager
from core.win32_utils import (
    find_autocad_main_hwnd,
    find_window_handle_by_title,
    hide_window_from_taskbar,
    is_autocad_or_assistant_foreground,
    is_window_minimized,
    is_window_visible,
    post_close_window,
    set_window_topmost,
    show_window_async,
)
from mcp_server.cli_manager import (
    configure_autocad_mcp,
    get_agent_ecosystem_status,
    launch_agent_cli_window,
)
from providers.factory import create_provider, get_fallback_models, get_provider_catalog


def _log_runtime(msg: str) -> None:
    try:
        log_path = get_app_data_dir() / "runtime.log"
        stamp = time.strftime("%H:%M:%S")
        with log_path.open("a", encoding="utf-8") as fp:
            fp.write(f"[{stamp}] {msg}\n")
    except Exception:
        pass


class AssistantBackend:
    """Lógica de negocio de la aplicación (hilo-segura, accesible vía HTTP local)."""

    def __init__(self, main_script_path: Path, window_title: str) -> None:
        self._main_script_path = main_script_path
        self.config_mgr = ConfigManager()
        self.history = HistoryStore()
        self.cad = AutoCADWorkerBridge(main_script_path)
        self.pty = PtyWebSocketManager(main_script_path)
        self.window_title = window_title
        self._hwnd: int = 0
        self._lock = threading.Lock()
        self._pending_attachments: dict[str, dict[str, Any]] = {}
        self._dropped_paths_queue: list[str] = []
        self._jobs: dict[str, dict[str, Any]] = {}
        self._update_info: dict[str, Any] = {
            "current": APP_VERSION,
            "available": False,
            "latest": APP_VERSION,
            "url": "",
        }
        self._stop_event = threading.Event()
        self._last_topmost_applied: bool | None = None
        self._taskbar_hide_ticks: int = 0
        self._was_visible: bool = False
        self._linked_to_autocad: bool = False
        self._acad_missing_since: float | None = None
        self._hidden_with_autocad: bool = False
        self._pin_thread = threading.Thread(target=self._pin_monitor_loop, daemon=True)
        self._pin_thread.start()
        self._update_thread = threading.Thread(target=self._check_updates_bg, daemon=True)
        self._update_thread.start()

    def _check_updates_bg(self) -> None:
        try:
            self._update_info = check_latest_release(timeout_s=4.0)
        except Exception:
            pass

    def _pin_monitor_loop(self) -> None:
        """Oculta Red Panda de la barra de tareas, lo sincroniza con AutoCAD (minimizar/restaurar/cerrar) y gestiona el pin."""
        while not self._stop_event.wait(0.35):
            try:
                hwnd = self._get_hwnd()
                if not hwnd:
                    continue

                currently_visible = is_window_visible(hwnd)

                # 1) Mantener Red Panda fuera de la barra de tareas de Windows (sin ícono extra abajo)
                if currently_visible and (not self._was_visible or self._taskbar_hide_ticks < 3):
                    hide_window_from_taskbar(hwnd)
                    self._taskbar_hide_ticks += 1
                self._was_visible = currently_visible

                # Si el usuario pulsa minimizar (_) en Red Panda, ocultarlo limpiamente (se vuelve a abrir desde el botón de AutoCAD)
                if currently_visible and is_window_minimized(hwnd):
                    show_window_async(hwnd, show=False)
                    self._was_visible = False
                    continue

                # 2) Sincronización de ciclo de vida con AutoCAD (minimizar/restaurar/cerrar juntos)
                acad_hwnd = find_autocad_main_hwnd()
                if acad_hwnd:
                    self._linked_to_autocad = True
                    self._acad_missing_since = None
                    if is_window_minimized(acad_hwnd):
                        if not self._hidden_with_autocad and currently_visible:
                            show_window_async(hwnd, show=False)
                            self._hidden_with_autocad = True
                            self._was_visible = False
                        continue
                    elif self._hidden_with_autocad:
                        show_window_async(hwnd, show=True, activate=False)
                        hide_window_from_taskbar(hwnd)
                        self._hidden_with_autocad = False
                        self._was_visible = True
                        currently_visible = True
                elif self._linked_to_autocad:
                    # Si AutoCAD se cerró por completo durante >2.5s, cerrar Red Panda automáticamente con él
                    now = time.monotonic()
                    if self._acad_missing_since is None:
                        self._acad_missing_since = now
                    elif (now - self._acad_missing_since) >= 2.5:
                        post_close_window(hwnd)
                        break

                if not currently_visible:
                    continue

                # 3) Pin inteligente (flotar SOLO sobre AutoCAD cuando pin_mode == 'auto')
                cfg = self.config_mgr.get_all()
                mode = str(cfg.get("pin_mode") or ("always" if cfg.get("always_on_top", True) else "off"))
                if mode != "auto":
                    continue
                should_be_top = is_autocad_or_assistant_foreground(self.window_title, hwnd)
                if should_be_top != self._last_topmost_applied:
                    set_window_topmost(hwnd, should_be_top)
                    self._last_topmost_applied = should_be_top
            except Exception:
                pass

    def set_hwnd(self, hwnd: int) -> None:
        if hwnd:
            self._hwnd = int(hwnd)

    def _get_hwnd(self) -> int:
        if not self._hwnd:
            self._hwnd = find_window_handle_by_title(self.window_title)
        return self._hwnd

    def push_native_dropped_paths(self, paths: list[str]) -> None:
        with self._lock:
            self._dropped_paths_queue.extend(paths)

    def shutdown(self) -> None:
        self._stop_event.set()
        self.pty.shutdown_all()
        self.cad.shutdown()

    # ---- Arranque y configuración ----
    def bootstrap(self) -> dict[str, Any]:
        cfg = self.config_mgr.get_all()
        catalog = get_provider_catalog()
        models_by_provider: dict[str, list[str]] = {}
        for item in catalog:
            pid = item["id"]
            cached = cfg.get("providers", {}).get(pid, {}).get("models_cache") or []
            models_by_provider[pid] = cached if cached else get_fallback_models(pid)

        conversations = self.history.list_conversations()
        initial_conv_id = conversations[0]["id"] if conversations else None
        initial_messages = self.history.get_messages(initial_conv_id) if initial_conv_id else []

        lang = self.get_active_language()
        return {
            "config": cfg,
            "language": lang,
            "github_repo_url": get_github_repo_url(),
            "catalog": catalog,
            "models_by_provider": models_by_provider,
            "conversations": conversations,
            "initial_conversation_id": initial_conv_id,
            "initial_messages": initial_messages,
            "appdata_dir": str(get_app_data_dir()),
            "ws_port": self.pty.port,
            "agent_status": self.get_agent_status(),
            "active_pty_sessions": self.pty.get_active_sessions(),
            "app_version": APP_VERSION,
            "update_info": self._update_info,
        }

    def get_active_language(self) -> str:
        raw = str(self.config_mgr.get_all().get("language") or "").strip().lower()
        if raw in ("es", "en"):
            return raw
        return detect_system_language()

    def set_language(self, language: str) -> dict[str, Any]:
        clean = "en" if str(language or "").strip().lower() == "en" else "es"
        updated = self.config_mgr.update({"language": clean})
        perm_mode = str(updated.get("cli_permissions") or "auto")
        try:
            sync_agent_workspace_docs(autonomous_mode=(perm_mode == "auto"), language=clean)
        except Exception:
            pass
        return {
            "ok": True,
            "language": clean,
            "config": updated,
            "message": "Language changed to English." if clean == "en" else "Idioma cambiado a Español.",
        }

    def test_connection(self, payload: dict[str, Any]) -> dict[str, Any]:
        provider_id = str(payload.get("provider_id", "gemini"))
        temp_cfg = {
            "api_key": payload.get("api_key", ""),
            "base_url": payload.get("base_url", ""),
        }
        provider = create_provider(provider_id, temp_cfg)
        result = provider.test_connection()
        if result.get("ok") and result.get("models"):
            self.config_mgr.set_provider_models_cache(provider_id, result["models"])
        return result

    def save_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        provider_id = str(payload.get("active_provider", "gemini"))
        provider_patch: dict[str, Any] = {
            "api_key": str(payload.get("api_key", "")),
            "model": str(payload.get("model", "")),
        }
        if payload.get("base_url") is not None:
            provider_patch["base_url"] = str(payload.get("base_url", ""))
        if isinstance(payload.get("models_cache"), list) and payload["models_cache"]:
            provider_patch["models_cache"] = payload["models_cache"]

        updated = self.config_mgr.update(
            {
                "configured": True,
                "active_provider": provider_id,
                "providers": {provider_id: provider_patch},
            }
        )
        return {"ok": True, "config": updated}

    def set_active_model(self, model_name: str) -> dict[str, Any]:
        pid = self.config_mgr.get_active_provider()
        self.config_mgr.set_provider_model(pid, model_name)
        return {"ok": True, "config": self.config_mgr.get_all()}

    def set_preview_mode(self, enabled: bool) -> dict[str, Any]:
        updated = self.config_mgr.update({"preview_mode": bool(enabled)})
        return {"ok": True, "config": updated}

    def set_agent_verify_mode(self, enabled: bool) -> dict[str, Any]:
        updated = self.config_mgr.update({"agent_verify_mode": bool(enabled)})
        return {"ok": True, "config": updated}

    def set_pin_mode(self, mode: str) -> dict[str, Any]:
        clean = mode if mode in ("auto", "always", "off") else "auto"
        # Guardar primero en config para que _pin_monitor_loop jamás sobreescriba con el modo anterior
        updated = self.config_mgr.update(
            {"pin_mode": clean, "always_on_top": clean != "off"}
        )
        hwnd = self._get_hwnd()
        if clean == "always":
            set_window_topmost(hwnd, True)
            self._last_topmost_applied = True
        elif clean == "off":
            set_window_topmost(hwnd, False)
            self._last_topmost_applied = False
        else:
            should_top = is_autocad_or_assistant_foreground(self.window_title, hwnd)
            set_window_topmost(hwnd, should_top)
            self._last_topmost_applied = should_top

        return {"ok": True, "pin_mode": clean, "always_on_top": clean != "off", "config": updated}

    def set_always_on_top(self, enabled: bool) -> dict[str, Any]:
        return self.set_pin_mode("always" if enabled else "off")

    # ---- Notas del despacho (notas_ia.md) ----
    def get_studio_notes(self) -> dict[str, Any]:
        perm_mode = str(self.config_mgr.get_all().get("cli_permissions") or "auto")
        lang = self.get_active_language()
        return {
            "ok": True,
            "content": read_studio_notes(autonomous_mode=(perm_mode == "auto"), language=lang),
            "path": str(get_studio_notes_path()),
        }

    def update_studio_notes(self, content: str) -> dict[str, Any]:
        perm_mode = str(self.config_mgr.get_all().get("cli_permissions") or "auto")
        lang = self.get_active_language()
        saved = save_studio_notes(content, autonomous_mode=(perm_mode == "auto"), language=lang)
        return {
            "ok": True,
            "content": saved,
            "path": str(get_studio_notes_path()),
            "message": (
                "Studio notes saved and synced with your AI agents."
                if lang == "en"
                else "Notas de despacho guardadas y sincronizadas con tus agentes."
            ),
        }

    # ---- Agentes CLI + Servidor MCP de AutoCAD ----
    def get_agent_status(self) -> dict[str, Any]:
        return get_agent_ecosystem_status(self._main_script_path)

    def setup_autocad_mcp(self) -> dict[str, Any]:
        perm_mode = str(self.config_mgr.get_all().get("cli_permissions") or "auto")
        lang = self.get_active_language()
        return configure_autocad_mcp(self._main_script_path, permissions_mode=perm_mode, language=lang)

    def launch_agent_cli(self, cli_id: str) -> dict[str, Any]:
        perm_mode = str(self.config_mgr.get_all().get("cli_permissions") or "auto")
        return launch_agent_cli_window(cli_id, self._main_script_path, permissions_mode=perm_mode)

    # ---- Terminal embebida ConPTY (Gemini / ChatGPT / Claude / OpenCode nativo en la app) ----
    def set_active_tab(self, tab_id: str) -> dict[str, Any]:
        updated = self.config_mgr.update({"active_tab": str(tab_id or "welcome")})
        return {"ok": True, "config": updated}

    def pty_start(self, payload: dict[str, Any]) -> dict[str, Any]:
        cli_id = str(payload.get("cli_id") or "agy")
        rows = int(payload.get("rows") or 28)
        cols = int(payload.get("cols") or 86)
        restart = bool(payload.get("restart", False))
        continue_session = bool(payload.get("continue_session", False))
        perm_mode = str(
            payload.get("permissions_mode")
            or self.config_mgr.get_all().get("cli_permissions")
            or "auto"
        )
        return self.pty.start_session(
            cli_id,
            rows=rows,
            cols=cols,
            restart=restart,
            permissions_mode=perm_mode,
            continue_session=continue_session,
        )

    def set_cli_permissions(self, payload: dict[str, Any]) -> dict[str, Any]:
        mode = "ask" if str(payload.get("mode") or "auto") == "ask" else "auto"
        updated = self.config_mgr.update({"cli_permissions": mode})
        try:
            configure_autocad_mcp(self._main_script_path, permissions_mode=mode)
        except Exception:
            pass

        cli_id = str(payload.get("cli_id") or "")
        rows = int(payload.get("rows") or 28)
        cols = int(payload.get("cols") or 86)
        restarted = False
        active_map = self.pty.get_active_sessions()
        # Reiniciar todas las sesiones vivas para que ninguna quede desincronizada con el modo de permisos
        for active_cid, is_alive in active_map.items():
            if not is_alive:
                continue
            res = self.pty.start_session(
                active_cid,
                rows=rows,
                cols=cols,
                restart=True,
                permissions_mode=mode,
                continue_session=(active_cid != "codex"),
            )
            if active_cid == cli_id and res.get("ok"):
                restarted = True

        same_chat_note = (
            "reiniciando sesión" if cli_id == "codex" else "reiniciando sesión en la misma plática"
        )
        return {
            "ok": True,
            "cli_permissions": mode,
            "restarted": restarted,
            "config": updated,
            "message": (
                f"Permisos: Todo sin preguntar ({same_chat_note})"
                if mode == "auto" and restarted
                else f"Permisos: Preguntar antes ({same_chat_note})"
                if mode == "ask" and restarted
                else (
                    "Permisos guardados: Todo sin preguntar"
                    if mode == "auto"
                    else "Permisos guardados: Preguntar antes"
                )
            ),
        }

    def pty_stop(self, cli_id: str) -> dict[str, Any]:
        return self.pty.stop_session(cli_id)

    def pty_send_command(self, cli_id: str, command: str) -> dict[str, Any]:
        clean = str(command or "").strip()
        if not clean:
            return {"ok": False, "message": "Comando vacío."}
        res = self.pty.write_to_session(cli_id, clean)
        if not res.get("ok"):
            return {"ok": False, "message": "La sesión de IA aún no está activa. Espera a que cargue o pulsa Reiniciar."}
        time.sleep(0.08)
        self.pty.write_to_session(cli_id, "\r")
        return {"ok": True, "message": f"Abriendo {clean} en tu IA..."}

    def open_external_url(self, url: str) -> dict[str, Any]:
        clean = str(url or "").strip()
        if not clean.startswith("https://"):
            return {"ok": False, "message": "Enlace no válido."}
        try:
            webbrowser.open(clean)
            return {"ok": True, "message": "Abriendo página de descarga en tu navegador..."}
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo abrir el navegador: {exc}"}

    def pty_install(self, payload: dict[str, Any]) -> dict[str, Any]:
        cli_id = str(payload.get("cli_id") or "")
        rows = int(payload.get("rows") or 28)
        cols = int(payload.get("cols") or 86)
        return self.pty.install_cli_in_tab(cli_id, rows=rows, cols=cols)

    def pty_inject_cad_capture(self, cli_id: str) -> dict[str, Any]:
        if not self.pty.get_active_sessions().get(cli_id):
            return {"ok": False, "message": "La sesión de IA no está activa. Iníciala o pulsa Reiniciar."}
        cap = self.cad.capture_view()
        if not cap.get("ok"):
            return {"ok": False, "message": cap.get("message", "No se pudo capturar AutoCAD.")}
        p = str(cap.get("path") or "")
        quoted = f'"{p}" ' if " " in p else f"{p} "
        wr = self.pty.write_to_session(cli_id, quoted)
        if not wr.get("ok"):
            return {"ok": False, "message": wr.get("message", "No se pudo insertar en la sesión activa.")}
        return {"ok": True, "path": p, "message": "Captura de AutoCAD insertada en el agente."}

    def pty_inject_picked_files(self, cli_id: str) -> dict[str, Any]:
        if not self.pty.get_active_sessions().get(cli_id):
            return {"ok": False, "message": "La sesión de IA no está activa. Iníciala o pulsa Reiniciar."}
        runner = str(get_worker_executable())
        if getattr(sys, "frozen", False):
            cmd = [runner, "--pick-files"]
        else:
            cmd = [runner, str(self._main_script_path), "--pick-files"]
        try:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=300,
                creationflags=creation_flags,
            )
            raw = (proc.stdout or "").strip()
            paths = json.loads(raw) if raw else []
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo abrir el selector: {exc}"}

        if not paths:
            return {"ok": True, "count": 0, "message": ""}

        joined = " ".join(f'"{p}"' if " " in p else p for p in paths) + " "
        wr = self.pty.write_to_session(cli_id, joined)
        if not wr.get("ok"):
            return {"ok": False, "message": wr.get("message", "No se pudo insertar en la sesión activa.")}
        return {"ok": True, "count": len(paths), "message": f"{len(paths)} ruta(s) insertada(s) en el agente."}

    def pty_inject_pasted_image(self, cli_id: str, name: str, data_b64: str) -> dict[str, Any]:
        if not self.pty.get_active_sessions().get(cli_id):
            return {"ok": False, "message": "La sesión de IA no está activa. Iníciala o pulsa Reiniciar."}
        try:
            if "," in data_b64 and data_b64.startswith("data:"):
                data_b64 = data_b64.split(",", 1)[1]
            raw = base64.b64decode(data_b64)
            cap_dir = get_captures_dir()
            # Limitar extensiones permitidas y limpiar imágenes pegadas antiguas (> 20)
            raw_ext = Path(name).suffix.lower()
            ext = raw_ext if raw_ext in (".png", ".jpg", ".jpeg", ".webp") else ".png"
            try:
                old_pasted = sorted(
                    cap_dir.glob("pasted_*.*"),
                    key=lambda item: item.stat().st_mtime,
                    reverse=True,
                )
                for old in old_pasted[20:]:
                    try:
                        old.unlink()
                    except OSError:
                        pass
            except Exception:
                pass
            dest = cap_dir / f"pasted_{int(time.time())}_{uuid.uuid4().hex[:6]}{ext}"
            dest.write_bytes(raw)
            p = str(dest.resolve())
            quoted = f'"{p}" ' if " " in p else f"{p} "
            wr = self.pty.write_to_session(cli_id, quoted)
            if not wr.get("ok"):
                return {"ok": False, "message": wr.get("message", "No se pudo insertar en la sesión activa.")}
            return {"ok": True, "path": p, "message": "Imagen pegada en el agente."}
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo guardar imagen pegada: {exc}"}

    def _store_pending_attachment(self, att: dict[str, Any]) -> None:
        with self._lock:
            self._pending_attachments[att["id"]] = att
            while len(self._pending_attachments) > 40:
                oldest_key = next(iter(self._pending_attachments))
                self._pending_attachments.pop(oldest_key, None)

    # ---- Captura de vista de AutoCAD como adjunto ----
    def capture_cad_as_attachment(self) -> dict[str, Any]:
        cap = self.cad.capture_view()
        if not cap.get("ok"):
            return {"ok": False, "error": cap.get("message", "No se pudo capturar AutoCAD.")}

        att_id = uuid.uuid4().hex[:10]
        att = {
            "id": att_id,
            "name": cap["name"],
            "kind": "image",
            "ext": ".jpg",
            "path": cap.get("path", ""),
            "mime_type": cap.get("mime_type", "image/jpeg"),
            "size_label": f"{cap.get('width', 0)}×{cap.get('height', 0)}",
            "summary": "Captura en vivo de AutoCAD",
            "thumbnail_data_url": cap.get("thumbnail_data_url", ""),
            "base64_data": cap.get("base64_data", ""),
            "extracted_text": "",
        }
        self._store_pending_attachment(att)
        return {"ok": True, "attachment": self._to_ui_attachment(att), "message": cap.get("message", "")}

    # ---- AutoCAD COM (vía subproceso aislado con timeout) ----
    def get_cad_status(self) -> dict[str, Any]:
        return self.cad.get_status()

    def undo_cad(self) -> dict[str, Any]:
        return self.cad.undo()

    def backup_cad(self) -> dict[str, Any]:
        return self.cad.backup_drawing()

    def get_update_info(self) -> dict[str, Any]:
        return self._update_info

    def open_backups_folder(self) -> dict[str, Any]:
        try:
            bdir = get_backups_dir()
            count = len(list(bdir.glob("*.dwg")))
            subprocess.Popen(
                ["explorer.exe", str(bdir.resolve())],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return {
                "ok": True,
                "path": str(bdir.resolve()),
                "count": count,
                "message": f"Abriendo carpeta de respaldos ({count} archivo(s) .dwg).",
            }
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo abrir la carpeta de respaldos: {exc}"}

    def run_quick_diagnostics(self) -> dict[str, Any]:
        """Revisa en 1 clic AutoCAD, MCP, IAs sin API Key, respaldos y Chat API con mensajes claros."""
        checks: list[dict[str, str]] = []

        # 1) AutoCAD
        cad_st = self.get_cad_status()
        if cad_st.get("connected") and not cad_st.get("busy"):
            doc_n = cad_st.get("doc_name") or "dibujo abierto"
            units = cad_st.get("units_label") or ""
            checks.append(
                {
                    "id": "autocad",
                    "status": "ok",
                    "title": "AutoCAD conectado",
                    "detail": f"Plano activo: {doc_n}" + (f" ({units})" if units else ""),
                }
            )
        elif cad_st.get("connected") and cad_st.get("busy"):
            checks.append(
                {
                    "id": "autocad",
                    "status": "warn",
                    "title": "AutoCAD tiene un comando activo",
                    "detail": "Pulsa ESC en AutoCAD para dejarlo listo antes de pedir un dibujo.",
                }
            )
        else:
            checks.append(
                {
                    "id": "autocad",
                    "status": "err",
                    "title": "AutoCAD no detectado",
                    "detail": "Abre un dibujo (.dwg) en AutoCAD. Si abriste AutoCAD como Administrador, abre también Red Panda igual.",
                }
            )

        # 2) Servidor MCP autocad-ia
        ag = self.get_agent_status()
        if ag.get("mcp_registered"):
            checks.append(
                {
                    "id": "mcp",
                    "status": "ok",
                    "title": "Puente MCP autocad-ia conectado",
                    "detail": "14 herramientas activas (dibujo, ubicación estratégica, bloques, Layouts, pies de plano, capturas y respaldos).",
                }
            )
        else:
            checks.append(
                {
                    "id": "mcp",
                    "status": "warn",
                    "title": "Puente MCP pendiente",
                    "detail": "Pulsa «Conectar / Actualizar MCP de AutoCAD» arriba para activarlo en 1 clic.",
                }
            )

        # 3) Agentes CLI sin API Key
        installed_names = [c["name"] for c in (ag.get("clis") or []) if c.get("installed")]
        if installed_names:
            checks.append(
                {
                    "id": "clis",
                    "status": "ok",
                    "title": f"IAs listas sin API Key ({len(installed_names)})",
                    "detail": ", ".join(installed_names),
                }
            )
        else:
            checks.append(
                {
                    "id": "clis",
                    "status": "warn",
                    "title": "Sin IA CLI instalada todavía",
                    "detail": "Entra a la pestaña Gemini y pulsa «Descargar Google Antigravity» (o instala ChatGPT/Claude en 1 clic).",
                }
            )

        # 4) Respaldos y notas
        try:
            bdir = get_backups_dir()
            bcount = len(list(bdir.glob("*.dwg")))
            checks.append(
                {
                    "id": "storage",
                    "status": "ok",
                    "title": "Respaldos y Notas del despacho",
                    "detail": f"{bcount} respaldo(s) .dwg guardados en tu equipo. Tus datos nunca salen de tu PC.",
                }
            )
        except Exception:
            checks.append(
                {
                    "id": "storage",
                    "status": "warn",
                    "title": "Carpeta de respaldos",
                    "detail": "No se pudo verificar la carpeta de respaldos.",
                }
            )

        # 5) Chat API / Local (opcional)
        cfg = self.config_mgr.get_all()
        if cfg.get("configured"):
            pid = cfg.get("active_provider", "gemini")
            m = (cfg.get("providers", {}).get(pid) or {}).get("model", "")
            checks.append(
                {
                    "id": "chat_api",
                    "status": "ok",
                    "title": "Chat API configurado",
                    "detail": f"Proveedor: {pid} · Modelo: {m or 'predeterminado'}",
                }
            )
        else:
            checks.append(
                {
                    "id": "chat_api",
                    "status": "ok",
                    "title": "Chat API (opcional)",
                    "detail": "No hace falta configurarlo si usas Gemini, ChatGPT o Claude con tu cuenta.",
                }
            )

        all_ok = all(c["status"] == "ok" for c in checks)
        return {
            "ok": True,
            "all_ok": all_ok,
            "version": APP_VERSION,
            "checks": checks,
        }

    def zoom_to_bbox(self, bbox: list[float]) -> dict[str, Any]:
        return self.cad.zoom_to_bbox(bbox)

    def execute_lisp_manual(self, message_id: int, autolisp: str) -> dict[str, Any]:
        result = self.cad.execute_autolisp(autolisp)
        if message_id:
            self.history.mark_message_executed(
                int(message_id),
                bool(result.get("ok")),
                str(result.get("message", "")),
            )
        return result

    # ---- Historial SQLite ----
    def list_conversations(self) -> list[dict[str, Any]]:
        return self.history.list_conversations()

    def get_messages(self, conv_id: int) -> list[dict[str, Any]]:
        return self.history.get_messages(int(conv_id))

    def rename_conversation(self, conv_id: int, new_title: str) -> dict[str, Any]:
        ok = self.history.rename_conversation(int(conv_id), new_title)
        return {"ok": ok}

    def delete_conversation(self, conv_id: int) -> dict[str, Any]:
        ok = self.history.delete_conversation(int(conv_id))
        return {"ok": ok}

    # ---- Adjuntos ----
    def _to_ui_attachment(self, att: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": att["id"],
            "name": att["name"],
            "kind": att["kind"],
            "ext": att["ext"],
            "path": att.get("path", ""),
            "size_label": att.get("size_label", ""),
            "summary": att.get("summary", ""),
            "thumbnail_data_url": att.get("thumbnail_data_url", ""),
        }

    def register_paths_as_attachments(
        self, paths: list[str]
    ) -> tuple[list[dict[str, Any]], list[str]]:
        added: list[dict[str, Any]] = []
        errors: list[str] = []
        for p in paths:
            try:
                att = process_file_from_path(p)
                with self._lock:
                    self._pending_attachments[att["id"]] = att
                added.append(self._to_ui_attachment(att))
            except Exception as exc:
                errors.append(str(exc))
        return added, errors

    def pick_attachments(self) -> dict[str, Any]:
        """Abre el diálogo nativo en un subproceso aislado para nunca cargar Shell extensions en la UI."""
        runner = str(get_worker_executable())
        if getattr(sys, "frozen", False):
            cmd = [runner, "--pick-files"]
        else:
            cmd = [runner, str(self._main_script_path), "--pick-files"]

        try:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=300,
                creationflags=creation_flags,
            )
            raw = (proc.stdout or "").strip()
            selected = json.loads(raw) if raw else []
        except Exception as exc:
            _log_runtime(f"pick_attachments error: {exc}")
            return {"attachments": [], "errors": [f"No se pudo abrir el selector: {exc}"]}

        if not selected:
            return {"attachments": [], "errors": []}
        added, errors = self.register_paths_as_attachments(selected)
        return {"attachments": added, "errors": errors}

    def consume_native_dropped(self) -> dict[str, Any]:
        with self._lock:
            paths = list(self._dropped_paths_queue)
            self._dropped_paths_queue.clear()
        if not paths:
            return {"attachments": [], "errors": []}
        added, errors = self.register_paths_as_attachments(paths)
        return {"attachments": added, "errors": errors}

    def add_attachment_base64(self, name: str, data_b64: str) -> dict[str, Any]:
        try:
            att = process_file_from_base64(name, data_b64)
            self._store_pending_attachment(att)
            return {"ok": True, "attachment": self._to_ui_attachment(att)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ---- Chat con IA + AutoCAD (con progreso real paso a paso) ----
    def _update_job(
        self,
        job_id: str,
        step_id: str,
        label: str,
        status: str,
        detail: str = "",
        phase_text: str | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if phase_text is not None:
                job["phase_text"] = phase_text
            steps: list[dict[str, Any]] = job["steps"]
            for s in steps:
                if s["id"] == step_id:
                    s["label"] = label
                    s["status"] = status
                    if detail:
                        s["detail"] = detail
                    return
            steps.append(
                {
                    "id": step_id,
                    "label": label,
                    "status": status,
                    "detail": detail,
                }
            )

    def start_chat_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Inicia una petición de chat en segundo plano y devuelve job_id para seguir el progreso en vivo."""
        job_id = uuid.uuid4().hex[:12]
        now = time.monotonic()
        with self._lock:
            # Limpiar trabajos viejos (> 25)
            if len(self._jobs) > 25:
                oldest = list(self._jobs.keys())[:-15]
                for k in oldest:
                    self._jobs.pop(k, None)
            self._jobs[job_id] = {
                "job_id": job_id,
                "done": False,
                "started_at": now,
                "elapsed_s": 0.0,
                "phase_text": "Iniciando solicitud...",
                "steps": [],
                "result": None,
            }

        def _worker() -> None:
            try:
                res = self._run_chat_pipeline(payload, job_id)
            except Exception as exc:
                res = {"ok": False, "error": f"Error inesperado al procesar la solicitud: {exc}"}
            with self._lock:
                job = self._jobs.get(job_id)
                if job:
                    job["elapsed_s"] = round(time.monotonic() - job["started_at"], 1)
                    job["done"] = True
                    job["result"] = res

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "job_id": job_id}

    def get_chat_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return {"ok": False, "done": True, "error": "Trabajo no encontrado."}
            elapsed = (
                job["elapsed_s"]
                if job["done"]
                else round(time.monotonic() - job["started_at"], 1)
            )
            return {
                "ok": True,
                "job_id": job_id,
                "done": job["done"],
                "elapsed_s": elapsed,
                "phase_text": job["phase_text"],
                "steps": [dict(s) for s in job["steps"]],
                "result": job["result"],
            }

    def send_message(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._run_chat_pipeline(payload, job_id=None)

    def _run_chat_pipeline(self, payload: dict[str, Any], job_id: str | None) -> dict[str, Any]:
        def step(sid: str, label: str, status: str, detail: str = "", phase: str | None = None) -> None:
            if job_id:
                self._update_job(job_id, sid, label, status, detail, phase)

        user_text = str(payload.get("message", "")).strip()
        conv_id = payload.get("conversation_id")
        attachment_ids = payload.get("attachment_ids") or []
        preview_mode = bool(payload.get("preview_mode", False))
        agent_verify = bool(
            payload.get(
                "agent_verify_mode",
                self.config_mgr.get_all().get("agent_verify_mode", True),
            )
        )

        pid = self.config_mgr.get_active_provider()
        p_cfg = self.config_mgr.get_provider_config(pid)
        model = str(p_cfg.get("model") or "")

        resolved_attachments: list[dict[str, Any]] = []
        with self._lock:
            for aid in attachment_ids:
                if aid in self._pending_attachments:
                    resolved_attachments.append(self._pending_attachments.pop(aid))

        # Paso 1: Leer contexto de AutoCAD + Notas de despacho
        step(
            "cad_read",
            "Leyendo tu dibujo abierto en AutoCAD",
            "active",
            phase="Leyendo unidades, capas, selección y vista de AutoCAD...",
        )
        cad_context = self.cad.get_context()
        studio_notes_block = build_studio_notes_block(read_studio_notes())
        cad_context_text = build_cad_context_block(cad_context)
        if studio_notes_block:
            cad_context_text = f"{studio_notes_block}\n\n{cad_context_text}"
        if cad_context.get("connected"):
            sel_cnt = (cad_context.get("selection") or {}).get("count", 0)
            cad_detail = f"{cad_context.get('doc_name', '')} · {cad_context.get('units_label', '')}"
            if sel_cnt > 0:
                cad_detail += f" · {sel_cnt} sel."
            step("cad_read", "Contexto de AutoCAD leído", "done", cad_detail)
        else:
            step("cad_read", "Sin dibujo activo en AutoCAD", "warn", "Continuando en modo consulta")

        # Paso 2: Adjuntos (si el usuario agregó imágenes, PDF, Excel, DWG, etc.)
        if resolved_attachments:
            names = ", ".join(a.get("name", "") for a in resolved_attachments[:3])
            if len(resolved_attachments) > 3:
                names += f" (+{len(resolved_attachments) - 3})"
            step(
                "attachments",
                f"Adjuntos preparados ({len(resolved_attachments)})",
                "done",
                names,
            )

        prior_messages: list[dict[str, Any]] = []
        if conv_id:
            prior_messages = self.history.get_messages(int(conv_id))

        # Paso 3: Consultar a la IA
        provider_label = {
            "gemini": "Gemini",
            "openai": "OpenAI",
            "anthropic": "Claude",
            "openrouter": "OpenRouter",
            "local": "IA Local",
        }.get(pid, pid)
        step(
            "ai_think",
            f"Pensando con {provider_label}",
            "active",
            model,
            phase=f"Pensando con {provider_label} ({model})...",
        )

        try:
            provider = create_provider(pid, p_cfg)
            ai_result = provider.generate(
                model=model,
                system_prompt=get_system_prompt(self.get_active_language()),
                history=prior_messages,
                user_text=user_text,
                cad_context_text=cad_context_text,
                attachments=resolved_attachments,
            )
            plan_preview = (ai_result.get("plan") or "").replace("\n", " ").strip()
            think_detail = (
                f"{model} · {plan_preview[:120]}…"
                if len(plan_preview) > 120
                else (f"{model} · {plan_preview}" if plan_preview else model)
            )
            step("ai_think", f"Respuesta generada por {provider_label}", "done", think_detail)
        except Exception as exc:
            step("ai_think", f"Error al consultar {provider_label}", "error", str(exc))
            with self._lock:
                for att in resolved_attachments:
                    self._pending_attachments[att["id"]] = att
            return {
                "ok": False,
                "error": f"No se pudo obtener respuesta de {pid}: {exc}",
                "cad_status": cad_context,
            }

        explicacion = ai_result.get("explicacion", "").strip()
        autolisp = ai_result.get("autolisp", "").strip()

        if not conv_id:
            short_title = user_text[:48].strip()
            if len(user_text) > 48:
                short_title += "…"
            conv = self.history.create_conversation(
                title=short_title or "Nueva conversación",
                provider=pid,
                model=model,
            )
            conv_id = conv["id"]

        self.history.add_message(
            conv_id=int(conv_id),
            role="user",
            content=user_text,
            attachments=resolved_attachments,
            provider=pid,
            model=model,
        )

        executed = False
        execution_note = ""
        bbox = None
        if autolisp:
            if preview_mode:
                execution_note = (
                    "Modo vista previa activo: revisa el código y pulsa "
                    "«Ejecutar en AutoCAD» cuando quieras aplicarlo."
                )
                step("cad_exec", "Listo en modo vista previa", "done", "Sin ejecutar aún en AutoCAD")
            else:
                step(
                    "cad_exec",
                    "Dibujando en AutoCAD",
                    "active",
                    phase="Ejecutando comandos en AutoCAD...",
                )
                exec_res = self.cad.execute_autolisp(autolisp)
                executed = bool(exec_res.get("ok"))
                execution_note = str(exec_res.get("message", ""))
                bbox = exec_res.get("bbox")
                created_count = exec_res.get("created_count")
                step(
                    "cad_exec",
                    "Dibujado en AutoCAD" if executed else "Error en AutoCAD",
                    "done" if executed else "warn",
                    execution_note,
                )

                # ---- BUCLE AGENTE MULTI-PASO (Auto-reparación de error o Auto-verificación visual) ----
                if agent_verify and cad_context.get("connected"):
                    if not executed:
                        # Auto-reparación ante error real de AutoLISP
                        step(
                            "agent_fix",
                            "Corrigiendo error de AutoCAD automáticamente",
                            "active",
                            phase="Analizando error de AutoCAD para corregirlo...",
                        )
                        try:
                            fix_prompt = (
                                f"Tu código AutoLISP anterior falló al ejecutarse en AutoCAD con este error:\n"
                                f"{execution_note}\n\n"
                                f"Código anterior:\n{autolisp}\n\n"
                                "Corrige el error y devuelve el código AutoLISP completo ya corregido."
                            )
                            fix_res = provider.generate(
                                model=model,
                                system_prompt=SYSTEM_PROMPT,
                                history=prior_messages,
                                user_text=fix_prompt,
                                cad_context_text=cad_context_text,
                                attachments=[],
                            )
                            fixed_lisp = (fix_res.get("autolisp") or "").strip()
                            if fixed_lisp:
                                exec_res2 = self.cad.execute_autolisp(fixed_lisp)
                                if exec_res2.get("ok"):
                                    autolisp = fixed_lisp
                                    executed = True
                                    execution_note = str(exec_res2.get("message", ""))
                                    bbox = exec_res2.get("bbox")
                                    created_count = exec_res2.get("created_count")
                                    if fix_res.get("explicacion"):
                                        explicacion += f"\n\n**Auto-corrección aplicada:** {fix_res['explicacion']}"
                                    step("agent_fix", "Error corregido automáticamente", "done", execution_note)
                                else:
                                    step("agent_fix", "No se pudo auto-corregir", "error", str(exec_res2.get("message", "")))
                            else:
                                step("agent_fix", "Sin código de corrección", "warn", "")
                        except Exception as fix_exc:
                            step("agent_fix", "Auto-corrección omitida", "warn", str(fix_exc)[:120])

                    elif executed and created_count and created_count > 0:
                        # Auto-verificación visual: enfocar + capturar vista + revisar con la IA
                        step(
                            "agent_verify",
                            "Verificando visualmente en AutoCAD",
                            "active",
                            phase="Capturando pantalla de AutoCAD para revisar lo dibujado...",
                        )
                        try:
                            if bbox:
                                self.cad.zoom_to_bbox(bbox)
                                time.sleep(0.35)
                            cap = self.cad.capture_view()
                            if cap.get("ok") and cap.get("base64_data"):
                                verify_att = {
                                    "id": "verify_cap",
                                    "name": cap["name"],
                                    "kind": "image",
                                    "ext": ".jpg",
                                    "mime_type": cap.get("mime_type", "image/jpeg"),
                                    "base64_data": cap["base64_data"],
                                    "extracted_text": "",
                                }
                                verify_prompt = (
                                    f"Acabas de dibujar en AutoCAD la petición: «{user_text}».\n"
                                    f"Resultado reportado: {execution_note}.\n"
                                    "Observa la captura adjunta de AutoCAD. Verifica si hay fallos visuales claros "
                                    "(textos encimados o ilegibles, líneas faltantes, proporciones incorrectas o detalles incompletos). "
                                    "Si el dibujo se ve correcto y completo, responde con autolisp vacío \"\" y confirma brevemente. "
                                    "Si necesita mejoras o correcciones concretas, entrega únicamente el AutoLISP complementario o de ajuste "
                                    "(sin duplicar lo que ya está bien)."
                                )
                                v_res = provider.generate(
                                    model=model,
                                    system_prompt=SYSTEM_PROMPT,
                                    history=[],
                                    user_text=verify_prompt,
                                    cad_context_text=cad_context_text,
                                    attachments=[verify_att],
                                )
                                extra_lisp = (v_res.get("autolisp") or "").strip()
                                if extra_lisp:
                                    step(
                                        "agent_verify",
                                        "Aplicando mejora tras revisión visual",
                                        "active",
                                        phase="Aplicando ajustes visuales en AutoCAD...",
                                    )
                                    adj_res = self.cad.execute_autolisp(extra_lisp)
                                    if adj_res.get("ok"):
                                        autolisp = f"{autolisp}\n\n;; --- Ajuste tras verificacion visual ---\n{extra_lisp}"
                                        if adj_res.get("bbox") and not bbox:
                                            bbox = adj_res.get("bbox")
                                        adj_note = v_res.get("explicacion") or "Ajuste visual aplicado."
                                        explicacion += f"\n\n**Verificación visual:** {adj_note}"
                                        execution_note += f" + {adj_res.get('created_count', 0)} ajuste(s) visual(es)."
                                        step("agent_verify", "Verificación visual · Ajuste aplicado", "done", adj_note[:120])
                                    else:
                                        step("agent_verify", "Verificación visual completada", "done", "Sin cambios adicionales")
                                else:
                                    ok_note = (v_res.get("explicacion") or "Dibujo verificado visualmente.").strip()
                                    step("agent_verify", "Verificación visual aprobada", "done", ok_note[:120])
                            else:
                                step("agent_verify", "Captura no disponible", "warn", cap.get("message", ""))
                        except Exception as ver_exc:
                            step("agent_verify", "Verificación visual omitida", "warn", str(ver_exc)[:120])

        saved_assistant = self.history.add_message(
            conv_id=int(conv_id),
            role="assistant",
            content=explicacion,
            autolisp=autolisp,
            executed=executed,
            execution_note=execution_note,
            provider=pid,
            model=model,
        )
        saved_assistant["bbox"] = bbox

        steps_snapshot: list[dict[str, Any]] = []
        elapsed_final = 0.0
        if job_id:
            with self._lock:
                job = self._jobs.get(job_id)
                if job:
                    steps_snapshot = [dict(s) for s in job["steps"]]
                    elapsed_final = round(time.monotonic() - job["started_at"], 1)

        return {
            "ok": True,
            "conversation_id": int(conv_id),
            "assistant_message": saved_assistant,
            "cad_status": cad_context,
            "steps": steps_snapshot,
            "elapsed_s": elapsed_final,
        }


def start_local_server(backend: AssistantBackend) -> tuple[ThreadingHTTPServer, int]:
    """Inicia el servidor HTTP local en 127.0.0.1 en un puerto libre y devuelve (server, port)."""
    ui_root = get_resource_path("ui").resolve()

    class RequestHandler(BaseHTTPRequestHandler):
        # HTTP/1.0 + Connection: close evita que sockets keep-alive bloqueen el pool de WebView2
        protocol_version = "HTTP/1.0"

        def log_message(self, format: str, *args: Any) -> None:
            return  # Silenciar logs por consola

        def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length") or "0"
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError("Encabezado Content-Length inválido.") from exc
            if length < 0:
                raise ValueError("Content-Length negativo.")
            if length > 30 * 1024 * 1024:
                raise OverflowError("El cuerpo de la petición excede el límite de 30 MB.")
            if length == 0:
                return {}
            body = self.rfile.read(length)
            parsed = json.loads(body.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("El cuerpo JSON debe ser un objeto.")
            return parsed

        def _serve_static(self, rel_path: str) -> None:
            if rel_path == "/favicon.ico":
                ico = get_resource_path("assets/red_panda.ico")
                if ico.is_file():
                    content = ico.read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "image/x-icon")
                    self.send_header("Content-Length", str(len(content)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(content)
                    return
                self.send_response(HTTPStatus.NO_CONTENT)
                self.send_header("Connection", "close")
                self.end_headers()
                return
            clean = rel_path.lstrip("/") or "index.html"
            target = (ui_root / clean).resolve()
            if not target.is_relative_to(ui_root) or not target.is_file():
                self.send_response(HTTPStatus.NOT_FOUND)
                self.send_header("Connection", "close")
                self.end_headers()
                return
            ext_mime = {
                ".svg": "image/svg+xml",
                ".png": "image/png",
                ".ico": "image/x-icon",
                ".css": "text/css",
                ".js": "application/javascript",
                ".html": "text/html",
            }.get(target.suffix.lower())
            mime = ext_mime or mimetypes.guess_type(str(target))[0]
            content = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            is_text = (mime or "").startswith("text/") or mime == "application/javascript"
            self.send_header(
                "Content-Type",
                f"{mime or 'application/octet-stream'}; charset=utf-8" if is_text else (mime or "application/octet-stream"),
            )
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                if path == "/api/bootstrap":
                    self._send_json(backend.bootstrap())
                elif path == "/api/cad/status":
                    self._send_json(backend.get_cad_status())
                elif path == "/api/conversations":
                    self._send_json(backend.list_conversations())
                elif path.startswith("/api/conversations/") and path.endswith("/messages"):
                    parts = path.strip("/").split("/")
                    try:
                        conv_id = int(parts[2])
                    except (IndexError, ValueError):
                        self._send_json({"ok": False, "error": "ID de conversación inválido."}, HTTPStatus.BAD_REQUEST)
                        return
                    self._send_json(backend.get_messages(conv_id))
                elif path.startswith("/api/chat/job/"):
                    job_id = path.split("/api/chat/job/", 1)[1].strip("/")
                    self._send_json(backend.get_chat_job(job_id))
                elif path == "/api/notes":
                    self._send_json(backend.get_studio_notes())
                elif path == "/api/agent/status":
                    self._send_json(backend.get_agent_status())
                elif path == "/api/system/update":
                    self._send_json(backend.get_update_info())
                elif path == "/api/system/diagnostics":
                    self._send_json(backend.run_quick_diagnostics())
                else:
                    self._serve_static(path)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return
            except Exception as exc:
                try:
                    self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
                except Exception:
                    pass

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                try:
                    body = self._read_json()
                except OverflowError as ov_exc:
                    self._send_json({"ok": False, "error": str(ov_exc)}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                    return
                except (ValueError, json.JSONDecodeError) as bad_exc:
                    self._send_json({"ok": False, "error": f"Petición JSON inválida: {bad_exc}"}, HTTPStatus.BAD_REQUEST)
                    return
                if path == "/api/settings/test":
                    self._send_json(backend.test_connection(body))
                elif path == "/api/settings/save":
                    self._send_json(backend.save_settings(body))
                elif path == "/api/settings/model":
                    self._send_json(backend.set_active_model(str(body.get("model", ""))))
                elif path == "/api/settings/preview":
                    self._send_json(backend.set_preview_mode(bool(body.get("enabled", False))))
                elif path == "/api/settings/agent-verify":
                    self._send_json(backend.set_agent_verify_mode(bool(body.get("enabled", True))))
                elif path == "/api/settings/language":
                    self._send_json(backend.set_language(str(body.get("language") or "es")))
                elif path == "/api/window/pin":
                    if "mode" in body:
                        self._send_json(backend.set_pin_mode(str(body.get("mode") or "auto")))
                    else:
                        self._send_json(backend.set_always_on_top(bool(body.get("enabled", True))))
                elif path == "/api/notes":
                    self._send_json(backend.update_studio_notes(str(body.get("content") or "")))
                elif path == "/api/cad/capture":
                    self._send_json(backend.capture_cad_as_attachment())
                elif path == "/api/agent/configure-mcp":
                    self._send_json(backend.setup_autocad_mcp())
                elif path == "/api/agent/launch":
                    self._send_json(backend.launch_agent_cli(str(body.get("cli_id") or "")))
                elif path == "/api/system/open-url":
                    self._send_json(backend.open_external_url(str(body.get("url") or "")))
                elif path == "/api/system/open-backups":
                    self._send_json(backend.open_backups_folder())
                elif path == "/api/ui/tab":
                    self._send_json(backend.set_active_tab(str(body.get("tab") or "welcome")))
                elif path == "/api/pty/start":
                    self._send_json(backend.pty_start(body))
                elif path == "/api/pty/permissions":
                    self._send_json(backend.set_cli_permissions(body))
                elif path == "/api/pty/stop":
                    self._send_json(backend.pty_stop(str(body.get("cli_id") or "")))
                elif path == "/api/pty/command":
                    self._send_json(
                        backend.pty_send_command(
                            str(body.get("cli_id") or ""),
                            str(body.get("command") or ""),
                        )
                    )
                elif path == "/api/pty/install":
                    self._send_json(backend.pty_install(body))
                elif path == "/api/pty/inject-capture":
                    self._send_json(backend.pty_inject_cad_capture(str(body.get("cli_id") or "")))
                elif path == "/api/pty/inject-files":
                    self._send_json(backend.pty_inject_picked_files(str(body.get("cli_id") or "")))
                elif path == "/api/pty/inject-image":
                    self._send_json(
                        backend.pty_inject_pasted_image(
                            str(body.get("cli_id") or ""),
                            str(body.get("name") or "captura.png"),
                            str(body.get("data_b64") or ""),
                        )
                    )
                elif path == "/api/cad/undo":
                    self._send_json(backend.undo_cad())
                elif path == "/api/cad/backup":
                    self._send_json(backend.backup_cad())
                elif path == "/api/cad/zoom":
                    self._send_json(backend.zoom_to_bbox(body.get("bbox") or []))
                elif path == "/api/cad/execute":
                    self._send_json(
                        backend.execute_lisp_manual(
                            int(body.get("message_id") or 0),
                            str(body.get("autolisp") or ""),
                        )
                    )
                elif path == "/api/conversations/rename":
                    self._send_json(
                        backend.rename_conversation(
                            int(body.get("id") or 0),
                            str(body.get("title") or ""),
                        )
                    )
                elif path == "/api/conversations/delete":
                    self._send_json(backend.delete_conversation(int(body.get("id") or 0)))
                elif path == "/api/attachments/pick":
                    self._send_json(backend.pick_attachments())
                elif path == "/api/attachments/upload":
                    self._send_json(
                        backend.add_attachment_base64(
                            str(body.get("name") or ""),
                            str(body.get("data_b64") or ""),
                        )
                    )
                elif path == "/api/attachments/consume-dropped":
                    self._send_json(backend.consume_native_dropped())
                elif path == "/api/chat/start":
                    self._send_json(backend.start_chat_job(body))
                elif path == "/api/chat/send":
                    self._send_json(backend.send_message(body))
                else:
                    self._send_json({"ok": False, "error": "Ruta no encontrada"}, HTTPStatus.NOT_FOUND)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return
            except Exception as exc:
                try:
                    self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
                except Exception:
                    pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), RequestHandler)
    server.daemon_threads = True
    port = int(server.server_address[1])

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port
