"""Cliente COM robusto para conectar en tiempo real con AutoCAD abierto en Windows."""

from __future__ import annotations

import base64
import contextlib
import ctypes
from ctypes import wintypes
import io
import math
import shutil
import threading
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Iterator, TypeVar

from PIL import Image, ImageGrab
import pythoncom
import win32com.client

from cad.lisp_runner import write_temp_lisp_script
from core.paths import get_backups_dir, get_captures_dir, get_temp_lisp_dir

_COM_LOCK = threading.RLock()
_LAST_GOOD_DOC_NAME: str = ""
_LAST_ACAD_HWND: int = 0
_LAST_CONTEXT: dict[str, Any] | None = None

RPC_E_CALL_REJECTED = -2147418111
RPC_E_SERVERCALL_RETRYLATER = -2147417846
BUSY_HRESULTS = {RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER}

WM_NULL = 0x0000
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
VK_ESCAPE = 0x1B
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
SW_RESTORE = 9

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _WIN32INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]

T = TypeVar("T")

INSUNITS_MAP: dict[int, str] = {
    0: "Sin unidades",
    1: "Pulgadas (in)",
    2: "Pies (ft)",
    3: "Millas",
    4: "Milímetros (mm)",
    5: "Centímetros (cm)",
    6: "Metros (m)",
    7: "Kilómetros (km)",
    8: "Micropulgadas",
    9: "Milésimas",
    10: "Yardas",
    11: "Angstroms",
    12: "Nanómetros",
    13: "Micras",
    14: "Decímetros (dm)",
    15: "Decámetros",
    16: "Hectómetros",
    17: "Gigámetros",
    18: "Unidades astronómicas",
    19: "Años luz",
    20: "Parsecs",
}

ENTITY_FRIENDLY_NAMES: dict[str, str] = {
    "AcDbLine": "Línea",
    "AcDbPolyline": "Polilínea",
    "AcDb2dPolyline": "Polilínea 2D",
    "AcDb3dPolyline": "Polilínea 3D",
    "AcDbCircle": "Círculo",
    "AcDbArc": "Arco",
    "AcDbEllipse": "Elipse",
    "AcDbSpline": "Spline",
    "AcDbBlockReference": "Bloque",
    "AcDbHatch": "Sombreado",
    "AcDbText": "Texto",
    "AcDbMText": "Texto múltiple",
    "AcDb3dSolid": "Sólido 3D",
    "AcDbRegion": "Región",
    "AcDbSurface": "Superficie",
    "AcDbRotatedDimension": "Cota",
    "AcDbAlignedDimension": "Cota alineada",
    "AcDbPoint": "Punto",
    "AcDbRasterImage": "Imagen",
}

AUTOCAD_PROGIDS: tuple[str, ...] = (
    "AutoCAD.Application",
    "AutoCAD.Application.26",
    "AutoCAD.Application.25.2",
    "AutoCAD.Application.25.1",
    "AutoCAD.Application.25",
    "AutoCAD.Application.24.3",
    "AutoCAD.Application.24.2",
    "AutoCAD.Application.24.1",
    "AutoCAD.Application.24",
    "AutoCAD.Application.23.1",
    "AutoCAD.Application.23",
)

MAX_LAYERS_CONTEXT = 80
MAX_SELECTION_INSPECT = 250
MAX_DETAILED_ENTITIES = 30


class AutoCADBusyError(RuntimeError):
    """AutoCAD está abierto y conectado, pero ocupado en un comando activo o diálogo."""


@contextlib.contextmanager
def com_thread_context() -> Iterator[None]:
    """Inicializa y libera COM de forma segura en cualquier hilo (ref-counted en Windows)."""
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


def _is_busy_error(exc: BaseException) -> bool:
    """Detecta todos los síntomas COM de que AutoCAD está en un comando activo (ej. -MText:)."""
    hresult = getattr(exc, "hresult", None)
    if hresult in BUSY_HRESULTS:
        return True
    args = getattr(exc, "args", ())
    if args and args[0] in BUSY_HRESULTS:
        return True
    msg = str(exc).lower()
    # Cuando AutoCAD rechaza IDispatch durante un comando, win32com late-binding suele lanzar "<unknown>.Name"
    if isinstance(exc, AttributeError) and "<unknown>." in msg:
        return True
    if any(
        tok in msg
        for tok in (
            "call was rejected",
            "llamada rechazada",
            "servercall_retrylater",
            "busy",
            "ocupado",
            "-2147418111",
            "-2147417846",
        )
    ):
        return True
    return False


def _com_retry(fn: Callable[[], T], retries: int = 3, delay: float = 0.16) -> T:
    """Ejecuta una llamada COM reintentando si AutoCAD está momentáneamente ocupado."""
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if _is_busy_error(exc) and attempt < retries - 1:
                time.sleep(delay)
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _find_acad_in_rot() -> Any | None:
    """Busca una instancia activa de AutoCAD directamente en la Running Object Table (ROT)."""
    try:
        rot = pythoncom.GetRunningObjectTable()
        enum = rot.EnumRunning()
        bind_ctx = pythoncom.CreateBindCtx(0)
        while True:
            monikers = enum.Next(1)
            if not monikers:
                break
            moniker = monikers[0]
            try:
                name = str(moniker.GetDisplayName(bind_ctx, None) or "")
            except Exception:
                continue
            lower = name.lower()
            if "autocad" in lower or lower.endswith(".dwg"):
                try:
                    obj = rot.GetObject(moniker)
                    disp = win32com.client.Dispatch(
                        obj.QueryInterface(pythoncom.IID_IDispatch)
                    )
                    cand = None
                    if hasattr(disp, "ActiveDocument"):
                        cand = disp
                    elif hasattr(disp, "Application") and hasattr(disp.Application, "ActiveDocument"):
                        cand = disp.Application
                    if cand is not None:
                        app_name = str(getattr(cand, "Name", "") or "").lower()
                        if "autocad" in app_name or hasattr(cand.ActiveDocument, "ModelSpace"):
                            return cand
                except Exception:
                    continue
    except Exception:
        pass
    return None


def _get_active_application(retries: int = 3) -> Any:
    """Conecta con la instancia de AutoCAD abierta probando ProgIDs y tabla ROT."""
    last_error: Exception | None = None
    for attempt in range(retries):
        for prog_id in AUTOCAD_PROGIDS:
            try:
                return win32com.client.GetActiveObject(prog_id)
            except Exception as exc:
                if last_error is None or "-2147221005" not in str(exc):
                    last_error = exc
                if _is_busy_error(exc):
                    break

        acad = _find_acad_in_rot()
        if acad is not None:
            return acad

        if attempt < retries - 1:
            time.sleep(0.18)

    if last_error and _is_busy_error(last_error):
        raise AutoCADBusyError(
            "AutoCAD está ocupado (posiblemente con un comando activo). Pulsa ESC en AutoCAD."
        )

    detail = f" ({last_error})" if last_error else ""
    if last_error and ("-2147221021" in str(last_error) or "unavailable" in str(last_error).lower()):
        raise RuntimeError(
            "No se detectó AutoCAD en la tabla COM de Windows. "
            "Si abriste AutoCAD como Administrador, ejecuta también iniciar.bat como Administrador."
            f"{detail}"
        )
    raise RuntimeError(f"No se detectó una ventana de AutoCAD abierta con un dibujo activo.{detail}")


def _find_autocad_hwnd_win32(acad: Any | None = None) -> int:
    """Obtiene el HWND de la ventana de AutoCAD sin depender de COM (funciona aunque esté ocupada)."""
    global _LAST_ACAD_HWND

    # 1) Intentar vía COM si no está ocupada
    if acad is not None:
        try:
            hwnd = int(getattr(acad, "HWND", 0) or 0)
            if hwnd and ctypes.windll.user32.IsWindow(hwnd):
                _LAST_ACAD_HWND = hwnd
                return hwnd
        except Exception:
            pass

    # 2) Usar HWND cacheado si sigue válido
    if _LAST_ACAD_HWND and ctypes.windll.user32.IsWindow(_LAST_ACAD_HWND):
        return _LAST_ACAD_HWND

    # 3) Buscar la ventana principal de AutoCAD directamente vía Win32 EnumWindows
    found: list[int] = []
    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def _cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        lower = title.lower()
        # Ignorar nuestra propia ventana flotante
        if "red panda cad ai assistant" in lower or "autocad ai assistant" in lower:
            return True
        if "autocad" in lower or ".dwg" in lower:
            cls_buf = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, cls_buf, 128)
            cls_name = cls_buf.value.lower()
            # Requerir clase de ventana MFC/Afx de AutoCAD para jamás confundir con VS Code, Chrome o Explorador
            if "afxmdiframe" in cls_name or cls_name.startswith("afx:"):
                found.append(int(hwnd))
                return False
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass

    if found:
        _LAST_ACAD_HWND = found[0]
        return found[0]
    return 0


