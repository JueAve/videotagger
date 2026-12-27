"""Abfragen für Dashboard und Player (Spezifikation 4)."""
from __future__ import annotations

import sqlite3

from .errors import AppError
from .tagging import video_tags
from .video import delivery_mode

# Verfügbar = nicht fehlend und in einem aktiven Ordner
AVAILABLE = "v.status != 'missing' AND f.enabled = 1"
UNTAGGED = "NOT EXISTS (SELECT 1 FROM video_tags vt WHERE vt.video_id = v.id)"
TAGGED = "EXISTS (SELECT 1 FROM video_tags vt WHERE vt.video_id = v.id)"

SORTS = {
    "path": "v.path",
    "name": "v.filename",
    "imported": "v.imported_at",
    # ohne Erstelldatum (z. B. Cryptomator unter Linux) zählt das Änderungsdatum;
    # nie NULL, das ließe sich in _neighbor nicht vergleichen
    "created": "COALESCE(v.file_created_at, v.file_last_change_at, '')",
}


def stats(conn: sqlite3.Connection) -> dict:
    row = conn.execute(
        f"""
        SELECT COUNT(*) AS total,
               COALESCE(SUM(CASE WHEN {UNTAGGED} THEN 1 ELSE 0 END), 0) AS untagged
        FROM videos v JOIN folders f ON f.id = v.folder_id
        WHERE {AVAILABLE}
        """
    ).fetchone()
    missing = conn.execute("SELECT COUNT(*) FROM videos WHERE status = 'missing'").fetchone()[0]
    errors = conn.execute(
        "SELECT COUNT(*) FROM videos v JOIN folders f ON f.id = v.folder_id "
        "WHERE v.status = 'error' AND f.enabled = 1"
    ).fetchone()[0]
    folders = conn.execute("SELECT COUNT(*) FROM folders").fetchone()[0]
    return {
        "total": row["total"],
        "untagged": row["untagged"],
        "tagged": row["total"] - row["untagged"],
        "missing": missing,
        "errors": errors,
        "folders": folders,
    }


def _order(sort: str, direction: str) -> tuple[str, str]:
    col = SORTS.get(sort)
    if col is None:
        raise AppError(400, "errors.sort_unknown", {"sort": sort})
    if direction not in ("asc", "desc"):
        raise AppError(400, "errors.sort_dir_unknown", {"dir": direction})
    if sort in ("path", "name"):
        col += " COLLATE NOCASE"
    return col, direction.upper()


def untagged(conn: sqlite3.Connection, sort: str = "path", direction: str = "asc",
             page: int = 1, page_size: int = 50) -> dict:
    col, d = _order(sort, direction)
    page = max(page, 1)
    total = conn.execute(
        f"SELECT COUNT(*) FROM videos v JOIN folders f ON f.id = v.folder_id WHERE {AVAILABLE} AND {UNTAGGED}"
    ).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT v.id, v.filename, v.path, f.path AS folder, v.duration_s, v.imported_at, v.status
        FROM videos v JOIN folders f ON f.id = v.folder_id
        WHERE {AVAILABLE} AND {UNTAGGED}
        ORDER BY {col} {d}, v.id {d}
        LIMIT ? OFFSET ?
        """,
        (page_size, (page - 1) * page_size),
    ).fetchall()
    return {"total": total, "page": page, "page_size": page_size, "items": [dict(r) for r in rows]}


def filter_condition(tagged: bool, rated: bool) -> str:
    """SQL-Bedingung für den Schnellfilter im Dashboard: Haken an = mit Tag bzw. Bewertung,
    Haken aus = ohne."""
    return " AND ".join((
        TAGGED if tagged else UNTAGGED,
        "v.rating IS NOT NULL" if rated else "v.rating IS NULL",
    ))


def filtered(conn: sqlite3.Connection, tagged: bool = False, rated: bool = False, sort: str = "path",
             direction: str = "asc", page: int = 1, page_size: int = 50) -> dict:
    """Videoliste des Dashboards mit Schnellfilter nach Tag und Bewertung."""
    col, d = _order(sort, direction)
    page = max(page, 1)
    cond = filter_condition(tagged, rated)
    total = conn.execute(
        f"SELECT COUNT(*) FROM videos v JOIN folders f ON f.id = v.folder_id WHERE {AVAILABLE} AND {cond}"
    ).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT v.id, v.filename, v.path, f.path AS folder, v.duration_s, v.imported_at, v.file_created_at,
               v.file_last_change_at,
               v.status, v.rating,
               (SELECT GROUP_CONCAT(name, ', ') FROM (
                   SELECT t.name FROM video_tags vt JOIN tags t ON t.id = vt.tag_id
                   WHERE vt.video_id = v.id ORDER BY t.name COLLATE NOCASE)) AS tags
        FROM videos v JOIN folders f ON f.id = v.folder_id
        WHERE {AVAILABLE} AND {cond}
        ORDER BY {col} {d}, v.id {d}
        LIMIT ? OFFSET ?
        """,
        (page_size, (page - 1) * page_size),
    ).fetchall()
    return {"total": total, "page": page, "page_size": page_size, "items": [dict(r) for r in rows]}


def next_untagged(conn: sqlite3.Connection, after_id: int | None, sort: str = "path",
                  direction: str = "asc") -> int | None:
    """Nächstes ungetaggtes Video in der gewählten Sortierung nach after_id.
    Gibt es danach keines mehr, wird von vorn begonnen."""
    return _next_matching(conn, after_id, sort, direction, UNTAGGED)


