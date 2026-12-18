"""Videodateien in den Papierkorb verschieben (nie endgültig löschen)."""
from __future__ import annotations

import logging
import os
import time

from .errors import AppError
from .paths import IS_WINDOWS

log = logging.getLogger("videotagger")

_DRIVE_REMOTE = 4


def _no_recycle_bin(path: str) -> bool:
    """Netzwerkpfade haben unter Windows keinen Papierkorb: Windows würde sie
    ohne Rückfrage endgültig löschen. Deshalb lehnen wir das ab."""
    if not IS_WINDOWS:
        return False
    p = path.replace("/", "\\")
    if p.startswith("\\\\"):
        return True
    if len(p) >= 2 and p[1] == ":":
        import ctypes

        return ctypes.windll.kernel32.GetDriveTypeW(p[:2] + "\\") == _DRIVE_REMOTE
    return False


def move_to_trash(path: str) -> None:
    """Verschiebt die Datei in den Papierkorb. Wirft AppError, wenn das nicht geht;
    die Datei bleibt dann unverändert liegen."""
    if _no_recycle_bin(path):
        raise AppError(
            409,
            "Die Datei liegt auf einem Netzlaufwerk ohne Papierkorb. "
            "Sie wurde nicht gelöscht; bitte im Explorer löschen.",
        )
    try:
        from send2trash import send2trash
        from send2trash.exceptions import TrashPermissionError
    except ImportError as e:  # pragma: no cover - Abhängigkeit fehlt
        raise AppError(500, "Das Paket send2trash fehlt. Bitte start.bat/start.sh erneut ausführen.") from e

    # Unter Windows kann die Datei kurz noch vom Player geöffnet sein
    for attempt in range(10):
        try:
            send2trash(os.path.normpath(path))
            return
        except TrashPermissionError as e:
            log.warning("Papierkorb nicht verfügbar für %s: %s", path, e)
            raise AppError(409, "Für dieses Laufwerk gibt es keinen Papierkorb. Die Datei wurde nicht gelöscht.") from e
        except PermissionError as e:
            if attempt == 9:
                raise AppError(409, "Die Datei ist noch geöffnet und konnte nicht in den Papierkorb "
                                    "verschoben werden. Bitte später erneut versuchen.") from e
            time.sleep(0.3)
        except OSError as e:
            log.warning("Papierkorb fehlgeschlagen für %s: %s", path, e)
            raise AppError(500, f"Die Datei konnte nicht in den Papierkorb verschoben werden: {e}") from e