def _wake_autocad_window(acad: Any | None = None) -> None:
    """Despierta la cola de mensajes de AutoCAD para que procese SendCommand al instante en segundo plano."""
    try:
        hwnd = _find_autocad_hwnd_win32(acad)
        if hwnd:
            ctypes.windll.user32.PostMessageW(hwnd, WM_NULL, 0, 0)
    except Exception:
        pass


def _send_real_escape_via_sendinput(acad_hwnd: int) -> bool:
    """Enfoca brevemente AutoCAD sin AttachThreadInput, envía 2 ESC reales (SendInput) y devuelve foco."""
    if not acad_hwnd:
        return False

    user32 = ctypes.windll.user32
    prev_hwnd = int(user32.GetForegroundWindow() or 0)

    try:
        if user32.IsIconic(acad_hwnd):
            user32.ShowWindow(acad_hwnd, SW_RESTORE)

        # Permitir transferencia de foco sin acoplar colas de entrada (nunca usar AttachThreadInput)
        try:
            user32.AllowSetForegroundWindow(0xFFFFFFFF)
        except Exception:
            pass

        user32.SetForegroundWindow(acad_hwnd)
        time.sleep(0.06)

        # Verificar que AutoCAD realmente tomó el foco antes de enviar ESC global (evitar enviarlo a otra app)
        if int(user32.GetForegroundWindow() or 0) != acad_hwnd:
            return False

        # Enviar 2 pulsaciones reales de ESC (VK_ESCAPE=0x1B, scan code=0x01)
        events = (_WIN32INPUT * 4)()
        for idx in (0, 2):
            events[idx].type = INPUT_KEYBOARD
            events[idx].union.ki = _KEYBDINPUT(VK_ESCAPE, 0x01, 0, 0, 0)
            events[idx + 1].type = INPUT_KEYBOARD
            events[idx + 1].union.ki = _KEYBDINPUT(VK_ESCAPE, 0x01, KEYEVENTF_KEYUP, 0, 0)

        sent = user32.SendInput(4, ctypes.byref(events), ctypes.sizeof(_WIN32INPUT))
        time.sleep(0.08)

        # Devolver foco suavemente a la ventana flotante si sigue existiendo
        if prev_hwnd and prev_hwnd != acad_hwnd and user32.IsWindow(prev_hwnd):
            user32.SetForegroundWindow(prev_hwnd)

        return bool(sent > 0)
    except Exception:
        return False


def _send_escape_to_autocad(acad: Any, doc: Any | None = None) -> None:
    """Cancela automáticamente cualquier comando abierto en AutoCAD (ej. -LAYER, -MText) sin intervención."""
    # 1) Si COM responde, intentar primero cancelar con \x03\x03 (sin cambiar foco)
    if doc is not None:
        try:
            doc.SendCommand("\x03\x03")
            _wake_autocad_window(acad)
            time.sleep(0.18)
            try:
                if int(doc.GetVariable("CMDACTIVE")) == 0:
                    return
            except Exception:
                pass
        except Exception:
            pass

    # 2) AutoCAD moderno (WPF) rechaza COM y PostMessage cuando un comando espera entrada:
    #    usar SendInput real con VK_ESCAPE (~150ms) y devolver foco al instante.
    hwnd = _find_autocad_hwnd_win32(acad)
    if hwnd:
        _send_real_escape_via_sendinput(hwnd)
        _wake_autocad_window(acad)
        time.sleep(0.18)


def _get_active_document(retries: int = 3, auto_cancel_busy: bool = False):
    """Obtiene (acad, doc) y opcionalmente cancela comandos atorados si AutoCAD está en medio de uno."""
    acad = _get_active_application(retries=retries)
    _find_autocad_hwnd_win32(acad)

    max_attempts = max(retries, 4) if auto_cancel_busy else retries
    for attempt in range(max_attempts):
        try:
            doc = acad.ActiveDocument
            _ = str(doc.Name)
            return acad, doc
        except Exception as exc:
            if _is_busy_error(exc):
                if auto_cancel_busy:
                    doc_ref = None
                    try:
                        doc_ref = acad.ActiveDocument
                    except Exception:
                        pass
                    _send_escape_to_autocad(acad, doc_ref)
                    continue
                if attempt < max_attempts - 1:
                    time.sleep(0.18)
                    continue
                raise AutoCADBusyError(
                    "AutoCAD tiene un comando activo en la línea de comandos. "
                    "Al enviar tu próxima petición lo cancelaré automáticamente."
                ) from exc
            if attempt < max_attempts - 1:
                time.sleep(0.18)
                continue
            raise RuntimeError(f"AutoCAD está abierto pero sin un dibujo accesible ({exc}).") from exc

    raise AutoCADBusyError("AutoCAD está ocupado en un comando activo. Pulsa ESC en AutoCAD.")


def _try_ensure_trusted_path(doc: Any) -> None:
    """Intenta agregar la carpeta temp_lisp a TRUSTEDPATHS para evitar bloqueos de SECURELOAD."""
    try:
        temp_folder = str(get_temp_lisp_dir().resolve())
        current = str(doc.GetVariable("TRUSTEDPATHS") or "")
        entries = [e.strip() for e in current.split(";") if e.strip()]
        normalized = {e.rstrip("\\/").lower() for e in entries}
        if temp_folder.rstrip("\\/").lower() not in normalized:
            entries.append(temp_folder)
            doc.SetVariable("TRUSTEDPATHS", ";".join(entries))
    except Exception:
        pass


def _extract_entity_geometry(ent: Any, raw_name: str, friendly: str, layer_name: str) -> tuple[dict[str, Any], list[float] | None]:
    """Extrae geometría clave de una entidad seleccionada sin ralentizar COM."""
    info: dict[str, Any] = {"type": friendly, "layer": layer_name}
    ent_bbox: list[float] | None = None

    try:
        ll, ur = ent.GetBoundingBox()
        ent_bbox = [
            round(float(ll[0]), 3),
            round(float(ll[1]), 3),
            round(float(ur[0]), 3),
            round(float(ur[1]), 3),
        ]
    except Exception:
        pass

    try:
        if raw_name == "AcDbLine":
            sp = ent.StartPoint
            ep = ent.EndPoint
            info["start"] = [round(float(sp[0]), 3), round(float(sp[1]), 3)]
            info["end"] = [round(float(ep[0]), 3), round(float(ep[1]), 3)]
            info["length"] = round(float(ent.Length), 3)
        elif raw_name in ("AcDbPolyline", "AcDb2dPolyline"):
            info["closed"] = bool(getattr(ent, "Closed", False))
            try:
                info["length"] = round(float(ent.Length), 3)
            except Exception:
                pass
            if info["closed"]:
                try:
                    info["area"] = round(float(ent.Area), 3)
                except Exception:
                    pass
            try:
                coords = list(ent.Coordinates)
                step = 2 if raw_name == "AcDbPolyline" else 3
                verts = [
                    [round(float(coords[i]), 3), round(float(coords[i + 1]), 3)]
                    for i in range(0, min(len(coords), step * 12), step)
                ]
                info["vertices_total"] = len(coords) // step
                info["vertices_sample"] = verts
            except Exception:
                pass
        elif raw_name == "AcDbCircle":
            c = ent.Center
            info["center"] = [round(float(c[0]), 3), round(float(c[1]), 3)]
            info["radius"] = round(float(ent.Radius), 3)
        elif raw_name == "AcDbArc":
            c = ent.Center
            info["center"] = [round(float(c[0]), 3), round(float(c[1]), 3)]
            info["radius"] = round(float(ent.Radius), 3)
        elif raw_name == "AcDbBlockReference":
            info["block_name"] = str(getattr(ent, "EffectiveName", "") or getattr(ent, "Name", ""))
            ip = ent.InsertionPoint
            info["pos"] = [round(float(ip[0]), 3), round(float(ip[1]), 3)]
        elif raw_name in ("AcDbText", "AcDbMText"):
            txt = str(getattr(ent, "TextString", "") or "").replace("\r", " ").replace("\n", " ").strip()
            info["text"] = txt[:80]
            ip = ent.InsertionPoint
            info["pos"] = [round(float(ip[0]), 3), round(float(ip[1]), 3)]
            try:
                info["height"] = round(float(ent.Height), 3)
            except Exception:
                pass
        elif ent_bbox:
            info["bbox"] = ent_bbox
    except Exception:
        if ent_bbox:
            info["bbox"] = ent_bbox

    return info, ent_bbox


