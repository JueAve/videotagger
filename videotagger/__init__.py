"""VideoTagger – lokale Videoverwaltung mit Tags."""
# Version nach dem Schema <JJJJ-MM-TT>_<PR>: Datum der Veröffentlichung und Nummer des Pull Requests,
# der sie veröffentlicht. Die Build-Skripte lesen genau diese Zeile.
__version__ = "2026-12-20_36"


def _paketversion(version: str) -> str:
    """Version für Python-Pakete (PEP 440 kennt kein „-“ und „_“): 2026-12-19_29 → 2026.12.19.29."""
    return version.replace("-", ".").replace("_", ".")


__paketversion__ = _paketversion(__version__)
