"""Scan der Stammverzeichnisse im Hintergrund (Spezifikation 3.3 bis 3.5).

Ablauf:
1. Alle aktiven, erreichbaren Stammverzeichnisse rekursiv durchsuchen.
2. Bekannte Pfade: Größe und Änderungsdatum vergleichen, bei Änderung neu erfassen.
   Ein fehlendes oder abweichendes Erstelldatum wird ohne neue Analyse nachgetragen.
3. Bekannte, nicht gefundene Videos erreichbarer Ordner als „fehlend“ markieren.
4. Unbekannte Pfade: Fingerabdruck mit fehlenden Videos vergleichen. Eindeutiger
   Treffer = Pfad des bestehenden Eintrags aktualisieren (Tags und Bewertung bleiben).
   Sonst neuer Eintrag. Mehrdeutige Treffer erscheinen unter „Zuordnung prüfen“.
   Liegt der alte Eintrag in einem übersprungenen Ordner (leer oder nicht erreichbar),
   ist offen, ob die Datei verschoben wurde oder nur das Laufwerk fehlt: Dann bleibt der
   alte Eintrag und der neue übernimmt Tags und Bewertung.
5. Fehlende Videos, deren Datei schon früher am neuen Ort erfasst wurde (z. B. Scan
   während des Verschiebens), mit dem noch leeren neuen Eintrag zusammenführen.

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
from . import folders as folders_mod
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
    created: str | None  # None: Dateisystem liefert kein Erstelldatum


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
                                    db.ts_to_iso(created) if created is not None else None))
                p.found += 1
            scanned_folder_ids.append(folder["id"])
        self._check_cancel()

        # Bekannte Videos der durchsuchten Ordner sowie Videos ohne Ordner
        # (Ordner wurde ohne Videos entfernt und ggf. neu angelegt)
        known: dict[str, dict] = {}
        marks = ",".join("?" * len(scanned_folder_ids)) or "NULL"
        for row in conn.execute(
            f"SELECT id, path, size_bytes, file_last_change_at, file_created_at, status FROM videos "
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
            if row["size_bytes"] == f.size and row["file_last_change_at"] == f.mtime and row["status"] != "missing":
                conn.execute(
                    "UPDATE videos SET last_seen_at = ?, folder_id = ? WHERE id = ?", (now, f.folder_id, row["id"])
                )
            elif row["size_bytes"] == f.size and row["file_last_change_at"] == f.mtime:
                # wieder aufgetaucht, unverändert
                conn.execute(
                    "UPDATE videos SET status = 'ok', last_seen_at = ?, path = ?, folder_id = ? WHERE id = ?",
                    (now, f.path, f.folder_id, row["id"]),
                )
            else:
                p.current = f.path
                self._update_entry(conn, row["id"], f, now)
                p.changed += 1
            if f.created and f.created != row["file_created_at"]:
                conn.execute("UPDATE videos SET file_created_at = ? WHERE id = ?", (f.created, row["id"]))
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
            moved, unclear = self._find_previous(conn, fp, scanned_folder_ids)
            vid = self._pick(conn, moved, f)
            if vid is not None:
                conn.execute(
                    "UPDATE videos SET path = ?, filename = ?, folder_id = ?, file_last_change_at = ?, "
                    "file_created_at = COALESCE(?, file_created_at), status = 'ok', last_seen_at = ? WHERE id = ?",
                    (f.path, os.path.basename(f.path), f.folder_id, f.mtime, f.created, now, vid),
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
                new_id = self._insert(conn, f, fp, result, status, now)
                source = self._pick(conn, unclear, f) if not moved else None
                if source is not None:
                    self._copy_marks(conn, source, new_id)
                p.new += 1
                if status == "error":
                    p.errors += 1
            p.processed += 1
            if i % 20 == 0:
                conn.commit()
        conn.commit()

        # 5. Fehlende Videos, deren Datei am neuen Ort schon als leerer Eintrag bekannt ist
        for vid in self._merge_known_moves(conn):
            p.moved += 1
            if vid in marked_now:
                marked_now.discard(vid)
                p.missing -= 1
        p.phase = "done"
        log.info(
            "Scan beendet: %d gefunden, %d neu, %d geändert, %d verschoben, %d fehlend, %d Fehler",
            p.found, p.new, p.changed, p.moved, p.missing, p.errors,
        )

    @staticmethod
    def _find_previous(conn, fp: str, scanned_folder_ids: list[int]) -> tuple[list, list]:
        """Einträge mit gleichem Inhalt, deren Datei nicht mehr am alten Ort liegt.
        Erste Liste: sicher verschoben (fehlend, oder aus einem abgeschalteten Ordner verschwunden).
        Zweite Liste: unklar, weil der alte Ordner leer oder nicht erreichbar ist (Laufwerk fehlt?)."""
        moved, unclear = [], []
        for row in conn.execute(
            "SELECT v.id, v.path, v.filename, v.status, v.folder_id, f.path AS root "
            "FROM videos v LEFT JOIN folders f ON f.id = v.folder_id WHERE v.fingerprint = ?", (fp,)
        ).fetchall():
            if row["status"] == "missing":
                moved.append(row)
            elif row["root"] is None or row["folder_id"] in scanned_folder_ids:
                continue  # in diesem Scan gefunden: Kopie, nicht verschoben
            elif not folder_reachable(row["root"]) or _dir_is_empty(row["root"]):
                unclear.append(row)
            elif not os.path.lexists(long_path(row["path"])):
                moved.append(row)
        return moved, unclear

    @staticmethod
    def _pick(conn, candidates: list, f: _Found) -> int | None:
        """Passender Eintrag unter mehreren mit gleichem Inhalt oder None, wenn es nicht eindeutig ist."""
        if len(candidates) > 1:
            name = os.path.normcase(os.path.basename(f.path))
            candidates = [c for c in candidates if os.path.normcase(c["filename"]) == name] or candidates
        if not candidates:
            return None
        marks = {
            (conn.execute("SELECT rating FROM videos WHERE id = ?", (c["id"],)).fetchone()["rating"],
             frozenset(r["tag_id"] for r in conn.execute(
                 "SELECT tag_id FROM video_tags WHERE video_id = ?", (c["id"],))))
            for c in candidates
        }
        # Gleiche Tags und Bewertung: Es ist egal, welcher Eintrag die Datei übernimmt
        return candidates[0]["id"] if len(marks) == 1 else None

    @staticmethod
    def _copy_marks(conn, source: int, target: int) -> None:
        conn.execute(
            "INSERT OR IGNORE INTO video_tags(video_id, tag_id, added_at) "
            "SELECT ?, tag_id, added_at FROM video_tags WHERE video_id = ?", (target, source),
        )
        conn.execute("UPDATE videos SET rating = (SELECT rating FROM videos WHERE id = ?) WHERE id = ?",
                     (source, target))

    @staticmethod
    def _merge_known_moves(conn) -> list[int]:
        """Führt Paare zusammen, wenn genau ein fehlendes Video mit Tags oder Bewertung und genau ein
        vorhandenes ohne beides denselben Inhalt haben. Liefert die IDs der wiedergefundenen Videos."""
        pairs = conn.execute(
            """
            SELECT m.id AS missing_id, n.id AS video_id
            FROM videos m CROSS JOIN videos n ON n.fingerprint = m.fingerprint AND n.id != m.id
            WHERE m.status = 'missing' AND n.status != 'missing'
              AND (m.rating IS NOT NULL OR EXISTS (SELECT 1 FROM video_tags WHERE video_id = m.id))
              AND n.rating IS NULL AND NOT EXISTS (SELECT 1 FROM video_tags WHERE video_id = n.id)
              AND (SELECT COUNT(*) FROM videos o WHERE o.fingerprint = m.fingerprint) = 2
            """
        ).fetchall()
        for pair in pairs:
            folders_mod.resolve_review(conn, pair["video_id"], pair["missing_id"])
        return [pair["missing_id"] for pair in pairs]

    def _update_entry(self, conn, vid: int, f: _Found, now: str, fp: str | None = None) -> None:
        if fp is None:
            try:
                fp = fingerprint(f.path, f.size)
            except OSError:
                fp = None
        result, status = self._probe(f.path) if fp else (ProbeResult(), "error")
        conn.execute(
            "UPDATE videos SET path = ?, filename = ?, folder_id = ?, size_bytes = ?, file_last_change_at = ?, "
            "fingerprint = ?, duration_s = ?, width = ?, height = ?, container = ?, video_codec = ?, "
            "audio_codec = ?, status = ?, last_seen_at = ? WHERE id = ?",
            (f.path, os.path.basename(f.path), f.folder_id, f.size, f.mtime, fp, result.duration_s,
             result.width, result.height, result.container, result.video_codec, result.audio_codec,
             status, now, vid),
        )

    def _insert(self, conn, f: _Found, fp: str | None, r: ProbeResult, status: str, now: str) -> int:
        cur = conn.execute(
            "INSERT INTO videos (folder_id, path, filename, size_bytes, file_last_change_at, file_created_at, "
            "fingerprint, duration_s, width, height, container, video_codec, audio_codec, status, imported_at, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f.folder_id, f.path, os.path.basename(f.path), f.size, f.mtime, f.created, fp, r.duration_s,
             r.width, r.height, r.container, r.video_codec, r.audio_codec, status, now, now),
        )
        return cur.lastrowid