def _read_selection_summary(doc: Any) -> dict[str, Any]:
    """Lee conteo, capas, caja envolvente y geometría real de los objetos realmente seleccionados en pantalla."""
    selection_set = None
    try:
        pickfirst = doc.PickfirstSelectionSet
        if pickfirst and pickfirst.Count > 0:
            selection_set = pickfirst
    except Exception:
        pass

    if selection_set is None:
        return {
            "count": 0,
            "by_type": {},
            "layers": [],
            "bbox": None,
            "items": [],
            "truncated": False,
        }

    total_count = int(selection_set.Count)
    limit = min(total_count, MAX_SELECTION_INSPECT)
    type_counts: Counter[str] = Counter()
    layers_seen: set[str] = set()
    detailed_items: list[dict[str, Any]] = []
    minx = miny = maxx = maxy = None

    for idx in range(limit):
        try:
            ent = selection_set.Item(idx)
            raw_name = str(getattr(ent, "ObjectName", "Objeto"))
            friendly = ENTITY_FRIENDLY_NAMES.get(raw_name, raw_name.replace("AcDb", ""))
            type_counts[friendly] += 1
            layer_name = str(getattr(ent, "Layer", ""))
            if layer_name:
                layers_seen.add(layer_name)

            if idx < MAX_DETAILED_ENTITIES:
                item_info, ent_bb = _extract_entity_geometry(ent, raw_name, friendly, layer_name)
                detailed_items.append(item_info)
                if ent_bb:
                    minx = ent_bb[0] if minx is None else min(minx, ent_bb[0])
                    miny = ent_bb[1] if miny is None else min(miny, ent_bb[1])
                    maxx = ent_bb[2] if maxx is None else max(maxx, ent_bb[2])
                    maxy = ent_bb[3] if maxy is None else max(maxy, ent_bb[3])
        except Exception:
            type_counts["Objeto"] += 1

    bbox_summary = None
    if minx is not None and miny is not None and maxx is not None and maxy is not None:
        bbox_summary = {
            "min": [round(minx, 3), round(miny, 3)],
            "max": [round(maxx, 3), round(maxy, 3)],
            "width": round(maxx - minx, 3),
            "height": round(maxy - miny, 3),
            "center": [round((minx + maxx) / 2.0, 3), round((miny + maxy) / 2.0, 3)],
        }

    return {
        "count": total_count,
        "by_type": dict(type_counts.most_common(10)),
        "layers": sorted(layers_seen)[:20],
        "bbox": bbox_summary,
        "items": detailed_items,
        "truncated": total_count > limit,
    }


def _empty_context(connected: bool, busy: bool, message: str, doc_name: str = "") -> dict[str, Any]:
    return {
        "connected": connected,
        "busy": busy,
        "doc_name": doc_name,
        "doc_full_name": "",
        "insunits_code": 0,
        "units_label": "",
        "active_layer": "",
        "view_center": [0.0, 0.0],
        "view_size": 0.0,
        "active_space": "",
        "layers": [],
        "layers_total": 0,
        "selection": {"count": 0, "by_type": {}, "layers": [], "truncated": False},
        "message": message,
    }


def get_drawing_context(full: bool = True) -> dict[str, Any]:
    """Lee estado del dibujo activo. full=False es ligero (barra); full=True lee capas, VIEWCTR y selección."""
    global _LAST_CONTEXT, _LAST_GOOD_DOC_NAME

    acquired = _COM_LOCK.acquire(blocking=full)
    if not acquired:
        if _LAST_CONTEXT is not None:
            return dict(_LAST_CONTEXT)
        return _empty_context(False, False, "AutoCAD ocupado en otra operación...")

    try:
        with com_thread_context():
            try:
                # Si es una consulta completa (antes de enviar prompt), cancelar comandos atorados si hiciera falta
                _acad, doc = _get_active_document(retries=3, auto_cancel_busy=full)
                doc_name = str(_com_retry(lambda: doc.Name))
                _LAST_GOOD_DOC_NAME = doc_name
                doc_full_name = ""
                try:
                    doc_full_name = str(getattr(doc, "FullName", "") or "")
                except Exception:
                    pass

                # Comprobar si hay un comando activo en AutoCAD (CMDACTIVE > 0)
                cmd_active = 0
                try:
                    cmd_active = int(doc.GetVariable("CMDACTIVE"))
                except Exception:
                    cmd_active = 0

                if full and cmd_active > 0:
                    _send_escape_to_autocad(_acad, doc)
                    try:
                        cmd_active = int(doc.GetVariable("CMDACTIVE"))
                    except Exception:
                        cmd_active = 0

                try:
                    insunits_code = int(doc.GetVariable("INSUNITS"))
                except Exception:
                    insunits_code = 0
                units_label = INSUNITS_MAP.get(insunits_code, f"Código {insunits_code}")

                try:
                    active_layer = str(doc.GetVariable("CLAYER"))
                except Exception:
                    active_layer = "0"

                view_center = [0.0, 0.0]
                view_size = 0.0
                active_space = "Espacio Modelo"
                layers: list[str] = []
                layers_total = 0

                if full:
                    try:
                        vc = doc.GetVariable("VIEWCTR")
                        if vc and len(vc) >= 2:
                            view_center = [round(float(vc[0]), 3), round(float(vc[1]), 3)]
                    except Exception:
                        pass

                    try:
                        view_size = round(float(doc.GetVariable("VIEWSIZE")), 3)
                    except Exception:
                        pass

                    try:
                        tilemode = int(doc.GetVariable("TILEMODE"))
                        active_space = (
                            "Espacio Modelo" if tilemode == 1 else "Presentación (Paper Space)"
                        )
                    except Exception:
                        pass

                    try:
                        layer_collection = doc.Layers
                        layers_total = int(layer_collection.Count)
                        for i in range(min(layers_total, MAX_LAYERS_CONTEXT)):
                            try:
                                layers.append(str(layer_collection.Item(i).Name))
                            except Exception:
                                continue
                    except Exception:
                        pass

                    selection = _read_selection_summary(doc)
                    extents: list[float] | None = None
                    strategic_placement: dict[str, Any] | None = None
                    try:
                        ex1 = doc.GetVariable("EXTMIN")
                        ex2 = doc.GetVariable("EXTMAX")
                        if ex1 and ex2 and float(ex1[0]) <= float(ex2[0]) and float(ex1[1]) <= float(ex2[1]):
                            if (
                                abs(float(ex1[0])) < 1e15
                                and abs(float(ex2[0])) < 1e15
                                and abs(float(ex1[1])) < 1e15
                                and abs(float(ex2[1])) < 1e15
                            ):
                                extents = [
                                    round(float(ex1[0]), 3),
                                    round(float(ex1[1]), 3),
                                    round(float(ex2[0]), 3),
                                    round(float(ex2[1]), 3),
                                ]
                    except Exception:
                        extents = None
                    try:
                        u_scale = _unit_scale_from_insunits(insunits_code)
                        # Chequeo rápido (0.15s máx) para no retrasar get_drawing_context; análisis completo en autocad_find_empty_spot
                        strategic_placement = _compute_strategic_spot_in_doc(
                            doc=doc,
                            width=10.0 * u_scale,
                            height=8.0 * u_scale,
                            view_center=view_center,
                            view_size=view_size,
                            insunits_code=insunits_code,
                            extents=extents,
                            selection=selection,
                            fast_mode=True,
                        )
                    except Exception:
                        strategic_placement = None
                else:
                    sel_count = 0
                    try:
                        pf = doc.PickfirstSelectionSet
                        if pf:
                            sel_count = int(pf.Count)
                    except Exception:
                        pass
                    selection = {
                        "count": sel_count,
                        "by_type": {},
                        "layers": [],
                        "truncated": False,
                    }
                    extents = None
                    strategic_placement = None

                result = {
                    "connected": True,
                    "busy": cmd_active > 0,
                    "doc_name": doc_name,
                    "doc_full_name": doc_full_name,
                    "insunits_code": insunits_code,
                    "units_label": units_label,
                    "active_layer": active_layer,
                    "view_center": view_center,
                    "view_size": view_size,
                    "extents": extents,
                    "strategic_placement": strategic_placement,
                    "active_space": active_space,
                    "layers": layers,
                    "layers_total": layers_total,
                    "selection": selection,
                    "message": (
                        f"{doc_name} (comando activo en AutoCAD)"
                        if cmd_active > 0
                        else f"Conectado a {doc_name}"
                    ),
                }
                _LAST_CONTEXT = result
                return result
            except AutoCADBusyError as busy_exc:
                # AutoCAD SIGUE abierto y conectado, solo tiene un comando activo
                result = _empty_context(
                    connected=True,
                    busy=True,
                    message=str(busy_exc),
                    doc_name=_LAST_GOOD_DOC_NAME or "AutoCAD (comando activo)",
                )
                _LAST_CONTEXT = result
                return result
            except Exception as exc:
                result = _empty_context(connected=False, busy=False, message=str(exc))
                _LAST_CONTEXT = result
                return result
    finally:
        _COM_LOCK.release()


