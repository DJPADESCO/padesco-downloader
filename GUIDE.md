# Guide d'utilisation de PADESCO Downloader

Ce guide explique comment installer et utiliser PADESCO Downloader sur un téléphone Android, pas à pas.

## Avant de commencer

Il te faut l'application **Termux**. Installe-la depuis **F-Droid** ou depuis la page GitHub de Termux. N'utilise pas la version du Play Store : elle n'est plus à jour et ne fonctionne pas bien.

## Étape 1 : installer

Ouvre Termux, puis tape ces trois commandes l'une après l'autre. Appuie sur Entrée après chacune et attends la fin.

    pkg install -y git
    git clone https://github.com/DJPADESCO/padesco-downloader.git
    bash padesco-downloader/install.sh

Android te demande l'accès au stockage : appuie sur **Autoriser**. Si tu as refusé par erreur, relance la dernière commande.

## Étape 2 : lancer

Tape :

    pdl

Au bout de quelques secondes, ton navigateur s'ouvre sur la page de PADESCO Downloader. Si rien ne s'ouvre, ouvre ton navigateur et va à l'adresse :

    http://127.0.0.1:8765

Laisse Termux ouvert en arrière-plan pendant que tu télécharges.

## Étape 3 : télécharger

1. Copie le lien de la vidéo, de la musique, de l'image ou du fichier.
2. Colle-le dans la page et appuie sur **Analyser**.
3. Choisis ce que tu veux : vidéo, audio ou image, puis la qualité et le format.
4. Appuie sur **Télécharger** et attends la fin.

Le mode **Simple** suffit pour la plupart des usages. Le mode **Pro** est réservé aux DJ, vidéastes et graphistes : il donne plus de formats, mais les fichiers sont plus lourds.

Pour une playlist, coche les éléments voulus, ou utilise « Tout sélectionner ».

## Où sont mes fichiers ?

Dans le dossier **Download**, sous **PADESCO Downloader**, rangés dans :

- Videos
- Audios
- Images
- Documents

## Arrêter

Dans Termux, appuie sur **CTRL** puis **C**.

## Mettre à jour

Si un téléchargement ne marche plus, mets à jour avec ces deux commandes :

    cd ~/padesco-downloader && git pull
    python -m pip install -U yt-dlp

## En cas de problème

- **pdl : command not found** : relance `bash ~/padesco-downloader/install.sh`.
- **La page ne s'ouvre pas** : vérifie que Termux est toujours ouvert et que `pdl` tourne, puis recharge la page.
- **Le téléchargement s'arrête quand le téléphone se met en veille** : dans les réglages Android, désactive l'optimisation de la batterie pour Termux.
- **Espace de stockage insuffisant** : libère de la place, ou choisis une qualité plus basse.

## Licence

MIT. Créé par DJ PADESCO, Padesco Digital Studio.
