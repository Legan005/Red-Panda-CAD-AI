"""Puente sin bloqueos entre la interfaz PyWebView y el trabajador aislado de AutoCAD COM."""

from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from core.paths import get_worker_executable


class AutoCADWorkerBridge:
    """Ejecuta todas las llamadas COM en un subproceso oculto con tiempo límite estricto."""

    def __init__(self, main_script_path: Path) -> None:
        self._main_script = main_script_path
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._out_queue: queue.Queue[str | None] = queue.Queue()
        self._reader_thread: threading.Thread | None = None
        self._last_status: dict[str, Any] | None = None

    def _build_command(self) -> list[str]:
        runner = str(get_worker_executable())
        if getattr(sys, "frozen", False):
            return [runner, "--cad-worker"]
        return [runner, str(self._main_script), "--cad-worker"]

    def _start_process(self) -> None:
        self._stop_process()
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out_q: queue.Queue[str | None] = queue.Queue()
        self._out_queue = out_q
        self._proc = subprocess.Popen(
            self._build_command(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            creationflags=creation_flags,
        )
        proc_ref = self._proc

        def _reader() -> None:
            assert proc_ref.stdout is not None
            try:
                for line in proc_ref.stdout:
                    out_q.put(line)
            except Exception:
                pass
            finally:
                out_q.put(None)

        self._reader_thread = threading.Thread(target=_reader, daemon=True)
        self._reader_thread.start()

    def _stop_process(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            for stream in (proc.stdin, proc.stdout):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.0)
            except Exception:
                pass

    def shutdown(self) -> None:
        # Detener sin bloquear hasta 18s si hay una petición COM en curso
        self._stop_process()

    def _request(self, payload: dict[str, Any], timeout_s: float, blocking: bool = True) -> dict[str, Any] | None:
        acquired = self._lock.acquire(blocking=blocking)
        if not acquired:
            return None

        try:
            if self._proc is None or self._proc.poll() is not None:
                self._start_process()

            assert self._proc is not None and self._proc.stdin is not None
            # Vaciar restos previos de la cola
            while not self._out_queue.empty():
                try:
                    self._out_queue.get_nowait()
                except queue.Empty:
                    break

            self._proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()

            try:
                line = self._out_queue.get(timeout=timeout_s)
            except queue.Empty:
                # AutoCAD tardó demasiado (posible diálogo modal abierto): reiniciar trabajador sin congelar UI
                self._stop_process()
                return {
                    "ok": False,
                    "connected": False,
                    "timeout": True,
                    "message": (
                        "AutoCAD no respondió a tiempo. Revisa si AutoCAD tiene un cuadro de diálogo "
                        "abierto (como un aviso de seguridad o Guardar) o presiona ESC en AutoCAD."
                    ),
                }

            if line is None:
                self._stop_process()
                return {
                    "ok": False,
                    "connected": False,
                    "message": "El puente con AutoCAD se reinició. Intenta de nuevo.",
                }

            return json.loads(line)
        except Exception as exc:
            self._stop_process()
            return {
                "ok": False,
                "connected": False,
                "message": f"Error de comunicación con AutoCAD: {exc}",
            }
        finally:
            self._lock.release()

    def get_status(self) -> dict[str, Any]:
        res = self._request({"action": "status"}, timeout_s=3.5, blocking=False)
        if res is None:
            return self._last_status or {
                "connected": False,
                "doc_name": "",
                "message": "Consultando AutoCAD...",
            }
        self._last_status = res
        return res

    def get_context(self) -> dict[str, Any]:
        res = self._request({"action": "context"}, timeout_s=8.0, blocking=True)
        if not res:
            return {"connected": False, "message": "No se pudo leer AutoCAD."}
        self._last_status = res
        return res

    def execute_autolisp(self, raw_lisp: str) -> dict[str, Any]:
        res = self._request({"action": "execute", "autolisp": raw_lisp}, timeout_s=18.0, blocking=True)
        return res or {"ok": False, "message": "No se recibió respuesta del puente CAD."}

    def undo(self) -> dict[str, Any]:
        res = self._request({"action": "undo"}, timeout_s=4.0, blocking=True)
        return res or {"ok": False, "message": "No se pudo deshacer en AutoCAD."}

    def zoom_to_bbox(self, bbox: list[float]) -> dict[str, Any]:
        res = self._request({"action": "zoom", "bbox": bbox}, timeout_s=4.0, blocking=True)
        return res or {"ok": False, "message": "No se pudo enfocar en AutoCAD."}

    def capture_view(self) -> dict[str, Any]:
        res = self._request({"action": "capture"}, timeout_s=8.0, blocking=True)
        if not res or not res.get("ok"):
            # Garantizar que la ventana de Red Panda jamás quede oculta si el trabajador falló o expiró
            try:
                import ctypes
                from ctypes import wintypes

                user32 = ctypes.windll.user32
                WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

                def _restore_cb(hwnd, _lparam):
                    try:
                        length = user32.GetWindowTextLengthW(hwnd)
                        if length > 0:
                            buf = ctypes.create_unicode_buffer(length + 1)
                            user32.GetWindowTextW(hwnd, buf, length + 1)
                            if buf.value.strip().lower() in ("red panda cad ai assistant", "autocad ai assistant"):
                                if not user32.IsWindowVisible(hwnd):
                                    from core.win32_utils import hide_window_from_taskbar

                                    user32.ShowWindowAsync(wintypes.HWND(hwnd), 8)  # SW_SHOWNA
                                    hide_window_from_taskbar(int(hwnd))
                    except Exception:
                        pass
                    return True

                user32.EnumWindows(WNDENUMPROC(_restore_cb), 0)
            except Exception:
                pass
        return res or {"ok": False, "message": "No se pudo capturar la vista de AutoCAD."}

    def backup_drawing(self) -> dict[str, Any]:
        res = self._request({"action": "backup"}, timeout_s=10.0, blocking=True)
        return res or {"ok": False, "message": "No se pudo respaldar el dibujo de AutoCAD."}

    def list_blocks(self, limit: int = 120) -> dict[str, Any]:
        res = self._request({"action": "list_blocks", "limit": limit}, timeout_s=8.0, blocking=True)
        return res or {"ok": False, "blocks": [], "message": "No se pudieron listar los bloques."}

    def list_layouts(self) -> dict[str, Any]:
        res = self._request({"action": "list_layouts"}, timeout_s=8.0, blocking=True)
        return res or {"ok": False, "layouts": [], "message": "No se pudieron listar los Layouts."}

    def switch_layout(self, layout_name: str) -> dict[str, Any]:
        res = self._request({"action": "switch_layout", "layout_name": layout_name}, timeout_s=6.0, blocking=True)
        return res or {"ok": False, "message": "No se pudo cambiar de Layout."}

    def get_block_attributes(self, block_name: str = "", layout_name: str = "") -> dict[str, Any]:
        res = self._request(
            {"action": "get_block_attributes", "block_name": block_name, "layout_name": layout_name},
            timeout_s=8.0,
            blocking=True,
        )
        return res or {"ok": False, "blocks": [], "message": "No se pudieron leer los atributos."}

    def update_block_attributes(
        self,
        updates: dict[str, str],
        block_name: str = "",
        handle: str = "",
        layout_name: str = "",
    ) -> dict[str, Any]:
        res = self._request(
            {
                "action": "update_block_attributes",
                "updates": updates,
                "block_name": block_name,
                "handle": handle,
                "layout_name": layout_name,
            },
            timeout_s=10.0,
            blocking=True,
        )
        return res or {"ok": False, "message": "No se pudieron actualizar los atributos."}

    def find_empty_spot(self, width: float | None = None, height: float | None = None) -> dict[str, Any]:
        res = self._request(
            {"action": "find_empty_spot", "width": width, "height": height},
            timeout_s=8.0,
            blocking=True,
        )
        return res or {"ok": False, "message": "No se pudo calcular la ubicación libre."}
