@echo off
setlocal
cd /d "%~dp0"

where git >nul 2>&1
if %errorlevel%==0 (
    if exist ".git" (
        echo Mise a jour depuis GitHub...
        git pull origin feature/windows-support
    )
)

call "%~dp0install.bat"
endlocal
