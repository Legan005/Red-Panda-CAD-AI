"""Gestor de terminales embebidas Windows ConPTY (pywinpty) + puente WebSocket local en 127.0.0.1."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import winpty
from websockets.asyncio.server import ServerConnection, serve

from core.paths import get_agent_workspace_dir
from mcp_server.cli_manager import AGENT_CLIS, _find_cli_executable, configure_autocad_mcp

MAX_BUFFER_CHARS = 80000


class PtySession:
    """Representa una sesión viva de un Agente CLI dentro de Windows ConPTY."""

    def __init__(
        self,
        cli_id: str,
        cmd: list[str],
        cwd: str,
        rows: int = 28,
        cols: int = 86,
        on_output=None,
        on_exit=None,
    ) -> None:
        self.cli_id = cli_id
        self.cmd = cmd
        self.cwd = cwd
        self._on_output = on_output
        self._on_exit = on_exit
        self._lock = threading.Lock()
        self._buffer: list[str] = []
        self._buffer_len = 0
        self.alive = False
        self._closed = False

        env = os.environ.copy()
        env["TERM"] = "xterm-256color"
        env["COLORTERM"] = "truecolor"
        env["FORCE_COLOR"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        safe_rows = max(10, min(int(rows), 200))
        safe_cols = max(30, min(int(cols), 400))

        self.proc = winpty.PtyProcess.spawn(
            cmd,
            cwd=cwd,
            env=env,
            dimensions=(safe_rows, safe_cols),
        )
        self.alive = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _append_buffer(self, chunk: str) -> None:
        with self._lock:
            self._buffer.append(chunk)
            self._buffer_len += len(chunk)
            while self._buffer_len > MAX_BUFFER_CHARS and len(self._buffer) > 1:
                removed = self._buffer.pop(0)
                self._buffer_len -= len(removed)

    def get_snapshot(self) -> str:
        with self._lock:
            return "".join(self._buffer)

    def _read_loop(self) -> None:
        try:
            while not self._closed:
                try:
                    data = self.proc.read(8192)
                except EOFError:
                    break
                except Exception:
                    if not self.proc.isalive():
                        break
                    time.sleep(0.03)
                    continue

                if not data:
                    if not self.proc.isalive():
                        break
                    time.sleep(0.012)
                    continue

                self._append_buffer(data)
                if self._on_output and not self._closed:
                    self._on_output(self, data)
        finally:
            self.alive = False
            if self._on_exit:
                self._on_exit(self)

    def write(self, data: str) -> bool:
        if not self.alive or self._closed:
            return False
        try:
            self.proc.write(data)
            return True
        except Exception:
            return False

    def resize(self, rows: int, cols: int) -> None:
        if not self.alive or self._closed:
            return
        try:
            safe_rows = max(10, min(int(rows), 200))
            safe_cols = max(30, min(int(cols), 400))
            self.proc.setwinsize(safe_rows, safe_cols)
        except Exception:
            pass

    def terminate(self) -> None:
        self._closed = True
        self.alive = False
        # Terminar árbol completo de procesos hijos en Windows (node.exe / MCP worker / cmd.exe)
        try:
            pid = getattr(self.proc, "pid", None)
            if pid and int(pid) > 0:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(int(pid))],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=3.0,
                )
        except Exception:
            pass
        try:
            if self.proc.isalive():
                self.proc.terminate(force=True)
        except Exception:
            pass
        try:
            self.proc.close()
        except Exception:
            pass


class PtyWebSocketManager:
    """Administra múltiples sesiones CLI simultáneas y un servidor WebSocket en 127.0.0.1."""

    def __init__(self, main_script_path: Path) -> None:
        self._main_script = main_script_path
        self._lock = threading.Lock()
        self._sessions: dict[str, PtySession] = {}
        self._clients: dict[str, set[asyncio.Queue[str | None]]] = {}

        self._loop: asyncio.AbstractEventLoop | None = None
        self._ws_server = None
        self._port: int = 0
        self._ready = threading.Event()
        self._stop_requested = False

        self._thread = threading.Thread(target=self._run_ws_loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5.0)

    @property
    def port(self) -> int:
        return self._port

    def _run_ws_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._serve_forever())
        except Exception:
            pass
        finally:
            try:
                loop.close()
            except Exception:
                pass

    async def _serve_forever(self) -> None:
        async with serve(self._handle_ws, "127.0.0.1", 0, max_size=2 * 1024 * 1024) as server:
            self._ws_server = server
            sockets = server.sockets or []
            if sockets:
                self._port = int(sockets[0].getsockname()[1])
            self._ready.set()
            while not self._stop_requested:
                await asyncio.sleep(0.25)

    def _broadcast(self, cli_id: str, payload: dict[str, Any]) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        text = json.dumps(payload, ensure_ascii=False)

        def _enqueue() -> None:
            with self._lock:
                queues = list(self._clients.get(cli_id, set()))
            for q in queues:
                try:
                    q.put_nowait(text)
                except Exception:
                    pass

        try:
            loop.call_soon_threadsafe(_enqueue)
        except Exception:
            pass

    def _on_pty_output(self, sess: PtySession, data: str) -> None:
        with self._lock:
            if self._sessions.get(sess.cli_id) is not sess:
                return
        self._broadcast(sess.cli_id, {"type": "output", "data": data})

    def _on_pty_exit(self, sess: PtySession) -> None:
        with self._lock:
            if self._sessions.get(sess.cli_id) is not sess:
                return
        self._broadcast(sess.cli_id, {"type": "status", "cli_id": sess.cli_id, "alive": False})

    async def _handle_ws(self, ws: ServerConnection) -> None:
        req_headers = getattr(getattr(ws, "request", None), "headers", None)
        if req_headers is not None:
            origin = str(req_headers.get("Origin", "") or "").strip().lower()
            if origin and not (
                origin.startswith("http://127.0.0.1")
                or origin.startswith("http://localhost")
                or origin.startswith("https://127.0.0.1")
                or origin.startswith("https://localhost")
            ):
                await ws.close(1008, "Origin not allowed")
                return

        raw_path = getattr(getattr(ws, "request", None), "path", "") or "/"
        cli_id = raw_path.strip("/").split("/")[0] or "agy"

        send_q: asyncio.Queue[str | None] = asyncio.Queue()

        # Encolar snapshot y estado inicial ANTES de registrar al cliente (evita duplicados y desorden ANSI)
        with self._lock:
            sess = self._sessions.get(cli_id)
            if sess is not None:
                snap = sess.get_snapshot()
                if snap:
                    send_q.put_nowait(json.dumps({"type": "snapshot", "data": snap}, ensure_ascii=False))
                send_q.put_nowait(
                    json.dumps({"type": "status", "cli_id": cli_id, "alive": sess.alive}, ensure_ascii=False)
                )
            else:
                send_q.put_nowait(
                    json.dumps({"type": "status", "cli_id": cli_id, "alive": False}, ensure_ascii=False)
                )
            self._clients.setdefault(cli_id, set()).add(send_q)

        async def _writer() -> None:
            try:
                while True:
                    msg = await send_q.get()
                    if msg is None:
                        break
                    await ws.send(msg)
            except Exception:
                pass

        writer_task = asyncio.create_task(_writer())
        try:
            async for raw_msg in ws:
                try:
                    msg = json.loads(raw_msg)
                except Exception:
                    continue
                if not isinstance(msg, dict):
                    continue
                mtype = msg.get("type")
                with self._lock:
                    cur = self._sessions.get(cli_id)
                if cur is None:
                    continue
                if mtype == "input":
                    cur.write(str(msg.get("data") or ""))
                elif mtype == "resize":
                    cur.resize(int(msg.get("rows") or 28), int(msg.get("cols") or 86))
        except Exception:
            pass
        finally:
            with self._lock:
                bucket = self._clients.get(cli_id)
                if bucket:
                    bucket.discard(send_q)
            try:
                send_q.put_nowait(None)
            except Exception:
                pass
            writer_task.cancel()

    def _build_cli_argv(
        self,
        cli_id: str,
        exe_path: str,
        permissions_mode: str = "auto",
        continue_session: bool = False,
    ) -> list[str]:
        extra_args: list[str] = []
        if cli_id == "agy":
            if permissions_mode == "auto":
                extra_args.append("--dangerously-skip-permissions")
            if continue_session:
                extra_args.append("--continue")
        elif cli_id == "claude":
            mcp_file = get_agent_workspace_dir() / ".mcp.json"
            if mcp_file.is_file():
                extra_args.extend(["--strict-mcp-config", "--mcp-config", str(mcp_file.resolve())])
            if permissions_mode == "auto":
                extra_args.append("--dangerously-skip-permissions")
            if continue_session:
                extra_args.append("--continue")
        elif cli_id == "codex":
            if permissions_mode == "auto":
                extra_args.append("--dangerously-bypass-approvals-and-sandbox")
        elif cli_id == "opencode":
            extra_args.append("--standalone")
            if permissions_mode == "auto":
                extra_args.append("--auto")
            if continue_session:
                extra_args.append("--continue")

        lower = exe_path.lower()
        if lower.endswith((".cmd", ".bat")):
            # /d /c call preserva correctamente comillas internas cuando ruta y argumentos tienen espacios
            return ["cmd.exe", "/d", "/c", "call", exe_path, *extra_args]
        return [exe_path, *extra_args]

    def get_active_sessions(self) -> dict[str, bool]:
        with self._lock:
            return {cid: bool(s.alive) for cid, s in self._sessions.items()}

    def start_session(
        self,
        cli_id: str,
        rows: int = 28,
        cols: int = 86,
        restart: bool = False,
        permissions_mode: str = "auto",
        continue_session: bool = False,
    ) -> dict[str, Any]:
        spec = next((s for s in AGENT_CLIS if s["id"] == cli_id), None)
        if not spec:
            return {"ok": False, "message": f"Agente desconocido: {cli_id}"}

        exe = _find_cli_executable(spec)
        if not exe:
            return {
                "ok": False,
                "installed": False,
                "message": f"{spec['name']} no está instalado en tu PC.",
                "install_hint": spec["install_hint"],
            }

        old_to_kill: PtySession | None = None
        with self._lock:
            existing = self._sessions.get(cli_id)
            if existing is not None and existing.alive and not restart:
                return {
                    "ok": True,
                    "cli_id": cli_id,
                    "alive": True,
                    "ws_port": self._port,
                    "message": f"{spec['name']} ya está activo.",
                }
            if existing is not None:
                old_to_kill = self._sessions.pop(cli_id, None)

        if old_to_kill is not None:
            old_to_kill.terminate()

        # Garantizar que el MCP de AutoCAD y las notas de despacho estén sincronizados con los permisos
        try:
            configure_autocad_mcp(self._main_script, permissions_mode=permissions_mode)
        except Exception:
            pass

        ws_dir = str(get_agent_workspace_dir().resolve())
        cmd = self._build_cli_argv(
            cli_id,
            exe,
            permissions_mode=permissions_mode,
            continue_session=continue_session,
        )

        try:
            sess = PtySession(
                cli_id=cli_id,
                cmd=cmd,
                cwd=ws_dir,
                rows=rows,
                cols=cols,
                on_output=self._on_pty_output,
                on_exit=self._on_pty_exit,
            )
            raced_old: PtySession | None = None
            with self._lock:
                raced_old = self._sessions.get(cli_id)
                self._sessions[cli_id] = sess
            if raced_old is not None and raced_old is not sess:
                raced_old.terminate()
            self._broadcast(cli_id, {"type": "status", "cli_id": cli_id, "alive": True})
            return {
                "ok": True,
                "cli_id": cli_id,
                "alive": True,
                "ws_port": self._port,
                "message": f"{spec['name']} iniciado y conectado a AutoCAD.",
            }
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo iniciar {spec['name']}: {exc}"}

    def install_cli_in_tab(self, cli_id: str, rows: int = 28, cols: int = 86) -> dict[str, Any]:
        """Ejecuta el comando oficial de instalación dentro de la pestaña ConPTY."""
        spec = next((s for s in AGENT_CLIS if s["id"] == cli_id), None)
        if not spec:
            return {"ok": False, "message": f"Agente desconocido: {cli_id}"}

        install_cmd = str(spec.get("install_hint", "") or "").strip()
        if (
            not install_cmd
            or install_cmd.startswith("Se incluye")
            or install_cmd.lower().startswith(("http://", "https://"))
        ):
            return {
                "ok": False,
                "download_url": spec.get("download_url") or (install_cmd if install_cmd.startswith("http") else ""),
                "message": f"{spec['name']} se instala descargándolo desde su sitio oficial ({install_cmd}).",
            }

        old_to_kill: PtySession | None = None
        with self._lock:
            old_to_kill = self._sessions.pop(cli_id, None)
        if old_to_kill is not None:
            old_to_kill.terminate()

        ws_dir = str(get_agent_workspace_dir().resolve())
        ps_cmd = [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-Command",
            f"Write-Host 'Instalando {spec['name']}...' -ForegroundColor Cyan; {install_cmd}; Write-Host '`nInstalacion finalizada. Pulsa Reiniciar para iniciar {spec['name']}.' -ForegroundColor Green",
        ]
        try:
            sess = PtySession(
                cli_id=cli_id,
                cmd=ps_cmd,
                cwd=ws_dir,
                rows=rows,
                cols=cols,
                on_output=self._on_pty_output,
                on_exit=self._on_pty_exit,
            )
            raced_old: PtySession | None = None
            with self._lock:
                raced_old = self._sessions.get(cli_id)
                self._sessions[cli_id] = sess
            if raced_old is not None and raced_old is not sess:
                raced_old.terminate()
            self._broadcast(cli_id, {"type": "status", "cli_id": cli_id, "alive": True})
            return {
                "ok": True,
                "cli_id": cli_id,
                "alive": True,
                "ws_port": self._port,
                "message": f"Instalando {spec['name']} aquí mismo...",
            }
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo lanzar el instalador: {exc}"}

    def write_to_session(self, cli_id: str, text: str) -> dict[str, Any]:
        with self._lock:
            sess = self._sessions.get(cli_id)
        if sess is None or not sess.alive:
            return {"ok": False, "message": "La sesión no está activa."}
        ok = sess.write(text)
        return {"ok": ok}

    def stop_session(self, cli_id: str) -> dict[str, Any]:
        with self._lock:
            sess = self._sessions.pop(cli_id, None)
        if sess is not None:
            sess.terminate()
        self._broadcast(cli_id, {"type": "status", "cli_id": cli_id, "alive": False})
        return {"ok": True, "cli_id": cli_id, "alive": False}

    def shutdown_all(self) -> None:
        self._stop_requested = True
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for sess in sessions:
            sess.terminate()
