#!/bin/sh
# VideoTagger unter Linux starten. Beim ersten Start wird eine virtuelle Umgebung
# (.venv) angelegt und die benötigten Pakete werden installiert.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        echo "VideoTagger benötigt Python 3.11 oder neuer." >&2
        exit 1
    fi
    echo "Erster Start: virtuelle Umgebung wird angelegt ..."
    python3 -m venv .venv || { echo "Fehlt das Paket python3-venv? z. B.: sudo apt install python3-venv" >&2; exit 1; }
fi
if ! .venv/bin/python -c 'import fastapi, uvicorn, platformdirs, send2trash' 2>/dev/null; then
    echo "Benötigte Pakete werden installiert ..."
    .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
fi
exec .venv/bin/python -m videotagger --open "$@"
