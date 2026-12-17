"""Generador oficial del paquete AutoCAD (.bundle) para Red Panda CAD AI Assistant.

Crea `autocad_bundle/RedPandaCADAI.bundle/` con:
  - PackageContents.xml (Autoloader oficial de Autodesk para AutoCAD 2019–2027+)
  - Contents/RedPandaCADAI.cuix (compilado con Autodesk AcCui.dll + íconos PNG 16x16 y 32x32)
    * Pestaña superior propia "Red Panda AI" con botón grande y logo del Panda Rojo
    * Panel integrado también en la pestaña "Add-ins / Complementos"
  - Contents/redpanda.lsp (define el comando REDPANDA en AutoCAD)
  - Contents/launch_redpanda.vbs (lanza Red Panda silenciosamente sin ventana negra)
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import winreg
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from core.version import APP_VERSION

BUNDLE_NAME = "RedPandaCADAI.bundle"
DEFAULT_BUNDLE_OUT = PROJECT_ROOT / "autocad_bundle" / BUNDLE_NAME


def _find_autocad_dir() -> Path | None:
    candidates: list[Path] = []
    # 1) Buscar en Registro de Windows (soporta instalaciones en D:\ u otras rutas personalizadas)
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Autodesk\AutoCAD") as root_key:
            i = 0
            while True:
                try:
                    ver_name = winreg.EnumKey(root_key, i)
                    i += 1
                except OSError:
                    break
                try:
                    with winreg.OpenKey(root_key, ver_name) as ver_key:
                        j = 0
                        while True:
                            try:
                                prod_name = winreg.EnumKey(ver_key, j)
                                j += 1
                            except OSError:
                                break
                            try:
                                with winreg.OpenKey(ver_key, prod_name) as prod_key:
                                    loc, _ = winreg.QueryValueEx(prod_key, "AcadLocation")
                                    p = Path(str(loc))
                                    if (p / "AcCui.dll").is_file():
                                        candidates.append(p)
                            except OSError:
                                continue
                except OSError:
                    continue
    except OSError:
        pass

    # 2) Buscar también en C:\Program Files\Autodesk
    autodesk_root = Path(r"C:\Program Files\Autodesk")
    if autodesk_root.is_dir():
        for d in autodesk_root.glob("AutoCAD*"):
            if (d / "AcCui.dll").is_file() and d not in candidates:
                candidates.append(d)

    candidates.sort(key=lambda p: p.name.lower(), reverse=True)
    return candidates[0] if candidates else None


def _find_dotnet_windowsdesktop_dir() -> Path | None:
    base = Path(r"C:\Program Files\dotnet\shared\Microsoft.WindowsDesktop.App")
    if not base.is_dir():
        return None
    v8 = sorted([d for d in base.glob("8.*") if (d / "System.Drawing.Common.dll").is_file()], reverse=True)
    if v8:
        return v8[0]
    any_v = sorted([d for d in base.iterdir() if d.is_dir() and (d / "System.Drawing.Common.dll").is_file()], reverse=True)
    return any_v[0] if any_v else None


def _detect_addins_tab_alias(acad_dir: Path | None) -> str:
    """Lee el alias real de la pestaña Add-ins en acad.CUIX (fallback ID_TabAddins)."""
    if acad_dir is None:
        return "ID_ADDINSTAB"
    for cuix in acad_dir.glob("UserDataCache/*/Support/acad.CUIX"):
        try:
            with zipfile.ZipFile(cuix, "r") as zf:
                root = ET.fromstring(zf.read("RibbonRoot.cui"))
            for tab in root.iter("RibbonTabSource"):
                text = (tab.attrib.get("Text") or "").strip().lower()
                uid = (tab.attrib.get("UID") or "").strip()
                if text in ("add-ins", "complementos") or "addins" in uid.lower():
                    aliases = [a.text.strip() for a in tab.findall("Alias") if a.text and a.text.strip()]
                    if aliases:
                        return aliases[0]
                    if uid:
                        return uid
        except Exception:
            continue
    return "ID_ADDINSTAB"


def _generate_ribbon_pngs(contents_dir: Path) -> tuple[Path, Path]:
    src = PROJECT_ROOT / "assets" / "red_panda.png"
    if not src.is_file():
        raise FileNotFoundError(f"No se encontró el logo fuente: {src}")

    img = Image.open(src).convert("RGBA")
    p16 = contents_dir / "red_panda_16.png"
    p32 = contents_dir / "red_panda_32.png"
    img.resize((16, 16), Image.Resampling.LANCZOS).save(p16, format="PNG")
    img.resize((32, 32), Image.Resampling.LANCZOS).save(p32, format="PNG")
    return p16, p32


def _embed_pngs_and_images_into_cuix(cuix_path: Path, p16: Path, p32: Path) -> None:
    """Incrusta los PNG dentro del paquete OPC .cuix y enlaza SmallImage/LargeImage en MenuGroup.cui."""
    tmp_path = cuix_path.with_suffix(".cuix.tmp")
    with zipfile.ZipFile(cuix_path, "r") as zin, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        existing_names = set()
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                text = data.decode("utf-8")
                if 'Extension="png"' not in text:
                    text = text.replace(
                        "</Types>",
                        '<Default Extension="png" ContentType="image/png" /></Types>',
                    )
                data = text.encode("utf-8")
            elif item.filename == "MenuGroup.cui":
                text = data.decode("utf-8")
                text = text.replace('<SmallImage Name="" />', f'<SmallImage Name="{p16.name}" />')
                text = text.replace('<LargeImage Name="" />', f'<LargeImage Name="{p32.name}" />')
                if "<SmallImage " not in text and "</Macro>" in text:
                    img_tags = (
                        f'        <SmallImage Name="{p16.name}" />\r\n'
                        f'        <LargeImage Name="{p32.name}" />\r\n'
                        f'      </Macro>'
                    )
                    text = text.replace("</Macro>", img_tags, 1)
                data = text.encode("utf-8")
            zout.writestr(item, data)
            existing_names.add(item.filename.lower())

        for png in (p16, p32):
            if png.name.lower() not in existing_names:
                zout.write(png, arcname=png.name)

    tmp_path.replace(cuix_path)


def _build_cuix_with_accui(contents_dir: Path, p16: Path, p32: Path) -> Path:
    acad_dir = _find_autocad_dir()
    if acad_dir is None:
        raise RuntimeError("No se encontró AutoCAD con AcCui.dll en C:\\Program Files\\Autodesk")

    dotnet_dir = _find_dotnet_windowsdesktop_dir()
    addins_alias = _detect_addins_tab_alias(acad_dir)

    # AutoCAD 2025+ usa .NET 8 (coreclr); AutoCAD 2019-2024 usa .NET Framework 4.8 (netfx)
    is_coreclr = (acad_dir / "acad.runtimeconfig.json").is_file() or any(
        acad_dir.glob("*.runtimeconfig.json")
    )
    from pythonnet import load

    if is_coreclr:
        load("coreclr")
    else:
        load("netfx")
    import clr

    if is_coreclr and dotnet_dir is not None:
        sys.path.append(str(dotnet_dir))
    sys.path.append(str(acad_dir))

    if is_coreclr:
        clr.AddReference("System.Drawing.Common")
    else:
        clr.AddReference("System.Drawing")
    clr.AddReference("AcCui")

    import Autodesk.AutoCAD.Customization as C

    cuix_path = contents_dir / "RedPandaCADAI.cuix"
    if cuix_path.exists():
        cuix_path.unlink()

    cs = C.CustomizationSection()
    cs.MenuGroupName = "REDPANDACADAI"
    cs.MenuGroupDisplayName = "Red Panda CAD AI Assistant"

    # 1) MacroGroup y Macro para el comando REDPANDA (auto-carga redpanda.lsp si hiciera falta)
    mg = C.MacroGroup("RedPandaMacros", cs.MenuGroup)
    mm = C.MenuMacro(
        mg,
        "Red Panda AI",
        '^C^C(if (not c:REDPANDA) (load "redpanda.lsp")) REDPANDA ',
        "ID_REDPANDA_LAUNCH",
    )
    mm.macro.HelpString = "Abre o enfoca Red Panda CAD AI Assistant sobre AutoCAD (comando: REDPANDA)."
    mm.macro.CLICommand = "REDPANDA"

    # 2) Ribbon Panel con botón grande del Panda Rojo
    ribbon_root = cs.MenuGroup.RibbonRoot
    panel_src = C.RibbonPanelSource(ribbon_root)
    panel_src.ElementID = "ID_RP_PANEL_MAIN"
    panel_src.Name = "Red Panda AI"
    panel_src.Text = "Red Panda AI"
    ribbon_root.RibbonPanelSources.Add(panel_src)

    row = C.RibbonRow(panel_src)
    panel_src.Items.Add(row)

    btn = C.RibbonCommandButton(row)
    btn.ElementID = "ID_RP_BTN_LAUNCH"
    btn.Text = "Red Panda AI"
    btn.TooltipTitle = "Red Panda CAD AI Assistant"
    btn.MacroID = mm.ElementID
    btn.ButtonStyle = C.RibbonButtonStyle.LargeWithText
    row.Items.Add(btn)

    # 3) Pestaña superior propia "Red Panda AI" (aparece directo en la barra superior de AutoCAD)
    own_tab = C.RibbonTabSource(ribbon_root)
    own_tab.ElementID = "ID_RP_TAB_MAIN"
    own_tab.Name = "Red Panda AI"
    own_tab.Text = "Red Panda AI"
    own_tab.DefaultDisplay = C.DefaultDisplay.AddToWorkspace
    own_tab.WorkspaceBehavior = C.TabWorkspaceBehavior.AddTabOnly
    ribbon_root.RibbonTabSources.Add(own_tab)

    own_ref = C.RibbonPanelSourceReference(own_tab)
    own_ref.PanelId = panel_src.ElementID
    own_tab.Items.Add(own_ref)

    # 4) También fusionar el botón en la pestaña nativa Add-ins / Complementos
    addins_tab = C.RibbonTabSource(ribbon_root)
    addins_tab.ElementID = "ID_RP_TAB_ADDINS"
    addins_tab.Name = "Add-ins"
    addins_tab.Text = "Add-ins"
    addins_tab.Aliases.Add(addins_alias)
    addins_tab.DefaultDisplay = C.DefaultDisplay.AddToWorkspace
    addins_tab.WorkspaceBehavior = C.TabWorkspaceBehavior.MergeOrAddTab
    ribbon_root.RibbonTabSources.Add(addins_tab)

    addins_ref = C.RibbonPanelSourceReference(addins_tab)
    addins_ref.PanelId = panel_src.ElementID
    addins_tab.Items.Add(addins_ref)

    # Guardar como CUIX oficial con AcCui.dll
    cs.SaveAs(str(cuix_path))

    # Incrustar los PNG dentro del paquete .cuix y enlazar SmallImage/LargeImage
    _embed_pngs_and_images_into_cuix(cuix_path, p16, p32)

    # Verificación de lectura con AcCui.dll (garantiza que AutoCAD lo abre sin errores)
    verify_cs = C.CustomizationSection(str(cuix_path))
    if verify_cs.CUIParseError:
        raise RuntimeError(f"Error al validar CUIX generado: {verify_cs.CUIParseError}")
    if verify_cs.MenuGroupName != "REDPANDACADAI":
        raise RuntimeError("MenuGroupName inesperado en CUIX")
    if verify_cs.MenuGroup.RibbonRoot.RibbonTabSources.Count < 2:
        raise RuntimeError("Faltan RibbonTabSources en CUIX")
    v_macro = verify_cs.MenuGroup.MacroGroups[0].MenuMacros[0].macro
    if v_macro.SmallImage != p16.name or v_macro.LargeImage != p32.name:
        raise RuntimeError(f"Imágenes no vinculadas en CUIX: {v_macro.SmallImage} / {v_macro.LargeImage}")

    print(f"CUIX_OK: {cuix_path} (Add-ins alias={addins_alias}, icons={v_macro.SmallImage}/{v_macro.LargeImage})")
    return cuix_path


def _write_vbs_launcher(contents_dir: Path, dev_project_dir: Path | None) -> Path:
    """Escribe un lanzador de respaldo (.vbs) usando SW_SHOWNORMAL (1) para que la ventana SIEMPRE sea visible."""
    if dev_project_dir is None:
        vbs = '''Option Explicit
Dim fso, sh, baseDir, exePath
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
exePath = baseDir & "\\app\\RedPandaCADAI.exe"

If fso.FileExists(exePath) Then
    sh.CurrentDirectory = baseDir & "\\app"
    sh.Run """" & exePath & """", 1, False
    WScript.Quit 0
End If

MsgBox "No se encontro el ejecutable de Red Panda CAD AI Assistant." & vbCrLf & _
       "Ejecuta de nuevo RedPanda_CAD_AI_Setup.exe para reparar la instalacion.", vbExclamation, "Red Panda CAD AI Assistant"
'''
    else:
        dev_dir_escaped = str(dev_project_dir).replace('"', '""')
        vbs = f'''Option Explicit
Dim fso, sh, baseDir, exePath, devDir, pywPath, mainPy, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

baseDir = fso.GetParentFolderName(WScript.ScriptFullName)

' 1) Modo instalado / empaquetado: RedPandaCADAI.exe dentro de Contents\\app\\
exePath = baseDir & "\\app\\RedPandaCADAI.exe"
If fso.FileExists(exePath) Then
    sh.CurrentDirectory = baseDir & "\\app"
    sh.Run """" & exePath & """", 1, False
    WScript.Quit 0
End If

' 2) Modo desarrollo local (antes de empaquetar con PyInstaller)
devDir = "{dev_dir_escaped}"
If devDir <> "" Then
    pywPath = devDir & "\\.venv\\Scripts\\pythonw.exe"
    mainPy = devDir & "\\main.py"
    If fso.FileExists(pywPath) And fso.FileExists(mainPy) Then
        sh.CurrentDirectory = devDir
        cmd = """" & pywPath & """ """ & mainPy & """"
        sh.Run cmd, 1, False
        WScript.Quit 0
    End If
