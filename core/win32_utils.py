"""Utilidades Win32 nativas sin pythonnet: Always on Top (SetWindowPos) y diálogo nativo de archivos."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from typing import Sequence

HWND_TOP = 0
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_ASYNCWINDOWPOS = 0x4000
WM_CLOSE = 0x0010
SW_HIDE = 0
SW_SHOW = 5
SW_SHOWNA = 8
SW_RESTORE = 9

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsWindowVisible.restype = wintypes.BOOL
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.IsIconic.restype = wintypes.BOOL
_user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.ShowWindowAsync.restype = wintypes.BOOL
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.PostMessageW.restype = wintypes.BOOL
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_user32.SetForegroundWindow.restype = wintypes.BOOL
_user32.GetForegroundWindow.argtypes = []
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
_user32.GetWindowTextLengthW.restype = ctypes.c_int
_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowTextW.restype = ctypes.c_int
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_uint,
]
_user32.SetWindowPos.restype = wintypes.BOOL


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


_CLSID_TASKBAR_LIST = _GUID(
    0x56FDF344, 0xFD6D, 0x11D0, (ctypes.c_ubyte * 8)(0x95, 0x8A, 0x00, 0x60, 0x97, 0xC9, 0xA0, 0x90)
)
_IID_ITASKBAR_LIST = _GUID(
    0x56FDF342, 0xFD6D, 0x11D0, (ctypes.c_ubyte * 8)(0x95, 0x8A, 0x00, 0x60, 0x97, 0xC9, 0xA0, 0x90)
)


def hide_window_from_taskbar(hwnd: int) -> bool:
    """Quita el botón de la barra de tareas vía ITaskbarList::DeleteTab (mantiene barra de título moderna, cero congelamientos)."""
    if not hwnd:
        return False
    ole32 = ctypes.windll.ole32
    co_inited = False
    p_tb = ctypes.c_void_p()
    try:
        # COINIT_APARTMENTTHREADED = 2; S_OK (0) o S_FALSE (1) requieren CoUninitialize
        hr_init = int(ole32.CoInitializeEx(None, 2))
        if hr_init in (0, 1):
            co_inited = True
        hr = int(
            ole32.CoCreateInstance(
                ctypes.byref(_CLSID_TASKBAR_LIST),
                None,
                1,  # CLSCTX_INPROC_SERVER
                ctypes.byref(_IID_ITASKBAR_LIST),
                ctypes.byref(p_tb),
            )
        )
        if hr != 0 or not p_tb.value:
            return False
        vtable = ctypes.cast(
            ctypes.cast(p_tb, ctypes.POINTER(ctypes.c_void_p))[0],
            ctypes.POINTER(ctypes.c_void_p),
        )
        hr_init_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtable[3])
        delete_tab_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND)(vtable[5])
        release_fn = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])
        try:
            if hr_init_fn(p_tb) != 0:
                return False
            return delete_tab_fn(p_tb, wintypes.HWND(hwnd)) == 0
        finally:
            release_fn(p_tb)
    except Exception:
        return False
    finally:
        if co_inited:
            try:
                ole32.CoUninitialize()
            except Exception:
                pass


def find_autocad_main_hwnd() -> int:
    """Encuentra el HWND principal de AutoCAD (visible o minimizado) vía Win32 puro sin COM."""
    try:
        found: list[int] = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _cb(hwnd, _lparam):
            if not _user32.IsWindowVisible(hwnd):
                return True
            length = _user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            tbuf = ctypes.create_unicode_buffer(length + 1)
            _user32.GetWindowTextW(hwnd, tbuf, length + 1)
            lower = tbuf.value.lower()
            if "red panda cad ai assistant" in lower or "autocad ai assistant" in lower:
                return True
            if "autocad" in lower or ".dwg" in lower:
                cbuf = ctypes.create_unicode_buffer(128)
                _user32.GetClassNameW(hwnd, cbuf, 128)
                cls_lower = cbuf.value.lower()
                if "afxmdiframe" in cls_lower or cls_lower.startswith("afx:"):
                    found.append(int(hwnd))
                    return False
            return True

        _user32.EnumWindows(WNDENUMPROC(_cb), 0)
        return found[0] if found else 0
    except Exception:
        return 0


def is_window_minimized(hwnd: int) -> bool:
    if not hwnd:
        return False
    try:
        return bool(_user32.IsIconic(hwnd))
    except Exception:
        return False


def is_window_visible(hwnd: int) -> bool:
    if not hwnd:
        return False
    try:
        return bool(_user32.IsWindowVisible(hwnd))
    except Exception:
        return False


def show_window_async(hwnd: int, show: bool, activate: bool = False) -> bool:
    if not hwnd:
        return False
    try:
        cmd = (SW_SHOW if activate else SW_SHOWNA) if show else SW_HIDE
        return bool(_user32.ShowWindowAsync(hwnd, cmd))
    except Exception:
        return False


def post_close_window(hwnd: int) -> bool:
    if not hwnd:
        return False
    try:
        return bool(_user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))
    except Exception:
        return False

OFN_ALLOWMULTISELECT = 0x00000200
OFN_EXPLORER = 0x00080000
OFN_FILEMUSTEXIST = 0x00001000
OFN_PATHMUSTEXIST = 0x00000800
OFN_NOCHANGEDIR = 0x00000008


class OPENFILENAMEW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD),
        ("hwndOwner", wintypes.HWND),
        ("hInstance", wintypes.HINSTANCE),
        ("lpstrFilter", wintypes.LPCWSTR),
        ("lpstrCustomFilter", wintypes.LPWSTR),
        ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD),
        ("lpstrFile", wintypes.LPWSTR),
        ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", wintypes.LPWSTR),
        ("nMaxFileTitle", wintypes.DWORD),
        ("lpstrInitialDir", wintypes.LPCWSTR),
        ("lpstrTitle", wintypes.LPCWSTR),
        ("Flags", wintypes.DWORD),
        ("nFileOffset", wintypes.WORD),
        ("nFileExtension", wintypes.WORD),
        ("lpstrDefExt", wintypes.LPCWSTR),
        ("lCustData", wintypes.LPARAM),
        ("lpfnHook", wintypes.LPVOID),
        ("lpTemplateName", wintypes.LPCWSTR),
        ("pvReserved", wintypes.LPVOID),
        ("dwReserved", wintypes.DWORD),
        ("FlagsEx", wintypes.DWORD),
    ]


def acquire_single_instance_mutex(name: str = "Local\\RedPandaCADAI_SingleInstance_v1") -> tuple[int, bool]:
    """Crea un Mutex Win32 de instancia única con handle 64-bit y GetLastError seguro."""
    try:
        ctypes.set_last_error(0)
        handle = _kernel32.CreateMutexW(None, False, name)
        already_exists = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
        return int(handle or 0), bool(already_exists)
    except Exception:
        return 0, False


def find_window_handle_by_title(
    title: str,
    own_process_only: bool = True,
    include_hidden: bool = False,
) -> int:
    """Encuentra el HWND de nuestra ventana por título exacto (opcionalmente incluyendo ventanas ocultas con SW_HIDE)."""
    try:
        my_pid = os.getpid()
        found: list[int] = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _cb(hwnd, _lparam):
            if not include_hidden and not _user32.IsWindowVisible(hwnd):
                return True
            length = _user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            tbuf = ctypes.create_unicode_buffer(length + 1)
            _user32.GetWindowTextW(hwnd, tbuf, length + 1)
            if tbuf.value != title:
                return True
            pid = wintypes.DWORD(0)
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if own_process_only:
                if int(pid.value) == my_pid:
                    found.append(int(hwnd))
                    return False
            else:
                cbuf = ctypes.create_unicode_buffer(128)
                _user32.GetClassNameW(hwnd, cbuf, 128)
                cls_lower = cbuf.value.lower()
                if int(pid.value) != my_pid and ("windowsforms" in cls_lower or "webview" in cls_lower):
                    found.append(int(hwnd))
                    return False
            return True

        _user32.EnumWindows(WNDENUMPROC(_cb), 0)
        return found[0] if found else 0
    except Exception:
        return 0


def focus_existing_window(hwnd: int) -> bool:
    """Restaura y trae al frente una ventana ya abierta (incluso oculta/minimizada) sin mostrar ícono en barra de tareas."""
    if not hwnd:
        return False
    try:
        if not _user32.IsWindowVisible(hwnd):
            _user32.ShowWindowAsync(hwnd, SW_SHOW)
        if _user32.IsIconic(hwnd):
            _user32.ShowWindowAsync(hwnd, SW_RESTORE)
        hide_window_from_taskbar(hwnd)
        _user32.SetWindowPos(
            hwnd,
            HWND_TOP,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_ASYNCWINDOWPOS,
        )
        _user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def get_foreground_window_info() -> tuple[int, str, str]:
    """Devuelve (hwnd, título, clase) de la ventana actualmente en primer plano (Win32 puro)."""
    try:
        hwnd = int(_user32.GetForegroundWindow() or 0)
        if not hwnd:
            return 0, "", ""
        length = _user32.GetWindowTextLengthW(hwnd)
        title = ""
        if length > 0:
            tbuf = ctypes.create_unicode_buffer(length + 1)
            _user32.GetWindowTextW(hwnd, tbuf, length + 1)
            title = tbuf.value
        cbuf = ctypes.create_unicode_buffer(128)
        _user32.GetClassNameW(hwnd, cbuf, 128)
        return hwnd, title, cbuf.value
    except Exception:
        return 0, "", ""


def is_autocad_or_assistant_foreground(assistant_title: str, assistant_hwnd: int = 0) -> bool:
    """Devuelve True si la ventana activa en Windows es AutoCAD o nuestro asistente."""
    fg_hwnd, title, cls_name = get_foreground_window_info()
    if not fg_hwnd:
        return False
    if assistant_hwnd and fg_hwnd == assistant_hwnd:
        return True
    t_lower = title.lower()
    if assistant_title.lower() in t_lower:
        return True
    c_lower = cls_name.lower()
    if "afxmdiframe" in c_lower or c_lower.startswith("afx:") or t_lower.endswith(".dwg"):
        return True
    return False


def set_window_topmost(hwnd: int, enabled: bool) -> bool:
    """Activa o desactiva Always-on-Top con SetWindowPos directo (seguro desde cualquier hilo)."""
    if not hwnd:
        return False
    try:
        insert_after = HWND_TOPMOST if enabled else HWND_NOTOPMOST
        ok = _user32.SetWindowPos(
            hwnd,
            insert_after,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS,
        )
        return bool(ok)
    except Exception:
        return False


def open_native_file_dialog(
    title: str = "Seleccionar archivos para adjuntar",
    filters: Sequence[tuple[str, str]] | None = None,
) -> list[str]:
    """Abre el diálogo nativo de Windows (multi-selección) devolviendo rutas locales reales."""
    if not filters:
        filters = [
            (
                "Todos los soportados (*.png;*.jpg;*.webp;*.pdf;*.txt;*.csv;*.xlsx;*.docx;*.dwg;*.dxf)",
                "*.png;*.jpg;*.jpeg;*.webp;*.pdf;*.txt;*.csv;*.xlsx;*.docx;*.dwg;*.dxf",
            ),
            ("Imágenes (*.png;*.jpg;*.jpeg;*.webp)", "*.png;*.jpg;*.jpeg;*.webp"),
            ("Documentos (*.pdf;*.txt;*.csv;*.xlsx;*.docx)", "*.pdf;*.txt;*.csv;*.xlsx;*.docx"),
            ("Archivos AutoCAD (*.dwg;*.dxf)", "*.dwg;*.dxf"),
            ("Todos los archivos (*.*)", "*.*"),
        ]

    filter_str = "".join(f"{label}\0{pattern}\0" for label, pattern in filters) + "\0"
    buf_size = 65536
    file_buf = ctypes.create_unicode_buffer(buf_size)

    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = 0  # Sin dueño modal para no bloquear el bucle de mensajes de la ventana flotante
    ofn.lpstrFilter = filter_str
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(file_buf, wintypes.LPWSTR)
    ofn.nMaxFile = buf_size
    ofn.lpstrTitle = title
    ofn.Flags = (
        OFN_ALLOWMULTISELECT
        | OFN_EXPLORER
        | OFN_FILEMUSTEXIST
        | OFN_PATHMUSTEXIST
        | OFN_NOCHANGEDIR
    )

    comdlg32 = ctypes.windll.comdlg32
    comdlg32.GetOpenFileNameW.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
    comdlg32.GetOpenFileNameW.restype = wintypes.BOOL

    if not comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
        return []

    raw = ctypes.wstring_at(file_buf, buf_size)
    parts = raw.split("\0")
    non_empty: list[str] = []
    for p in parts:
        if p == "":
            break
        non_empty.append(p)

    if not non_empty:
        return []
    if len(non_empty) == 1:
        return [non_empty[0]]

    # En multi-selección, el primer elemento es la carpeta y los siguientes son los nombres de archivo
    folder = non_empty[0].rstrip("\\/")
    return [f"{folder}\\{name}" for name in non_empty[1:]]
