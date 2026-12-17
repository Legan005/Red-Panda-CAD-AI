"""Proceso trabajador aislado para llamadas COM a AutoCAD (evita bloqueos con PyWebView/pythonnet)."""

from __future__ import annotations

import json
import sys
from typing import Any

import pythoncom

from cad.autocad_client import (
    backup_active_drawing,
    capture_autocad_view,
    execute_autolisp,
    find_strategic_empty_spot,
    get_block_attributes,
    get_drawing_context,
    list_drawing_blocks,
    list_layouts,
    switch_layout,
    undo_last_action,
    update_block_attributes,
    zoom_to_bbox,
)


def _handle_request(req: dict[str, Any]) -> dict[str, Any]:
    action = req.get("action")
    if action == "status":
        return get_drawing_context(full=False)
    if action == "context":
        return get_drawing_context(full=True)
    if action == "execute":
        return execute_autolisp(str(req.get("autolisp", "")))
    if action == "undo":
        return undo_last_action()
    if action == "zoom":
        return zoom_to_bbox(req.get("bbox") or [])
    if action == "capture":
        return capture_autocad_view()
    if action == "backup":
        return backup_active_drawing()
    if action == "list_blocks":
        return list_drawing_blocks(int(req.get("limit") or 120))
    if action == "list_layouts":
        return list_layouts()
    if action == "switch_layout":
        return switch_layout(str(req.get("layout_name") or ""))
    if action == "get_block_attributes":
        return get_block_attributes(
            str(req.get("block_name") or ""),
            str(req.get("layout_name") or ""),
        )
    if action == "update_block_attributes":
        return update_block_attributes(
            req.get("updates") or {},
            str(req.get("block_name") or ""),
            str(req.get("handle") or ""),
            str(req.get("layout_name") or ""),
        )
    if action == "find_empty_spot":
        raw_w = req.get("width")
        raw_h = req.get("height")
        return find_strategic_empty_spot(
            float(raw_w) if raw_w is not None else None,
            float(raw_h) if raw_h is not None else None,
        )
    return {"ok": False, "message": f"Acción COM desconocida: {action}"}


def run_worker_loop() -> None:
    """Inicializa COM en este proceso aislado y procesa peticiones JSON por stdin/stdout."""
    proto_out = sys.stdout
    # Aislar stdout del protocolo JSON-lines frente a cualquier print() accidental de librerías
    sys.stdout = sys.stderr
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        proto_out.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass

    pythoncom.CoInitialize()
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                if not isinstance(req, dict):
                    resp = {"ok": False, "connected": False, "message": "Petición JSON inválida."}
                elif req.get("action") == "quit":
                    break
                else:
                    resp = _handle_request(req)
            except Exception as exc:
                resp = {
                    "ok": False,
                    "connected": False,
                    "message": f"Error en trabajador CAD: {exc}",
                }

            try:
                encoded = json.dumps(resp, ensure_ascii=False, allow_nan=False, default=str)
            except Exception as ser_exc:
                encoded = json.dumps(
                    {
                        "ok": False,
                        "connected": False,
                        "message": f"Error al serializar respuesta CAD: {ser_exc}",
                    },
                    ensure_ascii=False,
                )
            proto_out.write(encoded + "\n")
            proto_out.flush()
    finally:
        pythoncom.CoUninitialize()
