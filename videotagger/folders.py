"""Stammverzeichnisse, fehlende Videos und „Zuordnung prüfen“ (Spezifikation 2.1, 3.1, 3.4, 3.5)."""
from __future__ import annotations

import os
import sqlite3

from . import database as db
from .errors import AppError
from .paths import canonical_folder, is_within, normkey


def list_folders(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT f.id, f.path, f.enabled, f.added_at,
               COUNT(v.id) FILTER (WHERE v.status != 'missing') AS videos,
               COUNT(v.id) FILTER (WHERE v.status = 'missing')  AS missing
        FROM folders f LEFT JOIN videos v ON v.folder_id = f.id
        GROUP BY f.id ORDER BY f.path
        """
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["enabled"] = bool(d["enabled"])
        d["reachable"] = os.path.isdir(d["path"])
        result.append(d)
    return result


def check_new_path(conn: sqlite3.Connection, path: str, ignore_id: int | None = None) -> str:
    if not path or not path.strip():
        raise AppError(400, "errors.folder_path_required")
    expanded = os.path.expanduser(path.strip())
    if not os.path.isabs(expanded):
        raise AppError(400, "errors.folder_path_absolute")
    if not os.path.isdir(expanded):
        raise AppError(400, "errors.folder_unreachable", {"path": path})
    canonical = canonical_folder(expanded)
    for row in conn.execute("SELECT id, path FROM folders"):
        if row["id"] == ignore_id:
            continue
        if normkey(row["path"]) == normkey(canonical):
            raise AppError(409, "errors.folder_exists", {"path": row['path']})
        if is_within(canonical, row["path"]):
            raise AppError(409, "errors.folder_inside", {"path": row['path']})
        if is_within(row["path"], canonical):
            raise AppError(409, "errors.folder_contains", {"path": row['path']})
    return canonical


def add_folder(conn: sqlite3.Connection, path: str) -> dict:
    canonical = check_new_path(conn, path)
    cur = conn.execute(
        "INSERT INTO folders(path, enabled, added_at) VALUES (?, 1, ?)", (canonical, db.now_iso())
    )
    conn.commit()
    return {"id": cur.lastrowid, "path": canonical}


def _get_folder(conn: sqlite3.Connection, folder_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if row is None:
        raise AppError(404, "errors.folder_not_found")
    return row


def set_enabled(conn: sqlite3.Connection, folder_id: int, enabled: bool) -> None:
    _get_folder(conn, folder_id)
    conn.execute("UPDATE folders SET enabled = ? WHERE id = ?", (int(enabled), folder_id))
    conn.commit()


def relocate_folder(conn: sqlite3.Connection, folder_id: int, new_path: str) -> dict:
    """Stammverzeichnis umziehen: alle Videopfade mit dem alten Präfix umschreiben."""
    folder = _get_folder(conn, folder_id)
    old_root = folder["path"]
    new_root = check_new_path(conn, new_path, ignore_id=folder_id)
    rows = conn.execute("SELECT id, path FROM videos WHERE folder_id = ?", (folder_id,)).fetchall()
    old_len = len(old_root.rstrip("\\/"))
    updated = 0
    try:
        conn.execute("UPDATE folders SET path = ? WHERE id = ?", (new_root, folder_id))
        for r in rows:
            rel = r["path"][old_len:].lstrip("\\/")
            new_video_path = os.path.join(new_root, rel)
            conn.execute(
                "UPDATE videos SET path = ?, filename = ? WHERE id = ?",
                (new_video_path, os.path.basename(new_video_path), r["id"]),
            )
            updated += 1
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise AppError(409, "errors.folder_move_conflict", {"detail": exc}) from exc
    return {"id": folder_id, "path": new_root, "videos_updated": updated}


def delete_folder(conn: sqlite3.Connection, folder_id: int, delete_videos: bool) -> dict:
    """Ohne delete_videos bleiben die Videos samt Tags als „fehlend“ erhalten
    und werden bei erneutem Hinzufügen per Fingerabdruck wiedergefunden."""
    _get_folder(conn, folder_id)
    count = conn.execute("SELECT COUNT(*) FROM videos WHERE folder_id = ?", (folder_id,)).fetchone()[0]
    if not delete_videos:
        conn.execute(
            "UPDATE videos SET folder_id = NULL, status = 'missing' WHERE folder_id = ?", (folder_id,)
        )
    conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))  # Videos per ON DELETE CASCADE
    conn.commit()
    return {"videos": count, "videos_deleted": delete_videos}


# ---------------------------------------------------------------------------
# Fehlende Videos (3.5)
# ---------------------------------------------------------------------------
def list_missing(conn: sqlite3.Connection, page: int = 1, page_size: int = 50) -> dict:
    total = conn.execute("SELECT COUNT(*) FROM videos WHERE status = 'missing'").fetchone()[0]
    rows = conn.execute(
        """
        SELECT v.id, v.path, v.filename, v.last_seen_at, f.path AS folder,
               (SELECT COUNT(*) FROM video_tags vt WHERE vt.video_id = v.id) AS tag_count
        FROM videos v LEFT JOIN folders f ON f.id = v.folder_id
        WHERE v.status = 'missing' ORDER BY v.path LIMIT ? OFFSET ?
        """,
        (page_size, (max(page, 1) - 1) * page_size),
    ).fetchall()
    return {"total": total, "page": page, "page_size": page_size, "items": [dict(r) for r in rows]}


def remove_missing(conn: sqlite3.Connection, video_id: int | None = None) -> int:
    if video_id is None:
        cur = conn.execute("DELETE FROM videos WHERE status = 'missing'")
    else:
        cur = conn.execute("DELETE FROM videos WHERE id = ? AND status = 'missing'", (video_id,))
        if cur.rowcount == 0:
            raise AppError(404, "errors.missing_not_found")
    conn.commit()
    return cur.rowcount


# ---------------------------------------------------------------------------
# Zuordnung prüfen (3.4): vorhandene Videos, deren Fingerabdruck zu fehlenden passt
# ---------------------------------------------------------------------------
def list_review(conn: sqlite3.Connection) -> list[dict]:
    # CROSS JOIN legt in SQLite die Reihenfolge fest: erst die wenigen fehlenden Videos, dann über den
    # Index ihre Gegenstücke. Leere Fingerabdrücke (NULL) schließt der Vergleich mit = aus.
    rows = conn.execute(
        """
        SELECT n.id AS video_id, n.path AS video_path,
               m.id AS missing_id, m.path AS missing_path,
               (SELECT COUNT(*) FROM video_tags vt WHERE vt.video_id = m.id) AS missing_tags
        FROM videos m CROSS JOIN videos n ON n.fingerprint = m.fingerprint AND n.id != m.id
        WHERE m.status = 'missing' AND n.status != 'missing'
        ORDER BY n.path, m.path
        """
    ).fetchall()
    grouped: dict[int, dict] = {}
    for r in rows:
        g = grouped.setdefault(r["video_id"], {"video_id": r["video_id"], "path": r["video_path"], "candidates": []})
        g["candidates"].append({"id": r["missing_id"], "path": r["missing_path"], "tags": r["missing_tags"]})
    return list(grouped.values())


def resolve_review(conn: sqlite3.Connection, video_id: int, missing_id: int) -> dict:
    """Ordnet die vorhandene Datei dem fehlenden Eintrag zu. Der fehlende Eintrag
    übernimmt Pfad und Eigenschaften, die Tags beider Einträge bleiben erhalten.
    Seine Bewertung gilt weiter; ohne eigene übernimmt er die der vorhandenen Datei."""
    new = conn.execute("SELECT * FROM videos WHERE id = ? AND status != 'missing'", (video_id,)).fetchone()
    old = conn.execute("SELECT * FROM videos WHERE id = ? AND status = 'missing'", (missing_id,)).fetchone()
    if new is None or old is None or new["fingerprint"] != old["fingerprint"]:
        raise AppError(404, "errors.review_outdated")
    now = db.now_iso()
    conn.execute(
        "INSERT OR IGNORE INTO video_tags(video_id, tag_id, added_at) "
        "SELECT ?, tag_id, added_at FROM video_tags WHERE video_id = ?",
        (missing_id, video_id),
    )
    conn.execute("DELETE FROM videos WHERE id = ?", (video_id,))
    conn.execute(
        "UPDATE videos SET folder_id = ?, path = ?, filename = ?, size_bytes = ?, file_last_change_at = ?, "
        "file_created_at = COALESCE(?, file_created_at), duration_s = ?, width = ?, height = ?, "
        "container = ?, video_codec = ?, audio_codec = ?, status = ?, last_seen_at = ?, "
        "rating = COALESCE(rating, ?) WHERE id = ?",
        (new["folder_id"], new["path"], new["filename"], new["size_bytes"], new["file_last_change_at"],
         new["file_created_at"], new["duration_s"], new["width"], new["height"],
         new["container"], new["video_codec"], new["audio_codec"], new["status"], now,
         new["rating"], missing_id),
    )
    conn.commit()
    return {"id": missing_id}
