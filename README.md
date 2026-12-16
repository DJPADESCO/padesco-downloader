# PADESCO Downloader

Téléchargeur multiplateforme (Android/Termux et Windows) : vidéo, audio, images et fichiers.

## Mise à jour rapide sur Windows (sans rien supprimer)

Ouvre **PowerShell** et colle cette commande unique :

```powershell
if (Test-Path "$HOME\padesco-downloader") { cd "$HOME\padesco-downloader" } elseif (Test-Path "$HOME\Downloads\padesco-downloader") { cd "$HOME\Downloads\padesco-downloader" }; git pull origin feature/windows-support; .\pdl.bat
```

## Installation sur Windows (première fois)

Ouvre **PowerShell** et colle cette commande :

```powershell
git clone -b feature/windows-support https://github.com/DJPADESCO/padesco-downloader.git; cd padesco-downloader; .\install.bat
```

L'installateur vérifie et installe automatiquement **Python 3** et **FFmpeg** (via `winget`) s'ils manquent, crée un environnement virtuel local (`.venv`) sans modifier le Python global, et crée la commande **`pdl`**.

Une fois terminé, ouvre un nouveau terminal et tape simplement de n'importe où :

    pdl

*(Tu peux aussi double-cliquer sur `pdl.bat` pour lancer, ou sur `maj.bat` pour mettre à jour.)*

Les fichiers sont enregistrés par défaut dans `Téléchargements\PADESCO Downloader` (ou sur une clé USB choisie dans l'interface).

## Installation sur Android (Termux)

Installe Termux depuis F-Droid ou GitHub (pas depuis le Play Store), puis tape :

    pkg install -y git
    git clone https://github.com/DJPADESCO/padesco-downloader.git
    bash padesco-downloader/install.sh
    pdl

Android demande l'accès au stockage : accepte.
Les fichiers sont enregistrés dans `Download/PADESCO Downloader`.

Licence MIT.

Guide complet pas à pas : [GUIDE.md](GUIDE.md)
