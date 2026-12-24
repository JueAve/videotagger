#!/usr/bin/env bash
# Baut VideoTagger-x86_64.AppImage: Python 3.12, alle Pakete und FFmpeg (conda-forge) in einer Datei.
#   packaging/appimage/build.sh            -> dist/VideoTagger-<version>-x86_64.AppImage
# Benötigt: curl. appimagetool wird bei Bedarf heruntergeladen
# (oder über die Umgebungsvariable APPIMAGETOOL vorgegeben).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/packaging/appimage"
. "$ROOT/packaging/gemeinsam.sh"
WORK="${WORK:-$(arbeitsordner "$ROOT" appimage)}"
DIST="$ROOT/dist"
APPDIR="$WORK/VideoTagger.AppDir"
PY_VERSION="3.12"
APPIMAGETOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/videotagger/__init__.py")"
echo "VideoTagger $VERSION"
brauche curl

rm -rf "$APPDIR"
mkdir -p "$WORK" "$DIST"

# 1. micromamba holen
hole_micromamba
waehle_conda_kanal linux-64

# 2. Python und FFmpeg (GPL-Build mit x264) aus conda-forge; laufen ab glibc 2.17
"$MICROMAMBA" create -y -q -p "$APPDIR/usr" -c "$CONDA_KANAL" --override-channels \
  "python=$PY_VERSION" "ffmpeg=*=gpl*"

# 3. VideoTagger mit Abhängigkeiten installieren
"$APPDIR/usr/bin/python3" -m pip install --no-cache-dir --no-compile -q "$ROOT"

# Lizenztexte sichern, bevor conda-meta wegfällt
"$APPDIR/usr/bin/python3" "$ROOT/packaging/lizenzen.py" "$APPDIR/usr" "$APPDIR/usr/share/licenses"
install -m 644 "$ROOT/LICENSE" "$APPDIR/LICENSE"

# 4. Unnötiges entfernen (Header, Doku, statische Bibliotheken, Hardware-Plugins)
U="$APPDIR/usr"
rm -rf "$U/include" "$U/man" "$U/conda-meta" "$U/lib/dri" "$U"/lib/openvino-*/ \
       "$U/lib/pkgconfig" "$U/lib/cmake" \
       "$U/share/doc" "$U/share/man" "$U/share/info" "$U/share/gtk-doc" "$U/share/gir-1.0" \
       "$U/share/locale" "$U/share/terminfo"
PYLIB="$U/lib/python$PY_VERSION"
rm -rf "$PYLIB/test" "$PYLIB/idlelib" "$PYLIB/tkinter" "$PYLIB/turtledemo" "$PYLIB/ensurepip" "$PYLIB/lib2to3"
find "$U/lib" -name "*.a" -delete
find "$U" -name __pycache__ -prune -exec rm -rf {} +
find "$U/bin" -mindepth 1 \( -type f -o -type l \) \
  ! -name ffmpeg ! -name ffprobe ! -name "python3" ! -name "python$PY_VERSION" -delete

# 5. Startskript, Desktop-Eintrag, Icon
install -m 755 "$HERE/AppRun" "$APPDIR/AppRun"
install -m 644 "$HERE/videotagger.desktop" "$APPDIR/videotagger.desktop"
install -m 644 "$HERE/videotagger.png" "$APPDIR/videotagger.png"
ln -sf videotagger.png "$APPDIR/.DirIcon"

# Kurzer Selbsttest im AppDir
"$APPDIR/usr/bin/python3" -c "import videotagger, fastapi, uvicorn, send2trash; print('Python ok')"
"$APPDIR/usr/bin/ffmpeg" -hide_banner -version | head -1
"$APPDIR/usr/bin/ffprobe" -hide_banner -version | head -1

# 6. AppImage packen
TOOL="${APPIMAGETOOL:-$WORK/appimagetool}"
if [ ! -x "$TOOL" ]; then
  lade "$APPIMAGETOOL_URL" "$TOOL"
  chmod +x "$TOOL"
fi
OUT="$DIST/VideoTagger-$VERSION-x86_64.AppImage"
ARCH=x86_64 "$TOOL" --appimage-extract-and-run --comp zstd "$APPDIR" "$OUT"
echo "Fertig: $OUT ($(du -h "$OUT" | cut -f1))"
