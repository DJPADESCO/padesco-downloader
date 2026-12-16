$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Refresh-SessionPath {
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = ($machinePath, $userPath | Where-Object { $_ }) -join ";"
}

function Find-Python3 {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        try {
            $ver = & py -3 -c "import sys; print(sys.version_info[0])" 2>$null
            if ($ver -eq "3") { return @("py", "-3") }
        } catch {}
    }
    if (Get-Command python -ErrorAction SilentlyContinue) {
        try {
            $ver = & python -c "import sys; print(sys.version_info[0])" 2>$null
            if ($ver -eq "3") { return @("python") }
        } catch {}
    }
    $candidates = Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending
    if ($candidates) { return @($candidates[0].FullName) }
    return $null
}

function Find-FFmpeg {
    if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { return $true }
    if (Test-Path (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\ffmpeg.exe")) { return $true }
    if (Test-Path "C:\ffmpeg\bin\ffmpeg.exe") { return $true }
    return $false
}

$hasWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)

# 1. Python 3 automatique
$pyCmd = Find-Python3
if (-not $pyCmd) {
    if ($hasWinget) {
        Write-Host "Python 3 absent : installation automatique via winget..." -ForegroundColor Cyan
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
        Refresh-SessionPath
        $pyCmd = Find-Python3
    }
}
if (-not $pyCmd) {
    Write-Error "Python 3 est introuvable et n'a pas pu etre installe automatiquement. Installe Python 3.10+ depuis https://www.python.org/downloads/ en cochant 'Add python.exe to PATH'."
    exit 1
}

# 2. FFmpeg automatique
if (-not (Find-FFmpeg)) {
    if ($hasWinget) {
        Write-Host "FFmpeg absent : installation automatique via winget..." -ForegroundColor Cyan
        try {
            winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
            Refresh-SessionPath
        } catch {
            Write-Warning "FFmpeg n'a pas pu etre installe automatiquement. Tu pourras l'installer plus tard avec : winget install Gyan.FFmpeg"
        }
    } else {
        Write-Warning "winget indisponible : installe FFmpeg manuellement pour les conversions (https://ffmpeg.org/download.html)."
    }
}

# 3. Environnement virtuel local (.venv)
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Creation de l'environnement virtuel local (.venv)..." -ForegroundColor Cyan
    if ($pyCmd.Count -eq 2) {
        & $pyCmd[0] $pyCmd[1] -m venv .venv
    } else {
        & $pyCmd[0] -m venv .venv
    }
}

Write-Host "Installation des dependances dans .venv..." -ForegroundColor Cyan
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r requirements.txt
& $venvPython -c "import flask, yt_dlp"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Verification des dependances dans .venv echouee."
    exit 1
}

# 4. Creation de la commande globale 'pdl' dans le PATH utilisateur
$binDir = Join-Path $env:LOCALAPPDATA "PADESCO\bin"
New-Item -ItemType Directory -Force -Path $binDir | Out-Null
$pdlCmd = Join-Path $binDir "pdl.cmd"
$cmdContent = "@echo off`r`ncd /d `"$PSScriptRoot`" || exit /b 1`r`n`"$venvPython`" app.py %*`r`n"
Set-Content -Path $pdlCmd -Value $cmdContent -Encoding ASCII

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$pathParts = @()
if ($userPath) {
    $pathParts = $userPath -split ";" | Where-Object { $_ -and $_.Trim() -ne "" }
}
if ($pathParts -notcontains $binDir) {
    $newUserPath = ($pathParts + $binDir) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
}
Refresh-SessionPath

Write-Host ""
Write-Host "Installation terminee !" -ForegroundColor Green
Write-Host "Ouvre un nouveau terminal (PowerShell ou CMD) et tape simplement : pdl" -ForegroundColor Green
Write-Host "(Tu peux aussi double-cliquer sur pdl.bat)"