End If

MsgBox "No se encontro el ejecutable de Red Panda CAD AI Assistant." & vbCrLf & _
       "Reinstala el plugin para restaurar los archivos.", vbExclamation, "Red Panda CAD AI Assistant"
'''
    vbs_path = contents_dir / "launch_redpanda.vbs"
    # UTF-16 LE con BOM garantiza que WSH (wscript.exe) lea acentos y rutas Unicode correctamente en Windows
    vbs_path.write_text(vbs, encoding="utf-16")
    return vbs_path


def _write_redpanda_lsp(contents_dir: Path) -> Path:
    """Escribe el archivo AutoLISP (ASCII puro) que registra REDPANDA y lanza RedPandaCADAI.exe con comillas seguras."""
    lsp = r''';;; Red Panda CAD AI Assistant - Comando nativo REDPANDA para AutoCAD
;;; Se carga automaticamente desde RedPandaCADAI.bundle al iniciar AutoCAD.

(defun _rp_find_in_bundle (relpath / p base)
  (setq p (findfile relpath))
  (if (and p (findfile p))
    p
    (progn
      (setq base (getenv "APPDATA"))
      (setq p (if base (strcat base "\\Autodesk\\ApplicationPlugins\\RedPandaCADAI.bundle\\Contents\\" relpath) nil))
      (if (and p (findfile p))
        p
        (progn
          (setq base (getenv "ProgramData"))
          (setq p (if base (strcat base "\\Autodesk\\ApplicationPlugins\\RedPandaCADAI.bundle\\Contents\\" relpath) nil))
          (if (and p (findfile p))
            p
            (progn
              (setq base (getenv "ProgramFiles"))
              (setq p (if base (strcat base "\\Autodesk\\ApplicationPlugins\\RedPandaCADAI.bundle\\Contents\\" relpath) nil))
              (if (and p (findfile p)) p nil)
            )
          )
        )
      )
    )
  )
)

