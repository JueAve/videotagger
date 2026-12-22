#!/usr/bin/env bash
# Release-Pakete bauen (unter Linux). Die Version kommt aus videotagger/__init__.py.
#   ./release.sh            -> dist/VideoTagger-<version>-x86_64.AppImage
#   ./release.sh windows    -> dist/VideoTagger-<version>-windows-x64.zip
#   ./release.sh alle       -> beides
# Die eigentliche Arbeit machen packaging/appimage/build.sh und packaging/windows/build.sh.
# Läuft auch in WSL (Windows). Ist conda.anaconda.org gesperrt, wird der Spiegel repo.prefix.dev benutzt.
set -euo pipefail
cd "$(dirname "$0")"

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' videotagger/__init__.py)"
[ -n "$VERSION" ] || { echo "Version in videotagger/__init__.py nicht gefunden." >&2; exit 1; }

case "${1:-appimage}" in
  appimage) ZIELE=(appimage) ;;
  windows)  ZIELE=(windows) ;;
  alle)     ZIELE=(appimage windows) ;;
  *) echo "Aufruf: $0 [appimage|windows|alle]" >&2; exit 2 ;;
esac

echo "== VideoTagger $VERSION: ${ZIELE[*]}"
for z in "${ZIELE[@]}"; do
  "packaging/$z/build.sh"
done

echo
echo "== Fertig, in dist/:"
ls -lh dist/ | grep -F -- "-$VERSION-" || true
