"""Script maestro de empaquetado v1.0 para Red Panda CAD AI Assistant.

Genera en `dist/`:
  1. `dist/RedPandaCADAI.bundle/` (paquete oficial AutoCAD limpio, con `Contents/app/RedPandaCADAI.exe` + `RedPandaWorker.exe`)
  2. `dist/RedPanda_CAD_AI_Setup.exe` (instalador de 1 clic para Windows, directo en AutoCAD, sin ícono en el Escritorio)
  3. `dist/RedPandaCADAI_v1.0.0_AutoCAD_Bundle.zip` (archivo listo para subir a GitHub Releases)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.version import APP_VERSION
from tools.build_autocad_bundle import BUNDLE_NAME, build_bundle


def _run(cmd: list[str], cwd: Path) -> None:
    print(">>", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(cwd))
    if res.returncode != 0:
        raise RuntimeError(f"Falló el comando ({res.returncode}): {' '.join(cmd)}")


def _zip_folder(folder_to_zip: Path, out_zip: Path) -> None:
    if out_zip.exists():
        out_zip.unlink()
    root_parent = folder_to_zip.parent
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in sorted(folder_to_zip.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(root_parent)
                zf.write(file_path, arcname=str(arcname))


def main() -> None:
    py = sys.executable
    dist_dir = PROJECT_ROOT / "dist"
    build_dir = PROJECT_ROOT / "build"

    # 1) Limpiar artefactos previos
    for d in (dist_dir, build_dir):
        if d.exists():
            shutil.rmtree(d)
    dist_dir.mkdir(parents=True, exist_ok=True)
    build_dir.mkdir(parents=True, exist_ok=True)

    # 2) Compilar RedPandaCADAI.exe (GUI) + RedPandaWorker.exe (stdio) con PyInstaller
    spec_path = PROJECT_ROOT / "installer" / "RedPandaCADAI.spec"
    _run(
        [
            py,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            str(spec_path),
        ],
        cwd=PROJECT_ROOT,
    )

    compiled_app = dist_dir / "RedPandaCADAI"
    if not (compiled_app / "RedPandaCADAI.exe").is_file():
        raise RuntimeError("No se generó dist/RedPandaCADAI/RedPandaCADAI.exe")
    if not (compiled_app / "RedPandaWorker.exe").is_file():
        raise RuntimeError("No se generó dist/RedPandaCADAI/RedPandaWorker.exe")

    # 3) Construir RedPandaCADAI.bundle en modo RELEASE (CERO rutas de desarrollo ni datos personales)
    release_bundle = dist_dir / BUNDLE_NAME
    build_bundle(release_bundle, include_dev_fallback=False)

    app_dest = release_bundle / "Contents" / "app"
    shutil.copytree(compiled_app, app_dest)

    # 4) Comprimir el bundle limpio para el instalador y para GitHub Releases
    internal_zip = build_dir / "RedPandaCADAI_bundle.zip"
    _zip_folder(release_bundle, internal_zip)

    release_zip = dist_dir / f"RedPandaCADAI_v{APP_VERSION}_AutoCAD_Bundle.zip"
    shutil.copy2(internal_zip, release_zip)

    # 5) Compilar el instalador único RedPanda_CAD_AI_Setup.exe (1 clic, sin ícono en el Escritorio)
    setup_script = PROJECT_ROOT / "installer" / "setup_gui.py"
    ico_path = PROJECT_ROOT / "assets" / "red_panda.ico"
    _run(
        [
            py,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--noconsole",
            "--specpath",
            str(build_dir),
            "--name",
            "RedPanda_CAD_AI_Setup",
            "--icon",
            str(ico_path),
            "--add-data",
            f"{internal_zip};.",
            "--add-data",
            f"{ico_path};.",
            str(setup_script),
        ],
        cwd=PROJECT_ROOT,
    )

    setup_exe = dist_dir / "RedPanda_CAD_AI_Setup.exe"
    if not setup_exe.is_file():
        raise RuntimeError(f"No se generó {setup_exe}")

    mb = setup_exe.stat().st_size / (1024 * 1024)
    print(f"\nRELEASE_OK: {setup_exe} ({mb:.1f} MB)")
    print(f"BUNDLE_OK:  {release_bundle}")
    print(f"ZIP_OK:     {release_zip}")


if __name__ == "__main__":
    main()