(defun _rp_find_exe ()
  (_rp_find_in_bundle "app\\RedPandaCADAI.exe")
)

(defun _rp_find_vbs ()
  (_rp_find_in_bundle "launch_redpanda.vbs")
)

(defun c:REDPANDA (/ exe vbs ok)
  (setq exe (_rp_find_exe))
  (setq ok nil)
  (if exe
    (progn
      (princ "\n[Red Panda AI] Abriendo Red Panda CAD AI Assistant...")
      ;; Comillas escapadas obligatorias cuando la ruta del usuario contiene espacios
      (setq ok (startapp (strcat "\"" exe "\"")))
    )
  )
  (if (not ok)
    (progn
      (setq vbs (_rp_find_vbs))
      (if vbs
        (progn
          (princ "\n[Red Panda AI] Abriendo Red Panda CAD AI Assistant...")
          (setq ok (startapp "wscript.exe" (strcat "\"" vbs "\"")))
        )
      )
    )
  )
  (if (not ok)
    (princ "\n[Red Panda AI] No se encontro RedPandaCADAI.exe. Ejecuta RedPanda_CAD_AI_Setup.exe.")
  )
  (princ)
)

(defun c:_REDPANDA () (c:REDPANDA))

(princ "\n[Red Panda AI] Plugin cargado. Escribe REDPANDA o usa el boton Red Panda AI en la barra superior.")
(princ)
'''
    lsp_path = contents_dir / "redpanda.lsp"
    lsp_path.write_text(lsp, encoding="ascii")
    return lsp_path


def _write_package_contents_xml(bundle_dir: Path) -> Path:
    xml = f'''<?xml version="1.0" encoding="utf-8"?>
