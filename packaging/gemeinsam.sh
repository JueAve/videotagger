# Gemeinsame Helfer der Build-Skripte, wird per „source“ eingebunden (nicht direkt aufrufen).

MICROMAMBA_URL="https://github.com/mamba-org/micromamba-releases/releases/download/2.9.0-0/micromamba-linux-64"
MICROMAMBA_SHA256="366cd9cd8be14df1ab8ed50352a82111082a36686b2d389fdb79a92c3fafb3e3"
# conda-forge und sein Spiegel; Firmennetze sperren oft nur conda.anaconda.org.
CONDA_FORGE_QUELLEN=(
  "https://conda.anaconda.org/conda-forge"
  "https://repo.prefix.dev/conda-forge"
)

fehler() { echo "Fehler: $*" >&2; exit 1; }

# Prüft vorab, ob alle Programme da sind: brauche curl unzip ...
brauche() {
  local p fehlt=()
  for p in "$@"; do
    # Unter WSL kann die Suche in Windows-Ordnern landen, deshalb nur ausführbare Dateien zählen.
    [ -x "$(type -P "$p" || true)" ] || fehlt+=("$p")
  done
  [ ${#fehlt[@]} -eq 0 ] || fehler "Es fehlen Programme. Bitte installieren: sudo apt install ${fehlt[*]}"
}

# Standard-Arbeitsordner: build/<ziel>. Liegt das Projekt unter WSL auf einem Windows-Laufwerk (/mnt/c/...),
# stattdessen im Linux-Dateisystem: viel schneller, und Rechte und Groß-/Kleinschreibung bleiben erhalten.
arbeitsordner() {  # <wurzel> <ziel>
  if [[ "$1" == /mnt/* ]] && grep -qi microsoft /proc/version 2>/dev/null; then
    echo "$HOME/.cache/videotagger-build/$2"
  else
    echo "$1/build/$2"
  fi
}

# Lädt erst in eine Zwischendatei, damit ein Abbruch keine halbe Datei hinterlässt.
lade() {  # <url> <zieldatei>
  curl -fsSL --retry 2 -o "$2.teil" "$1" || { rm -f "$2.teil"; fehler "Download fehlgeschlagen: $1"; }
  mv "$2.teil" "$2"
}

# Holt micromamba nach $WORK/micromamba/bin und setzt MICROMAMBA.
hole_micromamba() {
  MICROMAMBA="$WORK/micromamba/bin/micromamba"
  export MAMBA_ROOT_PREFIX="$WORK/mamba-root"
  [ ! -x "$MICROMAMBA" ] || return 0
  mkdir -p "$WORK/micromamba/bin"
  lade "$MICROMAMBA_URL" "$MICROMAMBA.neu"
  echo "$MICROMAMBA_SHA256  $MICROMAMBA.neu" | sha256sum -c --quiet - \
    || { rm -f "$MICROMAMBA.neu"; fehler "Prüfsumme von micromamba stimmt nicht."; }
  chmod +x "$MICROMAMBA.neu"
  mv "$MICROMAMBA.neu" "$MICROMAMBA"
}

# Setzt CONDA_KANAL auf die erste erreichbare Quelle (oder von außen vorgeben: CONDA_KANAL=https://...).
waehle_conda_kanal() {  # <plattform>, z. B. linux-64
  local q
  [ -z "${CONDA_KANAL:-}" ] || return 0
  for q in "${CONDA_FORGE_QUELLEN[@]}"; do
    if curl -fsSIL --connect-timeout 15 --max-time 60 -o /dev/null "$q/$1/repodata.json.zst"; then
      CONDA_KANAL="$q"
      echo "Paketquelle: $q"
      return 0
    fi
    echo "Nicht erreichbar: $q" >&2
  done
  fehler "Keine Paketquelle für conda-forge erreichbar. Vermutlich sperrt das Netzwerk (Firmen-Proxy, VPN) die" \
    "Adressen. Bitte in einem anderen Netz bauen oder einen erlaubten Spiegel angeben: CONDA_KANAL=https://... $0"
}
