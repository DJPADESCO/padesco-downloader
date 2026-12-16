# PADESCO Downloader

Téléchargeur multiplateforme (Android/Termux et Windows) : vidéo, audio, images et fichiers.

## Installation sur Windows

Ouvre **PowerShell** et lance :

    git clone -b feature/windows-support https://github.com/DJPADESCO/padesco-downloader.git
    cd padesco-downloader
    .\install.bat

L'installateur vérifie et installe automatiquement **Python 3** et **FFmpeg** (via `winget`) s'ils manquent, crée un environnement virtuel local (`.venv`) sans modifier le Python global, et crée la commande **`pdl`**.

Une fois terminé, ouvre un nouveau terminal et tape simplement de n'importe où :

    pdl

*(Tu peux aussi double-cliquer sur `pdl.bat`.)*

Les fichiers sont enregistrés par défaut dans `Téléchargements\PADESCO Downloader` (ou sur une clé USB choisie dans l'interface).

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
