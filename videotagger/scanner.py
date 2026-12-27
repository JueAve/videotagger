"""Scan der Stammverzeichnisse im Hintergrund (Spezifikation 3.3 bis 3.5).

Ablauf:
1. Alle aktiven, erreichbaren Stammverzeichnisse rekursiv durchsuchen.
2. Bekannte Pfade: Größe und Änderungsdatum vergleichen, bei Änderung neu erfassen.
   Ein fehlendes oder abweichendes Erstelldatum wird ohne neue Analyse nachgetragen.
3. Bekannte, nicht gefundene Videos erreichbarer Ordner als „fehlend“ markieren.
4. Unbekannte Pfade: Fingerabdruck mit fehlenden Videos vergleichen. Genau ein
   Treffer = Pfad des bestehenden Eintrags aktualisieren (Tags bleiben). Sonst
   neuer Eintrag. Mehrere Treffer erscheinen unter „Zuordnung prüfen“.

Originaldateien werden ausschließlich gelesen.
"""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from . import database as db
from .paths import file_created, folder_reachable, is_hidden, is_link, long_path, normkey
from .video import ProbeError, ProbeResult, fingerprint, probe

log = logging.getLogger("videotagger.scanner")

BATCH = 200


@dataclass
class ScanProgress:
    state: str = "idle"  # idle, running, done, cancelled, failed
    phase: str = ""  # search, compare, new, done; die Oberfläche übersetzt scan.phase_…
    current: str = ""
    found: int = 0
    processed: int = 0
    new: int = 0
    changed: int = 0
    moved: int = 0
    missing: int = 0
    errors: int = 0
    skipped_folders: list[str] = field(default_factory=list)
    started_at: str | None = None
    finished_at: str | None = None
    message: str = ""  # nur bei „failed“: Text der Ausnahme

    def to_dict(self) -> dict:
        return asdict(self)


class ScanCancelled(Exception):
    pass


@dataclass
class _Found:
    path: str
    folder_id: int
    size: int
    mtime: str
    created: str
    created_source: str  # „file“ oder „mtime“ (Ersatz, wenn das Dateisystem kein Erstelldatum liefert)


def walk_folder(root: str, extensions: set[str], cancel: threading.Event) -> list[tuple[str, int, float, float | None]]:
    """Rekursive Suche ohne Verfolgung von Links, versteckte Einträge werden übersprungen.
    Liefert je Datei Pfad, Größe, Änderungs- und Erstelldatum."""
    result: list[tuple[str, int, float, float | None]] = []
    stack = [root]
    while stack:
        if cancel.is_set():
            raise ScanCancelled
        current = stack.pop()
        try:
            with os.scandir(long_path(current)) as it:
                entries = list(it)
        except OSError as exc:
            log.warning("Ordner nicht lesbar: %s (%s)", current, exc)
            continue
        for entry in entries:
            if is_hidden(entry) or is_link(entry):
                continue
            full = os.path.join(current, entry.name)
            try:
                if entry.is_dir(follow_symlinks=False):
                    stack.append(full)
                elif entry.is_file(follow_symlinks=False):
                    if os.path.splitext(entry.name)[1].lower() in extensions:
                        st = entry.stat(follow_symlinks=False)
                        result.append((full, st.st_size, st.st_mtime, file_created(full, st)))
            except OSError as exc:
                log.warning("Eintrag nicht lesbar: %s (%s)", full, exc)
    return result


def _dir_is_empty(path: str) -> bool:
    try:
        with os.scandir(long_path(path)) as it:
            return next(it, None) is None
    except OSError:
        return True