def _wait_for_lisp_result(result_path: Path, timeout_s: float = 2.6) -> dict[str, Any] | None:
    """Espera brevemente a que AutoCAD escriba el archivo de estado del script ejecutado."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if result_path.exists():
            try:
                raw = result_path.read_text(encoding="utf-8", errors="replace").strip()
                if raw:
                    if raw.startswith("ERROR|"):
                        return {
                            "status": "error",
                            "error": raw.split("|", 1)[1] or "Error en AutoLISP",
                        }
                    parts = raw.split("|")
                    if parts[0] == "OK":
                        count = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
                        bbox = None
                        if len(parts) >= 6:
                            try:
                                bbox = [
                                    float(parts[2]),
                                    float(parts[3]),
                                    float(parts[4]),
                                    float(parts[5]),
                                ]
                            except ValueError:
                                bbox = None
                        return {"status": "ok", "created_count": count, "bbox": bbox}
            except OSError:
                pass
        time.sleep(0.12)
    return None


def execute_autolisp(raw_lisp: str) -> dict[str, Any]:
    """Envuelve, guarda en .lsp temporal, libera comandos atorados si existen y ejecuta en AutoCAD."""
    global _LAST_GOOD_DOC_NAME

    if not raw_lisp or not raw_lisp.strip():
        return {"ok": False, "message": "No hay código AutoLISP para ejecutar."}

    try:
        script_path, result_path, load_cmd = write_temp_lisp_script(raw_lisp)
    except ValueError as val_err:
        return {"ok": False, "message": f"Código AutoLISP inválido: {val_err}"}
    except Exception as exc:
        return {"ok": False, "message": f"No se pudo preparar el archivo temporal .lsp: {exc}"}

    with _COM_LOCK:
        with com_thread_context():
            try:
                acad, doc = _get_active_document(retries=3, auto_cancel_busy=True)
                doc_name = _LAST_GOOD_DOC_NAME or "dibujo activo"
                try:
                    doc_name = str(_com_retry(lambda: doc.Name))
                    _LAST_GOOD_DOC_NAME = doc_name
                except Exception:
                    pass

                # Si quedó algún comando a medias (ej. -MText:), cancelarlo antes de cargar el script
                try:
                    if int(doc.GetVariable("CMDACTIVE")) > 0:
                        _send_escape_to_autocad(acad, doc)
                except Exception:
                    _send_escape_to_autocad(acad, doc)

                _try_ensure_trusted_path(doc)
                _com_retry(lambda: doc.SendCommand(load_cmd), retries=3)
                _wake_autocad_window(acad)
            except Exception as exc:
                return {
                    "ok": False,
                    "script_path": str(script_path),
                    "message": f"No se pudo enviar a AutoCAD: {exc}",
                }

        feedback = _wait_for_lisp_result(result_path, timeout_s=14.0)
        _CLUSTER_CACHE["key"] = None
        _CLUSTER_CACHE["data"] = None

    if feedback is None:
        return {
            "ok": False,
            "timeout": True,
            "script_path": str(script_path),
            "doc_name": doc_name,
            "created_count": None,
            "bbox": None,
            "message": (
                f"Enviado a {doc_name}, pero AutoCAD no devolvió confirmación a tiempo. "
                "Revisa si AutoCAD mostró un aviso de seguridad (Cargar/Load) o pulsa ESC en AutoCAD."
            ),
        }

    if feedback["status"] == "error":
        return {
            "ok": False,
            "script_path": str(script_path),
            "doc_name": doc_name,
            "created_count": 0,
            "bbox": None,
            "message": f"Error en AutoCAD: {feedback['error']}",
        }

    count = feedback.get("created_count", 0)
    bbox = feedback.get("bbox")
    if count > 0 and bbox:
        cx = round((bbox[0] + bbox[2]) / 2.0, 2)
        cy = round((bbox[1] + bbox[3]) / 2.0, 2)
        msg = f"Ejecutado en {doc_name} · {count} objeto(s) nuevo(s) cerca de ({cx}, {cy})."
    elif count > 0:
        msg = f"Ejecutado en {doc_name} · {count} objeto(s) nuevo(s)."
    else:
        msg = f"Ejecutado en {doc_name} (sin objetos nuevos; p. ej. cambios de capas o propiedades)."

    return {
        "ok": True,
        "script_path": str(script_path),
        "doc_name": doc_name,
        "created_count": count,
        "bbox": bbox,
        "message": msg,
    }


def zoom_to_bbox(bbox: list[float]) -> dict[str, Any]:
    """Hace zoom en AutoCAD usando acad.ZoomWindow COM nativo (sin tocar la línea de comandos)."""
    if not bbox or len(bbox) != 4:
        return {"ok": False, "message": "No hay coordenadas para enfocar."}

    try:
        vals = [float(v) for v in bbox]
        if not all(math.isfinite(v) for v in vals):
            return {"ok": False, "message": "Las coordenadas para enfocar no son números válidos."}
    except Exception:
        return {"ok": False, "message": "Las coordenadas para enfocar deben ser 4 números [minx, miny, maxx, maxy]."}

    minx, maxx = min(vals[0], vals[2]), max(vals[0], vals[2])
    miny, maxy = min(vals[1], vals[3]), max(vals[1], vals[3])
    dx = max(maxx - minx, 1.0)
    dy = max(maxy - miny, 1.0)
    pad = max(dx, dy) * 0.25
    x1, y1 = minx - pad, miny - pad
    x2, y2 = maxx + pad, maxy + pad

    with _COM_LOCK:
        with com_thread_context():
            try:
                acad, doc = _get_active_document(retries=3, auto_cancel_busy=True)
                p1 = win32com.client.VARIANT(
                    pythoncom.VT_ARRAY | pythoncom.VT_R8, [x1, y1, 0.0]
                )
                p2 = win32com.client.VARIANT(
                    pythoncom.VT_ARRAY | pythoncom.VT_R8, [x2, y2, 0.0]
                )
                try:
                    _com_retry(lambda: acad.ZoomWindow(p1, p2), retries=3)
                except Exception:
                    # Respaldo seguro con _non para evitar interferencia de OSMODE
                    cmd = f"_.ZOOM _W _non {x1:.4f},{y1:.4f} _non {x2:.4f},{y2:.4f}\n"
                    _com_retry(lambda: doc.SendCommand(cmd), retries=3)
                _wake_autocad_window(acad)
                return {"ok": True, "message": "Vista enfocada en los objetos creados."}
            except Exception as exc:
                return {"ok": False, "message": f"No se pudo enfocar en AutoCAD: {exc}"}


def _find_redpanda_visible_hwnds() -> list[int]:
    """Encuentra las ventanas visibles de Red Panda CAD AI Assistant para ocultarlas 0.15s durante la captura."""
    found: list[int] = []
    try:
        user32 = ctypes.windll.user32
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def _cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            lower = buf.value.strip().lower()
            if lower in ("red panda cad ai assistant", "autocad ai assistant"):
                found.append(int(hwnd))
            return True

        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return found


def capture_autocad_view() -> dict[str, Any]:
    """Captura una imagen limpia de la ventana activa de AutoCAD (oculta Red Panda ~0.15s para no tapar el plano)."""
    hwnd = _find_autocad_hwnd_win32(None)
    if not hwnd:
        with _COM_LOCK:
            with com_thread_context():
                try:
                    acad = _get_active_application(retries=2)
                    hwnd = _find_autocad_hwnd_win32(acad)
                except Exception:
                    hwnd = 0

    if not hwnd:
        return {
            "ok": False,
            "message": "No se encontró la ventana de AutoCAD visible para capturar.",
        }

    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        return {
            "ok": False,
            "message": "AutoCAD está minimizado. Restaura la ventana de AutoCAD para capturar su vista.",
        }

    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return {"ok": False, "message": "No se pudieron obtener las dimensiones de AutoCAD."}

    left, top, right, bottom = int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
    if right - left < 120 or bottom - top < 120:
        return {"ok": False, "message": "La ventana de AutoCAD es demasiado pequeña para capturar."}

    hidden_hwnds: list[int] = []
    SW_HIDE = 0
    SW_SHOWNA = 8
    try:
        try:
            # Ocultar Red Panda de forma asíncrona solo ~150 ms mientras Windows captura AutoCAD limpio
            for rp_hwnd in _find_redpanda_visible_hwnds():
                try:
                    user32.ShowWindowAsync(wintypes.HWND(rp_hwnd), SW_HIDE)
                    hidden_hwnds.append(rp_hwnd)
                except Exception:
                    pass
            if hidden_hwnds:
                time.sleep(0.12)
            img = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True)
        finally:
            from core.win32_utils import hide_window_from_taskbar

            for rp_hwnd in hidden_hwnds:
                try:
                    user32.ShowWindowAsync(wintypes.HWND(rp_hwnd), SW_SHOWNA)
                    hide_window_from_taskbar(rp_hwnd)
                except Exception:
                    pass
            hidden_hwnds.clear()

        if img.mode not in ("RGB",):
            img = img.convert("RGB")

        work_img = img.copy()
        if max(work_img.size) > 1280:
            work_img.thumbnail((1280, 1280), Image.Resampling.LANCZOS)

        # Guardar captura ligera en JPEG (10x mas rapido que PNG optimize=True y 2-3x mas ligero para las IAs)
        cap_dir = get_captures_dir()
        try:
            old_caps = sorted(cap_dir.glob("cad_view_*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in old_caps[20:]:
                try:
                    old.unlink()
                except OSError:
                    pass
        except Exception:
            pass

        buf = io.BytesIO()
        work_img.save(buf, format="JPEG", quality=76)
        jpg_bytes = buf.getvalue()

        cap_name = f"cad_view_{int(time.time())}_{uuid.uuid4().hex[:6]}.jpg"
        cap_path = cap_dir / cap_name
        cap_path.write_bytes(jpg_bytes)
        b64_data = base64.b64encode(jpg_bytes).decode("ascii")

        # Miniatura para mostrar en el chat
        thumb = work_img.copy()
        thumb.thumbnail((240, 240), Image.Resampling.LANCZOS)
        tbuf = io.BytesIO()
        thumb.save(tbuf, format="JPEG", quality=78)
        thumb_b64 = base64.b64encode(tbuf.getvalue()).decode("ascii")

        w, h = work_img.size
        return {
            "ok": True,
            "name": cap_name,
            "path": str(cap_path.resolve()),
            "mime_type": "image/jpeg",
            "width": w,
            "height": h,
            "base64_data": b64_data,
            "thumbnail_data_url": f"data:image/jpeg;base64,{thumb_b64}",
            "message": f"Vista de AutoCAD capturada ({w}×{h} px).",
        }
    except Exception as exc:
        return {"ok": False, "message": f"No se pudo capturar la vista de AutoCAD: {exc}"}


def undo_last_action() -> dict[str, Any]:
    """Ejecuta el comando internacional _.U en AutoCAD para deshacer el último bloque."""
    with _COM_LOCK:
        with com_thread_context():
            try:
                _acad, doc = _get_active_document(retries=3, auto_cancel_busy=True)
                doc_name = _LAST_GOOD_DOC_NAME or "AutoCAD"
                try:
                    doc_name = str(_com_retry(lambda: doc.Name))
                except Exception:
                    pass
                _com_retry(lambda: doc.SendCommand("_.U\n"), retries=3)
                _wake_autocad_window(_acad)
                _CLUSTER_CACHE["key"] = None
                _CLUSTER_CACHE["data"] = None
                return {
                    "ok": True,
                    "message": f"Deshecho último cambio en {doc_name}.",
                }
            except Exception as exc:
                return {
                    "ok": False,
                    "message": f"No se pudo deshacer en AutoCAD: {exc}",
                }


def backup_active_drawing() -> dict[str, Any]:
    """Guarda una copia de seguridad rápida (.dwg) del plano activo en %APPDATA%\\...\\backups\\ sin alterar tu archivo."""
    with _COM_LOCK:
        with com_thread_context():
            try:
                _acad, doc = _get_active_document(retries=3, auto_cancel_busy=False)
                doc_name = str(_com_retry(lambda: doc.Name) or "dibujo.dwg")
                full_name = ""
                saved_flag = True
                try:
                    full_name = str(_com_retry(lambda: doc.FullName) or "")
                except Exception:
                    pass
                try:
                    saved_flag = bool(_com_retry(lambda: doc.Saved))
                except Exception:
                    saved_flag = True

                backups_dir = get_backups_dir()
                stem = Path(doc_name).stem or "plano"
                safe_stem = "".join(ch if (ch.isalnum() or ch in ("-", "_", " ")) else "_" for ch in stem).strip()[:48] or "plano"
                stamp = time.strftime("%Y%m%d_%H%M%S")
                dest = backups_dir / f"{safe_stem}_backup_{stamp}.dwg"

                # Mantener los últimos 25 respaldos para no llenar el disco
                try:
                    old_files = sorted(backups_dir.glob("*.dwg"), key=lambda p: p.stat().st_mtime, reverse=True)
                    for old in old_files[25:]:
                        try:
                            old.unlink()
                        except Exception:
                            pass
                except Exception:
                    pass

                if full_name and Path(full_name).is_file():
                    shutil.copy2(full_name, dest)
                    if not saved_flag:
                        msg = (
                            f"Respaldo creado: {dest.name} (copia de tu último guardado; "
                            "pulsa Ctrl+S en AutoCAD si también quieres respaldar cambios recientes)."
                        )
                    else:
                        msg = f"Respaldo guardado: {dest.name}"
                    return {
                        "ok": True,
                        "path": str(dest.resolve()),
                        "filename": dest.name,
                        "backups_dir": str(backups_dir.resolve()),
                        "unsaved_changes": not saved_flag,
                        "message": msg,
                    }

                return {
                    "ok": False,
                    "message": (
                        "Este plano aún no tiene nombre ni ruta en disco. "
                        "Guárdalo una vez en AutoCAD (Ctrl+S) y vuelve a pulsar Respaldo para copiarlo sin renombrar tu archivo."
                    ),
                }
            except Exception as exc:
                return {
                    "ok": False,
                    "message": f"No se pudo crear el respaldo: {exc}",
                }


def _unit_scale_from_insunits(insunits_code: int) -> float:
    """Devuelve factor aproximado respecto a 1 metro según INSUNITS de AutoCAD."""
    return {
        1: 39.37,    # Pulgadas
        2: 3.2808,   # Pies
        4: 1000.0,   # Milímetros
        5: 100.0,    # Centímetros
        6: 1.0,      # Metros
    }.get(int(insunits_code or 0), 1.0)


def _box_entity_count_fast(doc: Any, x1: float, y1: float, x2: float, y2: float) -> int:
    """Comprueba en ~4ms (filtro C++ Crossing) cuántos objetos tocan o ocupan el rectángulo [x1,y1]-[x2,y2]."""
    ss_name = "_RP_AI_SPOT_SS"
    try:
        doc.SelectionSets.Item(ss_name).Delete()
    except Exception:
        pass
    old_offscreen = None
    try:
        val = int(doc.GetVariable("SELECTIONOFFSCREEN"))
        if val == 0:
            old_offscreen = val
            doc.SetVariable("SELECTIONOFFSCREEN", 1)
    except Exception:
        old_offscreen = None

    ss = doc.SelectionSets.Add(ss_name)
    try:
        p1 = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(min(x1, x2)), float(min(y1, y2)), 0.0])
        p2 = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(max(x1, x2)), float(max(y1, y2)), 0.0])
        # 1 = acSelectionSetCrossing
        ss.Select(1, p1, p2)
        return int(ss.Count)
    except Exception:
        return -1
    finally:
        try:
            ss.Clear()
        except Exception:
            pass
        try:
            ss.Delete()
        except Exception:
            pass
        if old_offscreen is not None:
            try:
                doc.SetVariable("SELECTIONOFFSCREEN", old_offscreen)
            except Exception:
                pass


_CLUSTER_CACHE: dict[str, Any] = {"key": None, "ts": 0.0, "data": None}


def _get_active_space_block(doc: Any) -> tuple[Any, bool]:
    """Devuelve (bloque_espacio_activo, es_paper_space) respetando TILEMODE y CVPORT."""
    try:
        tilemode = int(doc.GetVariable("TILEMODE"))
        cvport = int(doc.GetVariable("CVPORT"))
        if tilemode == 0 and cvport == 1:
            return doc.ActiveLayout.Block, True
    except Exception:
        pass
    return doc.ModelSpace, False


def _sample_real_drawing_cluster(
    doc: Any,
    extents: list[float] | None,
    u_scale: float,
    doc_key: str = "",
) -> dict[str, Any] | None:
    """Muestrea en ~0.10s 64 entidades reales del espacio activo para hallar el núcleo real de planos (inmune a outliers)."""
    try:
        space_blk, is_paper = _get_active_space_block(doc)
        total = int(space_blk.Count)
    except Exception:
        return None

    if total <= 0:
        return None

    ext_key = tuple(round(float(v), 1) for v in extents) if extents and len(extents) == 4 else None
    cache_key = (doc_key or "", is_paper, total, ext_key)
    now = time.monotonic()
    if (
        _CLUSTER_CACHE["key"] == cache_key
        and _CLUSTER_CACHE["data"] is not None
        and (now - float(_CLUSTER_CACHE["ts"])) < 25.0
    ):
        return dict(_CLUSTER_CACHE["data"])

    # Si el dibujo ya es compacto (< 180 m) y pequeño en Espacio Modelo, usar extents directamente
    if not is_paper and extents and len(extents) == 4:
        ew = float(extents[2]) - float(extents[0])
        eh = float(extents[3]) - float(extents[1])
        if max(ew, eh) <= 180.0 * u_scale and total <= 8000:
            x1, y1, x2, y2 = [float(v) for v in extents]
            data = {
                "bounds": [x1, y1, x2, y2],
                "right_anchor": [x2, (y1 + y2) / 2.0],
                "top_anchor": [(x1 + x2) / 2.0, y2],
                "bottom_anchor": [(x1 + x2) / 2.0, y1],
                "left_anchor": [x1, (y1 + y2) / 2.0],
                "entity_total": total,
            }
            _CLUSTER_CACHE["key"] = cache_key
            _CLUSTER_CACHE["ts"] = now
            _CLUSTER_CACHE["data"] = data
            return dict(data)

    sample_target = 64
    step = max(1, total // sample_target)
    boxes: list[tuple[float, float, float, float]] = []
    t0 = time.monotonic()
    for i in range(0, total, step):
        if len(boxes) >= sample_target or (time.monotonic() - t0) > 0.45:
            break
        try:
            ll, ur = space_blk.Item(i).GetBoundingBox()
            bx1, by1 = float(ll[0]), float(ll[1])
            bx2, by2 = float(ur[0]), float(ur[1])
            if abs(bx1) < 1e12 and abs(by1) < 1e12 and abs(bx2) < 1e12 and abs(by2) < 1e12:
                boxes.append((bx1, by1, bx2, by2))
        except Exception:
            continue

    if not boxes:
        return None

    # Filtrar outliers usando percentiles P05-P95 sobre los centros reales muestreados
    cxs = sorted((b[0] + b[2]) / 2.0 for b in boxes)
    cys = sorted((b[1] + b[3]) / 2.0 for b in boxes)
    n = len(boxes)
    lo_i = max(0, int(n * 0.05))
    hi_i = min(n - 1, int(n * 0.95))
    px1, px2 = cxs[lo_i], cxs[hi_i]
    py1, py2 = cys[lo_i], cys[hi_i]
    span_x = max(20.0 * u_scale, px2 - px1)
    span_y = max(20.0 * u_scale, py2 - py1)

    # Quedarse solo con las muestras que pertenecen al núcleo real (descarta cualquier punto aislado a miles de metros)
    inliers = [
        b
        for b in boxes
        if (px1 - span_x * 0.25) <= ((b[0] + b[2]) / 2.0) <= (px2 + span_x * 0.25)
        and (py1 - span_y * 0.25) <= ((b[1] + b[3]) / 2.0) <= (py2 + span_y * 0.25)
    ]
    if not inliers:
        inliers = boxes

    rx1 = min(b[0] for b in inliers)
    ry1 = min(b[1] for b in inliers)
    rx2 = max(b[2] for b in inliers)
    ry2 = max(b[3] for b in inliers)

    # Anclas pegadas a planos REALES en cada borde (no al centro geométrico de una caja vacía)
    rightmost = max(inliers, key=lambda b: b[2])
    topmost = max(inliers, key=lambda b: b[3])
    bottommost = min(inliers, key=lambda b: b[1])
    leftmost = min(inliers, key=lambda b: b[0])

    data = {
        "bounds": [rx1, ry1, rx2, ry2],
        "right_anchor": [rightmost[2], (rightmost[1] + rightmost[3]) / 2.0],
        "top_anchor": [(topmost[0] + topmost[2]) / 2.0, topmost[3]],
        "bottom_anchor": [(bottommost[0] + bottommost[2]) / 2.0, bottommost[1]],
        "left_anchor": [leftmost[0], (leftmost[1] + leftmost[3]) / 2.0],
        "entity_total": total,
    }
    _CLUSTER_CACHE["key"] = cache_key
    _CLUSTER_CACHE["ts"] = time.monotonic()
    _CLUSTER_CACHE["data"] = data
    return dict(data)


def _compute_strategic_spot_in_doc(
    doc: Any,
    width: float | None,
    height: float | None,
    view_center: list[float],
    view_size: float,
    insunits_code: int,
    extents: list[float] | None,
    selection: dict[str, Any] | None = None,
    fast_mode: bool = False,
) -> dict[str, Any]:
    """Calcula una ubicación estratégica libre junto a los planos reales (inmune a puntos perdidos/outliers y nunca a ciegas en 0,0)."""
    u = _unit_scale_from_insunits(insunits_code)
    w = max(float(width) if (width is not None and float(width) > 0) else 10.0 * u, 0.1 * u)
    h = max(float(height) if (height is not None and float(height) > 0) else 8.0 * u, 0.1 * u)
    pad = max(1.5 * u, min(w, h) * 0.30)

    sel_bbox = (selection or {}).get("bbox") if isinstance(selection, dict) else None
    vx, vy = float(view_center[0]), float(view_center[1])
    candidates: list[tuple[float, float, str]] = []

    if isinstance(sel_bbox, dict) and sel_bbox.get("min") and sel_bbox.get("max"):
        sx1, sy1 = float(sel_bbox["min"][0]), float(sel_bbox["min"][1])
        sx2, sy2 = float(sel_bbox["max"][0]), float(sel_bbox["max"][1])
        scx, scy = (sx1 + sx2) / 2.0, (sy1 + sy2) / 2.0
        candidates.extend([
            (sx2 + pad + w / 2.0, scy, "Junto a la derecha de los objetos seleccionados"),
            (scx, sy1 - pad - h / 2.0, "Debajo de los objetos seleccionados"),
            (scx, sy2 + pad + h / 2.0, "Arriba de los objetos seleccionados"),
            (sx1 - pad - w / 2.0, scy, "A la izquierda de los objetos seleccionados"),
        ])
    elif isinstance(sel_bbox, (list, tuple)) and len(sel_bbox) == 4:
        sx1, sy1, sx2, sy2 = [float(v) for v in sel_bbox]
        scx, scy = (sx1 + sx2) / 2.0, (sy1 + sy2) / 2.0
        candidates.extend([
            (sx2 + pad + w / 2.0, scy, "Junto a la derecha de los objetos seleccionados"),
            (scx, sy1 - pad - h / 2.0, "Debajo de los objetos seleccionados"),
            (scx, sy2 + pad + h / 2.0, "Arriba de los objetos seleccionados"),
            (sx1 - pad - w / 2.0, scy, "A la izquierda de los objetos seleccionados"),
        ])

    doc_key = ""
    try:
        doc_key = str(getattr(doc, "FullName", "") or getattr(doc, "Name", "") or "")
    except Exception:
        doc_key = ""

    cluster_info = _sample_real_drawing_cluster(doc, extents, u, doc_key=doc_key)
    if cluster_info is not None:
        cx1, cy1, cx2, cy2 = cluster_info["bounds"]
        cw, ch = max(1.0, cx2 - cx1), max(1.0, cy2 - cy1)
        rax, ray = cluster_info["right_anchor"]
        tax, tay = cluster_info["top_anchor"]
        bax, bay = cluster_info["bottom_anchor"]
        lax, lay = cluster_info["left_anchor"]

        # ¿El arquitecto está haciendo zoom de trabajo cerca del núcleo real de planos?
        near_pad = max(40.0 * u, max(cw, ch) * 0.25)
        view_focused_near_cluster = (
            (cx1 - near_pad) <= vx <= (cx2 + near_pad)
            and (cy1 - near_pad) <= vy <= (cy2 + near_pad)
            and (0 < view_size <= max(160.0 * u, max(cw, ch) * 0.85))
        )

        if view_focused_near_cluster:
            candidates.append((vx, vy, "En el centro libre de tu vista actual"))
            for mult in (1.1, 2.2, 3.5):
                dx = (w + pad) * mult
                dy = (h + pad) * mult
                candidates.extend([
                    (vx + dx, vy, "Espacio libre inmediato a la derecha de tu vista actual"),
                    (vx, vy - dy, "Espacio libre inmediato debajo de tu vista actual"),
                    (vx, vy + dy, "Espacio libre inmediato arriba de tu vista actual"),
                    (vx - dx, vy, "Espacio libre inmediato a la izquierda de tu vista actual"),
                ])

        # Candidatos pegados a los PLANOS REALES del proyecto (marcha progresiva para librar cualquier bloque vecino)
        for mult in (1.5, 4.0, 9.0, 18.0):
            off_x = max(pad * mult, 6.0 * u * mult) + w / 2.0
            off_y = max(pad * mult, 6.0 * u * mult) + h / 2.0
            candidates.extend([
                (rax + off_x, ray, "Zona libre inmediata a la derecha de tus planos principales"),
                (tax, tay + off_y, "Zona libre inmediata arriba de tus planos principales"),
                (bax, bay - off_y, "Zona libre inmediata debajo de tus planos principales"),
                (lax - off_x, lay, "Zona libre inmediata a la izquierda de tus planos principales"),
            ])
    elif not candidates:
        cx, cy = (vx, vy) if (abs(vx) > 0.01 or abs(vy) > 0.01) else (round(5.0 * u, 2), round(5.0 * u, 2))
        return {
            "ok": True,
            "origin_bl": [round(cx - w / 2.0, 3), round(cy - h / 2.0, 3)],
            "center": [round(cx, 3), round(cy, 3)],
            "width": round(w, 3),
            "height": round(h, 3),
            "clear": True,
            "reason": "Dibujo vacío: ubicado limpiamente en el centro de tu vista actual.",
        }

    best_cx, best_cy, best_reason = candidates[0]
    best_count = 10**9
    t0 = time.monotonic()
    budget = 0.22 if fast_mode else 0.75
    for cx, cy, reason in candidates:
        if (time.monotonic() - t0) > budget:
            break
        cnt = _box_entity_count_fast(
            doc,
            cx - w / 2.0 - pad * 0.65,
            cy - h / 2.0 - pad * 0.65,
            cx + w / 2.0 + pad * 0.65,
            cy + h / 2.0 + pad * 0.65,
        )
        if cnt == 0:
            return {
                "ok": True,
                "origin_bl": [round(cx - w / 2.0, 3), round(cy - h / 2.0, 3)],
                "center": [round(cx, 3), round(cy, 3)],
                "width": round(w, 3),
                "height": round(h, 3),
                "clear": True,
                "reason": reason,
            }
        if 0 <= cnt < best_count:
            best_count = cnt
            best_cx, best_cy, best_reason = cx, cy, reason

    return {
        "ok": True,
        "origin_bl": [round(best_cx - w / 2.0, 3), round(best_cy - h / 2.0, 3)],
        "center": [round(best_cx, 3), round(best_cy, 3)],
        "width": round(w, 3),
        "height": round(h, 3),
        "clear": best_count == 0,
        "reason": best_reason,
    }


def find_strategic_empty_spot(width: float | None = None, height: float | None = None) -> dict[str, Any]:
    """Encuentra un espacio libre estratégico (sin traslapar dibujos ni alejarse ni caer en 0,0) para un dibujo de width x height."""
    with _COM_LOCK:
        with com_thread_context():
            try:
                _acad, doc = _get_active_document(retries=2, auto_cancel_busy=False)
                insunits_code = 0
                try:
                    insunits_code = int(doc.GetVariable("INSUNITS"))
                except Exception:
                    pass
                view_center = [0.0, 0.0]
                view_size = 0.0
                try:
                    vc = doc.GetVariable("VIEWCTR")
                    if vc and len(vc) >= 2:
                        view_center = [float(vc[0]), float(vc[1])]
                except Exception:
                    pass
                try:
                    view_size = float(doc.GetVariable("VIEWSIZE"))
                except Exception:
                    pass
                extents = None
                try:
                    ex1 = doc.GetVariable("EXTMIN")
                    ex2 = doc.GetVariable("EXTMAX")
                    if ex1 and ex2 and float(ex1[0]) <= float(ex2[0]) and float(ex1[1]) <= float(ex2[1]):
                        if (
                            abs(float(ex1[0])) < 1e15
                            and abs(float(ex2[0])) < 1e15
                            and abs(float(ex1[1])) < 1e15
                            and abs(float(ex2[1])) < 1e15
                        ):
                            extents = [float(ex1[0]), float(ex1[1]), float(ex2[0]), float(ex2[1])]
                except Exception:
                    pass
                selection = _read_selection_summary(doc)
                spot = _compute_strategic_spot_in_doc(
                    doc=doc,
                    width=width,
                    height=height,
                    view_center=view_center,
                    view_size=view_size,
                    insunits_code=insunits_code,
                    extents=extents,
                    selection=selection,
                )
                spot["units_label"] = INSUNITS_MAP.get(insunits_code, f"Código {insunits_code}")
                spot["message"] = (
                    f"Ubicación estratégica libre: origen inferior izquierdo {spot['origin_bl']}, "
                    f"centro {spot['center']} ({spot['reason']})."
                )
                return spot
            except Exception as exc:
                return {"ok": False, "message": f"No se pudo calcular ubicación estratégica: {exc}"}


def _block_ref_effective_name(obj: Any) -> str:
    try:
        eff = str(getattr(obj, "EffectiveName", "") or "").strip()
        if eff:
            return eff
    except Exception:
        pass
    try:
        return str(getattr(obj, "Name", "") or "").strip()
    except Exception:
        return ""


def list_drawing_blocks(limit: int = 120) -> dict[str, Any]:
    """Lista ultrarrápida (<0.2s) de bloques reutilizables en el .dwg activo sin recorrer ModelSpace."""
    with _COM_LOCK:
        with com_thread_context():
            try:
                t0 = time.monotonic()
                _acad, doc = _get_active_document(retries=2, auto_cancel_busy=False)
                doc_name = str(_com_retry(lambda: doc.Name) or "dibujo.dwg")

                blocks_out: list[dict[str, Any]] = []
                blocks_col = _com_retry(lambda: doc.Blocks)
                total_raw = int(_com_retry(lambda: blocks_col.Count))
                for i in range(total_raw):
                    # Límite estricto de tiempo (1.5s) para jamás trabar a ninguna IA en planos masivos
                    if (time.monotonic() - t0) > 1.5:
                        break
                    try:
                        blk = blocks_col.Item(i)
                        name = str(blk.Name or "")
                        if not name or name.startswith("*") or "|" in name:
                            continue
                        if bool(getattr(blk, "IsXRef", False)):
                            continue
                        blocks_out.append({"name": name})
                    except Exception:
                        continue

                blocks_out.sort(key=lambda b: b["name"].lower())
                return {
                    "ok": True,
                    "doc_name": doc_name,
                    "total_blocks": len(blocks_out),
                    "blocks": blocks_out[:limit],
                    "message": f"Se encontraron {len(blocks_out)} bloque(s) reutilizable(s) en {doc_name}.",
                }
            except Exception as exc:
                return {"ok": False, "blocks": [], "message": f"No se pudieron listar los bloques: {exc}"}


def list_layouts() -> dict[str, Any]:
    """Lista todas las pestañas de presentación (Model y Layouts), tamaño de papel, viewports y pies de plano."""
    with _COM_LOCK:
        with com_thread_context():
            try:
                t0 = time.monotonic()
                _acad, doc = _get_active_document(retries=2, auto_cancel_busy=False)
                doc_name = str(_com_retry(lambda: doc.Name) or "dibujo.dwg")
                active_name = ""
                try:
                    active_name = str(_com_retry(lambda: doc.ActiveLayout.Name) or "")
                except Exception:
                    pass

                layouts_col = _com_retry(lambda: doc.Layouts)
                total = int(_com_retry(lambda: layouts_col.Count))
                items: list[dict[str, Any]] = []
                truncated = False
                for i in range(total):
                    try:
                        lay = layouts_col.Item(i)
                        lname = str(lay.Name or "")
                        tab_order = int(getattr(lay, "TabOrder", i))
                        is_model = bool(getattr(lay, "ModelType", False)) or lname.lower() == "model"
                        media = ""
                        try:
                            media = str(getattr(lay, "CanonicalMediaName", "") or "")
                        except Exception:
                            pass

                        vp_count = 0
                        title_blocks: list[str] = []
                        if not is_model and (time.monotonic() - t0) <= 2.0:
                            try:
                                blk = lay.Block
                                bcnt = int(blk.Count)
                                for j in range(min(bcnt, 500)):
                                    if (time.monotonic() - t0) > 2.0:
                                        truncated = True
                                        break
                                    try:
                                        ent = blk.Item(j)
                                        oname = str(getattr(ent, "ObjectName", ""))
                                        if oname == "AcDbViewport":
                                            vp_count += 1
                                        elif oname == "AcDbBlockReference" and bool(getattr(ent, "HasAttributes", False)):
                                            bn = _block_ref_effective_name(ent)
                                            if bn and bn not in title_blocks:
                                                title_blocks.append(bn)
                                    except Exception:
                                        continue
                                vp_count = max(0, vp_count - 1)
                            except Exception:
                                pass
                        elif not is_model:
                            truncated = True

                        items.append(
                            {
                                "name": lname,
                                "tab_order": tab_order,
                                "is_model": is_model,
                                "active": lname.lower() == active_name.lower(),
                                "paper_media": media,
                                "viewports": vp_count,
                                "attributed_blocks": title_blocks,
                            }
                        )
                    except Exception:
                        continue

                items.sort(key=lambda x: x["tab_order"])
                return {
                    "ok": True,
                    "doc_name": doc_name,
                    "active_layout": active_name,
                    "layouts": items,
                    "truncated": truncated,
                    "message": f"{len(items)} pestaña(s) encontrada(s) en {doc_name} (activa: {active_name}).",
                }
            except Exception as exc:
                return {"ok": False, "layouts": [], "message": f"No se pudieron leer los Layouts: {exc}"}


def switch_layout(layout_name: str) -> dict[str, Any]:
    """Cambia la pestaña activa de AutoCAD (Model o cualquier Layout/Presentación)."""
    target = str(layout_name or "").strip()
    if not target:
        return {"ok": False, "message": "Especifica el nombre del Layout o 'Model'."}
    with _COM_LOCK:
        with com_thread_context():
            try:
                _acad, doc = _get_active_document(retries=2, auto_cancel_busy=True)
                layouts_col = _com_retry(lambda: doc.Layouts)
                total = int(_com_retry(lambda: layouts_col.Count))
                matched = None
                available: list[str] = []
                for i in range(total):
                    lay = layouts_col.Item(i)
                    lname = str(lay.Name or "")
                    available.append(lname)
                    if lname.lower() == target.lower():
                        matched = lay
                        break
                if matched is None:
                    return {
                        "ok": False,
                        "message": f"No existe el Layout '{target}'. Disponibles: {', '.join(available)}",
                    }
                _com_retry(lambda: setattr(doc, "ActiveLayout", matched))
                _wake_autocad_window(_acad)
                return {
                    "ok": True,
                    "active_layout": str(matched.Name),
                    "message": f"Vista cambiada a '{matched.Name}'.",
                }
            except Exception as exc:
                return {"ok": False, "message": f"No se pudo cambiar de Layout: {exc}"}


def _escape_acad_wcmatch(text: str) -> str:
    """Escapa comodines wcmatch de AutoCAD (#@.*?~[],`) para filtros DXF exactos."""
    specials = set("#@.*?~[],`")
    return "".join(f"`{ch}" if ch in specials else ch for ch in text)


def _select_attributed_inserts_fast(doc: Any, layout_name: str = "") -> list[tuple[str, Any]]:
    """Filtro C++ nativo de AutoCAD (0='INSERT', 66=1[, 410=layout]): <0.05s incluso en planos de 100,000 objetos."""
    ss_name = "_RP_AI_ATTR_SS"
    try:
        doc.SelectionSets.Item(ss_name).Delete()
    except Exception:
        pass

    clean = str(layout_name or "").strip()
    target_layout = ""
    if clean and clean != "*":
        # Resolver mayúsculas/minúsculas exactas del nombre del Layout
        try:
            lays = doc.Layouts
            for i in range(int(lays.Count)):
                ln = str(lays.Item(i).Name or "")
                if ln.lower() == clean.lower():
                    target_layout = ln
                    break
        except Exception:
            target_layout = clean
        if not target_layout:
            return []
    elif not clean:
        try:
            target_layout = str(doc.ActiveLayout.Name or "")
        except Exception:
            target_layout = ""

    ss = doc.SelectionSets.Add(ss_name)
    try:
        ftypes = [0, 66]
        fdata: list[Any] = ["INSERT", 1]
        if target_layout:
            ftypes.append(410)
            fdata.append(_escape_acad_wcmatch(target_layout))

        v_types = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_I2, ftypes)
        v_data = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_VARIANT, fdata)
        # 5 = acSelectionSetAll
        ss.Select(5, None, None, v_types, v_data)
        cnt = int(ss.Count)
        out: list[tuple[str, Any]] = []
        t0 = time.monotonic()
        for i in range(min(cnt, 1500)):
            if (time.monotonic() - t0) > 2.0:
                break
            try:
                ent = ss.Item(i)
                lname = target_layout
                if not lname:
                    try:
                        owner = doc.ObjectIdToObject(ent.OwnerID)
                        lname = str(getattr(owner, "Layout", None).Name)
                    except Exception:
                        lname = "Drawing"
                out.append((lname, ent))
            except Exception:
                continue
        return out
    finally:
        try:
            ss.Clear()
        except Exception:
            pass
        try:
            ss.Delete()
        except Exception:
            pass