def next_filtered(conn: sqlite3.Connection, after_id: int | None, tagged: bool, rated: bool,
                  sort: str = "path", direction: str = "asc") -> int | None:
    """Nächstes Video im Schnellfilter des Dashboards nach after_id (für „Speichern und nächstes“).
    Gibt es danach keines mehr, wird von vorn begonnen."""
    return _next_matching(conn, after_id, sort, direction, filter_condition(tagged, rated))


def _next_matching(conn: sqlite3.Connection, after_id: int | None, sort: str, direction: str,
                   condition: str) -> int | None:
    found = _neighbor(conn, after_id, sort, direction, condition, forward=True)
    if found is not None:
        return found
    col, d = _order(sort, direction)
    row = conn.execute(
        f"SELECT v.id FROM videos v JOIN folders f ON f.id = v.folder_id "
        f"WHERE {AVAILABLE} AND {condition} AND v.id != ? ORDER BY {col} {d}, v.id {d} LIMIT 1",
        (after_id or -1,),
    ).fetchone()
    return row["id"] if row else None


def neighbors(conn: sqlite3.Connection, video_id: int, sort: str = "path", direction: str = "asc") -> dict:
    """Vorheriges und nächstes Video (getaggt oder nicht) in der gewählten Sortierung,
    für die Knöpfe Zurück/Vor im Player. Am Anfang bzw. Ende None."""
    _order(sort, direction)  # prüft die Parameter
    return {
        "prev": _neighbor(conn, video_id, sort, direction, "1", forward=False),
        "next": _neighbor(conn, video_id, sort, direction, "1", forward=True),
    }


def _neighbor(conn: sqlite3.Connection, video_id: int | None, sort: str, direction: str,
              condition: str, forward: bool) -> int | None:
    if video_id is None:
        return None
    col, d = _order(sort, direction)
    raw_col = SORTS[sort]
    if not forward:  # rückwärts: Sortierung umdrehen
        d = "DESC" if d == "ASC" else "ASC"
    cmp = ">" if d == "ASC" else "<"
    cur = conn.execute(f"SELECT {raw_col} AS k FROM videos v WHERE v.id = ?", (video_id,)).fetchone()
    if cur is None:
        return None
    collate = " COLLATE NOCASE" if sort in ("path", "name") else ""
    row = conn.execute(
        f"SELECT v.id FROM videos v JOIN folders f ON f.id = v.folder_id "
        f"WHERE {AVAILABLE} AND {condition} AND v.id != ? "
        f"AND ({raw_col}{collate} {cmp} ?{collate} OR ({raw_col}{collate} = ?{collate} AND v.id {cmp} ?)) "
        f"ORDER BY {col} {d}, v.id {d} LIMIT 1",
        (video_id, cur["k"], cur["k"], video_id),
    ).fetchone()
    return row["id"] if row else None


def file_available(path: str) -> bool:
    """Ist die Datei gerade erreichbar? (Laufwerk eingebunden, Tresor entsperrt …)"""
    import os

    from .paths import long_path

    try:
        return os.path.isfile(long_path(path))
    except OSError:
        return False


def video_detail(conn: sqlite3.Connection, video_id: int) -> dict:
    row = conn.execute(
        """
        SELECT v.*, f.path AS folder, f.enabled AS folder_enabled
        FROM videos v LEFT JOIN folders f ON f.id = v.folder_id WHERE v.id = ?
        """,
        (video_id,),
    ).fetchone()
    if row is None:
        raise AppError(404, "errors.video_not_found")
    d = dict(row)
    d["delivery"] = delivery_mode(d["container"], d["video_codec"], d["audio_codec"])
    d["available"] = file_available(d["path"])
    d["tags"] = video_tags(conn, video_id)
    return d


def set_rating(conn: sqlite3.Connection, video_id: int, rating: int | None) -> dict:
    """Bewertung 1 bis 5 setzen, None löscht sie."""
    if rating is not None and not 1 <= rating <= 5:
        raise AppError(400, "errors.rating_range")
    cur = conn.execute("UPDATE videos SET rating = ? WHERE id = ?", (rating, video_id))
    if cur.rowcount == 0:
        raise AppError(404, "errors.video_not_found")
    conn.commit()
    return {"id": video_id, "rating": rating}


def delete_video(conn: sqlite3.Connection, video_id: int, trash=None, keep_file: bool = False,
                 permanent: bool = False) -> dict:
    """Entfernt das Video aus der Datenbank (Tags fallen per CASCADE weg) und
    verschiebt die Datei in den Papierkorb, mit permanent löscht es sie endgültig.
    Schlägt das fehl, bleibt alles unverändert. Mit keep_file wird nur der Eintrag entfernt, die Datei
    bleibt liegen (ein späterer Scan nimmt sie wieder als neues Video auf)."""
    import os

    from .paths import long_path

    if permanent:
        from .trash import delete_permanently as trash
    elif trash is None:
        from .trash import move_to_trash as trash
    row = conn.execute("SELECT path, filename FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is None:
        raise AppError(404, "errors.video_not_found")
    removed = False
    if not keep_file and os.path.isfile(long_path(row["path"])):
        trash(row["path"])
        removed = True
    conn.execute("DELETE FROM videos WHERE id = ?", (video_id,))
    conn.commit()
    return {"id": video_id, "filename": row["filename"],
            "trashed": removed and not permanent, "deleted": removed and permanent}