class Scanner:
    """Führt höchstens einen Scan gleichzeitig im Hintergrund aus."""

    def __init__(self, db_path: Path, ffprobe: Callable[[], str | None]):
        self.db_path = db_path
        self._ffprobe = ffprobe
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._cancel = threading.Event()
        self.progress = ScanProgress()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        with self._lock:
            if self.running:
                return False
            self._cancel.clear()
            self.progress = ScanProgress(state="running", phase="search", started_at=db.now_iso())
            self._thread = threading.Thread(target=self._run, name="scan", daemon=True)
            self._thread.start()
            return True

    def cancel(self) -> bool:
        if not self.running:
            return False
        self._cancel.set()
        return True

    def wait(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    # ------------------------------------------------------------------
    def _run(self) -> None:
        conn = db.connect(self.db_path)
        try:
            self.scan(conn)
            self.progress.state = "done"
        except ScanCancelled:
            conn.rollback()
            self.progress.state = "cancelled"
        except Exception as exc:  # noqa: BLE001
            log.exception("Scan fehlgeschlagen")
            conn.rollback()
            self.progress.state = "failed"
            self.progress.message = str(exc)
        finally:
            self.progress.finished_at = db.now_iso()
            self.progress.current = ""
            conn.close()

    def _check_cancel(self) -> None:
        if self._cancel.is_set():
            raise ScanCancelled

    def _probe(self, path: str) -> tuple[ProbeResult, str]:
        tool = self._ffprobe()
        if not tool:
            return ProbeResult(), "ok"
        try:
            return probe(tool, path), "ok"
        except ProbeError as exc:
            log.info("FFprobe-Fehler für %s: %s", path, exc)
            return ProbeResult(), "error"

    def scan(self, conn) -> None:
        p = self.progress
        extensions = {e.lower() for e in db.get_setting(conn, "extensions")}
        folders = conn.execute("SELECT id, path FROM folders WHERE enabled = 1").fetchall()
        now = db.now_iso()

        # 1. Dateien suchen
        found: list[_Found] = []
        scanned_folder_ids: list[int] = []
        for folder in folders:
            root = folder["path"]
            if not folder_reachable(root):
                p.skipped_folders.append(root)
                log.info("Stammverzeichnis nicht erreichbar, übersprungen: %s", root)
                continue
            known_ok = conn.execute(
                "SELECT COUNT(*) FROM videos WHERE folder_id = ? AND status != 'missing'", (folder["id"],)
            ).fetchone()[0]
            if known_ok and _dir_is_empty(root):
                # Typisch für einen nicht eingehängten Einhängepunkt: nichts als fehlend markieren
                p.skipped_folders.append(root)
                log.info("Stammverzeichnis leer, vermutlich nicht eingehängt: %s", root)
                continue
            p.current = root
            for path, size, mtime, created in walk_folder(root, extensions, self._cancel):
                found.append(_Found(path, folder["id"], size, db.ts_to_iso(mtime),
                                    *db.created_or_mtime(created, mtime)))
                p.found += 1
            scanned_folder_ids.append(folder["id"])
        self._check_cancel()

        # Bekannte Videos der durchsuchten Ordner sowie Videos ohne Ordner
        # (Ordner wurde ohne Videos entfernt und ggf. neu angelegt)
        known: dict[str, dict] = {}
        marks = ",".join("?" * len(scanned_folder_ids)) or "NULL"
        for row in conn.execute(
            f"SELECT id, path, size_bytes, mtime, file_created_at, file_created_source, status FROM videos "
            f"WHERE folder_id IN ({marks}) OR folder_id IS NULL",
            scanned_folder_ids,
        ):
            known[normkey(row["path"])] = dict(row)

        # 2. Bekannte Pfade abgleichen
        p.phase = "compare"
        seen_ids: set[int] = set()
        new_files: list[_Found] = []
        for i, f in enumerate(found, 1):
            self._check_cancel()
            key = normkey(f.path)
            row = known.get(key)
            if row is None:
                new_files.append(f)
                continue
            seen_ids.add(row["id"])
            if row["size_bytes"] == f.size and row["mtime"] == f.mtime and row["status"] != "missing":
                conn.execute(
                    "UPDATE videos SET last_seen_at = ?, folder_id = ? WHERE id = ?", (now, f.folder_id, row["id"])
                )
            elif row["size_bytes"] == f.size and row["mtime"] == f.mtime:
                # wieder aufgetaucht, unverändert
                conn.execute(
                    "UPDATE videos SET status = 'ok', last_seen_at = ?, path = ?, folder_id = ? WHERE id = ?",
                    (now, f.path, f.folder_id, row["id"]),
                )
            else:
                p.current = f.path
                self._update_entry(conn, row["id"], f, now)
                p.changed += 1
            if (f.created, f.created_source) != (row["file_created_at"], row["file_created_source"]):
                conn.execute(f"UPDATE videos SET {db.SET_CREATED} WHERE id = ?",
                             (*db.created_params(f.created, f.created_source), row["id"]))
            p.processed += 1
            if i % BATCH == 0:
                conn.commit()
        conn.commit()

        # 3. Nicht gefundene Videos erreichbarer Ordner als fehlend markieren
        marked_now: set[int] = set()
        for row in known.values():
            if row["id"] not in seen_ids and row["status"] != "missing":
                conn.execute("UPDATE videos SET status = 'missing' WHERE id = ?", (row["id"],))
                marked_now.add(row["id"])
                p.missing += 1
        conn.commit()

        # 4. Neue Pfade: Fingerabdruck mit fehlenden Videos vergleichen
        p.phase = "new"
        for i, f in enumerate(new_files, 1):
            self._check_cancel()
            p.current = f.path
            try:
                fp = fingerprint(f.path, f.size)
            except OSError as exc:
                log.warning("Datei nicht lesbar: %s (%s)", f.path, exc)
                self._insert(conn, f, None, ProbeResult(), "error", now)
                p.errors += 1
                p.processed += 1
                continue
            matches = conn.execute(
                "SELECT id FROM videos WHERE fingerprint = ? AND status = 'missing'", (fp,)
            ).fetchall()
            if len(matches) == 1:
                vid = matches[0]["id"]
                conn.execute(
                    "UPDATE videos SET path = ?, filename = ?, folder_id = ?, mtime = ?, "
                    f"{db.SET_CREATED}, status = 'ok', last_seen_at = ? WHERE id = ?",
                    (f.path, os.path.basename(f.path), f.folder_id, f.mtime,
                     *db.created_params(f.created, f.created_source), now, vid),
                )
                row = conn.execute(
                    "SELECT video_codec, audio_codec FROM videos WHERE id = ?", (vid,)
                ).fetchone()
                if row["video_codec"] is None and row["audio_codec"] is None:
                    # bisher nicht analysiert (z. B. früher fehlerhaft): neu erfassen
                    self._update_entry(conn, vid, f, now, fp)
                p.moved += 1
                if vid in marked_now:
                    marked_now.discard(vid)
                    p.missing -= 1
            else:
                result, status = self._probe(f.path)
                self._insert(conn, f, fp, result, status, now)
                p.new += 1
                if status == "error":
                    p.errors += 1
            p.processed += 1
            if i % 20 == 0:
                conn.commit()
        conn.commit()
        p.phase = "done"
        log.info(
            "Scan beendet: %d gefunden, %d neu, %d geändert, %d verschoben, %d fehlend, %d Fehler",
            p.found, p.new, p.changed, p.moved, p.missing, p.errors,
        )

    def _update_entry(self, conn, vid: int, f: _Found, now: str, fp: str | None = None) -> None:
        if fp is None:
            try:
                fp = fingerprint(f.path, f.size)
            except OSError:
                fp = None
        result, status = self._probe(f.path) if fp else (ProbeResult(), "error")
        conn.execute(
            "UPDATE videos SET path = ?, filename = ?, folder_id = ?, size_bytes = ?, mtime = ?, "
            "fingerprint = ?, duration_s = ?, width = ?, height = ?, container = ?, video_codec = ?, "
            "audio_codec = ?, status = ?, last_seen_at = ? WHERE id = ?",
            (f.path, os.path.basename(f.path), f.folder_id, f.size, f.mtime, fp, result.duration_s,
             result.width, result.height, result.container, result.video_codec, result.audio_codec,
             status, now, vid),
        )

    def _insert(self, conn, f: _Found, fp: str | None, r: ProbeResult, status: str, now: str) -> None:
        conn.execute(
            "INSERT INTO videos (folder_id, path, filename, size_bytes, mtime, file_created_at, "
            "file_created_source, fingerprint, duration_s, width, height, container, video_codec, audio_codec, "
            "status, imported_at, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f.folder_id, f.path, os.path.basename(f.path), f.size, f.mtime, f.created,
             f.created_source, fp, r.duration_s,
             r.width, r.height, r.container, r.video_codec, r.audio_codec, status, now, now),
        )
