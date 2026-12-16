# Guide d'utilisation de PADESCO Downloader

Ce guide explique comment installer et utiliser PADESCO Downloader sur **Windows** et sur **Android (Termux)**, pas à pas.

---

## Parcours 1 : Windows

### Avant de commencer (Windows)

1. Installe **Python 3.10 ou plus récent** depuis [python.org](https://www.python.org/downloads/). Coche impérativement **Add python.exe to PATH** pendant l'installation.
2. Installe **FFmpeg** (recommandé pour convertir en MP3, MP4, MKV, AVI, JPG ou PNG). Dans PowerShell :

    winget install Gyan.FFmpeg

   Puis ferme et rouvre ton terminal.

### Étape 1 : installer (Windows)

Télécharge ou clone le projet, ouvre un terminal dans le dossier `padesco-downloader`, puis lance une seule commande :

    install.bat

Ou en PowerShell :

    powershell -ExecutionPolicy Bypass -File install.ps1

L'installateur crée un environnement virtuel `.venv` dans le dossier du projet. Ton Python global n'est pas modifié.

### Étape 2 : lancer (Windows)

Double-clique sur `pdl.bat` ou tape dans le terminal :

    pdl.bat

Ton navigateur s'ouvre automatiquement sur :

    http://127.0.0.1:8765

Garde la fenêtre du terminal ouverte pendant que tu télécharges. Pour arrêter, appuie sur **CTRL** puis **C** (ou ferme la fenêtre).

### Où sont mes fichiers ? (Windows)

Dans ton dossier **Téléchargements** (`Downloads`), sous **PADESCO Downloader**, rangés dans :

- Videos
- Audios
- Images
- Documents

---

## Parcours 2 : Android (Termux)

### Avant de commencer (Android)

Il te faut l'application **Termux**. Installe-la depuis **F-Droid** ou depuis la page GitHub de Termux. N'utilise pas la version du Play Store : elle n'est plus à jour et ne fonctionne pas bien.

### Étape 1 : installer (Android)

Ouvre Termux, puis tape ces trois commandes l'une après l'autre. Appuie sur Entrée après chacune et attends la fin.

    pkg install -y git
    git clone https://github.com/DJPADESCO/padesco-downloader.git
    bash padesco-downloader/install.sh

Android te demande l'accès au stockage : appuie sur **Autoriser**. Si tu as refusé par erreur, relance la dernière commande.

### Étape 2 : lancer (Android)

Tape :

    pdl

Au bout de quelques secondes, ton navigateur s'ouvre sur la page de PADESCO Downloader. Si rien ne s'ouvre, ouvre ton navigateur et va à l'adresse :

    http://127.0.0.1:8765

Laisse Termux ouvert en arrière-plan pendant que tu télécharges. Pour arrêter, appuie sur **CTRL** puis **C**.

### Où sont mes fichiers ? (Android)

Dans le dossier **Download**, sous **PADESCO Downloader**, rangés dans :

- Videos
- Audios
- Images
- Documents

---

## Utiliser l'interface (Windows et Android)

1. Copie le lien de la vidéo, de la musique, de l'image ou du fichier.
2. Colle-le dans la page et appuie sur **Analyser le lien**.
3. Choisis ce que tu veux : vidéo, audio ou image, puis la qualité et le format.
4. Appuie sur **Télécharger** et attends la fin.

Le mode **Simple** suffit pour la plupart des usages. Le mode **Pro** est réservé aux DJ, vidéastes et graphistes : il donne plus de formats, mais les fichiers sont plus lourds.

Pour une playlist, coche les éléments voulus, ou utilise « Tout sélectionner ».

## Mettre à jour

Sur Windows :

    git pull
    .venv\Scripts\python.exe -m pip install -U yt-dlp

Sur Android (Termux) :

    cd ~/padesco-downloader && git pull
    python -m pip install -U yt-dlp

## En cas de problème

- **Windows — `.venv` introuvable** : lance d'abord `install.bat`.
- **Windows — FFmpeg est introuvable** : exécute `winget install Gyan.FFmpeg` dans PowerShell puis redémarre le terminal. Les téléchargements en mode « Original » restent utilisables sans conversion.
- **Android — `pdl : command not found`** : relance `bash ~/padesco-downloader/install.sh`.
- **La page ne s'ouvre pas** : vérifie que l'application est bien lancée (`pdl.bat` ou `pdl`), puis ouvre `http://127.0.0.1:8765`.
- **Android — Le téléchargement s'arrête en veille** : dans les réglages Android, désactive l'optimisation de la batterie pour Termux.
- **Espace de stockage insuffisant** : libère de la place, ou choisis une qualité plus basse.

## Licence

MIT. Créé par DJ PADESCO, Padesco Digital Studio.
