"""Einfacher Schnitteditor: Bereiche aus einem Video entfernen und die Datei ersetzen.

Geschnitten wird ohne Neukodierung (wie Avidemux im Kopiermodus). Jeder behaltene Abschnitt
beginnt deshalb am Keyframe vor dem gewählten Startpunkt. Das Ergebnis entsteht zuerst als
versteckte Zwischendatei im selben Ordner. Erst wenn FFmpeg fehlerfrei fertig ist, wird das
Original ersetzt: Es landet im Papierkorb oder, mit Sicherheitskopie, als „<Name>.bak“ neben
der neuen Datei. Nur wenn beides abgeschaltet ist (Einstellungen „cut_backup“ und „cut_trash“),
überschreibt das Ergebnis das Original in einem Schritt (atomares Umbenennen) und es ist endgültig weg.
"""
from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from typing import Callable

from . import database as db
from .errors import AppError
from .paths import long_path
from .video import ProbeError, fingerprint, probe

log = logging.getLogger("videotagger.cutting")

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
# Kürzere Reste behält der Schnitt nicht als eigenen Abschnitt
MIN_SEGMENT = 0.1


def keep_segments(remove: list[tuple[float, float]], duration: float) -> list[tuple[float, float]]:
    """Wandelt die zu entfernenden Bereiche in die zu behaltenden Abschnitte um.

    Überlappende Bereiche werden zusammengefasst, Bereiche außerhalb der Laufzeit abgeschnitten.
    """
    spans = sorted((max(0.0, s), min(duration, e)) for s, e in remove if e > s)
    merged: list[list[float]] = []
    for s, e in spans:
        if s >= duration or e <= 0:
            continue
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    keep: list[tuple[float, float]] = []
    pos = 0.0
    for s, e in merged:
        if s - pos >= MIN_SEGMENT:
            keep.append((pos, s))
        pos = e
    if duration - pos >= MIN_SEGMENT:
        keep.append((pos, duration))
    return keep


def _run(args: list[str], timeout: float) -> None:
    try:
        proc = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                              creationflags=_NO_WINDOW, check=False)
    except subprocess.TimeoutExpired as exc:
        raise AppError(500, "FFmpeg hat zu lange für den Schnitt gebraucht. Das Original ist unverändert.") from exc
    except OSError as exc:
        raise AppError(500, f"FFmpeg konnte nicht gestartet werden: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        log.warning("FFmpeg-Fehler beim Schneiden (Exitcode %s):\n%s", proc.returncode, detail[-2000:])
        last = detail.splitlines()[-1] if detail else f"Exitcode {proc.returncode}"
        raise AppError(500, f"Der Schnitt ist fehlgeschlagen, das Original ist unverändert. FFmpeg: {last}")


def _segment_args(ffmpeg: str, src: str, start: float, end: float, out: str) -> list[str]:
    """Ein Abschnitt ohne Neukodierung, alle Spuren (auch Untertitel), ohne Datenspuren."""
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if start > 0:
        args += ["-ss", f"{start:.3f}"]
    args += ["-i", long_path(src), "-t", f"{end - start:.3f}",
             "-map", "0", "-dn", "-ignore_unknown", "-c", "copy",
             "-avoid_negative_ts", "make_zero", long_path(out)]
    return args


def _concat_args(ffmpeg: str, listfile: str, out: str) -> list[str]:
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "concat", "-safe", "0", "-i", long_path(listfile),
            "-map", "0", "-c", "copy", long_path(out)]


def _concat_line(path: str) -> str:
    # Pfade in der Concat-Liste stehen in einfachen Anführungszeichen; ' wird als '\'' geschrieben
    return "file '" + path.replace("\\", "/").replace("'", "'\\''") + "'\n"


def backup_path(path: str) -> str:
    """Freier Name für die Sicherheitskopie: film.mp4.bak, sonst film.mp4.1.bak usw."""
    candidate = path + ".bak"
    n = 1
    while os.path.exists(long_path(candidate)):
        candidate = f"{path}.{n}.bak"
        n += 1
    return candidate


