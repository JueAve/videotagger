#!/usr/bin/env bash
# Baut dist/VideoTagger-<version>-windows-x64.zip (laeuft unter Linux oder in GitHub Actions):
# offizielles Python fuer Windows (NuGet-Paket "python", signiert von der PSF), alle Pakete
# als Windows-Wheels und FFmpeg/FFprobe (conda-forge, GPL) mit den noetigen DLLs.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/packaging/windows"
WORK="${WORK:-$ROOT/build/windows}"
DIST="$ROOT/dist"
PY_VERSION="${PY_VERSION:-3.13.17}"
PY_MINOR="${PY_VERSION%.*}"            # 3.13
PY_TAG="${PY_MINOR/./}"                # 313
MICROMAMBA_URL="https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.9.0-0.tar.bz2"

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/videotagger/__init__.py")"
OUT_DIR="$WORK/VideoTagger"
echo "VideoTagger $VERSION fuer Windows (Python $PY_VERSION)"
rm -rf "$OUT_DIR"
mkdir -p "$WORK" "$DIST" "$OUT_DIR"

# Hilfsumgebung fuer das Build-Skript (pefile zum Ermitteln der DLL-Abhaengigkeiten)
if [ ! -x "$WORK/venv/bin/python" ]; then
  python3 -m venv "$WORK/venv"
  "$WORK/venv/bin/pip" install -q pefile
fi

# 1. Offizielles Python (NuGet)
NUPKG="$WORK/python-$PY_VERSION.nupkg"
[ -f "$NUPKG" ] || curl -fsSL -o "$NUPKG" "https://api.nuget.org/v3-flatcontainer/python/$PY_VERSION/python.$PY_VERSION.nupkg"
rm -rf "$WORK/nupkg" && mkdir -p "$WORK/nupkg"
(cd "$WORK/nupkg" && unzip -q "$NUPKG" 'tools/*')
mv "$WORK/nupkg/tools" "$OUT_DIR/python"
rm -rf "$OUT_DIR/python/include" "$OUT_DIR/python/libs" \
       "$OUT_DIR/python/Lib/test" "$OUT_DIR/python/Lib/idlelib" "$OUT_DIR/python/Lib/turtledemo" \
       "$OUT_DIR/python/Lib/ensurepip"
find "$OUT_DIR/python" -name __pycache__ -prune -exec rm -rf {} +

# 2. Pakete als Windows-Wheels (es wird nichts ausgefuehrt) und VideoTagger selbst
SITE="$OUT_DIR/python/Lib/site-packages"
rm -rf "$WORK/wheel" && python3 -m pip wheel -q --no-deps -w "$WORK/wheel" "$ROOT"
python3 -m pip install -q --no-compile --target "$SITE" \
  --platform win_amd64 --python-version "$PY_MINOR" --implementation cp --abi "cp$PY_TAG" --only-binary=:all: \
  -r "$ROOT/requirements.txt" "$WORK"/wheel/videotagger-*.whl
rm -rf "$SITE/bin"
rm -rf "$ROOT/build/lib" "$ROOT"/*.egg-info

# 3. FFmpeg fuer Windows aus conda-forge, nur die benoetigten DLLs
if [ ! -x "$WORK/micromamba/bin/micromamba" ]; then
  mkdir -p "$WORK/micromamba"
  curl -fsSL "$MICROMAMBA_URL" | tar -xj -C "$WORK/micromamba" bin/micromamba
fi
export MAMBA_ROOT_PREFIX="$WORK/mamba-root"
rm -rf "$WORK/ffenv"
"$WORK/micromamba/bin/micromamba" create -y -q -p "$WORK/ffenv" --platform win-64 \
  -c conda-forge --override-channels "ffmpeg=*=gpl*"
mkdir -p "$OUT_DIR/ffmpeg"
"$WORK/venv/bin/python" "$HERE/collect_dlls.py" "$WORK/ffenv" "$OUT_DIR/ffmpeg" ffmpeg.exe ffprobe.exe

# 4. Start-Datei, Hinweise, Lizenzen
install -m 644 "$HERE/VideoTagger.bat" "$OUT_DIR/VideoTagger.bat"
install -m 644 "$HERE/LIESMICH.txt" "$OUT_DIR/LIESMICH.txt"
sed -i 's/$/\r/' "$OUT_DIR/VideoTagger.bat" "$OUT_DIR/LIESMICH.txt"   # Windows-Zeilenenden
cp "$ROOT/README.md" "$OUT_DIR/README.md"
cp "$ROOT/CHANGELOG.md" "$OUT_DIR/CHANGELOG.md"
mkdir -p "$OUT_DIR/Lizenzen"
cp "$OUT_DIR/python/LICENSE.txt" "$OUT_DIR/Lizenzen/Python.txt"
find "$WORK/ffenv/info/licenses" -maxdepth 0 >/dev/null 2>&1 && cp -r "$WORK/ffenv/info/licenses" "$OUT_DIR/Lizenzen/ffmpeg" || true

# 5. ZIP
ZIP="$DIST/VideoTagger-$VERSION-windows-x64.zip"
rm -f "$ZIP"
(cd "$WORK" && python3 - "$ZIP" <<'PY'
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for root, _, files in os.walk("VideoTagger"):
        for f in sorted(files):
            p = os.path.join(root, f)
            z.write(p, p)
PY
)
echo "Fertig: $ZIP ($(du -h "$ZIP" | cut -f1))"
