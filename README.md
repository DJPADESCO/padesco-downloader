# PADESCO Downloader

Téléchargeur multiplateforme (Android/Termux et Windows) : vidéo, audio, images et fichiers.

## Installation sur Windows

Prérequis : Python 3.10+ installé avec l'option **Add python.exe to PATH** (et idéalement **FFmpeg** pour les conversions).

Ouvre PowerShell ou l'Invite de commandes dans le dossier du projet, puis lance :

    git clone https://github.com/DJPADESCO/padesco-downloader.git
    cd padesco-downloader
    install.bat

L'installateur crée un environnement virtuel local (`.venv`) sans modifier le Python global du système.

Lancement :

    pdl.bat

(Alternative PowerShell : `powershell -ExecutionPolicy Bypass -File install.ps1`)

Les fichiers sont enregistrés par défaut dans `Téléchargements\PADESCO Downloader`.

## Installation sur Android (Termux)

Installe Termux depuis F-Droid ou GitHub (pas depuis le Play Store), puis tape :

    pkg install -y git
    git clone https://github.com/DJPADESCO/padesco-downloader.git
    bash padesco-downloader/install.sh
    pdl

Android demande l'accès au stockage : accepte.
Les fichiers sont enregistrés dans `Download/PADESCO Downloader`.

## Mise à jour

Sur Windows :

    git pull
    .venv\Scripts\python.exe -m pip install -U yt-dlp

Sur Android (Termux) :

    cd ~/padesco-downloader && git pull
    python -m pip install -U yt-dlp

Licence MIT.

Guide complet pas à pas : [GUIDE.md](GUIDE.md)