def get_block_attributes(block_name: str = "", layout_name: str = "") -> dict[str, Any]:
    """Lee bloques con atributos (pies de plano/cajetines) usando filtro C++ nativo de AutoCAD (<0.08s)."""
    bfilter = str(block_name or "").strip().lower()
    with _COM_LOCK:
        with com_thread_context():
            try:
                _acad, doc = _get_active_document(retries=2, auto_cancel_busy=False)
                doc_name = str(_com_retry(lambda: doc.Name) or "dibujo.dwg")
                entries = _select_attributed_inserts_fast(doc, layout_name)

                results: list[dict[str, Any]] = []
                for lname, ent in entries:
                    try:
                        eff_name = _block_ref_effective_name(ent)
                        if bfilter and bfilter not in eff_name.lower():
                            continue
                        attrs_list: list[dict[str, str]] = []
                        for att in ent.GetAttributes():
                            try:
                                attrs_list.append(
                                    {
                                        "tag": str(att.TagString or ""),
                                        "value": str(att.TextString or ""),
                                    }
                                )
                            except Exception:
                                continue
                        pt = [0.0, 0.0]
                        try:
                            ip = ent.InsertionPoint
                            pt = [round(float(ip[0]), 3), round(float(ip[1]), 3)]
                        except Exception:
                            pass
                        results.append(
                            {
                                "handle": str(getattr(ent, "Handle", "") or ""),
                                "name": eff_name,
                                "layer": str(getattr(ent, "Layer", "") or ""),
                                "layout": lname,
                                "insertion_point": pt,
                                "attributes": attrs_list,
                            }
                        )
                        if len(results) >= 60:
                            break
                    except Exception:
                        continue

                return {
                    "ok": True,
                    "doc_name": doc_name,
                    "count": len(results),
                    "blocks": results,
                    "message": f"Se leyeron {len(results)} bloque(s) con atributos en {doc_name}.",
                }
            except Exception as exc:
                return {"ok": False, "blocks": [], "message": f"No se pudieron leer atributos: {exc}"}


