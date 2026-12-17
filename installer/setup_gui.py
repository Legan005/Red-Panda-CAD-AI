"""Instalador ligero de 1 clic para Red Panda CAD AI Assistant (directo en AutoCAD, sin ícono en Escritorio)."""

from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import winreg
import zipfile
from pathlib import Path

APP_NAME = "Red Panda CAD AI Assistant"
APP_VERSION = "1.1.0"
BUNDLE_NAME = "RedPandaCADAI.bundle"
UNINSTALL_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\RedPandaCADAI"


def _detect_installer_lang() -> str:
    try:
        lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        return "es" if (lang_id & 0x3FF) == 0x0A else "en"
    except Exception:
        return "es"


STRINGS = {
    "es": {
        "win_title": f"Instalador · {APP_NAME} v{APP_VERSION}",
        "subtitle": f"Versión {APP_VERSION} · Proyecto Open Source (MIT) para AutoCAD (sin ícono en el Escritorio)",
        "info": (
            "• Se instala directo en la barra superior de AutoCAD (pestaña Red Panda AI y Add-ins / Complementos) y activa el comando REDPANDA.\n\n"
            "• NO crea accesos directos en tu Escritorio ni pide permisos de administrador.\n\n"
            "• Compatible con tu propia cuenta de Google (Gemini), ChatGPT, Claude, OpenCode y modelos locales (Ollama).\n\n"
            "• Si ya tenías una versión anterior, se actualiza conservando tus notas e historial."
        ),
        "dest": "Destino:",
        "btn_install": "Instalar en AutoCAD",
        "btn_uninstall": "Desinstalar",
        "busy_close": "Espera unos segundos a que termine la operación actual antes de cerrar el instalador.",
        "prep": "Preparando archivos para AutoCAD...",
        "extracting": "Preparando archivos de AutoCAD... ({i}/{t})",
        "updating": "Cerrando procesos previos y actualizando...",
        "done_status": "¡Instalación completada correctamente!",
        "done_title": f"{APP_NAME} instalado",
        "done_msg": (
            "¡Listo! Red Panda CAD AI Assistant quedó instalado en AutoCAD.\n\n"
            "Próximos pasos:\n"
            "1. Cierra y vuelve a abrir AutoCAD.\n"
            "2. Si AutoCAD pregunta por redpanda.lsp la primera vez, pulsa «Always Load / Cargar siempre».\n"
            "3. Haz clic en «Red Panda AI» en la barra superior o escribe REDPANDA."
        ),
        "err_status": "Error durante la instalación.",
        "err_title": f"Error al instalar {APP_NAME}",
        "err_msg": "No se pudo instalar el plugin. Si tenías Red Panda abierto, ciérralo e intenta de nuevo.\n\nDetalle: {err}",
        "not_installed": "El plugin no se encuentra instalado actualmente en AutoCAD.",
        "uninst_title": f"Desinstalar {APP_NAME}",
        "uninst_ask": "¿Deseas quitar Red Panda CAD AI Assistant de AutoCAD?\n(Tus notas e historial se conservarán.)",
        "uninst_headless_ask": (
            f"¿Deseas desinstalar {APP_NAME} de AutoCAD?\n\n"
            "(Tus notas del despacho e historial en %APPDATA%\\AutoCAD_AI_Assistant\\ se conservarán intactos.)"
        ),
        "uninst_running": "Desinstalando plugin de AutoCAD...",
        "uninst_done_status": "Plugin desinstalado de AutoCAD.",
        "uninst_done_msg": "Plugin desinstalado correctamente. Reinicia AutoCAD para aplicar los cambios.",
        "uninst_err_status": "Error durante la desinstalación.",
        "uninst_err_msg": "No se pudo desinstalar (cierra AutoCAD y el asistente primero):\n{err}",
    },
    "en": {
        "win_title": f"Installer · {APP_NAME} v{APP_VERSION}",
        "subtitle": f"Version {APP_VERSION} · Open Source (MIT) AutoCAD Plugin (no Desktop shortcut)",
        "info": (
            "• Installs directly into AutoCAD's top Ribbon (Red Panda AI tab & Add-ins) and registers the REDPANDA command.\n\n"
            "• Does NOT create Desktop shortcuts and requires NO administrator privileges.\n\n"
            "• Works with your own Google (Gemini), ChatGPT, Claude, OpenCode accounts, API Keys, or local Ollama.\n\n"
            "• Upgrades existing installations cleanly while preserving your studio notes and chat history."
        ),
        "dest": "Destination:",
        "btn_install": "Install in AutoCAD",
        "btn_uninstall": "Uninstall",
        "busy_close": "Please wait a few seconds for the current operation to finish before closing.",
        "prep": "Preparing files for AutoCAD...",
        "extracting": "Preparing AutoCAD files... ({i}/{t})",
        "updating": "Closing previous processes and updating...",
        "done_status": "Installation completed successfully!",
        "done_title": f"{APP_NAME} installed",
        "done_msg": (
            "All set! Red Panda CAD AI Assistant has been installed in AutoCAD.\n\n"
            "Next steps:\n"
            "1. Close and reopen AutoCAD.\n"
            "2. If AutoCAD asks about redpanda.lsp on first launch, click «Always Load».\n"
            "3. Click «Red Panda AI» on the top Ribbon or type REDPANDA."
        ),
        "err_status": "Error during installation.",
        "err_title": f"Error installing {APP_NAME}",
        "err_msg": "Could not install the plugin. If Red Panda was open, close it and try again.\n\nDetails: {err}",
        "not_installed": "The plugin is not currently installed in AutoCAD.",
        "uninst_title": f"Uninstall {APP_NAME}",
        "uninst_ask": "Remove Red Panda CAD AI Assistant from AutoCAD?\n(Your studio notes and chat history will be preserved.)",
        "uninst_headless_ask": (
            f"Uninstall {APP_NAME} from AutoCAD?\n\n"
            "(Your studio notes and history in %APPDATA%\\AutoCAD_AI_Assistant\\ will remain intact.)"
        ),
        "uninst_running": "Uninstalling plugin from AutoCAD...",
        "uninst_done_status": "Plugin uninstalled from AutoCAD.",
        "uninst_done_msg": "Plugin uninstalled successfully. Restart AutoCAD to apply changes.",
        "uninst_err_status": "Error during uninstallation.",
        "uninst_err_msg": "Could not uninstall (please close AutoCAD and the assistant first):\n{err}",
    },
}


