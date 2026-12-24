"""Kopiert die Lizenztexte aller Pakete einer conda-Umgebung (FFmpeg, x264 …) für die fertigen Pakete.

Aufruf: lizenzen.py <conda-prefix> <ziel>
Legt je Paket einen Ordner mit seinen Lizenztexten an, dazu PACKAGES.txt mit Version, Lizenz und Herkunft.
Muss laufen, solange conda-meta und der Paket-Cache von micromamba noch da sind.
"""
import json
import shutil
import sys
from pathlib import Path

HEADER = """Third-party packages from conda-forge contained in this VideoTagger download.
The license texts are in the folders next to this file. "Build recipe" leads to the
recipe that names the original source code and all patches of the package.
FFmpeg is a separate program under the GPL; VideoTagger only starts it.
"""


def copy_licenses(prefix: Path, target: Path) -> int:
    """Gibt die Zahl der Pakete zurück, für die Lizenztexte kopiert wurden."""
    target.mkdir(parents=True, exist_ok=True)
    blocks, copied = [HEADER], 0
    for meta in sorted((prefix / "conda-meta").glob("*.json")):
        package = json.loads(meta.read_text(encoding="utf-8"))
        info = Path(package["extracted_package_dir"]) / "info"
        about_file = info / "about.json"
        about = json.loads(about_file.read_text(encoding="utf-8")) if about_file.is_file() else {}
        if (info / "licenses").is_dir():
            shutil.copytree(info / "licenses", target / package["name"], dirs_exist_ok=True)
            copied += 1
        recipe = (about.get("extra") or {}).get("remote_url") or "-"
        blocks.append(f"{package['name']} {package['version']}\n"
                      f"  License:      {package.get('license') or '-'}\n"
                      f"  Website:      {about.get('home') or '-'}\n"
                      f"  Build recipe: {recipe}\n"
                      f"  Package:      {package['url']}\n")
    (target / "PACKAGES.txt").write_text("\n".join(blocks), encoding="utf-8")
    return copied


if __name__ == "__main__":
    prefix, target = map(Path, sys.argv[1:])
    count = copy_licenses(prefix, target)
    if not (target / "ffmpeg").is_dir():
        sys.exit("Fehler: Lizenztexte von FFmpeg nicht gefunden.")
    print(f"Lizenztexte von {count} Paketen kopiert")
