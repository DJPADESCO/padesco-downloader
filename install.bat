@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD="
where py >nul 2>&1
if %errorlevel%==0 (
    py -3 --version >nul 2>&1
    if %errorlevel%==0 set "PY_CMD=py -3"
)

if "%PY_CMD%"=="" (
    where python >nul 2>&1
    if %errorlevel%==0 (
        python --version >nul 2>&1
        if %errorlevel%==0 set "PY_CMD=python"
    )
)

if "%PY_CMD%"=="" (
    echo Python 3 est introuvable. Installe Python 3.10+ depuis https://www.python.org/downloads/
    echo Pense a cocher "Add python.exe to PATH" pendant l'installation.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creation de l'environnement virtuel local ^(.venv^)...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo Echec de la creation de l'environnement virtuel.
        exit /b 1
    )
)

echo Installation des dependances dans .venv...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

where ffmpeg >nul 2>&1
if errorlevel 1 (
    if not exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" (
        if not exist "C:\ffmpeg\bin\ffmpeg.exe" (
            echo.
            echo [Information] FFmpeg n'est pas detecte sur ce PC.
            echo Certaines conversions ^(MP3, MP4, MKV, AVI, JPG/PNG^) en ont besoin.
            echo Pour l'installer facilement : winget install Gyan.FFmpeg
            echo.
        )
    )
)

echo Installation terminee. Lance l'application avec : pdl.bat
endlocal
