"""Videodateien in den Papierkorb verschieben (nie endgültig löschen)."""
from __future__ import annotations

import errno
import logging
import os
import shutil
import sys
import time
from datetime import datetime
from urllib.parse import quote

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
            if _home_trash_possible(path, e):
                log.warning("Papierkorb des Laufwerks nicht nutzbar für %s (%s), "
                            "verschiebe in den Papierkorb im Home-Verzeichnis", path, e)
                try:
                    _move_to_home_trash(path)
                    return
                except OSError as e2:
                    log.warning("Auch der Papierkorb im Home-Verzeichnis schlug fehl: %s", e2)
                    e = e2
            else:
                log.warning("Papierkorb fehlgeschlagen für %s: %s", path, e)
            raise AppError(500, f"Die Datei konnte nicht in den Papierkorb verschoben werden: {e}") from e


def _home_trash_possible(path: str, error: OSError) -> bool:
    """Linux/BSD: Scheitert der Papierkorb auf dem Laufwerk der Datei (z. B. FUSE-Laufwerke
    wie Cryptomator, die .Trash-1000 nicht anlegen können), nehmen wir den
    Papierkorb im Home-Verzeichnis. Nicht bei fehlender Datei oder fehlenden Rechten."""
    if IS_WINDOWS or sys.platform == "darwin":
        return False
    if error.errno in (errno.ENOENT, errno.EACCES, errno.EPERM):
        return False
    return os.path.isfile(path)


def _home_trash_dir() -> str:
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(data_home, "Trash")


def _move_to_home_trash(path: str) -> None:
    """Freedesktop-Papierkorb im Home-Verzeichnis (~/.local/share/Trash): Datei nach
    files/, Wiederherstellungsinfo nach info/. Über Laufwerksgrenzen wird kopiert und
    erst danach das Original entfernt; der Dateimanager kann sie wiederherstellen."""
    trash = _home_trash_dir()
    files_dir = os.path.join(trash, "files")
    info_dir = os.path.join(trash, "info")
    os.makedirs(files_dir, mode=0o700, exist_ok=True)
    os.makedirs(info_dir, mode=0o700, exist_ok=True)
    src = os.path.abspath(path)
    base = os.path.basename(src)
    stem, ext = os.path.splitext(base)
    for n in range(1, 10000):
        name = base if n == 1 else f"{stem} {n}{ext}"
        info_path = os.path.join(info_dir, name + ".trashinfo")
        try:
            fd = os.open(info_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        if os.path.exists(os.path.join(files_dir, name)):
            os.close(fd)
            os.remove(info_path)
            continue
        break
    else:  # pragma: no cover
        raise OSError(errno.EEXIST, "Kein freier Name im Papierkorb")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("[Trash Info]\n")
        f.write(f"Path={quote(src)}\n")
        f.write(f"DeletionDate={datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}\n")
    try:
        shutil.move(src, os.path.join(files_dir, name))
    except BaseException:
        os.remove(info_path)
        raise
