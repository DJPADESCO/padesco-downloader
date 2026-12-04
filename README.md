# PADESCO Downloader

Téléchargeur pour Android (Termux) : vidéo, audio, images et fichiers.

## Installation

Installe Termux depuis F-Droid ou GitHub (pas depuis le Play Store), puis tape :

    pkg install -y git
    git clone https://github.com/DJPADESCO/padesco-downloader.git
    bash padesco-downloader/install.sh
    pdl

Android demande l'accès au stockage : accepte.

## Mise à jour

    cd ~/padesco-downloader && git pull
    python -m pip install -U yt-dlp

Licence MIT.

Guide complet pas à pas : [GUIDE.md](GUIDE.md)
