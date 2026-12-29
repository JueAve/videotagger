"""Stündliche Sicherung der Datenbank.

Solange VideoTagger läuft, entsteht jede Stunde eine Kopie der Datenbank im Ordner „backups“ daneben,
aber nur, wenn sich ihr Inhalt seit der letzten Sicherung geändert hat (Vergleich über SHA-256).
Es bleiben höchstens MAX_BACKUPS Sicherungen, danach wird die jeweils älteste gelöscht.

Kopiert wird über die Backup-Schnittstelle von SQLite, nicht als Datei: Im WAL-Modus stehen neue
Änderungen zunächst nur in „videos.db-wal“, die Datei selbst wäre also oft veraltet.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import sqlite3
import tempfile
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import database as db

log = logging.getLogger("videotagger.dbbackup")

INTERVAL_S = 3600
MAX_BACKUPS = 25
_TIME_FORMAT = "%Y-%m-%d_%H-%M-%S"


def backup_dir(db_path: Path) -> Path:
    return db_path.parent / "backups"


def list_backups(db_path: Path) -> list[tuple[datetime, Path]]:
    """Vorhandene Sicherungen dieser Datenbank, älteste zuerst. Andere Dateien im Ordner zählen nicht."""
    pattern = re.compile(re.escape(db_path.stem) + r"_(\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d)\.db")
    result = []
    folder = backup_dir(db_path)
    for path in folder.iterdir() if folder.is_dir() else ():
        match = pattern.fullmatch(path.name)
        if match and path.is_file():
            try:
                result.append((datetime.strptime(match[1], _TIME_FORMAT), path))
            except ValueError:
                continue
    return sorted(result)


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _snapshot(db_path: Path, target: Path) -> None:
    """Vollständige, in sich stimmige Kopie; gleicher Inhalt ergibt eine bytegleiche Datei."""
    # Nur lesend öffnen: Eine fehlende Datenbank ist dann ein Fehler und wird nicht leer angelegt
    with closing(db.connect(db_path, readonly=True)) as source, closing(sqlite3.connect(target)) as copy:
        source.backup(copy)
        # Ohne WAL besteht die Sicherung aus genau einer Datei
        copy.execute("PRAGMA journal_mode = DELETE")
        # Eine beschädigte Datenbank darf die guten Sicherungen nicht nach und nach verdrängen
        check = copy.execute("PRAGMA quick_check").fetchone()[0]
        if check != "ok":
            raise sqlite3.DatabaseError(f"Datenbank beschädigt: {check}")


def create_backup(db_path: Path, now: datetime | None = None) -> Path | None:
    """Sichert die Datenbank, wenn sie sich geändert hat. Liefert die neue Datei, sonst None."""
    folder = backup_dir(db_path)
    folder.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=f"{db_path.stem}_", suffix=".tmp", dir=folder)
    os.close(handle)
    tmp = Path(name)
    try:
        _snapshot(db_path, tmp)
        backups = list_backups(db_path)
        if backups and _sha256(backups[-1][1]) == _sha256(tmp):
            return None
        target = folder / f"{db_path.stem}_{(now or datetime.now()).strftime(_TIME_FORMAT)}.db"
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    log.info("Datenbank gesichert: %s", target)
    for _, old in list_backups(db_path)[:-MAX_BACKUPS]:
        old.unlink()
        log.info("Älteste Sicherung gelöscht: %s", old)
    return target


class BackupScheduler:
    """Hintergrund-Thread: prüft jede Stunde, ob eine neue Sicherung nötig ist."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="dbbackup", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(10)

    def first_delay(self, now: datetime | None = None) -> float:
        """Sekunden bis zur ersten Prüfung: sofort, wenn die letzte Sicherung mindestens eine Stunde alt ist.

        So wird auch gesichert, wer VideoTagger immer nur kurz öffnet, und häufige Neustarts
        verdrängen ältere Sicherungen nicht schneller als stündlich.
        """
        backups = list_backups(self.db_path)
        if not backups:
            return 0
        age = ((now or datetime.now()) - backups[-1][0]).total_seconds()
        # Negativ: Uhr wurde zurückgestellt
        return INTERVAL_S - age if 0 <= age < INTERVAL_S else 0

    def _run(self) -> None:
        try:
            delay = self.first_delay()
        except OSError:
            delay = 0
        while not self._stop.wait(delay):
            try:
                create_backup(self.db_path)
            except (OSError, sqlite3.Error) as exc:
                log.warning("Datenbank konnte nicht gesichert werden: %s", exc)
            delay = INTERVAL_S