def update_block_attributes(
    updates: dict[str, str],
    block_name: str = "",
    handle: str = "",
    layout_name: str = "",
) -> dict[str, Any]:
    """Actualiza atributos de pies de plano/bloques usando filtro C++ nativo de AutoCAD (<0.15s)."""
    if not isinstance(updates, dict) or not updates:
        return {"ok": False, "message": "Debes indicar al menos un par etiqueta:valor en 'updates'."}

    norm_updates = {str(k).strip().upper(): str(v) for k, v in updates.items() if str(k).strip()}
    bfilter = str(block_name or "").strip().lower()
    hfilter = str(handle or "").strip().upper()

    with _COM_LOCK:
        with com_thread_context():
            try:
                _acad, doc = _get_active_document(retries=2, auto_cancel_busy=True)
                entries: list[tuple[str, Any]] = []
                if hfilter:
                    # Búsqueda O(1) directa por Handle (funciona en cualquier Layout sin depender del activo)
                    try:
                        ent = doc.HandleToObject(hfilter)
                        if ent is not None and bool(getattr(ent, "HasAttributes", False)):
                            lname = "Drawing"
                            try:
                                owner = doc.ObjectIdToObject(ent.OwnerID)
                                lname = str(getattr(owner, "Layout", None).Name)
                            except Exception:
                                pass
                            entries = [(lname, ent)]
                    except Exception:
                        entries = []
                if not entries:
                    entries = _select_attributed_inserts_fast(doc, layout_name)

                updated_blocks = 0
                updated_tags = 0
                touched_layouts: list[str] = []

                undo_started = False
                try:
                    doc.StartUndoMark()
                    undo_started = True
                except Exception:
                    pass

                try:
                    for lname, ent in entries:
                        try:
                            ent_handle = str(getattr(ent, "Handle", "") or "").upper()
                            if hfilter and ent_handle != hfilter:
                                continue
                            eff_name = _block_ref_effective_name(ent)
                            if bfilter and bfilter not in eff_name.lower():
                                continue

                            block_changed = False
                            for att in ent.GetAttributes():
                                try:
                                    tag_up = str(att.TagString or "").strip().upper()
                                    if tag_up in norm_updates:
                                        att.TextString = norm_updates[tag_up]
                                        att.Update()
                                        updated_tags += 1
                                        block_changed = True
                                except Exception:
                                    continue
                            if block_changed:
                                try:
                                    ent.Update()
                                except Exception:
                                    pass
                                updated_blocks += 1
                                if lname not in touched_layouts:
                                    touched_layouts.append(lname)
                        except Exception:
                            continue
                finally:
                    if undo_started:
                        try:
                            doc.EndUndoMark()
                        except Exception:
                            pass

                if updated_blocks > 0:
                    try:
                        doc.Regen(1)
                    except Exception:
                        pass
                    _wake_autocad_window(_acad)
                    return {
                        "ok": True,
                        "updated_blocks": updated_blocks,
                        "updated_tags": updated_tags,
                        "layouts": touched_layouts,
                        "message": (
                            f"Actualizados {updated_tags} atributo(s) en {updated_blocks} bloque(s) "
                            f"({', '.join(touched_layouts)})."
                        ),
                    }
                return {
                    "ok": False,
                    "updated_blocks": 0,
                    "updated_tags": 0,
                    "message": "No se encontraron bloques o etiquetas coincidentes para actualizar.",
                }
            except Exception as exc:
                return {"ok": False, "message": f"No se pudieron actualizar atributos: {exc}"}