def cut_video(conn: sqlite3.Connection, ffmpeg: str | None, ffprobe: str | None, video_id: int,
              remove: list[tuple[float, float]], backup: bool, to_trash: bool = True,
              trash: Callable[[str], None] | None = None, timeout: float = 6 * 3600) -> dict:
    """Entfernt die Bereiche ``remove`` (Sekunden) und ersetzt die Datei. Tags und Bewertung bleiben."""
    if trash is None:
        from .trash import move_to_trash as trash
    if not ffmpeg or not ffprobe:
        raise AppError(503, "Zum Schneiden werden FFmpeg und FFprobe benötigt.")
    row = conn.execute("SELECT path, status FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is None:
        raise AppError(404, "Video nicht gefunden.")
    path = row["path"]
    if row["status"] == "missing" or not os.path.isfile(long_path(path)):
        raise AppError(404, "Die Videodatei ist nicht verfügbar.")
    if not remove:
        raise AppError(400, "Es ist kein Bereich zum Entfernen gewählt.")
    try:
        duration = probe(ffprobe, path).duration_s
    except ProbeError as exc:
        raise AppError(500, f"Das Video konnte nicht gelesen werden: {exc}") from exc
    if not duration:
        raise AppError(400, "Die Laufzeit des Videos ist unbekannt, es kann nicht geschnitten werden.")
    keep = keep_segments(remove, duration)
    if not keep:
        raise AppError(400, "Der Schnitt würde das ganze Video entfernen. Zum Löschen bitte „Video löschen“ verwenden.")
    if len(keep) == 1 and keep[0][0] < MIN_SEGMENT and duration - keep[0][1] < MIN_SEGMENT:
        raise AppError(400, "Die gewählten Bereiche liegen außerhalb des Videos, es gibt nichts zu schneiden.")

    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    # Versteckter Arbeitsordner neben dem Video: gleiches Laufwerk für das Ersetzen,
    # und der Scanner überspringt versteckte Einträge
    work = tempfile.mkdtemp(prefix=".videotagger-schnitt-", dir=long_path(folder))
    try:
        result = os.path.join(work, "ergebnis" + ext)
        if len(keep) == 1:
            _run(_segment_args(ffmpeg, path, keep[0][0], keep[0][1], result), timeout)
        else:
            listfile = os.path.join(work, "liste.txt")
            with open(listfile, "w", encoding="utf-8") as f:
                for i, (s, e) in enumerate(keep):
                    part = os.path.join(work, f"teil{i:03d}{ext}")
                    _run(_segment_args(ffmpeg, path, s, e, part), timeout)
                    f.write(_concat_line(part))
            _run(_concat_args(ffmpeg, listfile, result), timeout)
        try:
            new = probe(ffprobe, result)
        except ProbeError as exc:
            raise AppError(500, f"Das geschnittene Video ist nicht lesbar, das Original ist unverändert: {exc}") from exc

        # Original beiseitelegen (.bak oder Papierkorb), dann das Ergebnis an seine Stelle.
        # Ohne beides ersetzt os.replace das Original in einem Schritt.
        saved_as = None
        if backup:
            saved_as = backup_path(path)
            os.replace(long_path(path), long_path(saved_as))
        elif to_trash:
            try:
                trash(path)
            except AppError as exc:
                raise AppError(exc.status, "Der Schnitt wurde nicht übernommen, das Original ist unverändert: "
                               f"{exc.message} Mit dem Haken „Sicherheitskopie“ oder ohne den Haken „Papierkorb“ "
                               "geht es ohne Papierkorb.") from exc
        try:
            os.replace(long_path(result), long_path(path))
        except OSError as exc:
            if saved_as:
                os.replace(long_path(saved_as), long_path(path))
            log.error("Geschnittenes Video konnte nicht abgelegt werden: %s (%s)", path, exc)
            raise AppError(500, "Das geschnittene Video konnte nicht abgelegt werden. "
                                + ("Das Original liegt im Papierkorb." if to_trash and not backup
                                   else "Das Original ist unverändert.")) from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)

    st = os.stat(long_path(path))
    try:
        fp = fingerprint(path, st.st_size)
    except OSError:
        fp = None
    conn.execute(
        "UPDATE videos SET size_bytes = ?, mtime = ?, fingerprint = ?, duration_s = ?, width = ?, height = ?, "
        "container = ?, video_codec = ?, audio_codec = ?, status = 'ok', last_seen_at = ? WHERE id = ?",
        (st.st_size, db.ts_to_iso(st.st_mtime), fp, new.duration_s, new.width, new.height,
         new.container, new.video_codec, new.audio_codec, db.now_iso(), video_id),
    )
    conn.commit()
    removed = duration - sum(e - s for s, e in keep)
    trashed = not backup and to_trash
    log.info("Video geschnitten: %s (%.1f s entfernt, Original %s)", path, removed,
             f"als {saved_as}" if saved_as else ("im Papierkorb" if trashed else "endgültig gelöscht"))
    return {
        "id": video_id,
        "duration_before": duration,
        "duration_after": new.duration_s,
        "segments": len(keep),
        "backup": saved_as,
        "trashed": trashed,
        "deleted": not backup and not to_trash,
    }
