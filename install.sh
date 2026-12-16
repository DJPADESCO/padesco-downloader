#!/data/data/com.termux/files/usr/bin/bash
set -e
cd "$(dirname "$(readlink -f "$0")")"
pkg install -y python python-pip ffmpeg termux-tools
python -m pip install -r requirements.txt
[ -d "$HOME/storage/downloads" ] || termux-setup-storage
printf '#!%s/bin/sh\ncd "%s" || exit 1\nexec python app.py\n' "$PREFIX" "$PWD" > "$PREFIX/bin/pdl"
chmod +x "$PREFIX/bin/pdl"
echo "Installation terminée. Tape : pdl"
