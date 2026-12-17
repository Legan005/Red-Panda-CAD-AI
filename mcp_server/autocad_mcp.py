"""Servidor MCP (Model Context Protocol, JSON-RPC 2.0 sobre stdio) para controlar AutoCAD en tiempo real."""

from __future__ import annotations

import json
import sys
from pathlib import Path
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
from core.notes import read_studio_notes
from core.version import APP_VERSION

SERVER_INFO = {
    "name": "autocad-ia",
    "version": APP_VERSION,
}

TOOLS_CATALOG: list[dict[str, Any]] = [
    {
        "name": "autocad_get_drawing_context",
        "description": (
            "Lee el estado real del dibujo activo en AutoCAD: nombre del archivo .dwg, unidades (INSUNITS), "
            "capa activa (CLAYER), centro de vista actual (VIEWCTR), tamaño visible (VIEWSIZE), extensión real del plano (extents), "
            "ubicación estratégica libre ya calculada (strategic_placement), lista de capas y geometría de objetos seleccionados."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_execute_autolisp",
        "description": (
            "Ejecuta código AutoLISP de forma segura en el dibujo abierto de AutoCAD. "
            "El entorno ya protege OSMODE, CMDECHO, FILEDIA, CMDDIA, _.UNDO _Begin/_End y *error*, "
            "y expone helpers rápidos sin prompts: "
            "(_ai_layer \"CAPA\" color), (_ai_layer_lt \"CAPA\" color \"CENTER\"), "
            "(_ai_line p1 p2), (_ai_pline pts closed), (_ai_rect p1 p2), (_ai_circle c r), "
            "(_ai_rebar c r), (_ai_hatch ename \"AR-CONC\" esc ang), (_ai_text pt h \"TXT\"), "
            "(_ai_text_left pt h \"TXT\"), (_ai_leader p1 p2 p3 \"NOTA\" h), "
            "(_ai_dim p1 p2 pt_cota), (_ai_grid_bubble pt r \"A\"), "
            "(_ai_insert_block \"BLOQUE\" pt sx sy rot), (_ai_door pt ancho ang swing), "
            "(_ai_window pt ancho esp ang), (_ai_level pt \"N.P.T. +0.00\" h), "
            "(_ai_north pt r), (_ai_section_mark pt ang \"A\" r). "
            "Devuelve cuántos objetos se crearon, su caja envolvente [minx, miny, maxx, maxy] o el error exacto."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "autolisp": {
                    "type": "string",
                    "description": "Código AutoLISP válido y balanceado a ejecutar en AutoCAD.",
                }
            },
            "required": ["autolisp"],
        },
    },
    {
        "name": "autocad_capture_view",
        "description": (
            "Toma una captura de pantalla en vivo de la ventana activa de AutoCAD y la devuelve como imagen "
            "(y ruta guardada en disco) para inspeccionar visualmente el plano o verificar lo que acabas de dibujar."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_zoom_bbox",
        "description": (
            "Hace zoom en AutoCAD directamente sobre una caja envolvente [minx, miny, maxx, maxy] con margen, "
            "usando COM nativo ZoomWindow sin tocar la línea de comandos."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bbox": {
                    "type": "array",
                    "items": {"type": "number"},
                    "minItems": 4,
                    "maxItems": 4,
                    "description": "Coordenadas [minx, miny, maxx, maxy] devueltas por autocad_execute_autolisp.",
                }
            },
            "required": ["bbox"],
        },
    },
    {
        "name": "autocad_undo",
        "description": "Deshace en AutoCAD la última operación completa (bloque UNDO).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_backup_drawing",
        "description": (
            "Crea una copia de seguridad rápida (.dwg) del plano activo antes de hacer modificaciones grandes, "
            "sin cambiar el nombre ni sobrescribir el dibujo abierto."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_find_empty_spot",
        "description": (
            "Analiza espacialmente el plano abierto en AutoCAD y devuelve coordenadas (origin_bl y center) "
            "100% libres y estratégicas justo junto a la vista actual o a los planos existentes — nunca en 0,0 ni lejos en el vacío. "
            "Úsala SIEMPRE antes de dibujar una planta, detalle o conjunto nuevo indicando su ancho y alto aproximados en unidades del dibujo."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {
                    "type": "number",
                    "description": "Ancho aproximado del dibujo nuevo en las unidades del plano (ej. 12.0 en metros).",
                },
                "height": {
                    "type": "number",
                    "description": "Alto aproximado del dibujo nuevo en las unidades del plano (ej. 8.0 en metros).",
                },
            },
            "required": ["width", "height"],
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_list_blocks",
        "description": (
            "Lista los bloques reutilizables que ya existen dentro del archivo .dwg abierto "
            "(puertas, muebles, árboles, norte, cajetines, etc.), incluyendo sus etiquetas de atributos y cuántas veces están insertados."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Máximo de bloques a listar (por defecto 120).",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_list_layouts",
        "description": (
            "Lista todas las pestañas de AutoCAD (Model y Layouts/Presentaciones), cuál está activa, "
            "tamaño de papel, cantidad de Viewports y bloques de pie de plano/cajetín en cada presentación."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_switch_layout",
        "description": "Cambia la pestaña activa en AutoCAD entre 'Model' o cualquier Layout/Presentación.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layout_name": {
                    "type": "string",
                    "description": "Nombre exacto de la pestaña (ej. 'Model', 'Layout1', 'PLANTA BAJA').",
                }
            },
            "required": ["layout_name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_get_block_attributes",
        "description": (
            "Lee los atributos (etiquetas y textos actuales) de bloques con atributos como pies de plano, cajetines o sellos. "
            "Usa layout_name='*' para leer todos los Layouts del archivo."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "block_name": {
                    "type": "string",
                    "description": "Filtro opcional por nombre del bloque (ej. 'PIE_PLANO' o vacío para todos).",
                },
                "layout_name": {
                    "type": "string",
                    "description": "Espacio a leer: vacío = pestaña activa, '*' = todos los Layouts, o nombre exacto del Layout.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_update_block_attributes",
        "description": (
            "Actualiza atributos de pies de plano/cajetines o bloques con atributos por handle o por nombre de bloque. "
            "Usa layout_name='*' para actualizar el mismo campo (ej. FECHA, PROYECTO, REVISION) en todas las presentaciones a la vez."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "updates": {
                    "type": "object",
                    "description": "Diccionario {ETIQUETA: nuevo_valor}, ej. {\"PROYECTO\": \"CASA VERDE\", \"FECHA\": \"DIC 2026\"}.",
                    "additionalProperties": {"type": "string"},
                },
                "block_name": {
                    "type": "string",
                    "description": "Nombre (o parte del nombre) del bloque a actualizar.",
                },
                "handle": {
                    "type": "string",
                    "description": "Handle único de un bloque específico devuelto por autocad_get_block_attributes.",
                },
                "layout_name": {
                    "type": "string",
                    "description": "Vacío = pestaña activa, '*' = todos los Layouts, o nombre exacto del Layout.",
                },
            },
            "required": ["updates"],
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_get_studio_notes",
        "description": "Lee las notas y estándares fijos del despacho del arquitecto (notas_ia.md).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "autocad_insert_file",
        "description": (
            "Inserta un archivo local .dwg o .dxf en el dibujo activo de AutoCAD como bloque o referencia externa (XREF)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Ruta completa en disco del archivo .dwg o .dxf.",
                },
                "mode": {
                    "type": "string",
                    "enum": ["block", "xref"],
                    "default": "block",
                    "description": "'block' para insertar con _.-INSERT o 'xref' para enlazar con _.-XREF.",
                },
                "x": {"type": "number", "default": 0.0},
                "y": {"type": "number", "default": 0.0},
                "scale": {"type": "number", "default": 1.0},
                "rotation": {"type": "number", "default": 0.0},
            },
            "required": ["file_path"],
        },
    },
]


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "autocad_get_drawing_context":
        ctx = get_drawing_context(full=True)
        return {
            "content": [{"type": "text", "text": json.dumps(ctx, ensure_ascii=False, indent=2)}],
            "isError": not bool(ctx.get("connected")),
        }

    if name == "autocad_execute_autolisp":
        code = str(arguments.get("autolisp") or "")
        res = execute_autolisp(code)
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_capture_view":
        cap = capture_autocad_view()
        if not cap.get("ok"):
            return {
                "content": [{"type": "text", "text": str(cap.get("message", "No se pudo capturar."))}],
                "isError": True,
            }
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"{cap['message']} Archivo guardado en: {cap['path']}",
                },
                {
                    "type": "image",
                    "data": cap["base64_data"],
                    "mimeType": cap.get("mime_type", "image/jpeg"),
                },
            ],
            "isError": False,
        }

    if name == "autocad_zoom_bbox":
        bbox = arguments.get("bbox") or []
        res = zoom_to_bbox([float(v) for v in bbox])
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_undo":
        res = undo_last_action()
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_backup_drawing":
        res = backup_active_drawing()
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_find_empty_spot":
        res = find_strategic_empty_spot(
            float(arguments.get("width") or 10.0),
            float(arguments.get("height") or 8.0),
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_list_blocks":
        res = list_drawing_blocks(int(arguments.get("limit") or 120))
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_list_layouts":
        res = list_layouts()
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_switch_layout":
        res = switch_layout(str(arguments.get("layout_name") or ""))
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_get_block_attributes":
        res = get_block_attributes(
            str(arguments.get("block_name") or ""),
            str(arguments.get("layout_name") or ""),
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_update_block_attributes":
        res = update_block_attributes(
            arguments.get("updates") or {},
            str(arguments.get("block_name") or ""),
            str(arguments.get("handle") or ""),
            str(arguments.get("layout_name") or ""),
        )
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    if name == "autocad_get_studio_notes":
        notes = read_studio_notes()
        return {
            "content": [{"type": "text", "text": notes}],
            "isError": False,
        }

    if name == "autocad_insert_file":
        raw_path = str(arguments.get("file_path") or "").strip()
        p_obj = Path(raw_path) if raw_path else None
        if not p_obj or not p_obj.is_file():
            return {
                "content": [{"type": "text", "text": f"Archivo no encontrado: {raw_path}"}],
                "isError": True,
            }
        lisp_path = str(p_obj.resolve()).replace("\\", "/").replace('"', '\\"')
        mode = str(arguments.get("mode") or "block").lower()
        x = float(arguments.get("x") or 0.0)
        y = float(arguments.get("y") or 0.0)
        scale = float(arguments.get("scale") or 1.0)
        rot = float(arguments.get("rotation") or 0.0)
        if mode == "xref":
            lisp = f'(command "_.-XREF" "_Attach" "{lisp_path}" (list {x} {y} 0.0) {scale} {scale} {rot})'
        else:
            lisp = f'(command "_.-INSERT" "{lisp_path}" (list {x} {y} 0.0) {scale} {scale} {rot})'
        res = execute_autolisp(lisp)
        return {
            "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
            "isError": not bool(res.get("ok")),
        }

    return {
        "content": [{"type": "text", "text": f"Herramienta desconocida: {name}"}],
        "isError": True,
    }


def _handle_jsonrpc(req: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(req, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Petición JSON-RPC inválida (se esperaba un objeto)."},
        }
    has_id = "id" in req
    req_id = req.get("id")
    method = str(req.get("method") or "")
    raw_params = req.get("params")
    params = raw_params if isinstance(raw_params, dict) else {}

    # Notificaciones JSON-RPC 2.0 (sin campo 'id' o prefijo notifications/) no llevan respuesta
    if (not has_id) or method.startswith("notifications/"):
        return None

    if method == "initialize":
        proto = str(params.get("protocolVersion") or "2024-11-05")
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": TOOLS_CATALOG},
        }

    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        raw_args = params.get("arguments")
        tool_args = raw_args if isinstance(raw_args, dict) else {}
        try:
            result = _call_tool(tool_name, tool_args)
        except Exception as exc:
            result = {
                "content": [{"type": "text", "text": f"Error interno en {tool_name}: {exc}"}],
                "isError": True,
            }
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Método no soportado: {method}"},
    }


def run_mcp_stdio_server() -> None:
    """Ejecuta el servidor MCP leyendo mensajes JSON-RPC por stdin y escribiendo por stdout (LF puro)."""
    proto_out = sys.stdout
    # Proteger el flujo JSON-RPC frente a cualquier print() accidental de librerías
    sys.stdout = sys.stderr
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        proto_out.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass

    def _emit(payload: dict[str, Any]) -> None:
        try:
            line_out = json.dumps(payload, ensure_ascii=False, allow_nan=False, default=str)
        except Exception as ser_exc:
            line_out = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": payload.get("id"),
                    "error": {"code": -32603, "message": f"Error de serialización: {ser_exc}"},
                },
                ensure_ascii=False,
            )
        proto_out.write(line_out + "\n")
        proto_out.flush()

    pythoncom.CoInitialize()
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except Exception as exc:
                _emit(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": f"JSON inválido: {exc}"},
                    }
                )
                continue

            try:
                resp = _handle_jsonrpc(req)
            except Exception as exc:
                resp = {
                    "jsonrpc": "2.0",
                    "id": req.get("id") if isinstance(req, dict) else None,
                    "error": {"code": -32603, "message": f"Error interno MCP: {exc}"},
                }
            if resp is not None:
                _emit(resp)
    finally:
        pythoncom.CoUninitialize()