def _enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _cleanup_mcp_registrations() -> None:
    """Elimina únicamente las entradas 'autocad-ia' al desinstalar (preservando Revit y todos los demás MCPs)."""
    home = Path.home()

    def _remove_json_key(path: Path, keys: tuple[str, ...]) -> None:
        if not path.is_file():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return
            cur = data
            for k in keys[:-1]:
                cur = cur.get(k)
                if not isinstance(cur, dict):
                    return
            if keys[-1] in cur:
                cur.pop(keys[-1], None)
                path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    _remove_json_key(home / ".gemini" / "config" / "mcp_config.json", ("mcpServers", "autocad-ia"))
    _remove_json_key(home / ".gemini" / "antigravity" / "mcp_config.json", ("mcpServers", "autocad-ia"))
    _remove_json_key(home / ".claude.json", ("mcpServers", "autocad-ia"))
    _remove_json_key(home / ".config" / "opencode" / "opencode.json", ("mcp", "servers", "autocad-ia"))

    codex_cfg = home / ".codex" / "config.toml"
    if codex_cfg.is_file():
        try:
            header_re = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")
            lines = codex_cfg.read_text(encoding="utf-8").splitlines()
            out_lines: list[str] = []
            skipping = False
            changed = False
            for line in lines:
                m = header_re.match(line)
                if m:
                    hdr = m.group(1).strip().lower()
                    if hdr in ("mcp_servers.autocad-ia", 'mcp_servers."autocad-ia"', "mcp_servers.'autocad-ia'"):
                        skipping = True
                        changed = True
                        continue
                    skipping = False
                if not skipping:
                    out_lines.append(line)
            if changed:
                codex_cfg.write_text("\n".join(out_lines).rstrip() + "\n", encoding="utf-8")
        except Exception:
            pass


