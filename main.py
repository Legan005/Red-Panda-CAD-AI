"""Red Panda CAD AI Assistant — Ventana flotante PyWebView con servidor HTTP local y cero hooks cruzados."""

from __future__ import annotations

import sys

# Modo servidor MCP oficial (Model Context Protocol stdio para Antigravity CLI, Claude Code, Codex, OpenCode)
if "--mcp-server" in sys.argv:
    from mcp_server.autocad_mcp import run_mcp_stdio_server

    run_mcp_stdio_server()
    sys.exit(0)

# Modo trabajador aislado para COM de AutoCAD (se ejecuta ANTES de cargar PyWebView/pythonnet)
if "--cad-worker" in sys.argv:
    from cad.com_worker import run_worker_loop

    run_worker_loop()
    sys.exit(0)

# Modo selector de archivos aislado (evita cargar extensiones Shell de OneDrive/DWG en el proceso UI)
if "--pick-files" in sys.argv:
    import json
    from core.win32_utils import open_native_file_dialog

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    selected_paths = open_native_file_dialog()
    sys.stdout.write(json.dumps(selected_paths, ensure_ascii=False))
    sys.stdout.flush()
    sys.exit(0)

from pathlib import Path

from core.paths import get_app_data_dir, get_resource_path
from core.win32_utils import (
    acquire_single_instance_mutex,
    find_window_handle_by_title,
    focus_existing_window,
    hide_window_from_taskbar,
)

WINDOW_TITLE = "Red Panda CAD AI Assistant"


def _show_fatal_error(exc: BaseException) -> None:
    """Guarda el error en %APPDATA% y muestra un aviso legible en Windows si falla al abrir."""
    import ctypes
    import traceback

    log_path = get_app_data_dir() / "error.log"
    try:
        log_path.write_text(traceback.format_exc(), encoding="utf-8")
    except Exception:
        pass
    msg = (
        f"No se pudo iniciar {WINDOW_TITLE}.\n\n"
        f"Detalle: {exc}\n\n"
        f"Se guardó un registro en:\n{log_path}"
    )
    try:
        ctypes.windll.user32.MessageBoxW(0, msg, f"{WINDOW_TITLE} - Error", 0x10)
    except Exception:
        print(msg, file=sys.stderr)


# Instancia única segura con Mutex Win32: restaura incluso si estaba oculta/minimizada con AutoCAD
_INSTANCE_MUTEX, _already_running = acquire_single_instance_mutex()
if _already_running:
    _existing_hwnd = find_window_handle_by_title(
        WINDOW_TITLE,
        own_process_only=False,
        include_hidden=True,
    )
    if _existing_hwnd:
        focus_existing_window(_existing_hwnd)
        sys.exit(0)


def _compute_side_dock_position(win_w: int, win_h: int) -> tuple[int | None, int | None, int]:
    """Calcula una posición inicial limpia recargada a la derecha (dejando libre el centro de AutoCAD)."""
    try:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        SPI_GETWORKAREA = 0x0030
        if ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            work_w = max(600, int(rect.right - rect.left))
            work_h = max(560, int(rect.bottom - rect.top))
            adj_h = min(win_h, max(560, work_h - 48))
            x = int(rect.right) - win_w - 14
            y = int(rect.top) + max(16, (work_h - adj_h) // 2)
            return max(int(rect.left) + 12, x), y, adj_h
    except Exception:
        pass
    return None, None, win_h


def main() -> None:
    backend = None
    http_server = None
    try:
        import webview
        from core.api_server import AssistantBackend, start_local_server

        backend = AssistantBackend(Path(__file__).resolve(), WINDOW_TITLE)
        cfg = backend.config_mgr.get_all()
        http_server, port = start_local_server(backend)

        pin_mode = str(cfg.get("pin_mode") or ("always" if cfg.get("always_on_top", True) else "off"))
        win_w = 540
        start_x, start_y, win_h = _compute_side_dock_position(win_w, 780)

        # Cero js_api, cero evaluate_js, cero acceso cruzado a WinForms/CoreWebView2
        window = webview.create_window(
            title=WINDOW_TITLE,
            url=f"http://127.0.0.1:{port}/index.html",
            width=win_w,
            height=win_h,
            x=start_x,
            y=start_y,
            min_size=(430, 560),
            resizable=True,
            on_top=(pin_mode != "off"),
            background_color="#0a0a0c",
            text_select=True,
        )

        def _on_closed() -> None:
            if backend is not None:
                backend.shutdown()
            if http_server is not None:
                try:
                    http_server.shutdown()
                except Exception:
                    pass

        def _on_shown() -> None:
            import threading
            import time

            def _hide_tb() -> None:
                for _ in range(10):
                    h = find_window_handle_by_title(WINDOW_TITLE, own_process_only=True)
                    if h:
                        hide_window_from_taskbar(h)
                        if backend is not None:
                            backend.set_hwnd(h)
                        break
                    time.sleep(0.06)

            threading.Thread(target=_hide_tb, daemon=True).start()

        window.events.shown += _on_shown
        window.events.closed += _on_closed
        icon_path = get_resource_path("assets/red_panda.ico")
        start_kwargs: dict[str, object] = {"gui": "edgechromium", "debug": False}
        if icon_path.is_file():
            start_kwargs["icon"] = str(icon_path)
        webview.start(**start_kwargs)
    except Exception as exc:
        _show_fatal_error(exc)
        sys.exit(1)
    finally:
        if backend is not None:
            backend.shutdown()
        if http_server is not None:
            try:
                http_server.shutdown()
            except Exception:
                pass


if __name__ == "__main__":
    main()