<ApplicationPackage
  SchemaVersion="1.0"
  AutodeskProduct="AutoCAD"
  ProductType="Application"
  Name="Red Panda CAD AI Assistant"
  AppVersion="{APP_VERSION}"
  Description="Asistente de IA arquitectónico y estructural conectado en tiempo real con AutoCAD (Gemini, ChatGPT, Claude, OpenCode y Chat API)."
  Author="Red Panda CAD AI Assistant"
  Icon="./Contents/red_panda.ico"
  ProductCode="{{8A4E6F2B-9C1D-4E7A-B352-7D1F4A8C9E01}}"
  UpgradeCode="{{C19B3D4E-6F2A-48B1-9E04-5A7C8D2F1B02}}"
  FriendlyVersion="{APP_VERSION}">

  <CompanyDetails
    Name="Red Panda CAD AI"
    Url="https://github.com" />

  <RuntimeRequirements
    OS="Win64"
    Platform="AutoCAD*"
    SeriesMin="R23.0" />

  <Components Description="Interfaz Ribbon, íconos y comando REDPANDA">
    <RuntimeRequirements
      SupportPath="./Contents"
      OS="Win64"
      Platform="AutoCAD*"
      SeriesMin="R23.0" />

    <!-- Botón en barra superior (pestaña Red Panda AI + Add-ins) -->
    <ComponentEntry
      AppName="RedPandaRibbonUI"
      Version="{APP_VERSION}"
      ModuleName="./Contents/RedPandaCADAI.cuix"
      LoadOnAutoCADStartup="True" />

    <!-- Comando nativo REDPANDA en cada plano abierto -->
    <ComponentEntry
      AppName="RedPandaCommand"
      Version="{APP_VERSION}"
      ModuleName="./Contents/redpanda.lsp"
      PerDocument="True"
      LoadOnAutoCADStartup="True"
      LoadOnCommandInvocation="True">
      <Commands GroupName="REDPANDACADAI">
        <Command Global="REDPANDA" Local="REDPANDA" />
      </Commands>
    </ComponentEntry>
  </Components>
