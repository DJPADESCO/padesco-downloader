@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Environnement virtuel .venv introuvable.
    echo Lance d'abord : install.bat
    pause
    exit /b 1
)

echo Demarrage de PADESCO Downloader sur http://127.0.0.1:8765 ...
".venv\Scripts\python.exe" app.py
endlocal