def _resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def _get_bundle_target() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Autodesk" / "ApplicationPlugins" / BUNDLE_NAME


def _get_uninstaller_copy_path() -> Path:
    return _get_bundle_target() / "Contents" / "Uninstall_RedPanda.exe"


def _register_uninstaller(bundle_dir: Path) -> None:
    try:
        # Guardar copia del instalador para permitir desinstalar desde Configuración de Windows
        uninst_exe = _get_uninstaller_copy_path()
        if getattr(sys, "frozen", False):
            src_exe = Path(sys.executable).resolve()
            if src_exe != uninst_exe.resolve():
                shutil.copy2(src_exe, uninst_exe)
            uninst_cmd = f'"{uninst_exe}" --uninstall'
        else:
            uninst_cmd = f'"{sys.executable}" "{Path(__file__).resolve()}" --uninstall'

        ico_path = bundle_dir / "Contents" / "red_panda.ico"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "Legan · Red Panda CAD AI (Open Source MIT)")
            winreg.SetValueEx(key, "URLInfoAbout", 0, winreg.REG_SZ, "https://github.com/Legan005/Red-Panda-CAD-AI")
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(bundle_dir))
            winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(ico_path))
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, uninst_cmd)
            winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    except Exception:
        pass


def _unregister_uninstaller() -> None:
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH)
    except Exception:
        pass