</ApplicationPackage>
'''
    pkg_path = bundle_dir / "PackageContents.xml"
    pkg_path.write_text(xml, encoding="utf-8")
    return pkg_path


def build_bundle(bundle_dir: Path, include_dev_fallback: bool = True) -> Path:
    contents_dir = bundle_dir / "Contents"
    contents_dir.mkdir(parents=True, exist_ok=True)

    ico_src = PROJECT_ROOT / "assets" / "red_panda.ico"
    if ico_src.is_file():
        shutil.copy2(ico_src, contents_dir / "red_panda.ico")

    p16, p32 = _generate_ribbon_pngs(contents_dir)
    _build_cuix_with_accui(contents_dir, p16, p32)
    _write_vbs_launcher(contents_dir, PROJECT_ROOT if include_dev_fallback else None)
    _write_redpanda_lsp(contents_dir)
    _write_package_contents_xml(bundle_dir)
    return bundle_dir


def install_bundle_to_user_autocad(bundle_src: Path) -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise RuntimeError("No se encontró la variable APPDATA de Windows.")
    target_root = Path(appdata) / "Autodesk" / "ApplicationPlugins"
    target_root.mkdir(parents=True, exist_ok=True)
    target = target_root / BUNDLE_NAME
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(bundle_src, target)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Construye e instala RedPandaCADAI.bundle para AutoCAD")
    parser.add_argument("--out", type=Path, default=DEFAULT_BUNDLE_OUT, help="Carpeta destino del .bundle")
    parser.add_argument("--install", action="store_true", help="Instala el .bundle en %APPDATA%\\Autodesk\\ApplicationPlugins")
    parser.add_argument("--install-only", action="store_true", help="Solo copia el .bundle ya construido a %APPDATA%\\Autodesk\\ApplicationPlugins")
    parser.add_argument("--release", action="store_true", help="Omite la ruta de desarrollo local (para instalador final)")
    args = parser.parse_args()

    if args.install_only:
        installed = install_bundle_to_user_autocad(args.out)
        print(f"BUNDLE_INSTALLED: {installed}")
        return

    built = build_bundle(args.out, include_dev_fallback=not args.release)
    print(f"BUNDLE_BUILT: {built}")
    if args.install:
        installed = install_bundle_to_user_autocad(built)
        print(f"BUNDLE_INSTALLED: {installed}")


if __name__ == "__main__":
    main()
