$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$pyCmd = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    try {
        & py -3 --version | Out-Null
        $pyCmd = @("py", "-3")
    } catch {}
}
if (-not $pyCmd -and (Get-Command python -ErrorAction SilentlyContinue)) {
    try {
        & python --version | Out-Null
        $pyCmd = @("python")
    } catch {}
}
if (-not $pyCmd) {
    Write-Error "Python 3 est introuvable. Installe Python 3.10+ depuis https://www.python.org/downloads/ en cochant 'Add python.exe to PATH'."
    exit 1
}

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Creation de l'environnement virtuel local (.venv)..."
    if ($pyCmd.Count -eq 2) {
        & $pyCmd[0] $pyCmd[1] -m venv .venv
    } else {
        & $pyCmd[0] -m venv .venv
    }
}

Write-Host "Installation des dependances dans .venv..."
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r requirements.txt

$ffmpegFound = (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or
    (Test-Path (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\ffmpeg.exe")) -or
    (Test-Path "C:\ffmpeg\bin\ffmpeg.exe")
if (-not $ffmpegFound) {
    Write-Host ""
    Write-Host "[Information] FFmpeg n'est pas detecte sur ce PC." -ForegroundColor Yellow
    Write-Host "Certaines conversions (MP3, MP4, MKV, AVI, JPG/PNG) en ont besoin."
    Write-Host "Pour l'installer facilement : winget install Gyan.FFmpeg"
    Write-Host ""
}

Write-Host "Installation terminee. Lance l'application avec : .\pdl.bat" -ForegroundColor Green
