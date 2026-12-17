@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo ============================================================
    echo  No se encontro el entorno virtual ^(.venv^).
    echo  Ejecuta primero: python -m venv .venv
    echo  y luego: .venv\Scripts\pip install -r requirements.txt
    echo ============================================================
    pause
    exit /b 1
)

start "" ".venv\Scripts\pythonw.exe" "main.py"
