@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 (
    echo.
    echo L'installation a rencontre une erreur.
    pause
    exit /b 1
)
endlocal