def _force_remove_readonly(func, path, _exc_info) -> None:
    """Quita el atributo de solo lectura en Windows si alguna DLL impide borrarla."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        raise


def _stop_running_redpanda() -> None:
    """Cierra cualquier instancia previa de RedPandaCADAI.exe o RedPandaWorker.exe antes de actualizar."""
    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for proc_name in ("RedPandaCADAI.exe", "RedPandaWorker.exe"):
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", proc_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation,
                timeout=5,
            )
        except Exception:
            pass
    time.sleep(0.45)


def _safe_rmtree(path: Path) -> None:
    if not path.exists():
        return
    _stop_running_redpanda()
    for attempt in range(4):
        try:
            shutil.rmtree(path, onerror=_force_remove_readonly)
            return
        except OSError:
            if attempt == 3:
                raise
            time.sleep(0.6)


def _is_running_inside(target: Path) -> bool:
    if not getattr(sys, "frozen", False):
        return False
    try:
        cur_exe = Path(sys.executable).resolve()
        return cur_exe.is_relative_to(target.resolve())
    except Exception:
        return False


def _remove_bundle_contents_except_self(target: Path) -> None:
    """Borra todo dentro del bundle excepto el ejecutable desinstalador en curso (y valida bloqueos antes de terminar)."""
    _stop_running_redpanda()
    self_exe = Path(sys.executable).resolve()
    for item in list(target.iterdir()):
        item_res = item.resolve()
        if item_res == self_exe:
            continue
        if item.is_dir():
            if self_exe.is_relative_to(item_res):
                for sub in list(item.iterdir()):
                    if sub.resolve() == self_exe:
                        continue
                    if sub.is_dir():
                        _safe_rmtree(sub)
                    else:
                        try:
                            os.chmod(sub, stat.S_IWRITE)
                        except OSError:
                            pass
                        sub.unlink()
            else:
                _safe_rmtree(item)
        else:
            try:
                os.chmod(item, stat.S_IWRITE)
            except OSError:
                pass
            item.unlink()


def _schedule_self_delete(target: Path) -> None:
    """Programa un bucle de reintentos (hasta 15s) que elimina la carpeta residual tras cerrarse el proceso."""
    t_str = str(target.resolve()).replace('"', "")
    cmd = f'for /l %i in (1,1,15) do (ping 127.0.0.1 -n 2 > nul & rmdir /s /q "{t_str}" 2>nul & if not exist "{t_str}" exit /b 0)'
    subprocess.Popen(
        ["cmd.exe", "/d", "/c", cmd],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _do_uninstall_headless() -> None:
    _enable_dpi_awareness()
    s = STRINGS[_detect_installer_lang()]
    target = _get_bundle_target()
    root = tk.Tk()
    root.withdraw()
    ans = messagebox.askyesno(s["uninst_title"], s["uninst_headless_ask"])
    if not ans:
        root.destroy()
        return

    need_self_delete = False
    try:
        if target.exists():
            if _is_running_inside(target):
                _remove_bundle_contents_except_self(target)
                need_self_delete = True
            else:
                _safe_rmtree(target)
        _cleanup_mcp_registrations()
        _unregister_uninstaller()
        messagebox.showinfo(APP_NAME, s["uninst_done_msg"])
        if need_self_delete:
            _schedule_self_delete(target)
    except Exception as exc:
        messagebox.showerror(s["uninst_title"], s["uninst_err_msg"].format(err=exc))
    finally:
        root.destroy()


class InstallerApp:
    def __init__(self) -> None:
        _enable_dpi_awareness()
        self._busy = False
        self._lang = _detect_installer_lang()
        self.root = tk.Tk()
        self.root.title(self._t("win_title"))
        self.root.configure(bg="#0a0a0c")
        self.root.resizable(True, True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_request)

        ico = _resource_path("red_panda.ico")
        if ico.is_file():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

        self._build_ui()
        self._apply_lang()

        # Auto-ajustar tamaño según el DPI de Windows limitando al área visible de la pantalla
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        req_w = min(max(560, self.root.winfo_reqwidth() + 24), max(480, sw - 60))
        req_h = min(max(430, self.root.winfo_reqheight() + 20), max(380, sh - 80))
        x = max(20, (sw - req_w) // 2)
        y = max(20, (sh - req_h) // 2)
        self.root.geometry(f"{req_w}x{req_h}+{x}+{y}")
        self.root.minsize(min(req_w, 520), min(req_h, 380))

    def _t(self, key: str) -> str:
        return STRINGS.get(self._lang, STRINGS["es"])[key]

    def _set_lang(self, lang: str) -> None:
        if self._busy or lang == self._lang:
            return
        self._lang = "en" if lang == "en" else "es"
        self._apply_lang()

    def _apply_lang(self) -> None:
        self.root.title(self._t("win_title"))
        self.lbl_subtitle.config(text=self._t("subtitle"))
        self.lbl_info.config(text=self._t("info"))
        self.btn_install.config(text=self._t("btn_install"))
        self.btn_uninstall.config(text=self._t("btn_uninstall"))
        if not self._busy:
            self.status_var.set(f"{self._t('dest')} {_get_bundle_target()}")
        self.btn_lang_es.config(
            bg="#e53935" if self._lang == "es" else "#1f1b20",
            fg="#ffffff" if self._lang == "es" else "#b3a7aa",
        )
        self.btn_lang_en.config(
            bg="#e53935" if self._lang == "en" else "#1f1b20",
            fg="#ffffff" if self._lang == "en" else "#b3a7aa",
        )

    def _on_close_request(self) -> None:
        if self._busy:
            messagebox.showwarning(APP_NAME, self._t("busy_close"))
            return
        self.root.destroy()

    def _build_ui(self) -> None:
        bg = "#0a0a0c"
        card = "#141216"
        fg = "#f4f1f2"
        muted = "#c2b6b9"
        red = "#e53935"

        # Empaquetar primero el pie (side="bottom") para garantizar que los botones SIEMPRE sean 100% visibles
        footer = tk.Frame(self.root, bg=bg, padx=22, pady=16)
        footer.pack(side="bottom", fill="x")

        self.btn_uninstall = tk.Button(
            footer,
            text=self._t("btn_uninstall"),
            command=self._on_uninstall,
            bg="#1f1b20",
            fg=fg,
            activebackground="#2f2328",
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=16,
            pady=9,
            cursor="hand2",
        )
        self.btn_uninstall.pack(side="left")

        self.btn_install = tk.Button(
            footer,
            text=self._t("btn_install"),
            command=self._on_install,
            bg=red,
            fg="#ffffff",
            activebackground="#ff5252",
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=22,
            pady=9,
            cursor="hand2",
        )
        self.btn_install.pack(side="right")

        header = tk.Frame(self.root, bg=bg, pady=16, padx=22)
        header.pack(side="top", fill="x")

        title_row = tk.Frame(header, bg=bg)
        title_row.pack(fill="x")

        tk.Label(
            title_row,
            text=APP_NAME,
            bg=bg,
            fg=fg,
            font=("Segoe UI", 16, "bold"),
            anchor="w",
        ).pack(side="left")

        lang_frame = tk.Frame(title_row, bg=bg)
        lang_frame.pack(side="right")
        self.btn_lang_es = tk.Button(
            lang_frame,
            text="ES",
            command=lambda: self._set_lang("es"),
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=2,
            cursor="hand2",
        )
        self.btn_lang_es.pack(side="left", padx=(0, 3))
        self.btn_lang_en = tk.Button(
            lang_frame,
            text="EN",
            command=lambda: self._set_lang("en"),
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=2,
            cursor="hand2",
        )
        self.btn_lang_en.pack(side="left")

        self.lbl_subtitle = tk.Label(
            header,
            text=self._t("subtitle"),
            bg=bg,
            fg="#ff8a8a",
            font=("Segoe UI", 10),
            wraplength=500,
            justify="left",
            anchor="w",
        )
        self.lbl_subtitle.pack(fill="x", pady=(4, 0))

        body = tk.Frame(self.root, bg=card, padx=18, pady=16, highlightbackground="#3d262b", highlightthickness=1)
        body.pack(side="top", fill="both", expand=True, padx=22, pady=(0, 4))

        self.lbl_info = tk.Label(
            body,
            text=self._t("info"),
            bg=card,
            fg=muted,
            font=("Segoe UI", 10),
            wraplength=490,
            justify="left",
            anchor="nw",
        )
        self.lbl_info.pack(fill="x")

        self.status_var = tk.StringVar(value=f"{self._t('dest')} {_get_bundle_target()}")
        tk.Label(
            body,
            textvariable=self.status_var,
            bg=card,
            fg="#9c8f93",
            font=("Segoe UI", 9),
            wraplength=490,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(14, 8))

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Red.Horizontal.TProgressbar",
            troughcolor="#1f1a1e",
            background=red,
            bordercolor="#261e22",
            lightcolor=red,
            darkcolor=red,
        )
        self.progress = ttk.Progressbar(
            body,
            style="Red.Horizontal.TProgressbar",
            orient="horizontal",
            mode="determinate",
            maximum=100,
        )
        self.progress.pack(fill="x", pady=(2, 4))

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        st = "disabled" if busy else "normal"
        self.btn_install.config(state=st)
        self.btn_uninstall.config(state=st)

    def _on_install(self) -> None:
        self._set_busy(True)
        self.progress["value"] = 5
        self.status_var.set(self._t("prep"))
        threading.Thread(target=self._run_install, daemon=True).start()

    def _run_install(self) -> None:
        staging_dir: Path | None = None
        try:
            bundle_zip = _resource_path("RedPandaCADAI_bundle.zip")
            if not bundle_zip.is_file():
                raise FileNotFoundError("Internal plugin bundle zip not found.")

            target = _get_bundle_target()
            plugins_root = target.parent
            plugins_root.mkdir(parents=True, exist_ok=True)

            # Extraer primero en una carpeta temporal para jamás corromper la instalación actual si algo falla
            staging_dir = Path(tempfile.mkdtemp(prefix=".rp_stage_", dir=str(plugins_root)))
            with zipfile.ZipFile(bundle_zip, "r") as zf:
                members = zf.infolist()
                total = max(len(members), 1)
                for idx, member in enumerate(members, start=1):
                    zf.extract(member, staging_dir)
                    if idx % 10 == 0 or idx == total:
                        pct = int(10 + (idx / total) * 75)
                        msg = self._t("extracting").format(i=idx, t=total)
                        self.root.after(
                            0,
                            lambda p=pct, m=msg: (
                                self.progress.configure(value=p),
                                self.status_var.set(m),
                            ),
                        )

            staged_bundle = staging_dir / BUNDLE_NAME
            if not staged_bundle.is_dir():
                raise RuntimeError("Missing RedPandaCADAI.bundle inside archive.")

            if target.exists():
                upd_msg = self._t("updating")
                self.root.after(0, lambda m=upd_msg: self.status_var.set(m))
                _safe_rmtree(target)

            self.root.after(0, lambda: self.progress.configure(value=92))
            shutil.move(str(staged_bundle), str(target))
            _register_uninstaller(target)
            self.root.after(0, self._on_install_success)
        except Exception as exc:
            err_msg = str(exc)
            self.root.after(0, lambda: self._on_install_error(err_msg))
        finally:
            if staging_dir and staging_dir.exists():
                try:
                    shutil.rmtree(staging_dir, ignore_errors=True)
                except Exception:
                    pass

    def _on_install_success(self) -> None:
        self.progress["value"] = 100
        self.status_var.set(self._t("done_status"))
        self._set_busy(False)
        messagebox.showinfo(self._t("done_title"), self._t("done_msg"))
        self.root.destroy()

    def _on_install_error(self, err_msg: str) -> None:
        self._set_busy(False)
        self.status_var.set(self._t("err_status"))
        messagebox.showerror(self._t("err_title"), self._t("err_msg").format(err=err_msg))

    def _on_uninstall(self) -> None:
        target = _get_bundle_target()
        if not target.exists():
            messagebox.showinfo(APP_NAME, self._t("not_installed"))
            return
        if not messagebox.askyesno(self._t("uninst_title"), self._t("uninst_ask")):
            return
        self._set_busy(True)
        self.status_var.set(self._t("uninst_running"))
        threading.Thread(target=self._run_uninstall, args=(target,), daemon=True).start()

    def _run_uninstall(self, target: Path) -> None:
        need_self_delete = False
        try:
            if _is_running_inside(target):
                _remove_bundle_contents_except_self(target)
                need_self_delete = True
            else:
                _safe_rmtree(target)
            _cleanup_mcp_registrations()
            _unregister_uninstaller()
            self.root.after(0, lambda: self._on_uninstall_success(target, need_self_delete))
        except Exception as exc:
            err_msg = str(exc)
            self.root.after(0, lambda: self._on_uninstall_error(err_msg))

    def _on_uninstall_success(self, target: Path, need_self_delete: bool) -> None:
        self._set_busy(False)
        self.status_var.set(self._t("uninst_done_status"))
        messagebox.showinfo(APP_NAME, self._t("uninst_done_msg"))
        if need_self_delete:
            _schedule_self_delete(target)
            self.root.destroy()

    def _on_uninstall_error(self, err_msg: str) -> None:
        self._set_busy(False)
        self.status_var.set(self._t("uninst_err_status"))
        messagebox.showerror("Error", self._t("uninst_err_msg").format(err=err_msg))

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    if "--uninstall" in sys.argv:
        _do_uninstall_headless()
    else:
        InstallerApp().run()
