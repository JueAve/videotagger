"""Tag-Verwaltung (Spezifikation 6)."""
from __future__ import annotations

import sqlite3

from . import database as db
from .errors import AppError

RESERVED = {"UND", "ODER", "NICHT", "AND", "OR", "NOT"}
FORBIDDEN_CHARS = set('()"')


def clean_name(name: str) -> str:
    """Prüft einen Tag-Namen nach 6.3 und gibt ihn ohne Randleerzeichen zurück."""
    name = (name or "").strip()
    if not 1 <= len(name) <= 64:
        raise AppError(400, "errors.tag_name_length")
    if FORBIDDEN_CHARS & set(name):
        raise AppError(400, "errors.tag_name_chars")
    if name.upper() in RESERVED:
        raise AppError(400, "errors.tag_name_reserved", {"name": name})
    return name


def find_by_name(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    """Sucht ohne Rücksicht auf Groß-/Kleinschreibung, auch für Umlaute
    (COLLATE NOCASE behandelt nur ASCII)."""
    key = name.strip().casefold()
    row = conn.execute("SELECT * FROM tags WHERE name = ?", (name.strip(),)).fetchone()
    if row is not None:
        return row
    for row in conn.execute("SELECT * FROM tags"):
        if row["name"].casefold() == key:
            return row
    return None


def list_tags(conn: sqlite3.Connection) -> list[dict]:
    """Alle Tags mit der Zahl ihrer vorhandenen Videos in aktiven Ordnern (videos). In hidden steht, wie
    viele vorhandene Videos in nicht aktiven Ordnern dazukommen, für die Rückfrage vor Löschen und Zusammenführen.

    Gezählt werden alle Zuordnungen je Tag (nur im Index) abzüglich der fehlenden und ausgeblendeten Videos. Jede
    Zuordnung einzeln in videos nachzuschlagen, dauert bei 200.000 Videos etwa eine Sekunde.
    CROSS JOIN legt in SQLite die Reihenfolge fest: erst diese Videos, dann ihre Tags.
    """
    rows = conn.execute(
        """
        SELECT t.id, t.name, t.description, t.created_at,
               (SELECT COUNT(*) FROM video_tags vt WHERE vt.tag_id = t.id) - COALESCE(m.videos, 0) AS videos,
               COALESCE(m.hidden, 0) AS hidden
        FROM tags t
        LEFT JOIN (
            SELECT vt.tag_id, COUNT(*) AS videos, SUM(v.status != 'missing') AS hidden
            FROM videos v CROSS JOIN video_tags vt ON vt.video_id = v.id
            WHERE v.status = 'missing' OR v.folder_id IN (SELECT id FROM folders WHERE enabled = 0)
            GROUP BY vt.tag_id
        ) m ON m.tag_id = t.id
        ORDER BY t.name COLLATE NOCASE
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_tag(conn: sqlite3.Connection, tag_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM tags WHERE id = ?", (tag_id,)).fetchone()
    if row is None:
        raise AppError(404, "errors.tag_not_found")
    return row


def create_tag(conn: sqlite3.Connection, name: str, description: str | None = None) -> dict:
    name = clean_name(name)
    existing = find_by_name(conn, name)
    if existing is not None:
        raise AppError(409, "errors.tag_exists", {"name": existing['name']}, tag=dict(existing))
    cur = conn.execute(
        "INSERT INTO tags(name, description, created_at) VALUES (?, ?, ?)",
        (name, (description or "").strip() or None, db.now_iso()),
    )
    conn.commit()
    return dict(get_tag(conn, cur.lastrowid))


def update_tag(
    conn: sqlite3.Connection,
    tag_id: int,
    name: str | None = None,
    description: str | None = None,
    merge: bool = False,
) -> dict:
    """Umbenennen und/oder Beschreibung ändern. Existiert der neue Name bereits,
    wird ohne merge=True mit 409 geantwortet, mit merge=True zusammengeführt."""
    tag = get_tag(conn, tag_id)
    if description is not None:
        conn.execute("UPDATE tags SET description = ? WHERE id = ?", (description.strip() or None, tag_id))
    if name is not None:
        name = clean_name(name)
        other = find_by_name(conn, name)
        if other is not None and other["id"] != tag_id:
            if not merge:
                conn.rollback()
                count = conn.execute(
                    "SELECT COUNT(*) FROM video_tags WHERE tag_id = ?", (tag_id,)
                ).fetchone()[0]
                raise AppError(
                    409,
                    "errors.tag_exists_merge", {"name": other['name']},
                    merge_target=dict(other),
                    videos=count,
                )
            conn.execute(
                "INSERT OR IGNORE INTO video_tags(video_id, tag_id, added_at) "
                "SELECT video_id, ?, added_at FROM video_tags WHERE tag_id = ?",
                (other["id"], tag_id),
            )
            if not other["description"] and tag["description"]:
                conn.execute("UPDATE tags SET description = ? WHERE id = ?", (tag["description"], other["id"]))
            conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
            conn.commit()
            return {**dict(get_tag(conn, other["id"])), "merged_into": other["id"]}
        conn.execute("UPDATE tags SET name = ? WHERE id = ?", (name, tag_id))
    conn.commit()
    return dict(get_tag(conn, tag_id))


def delete_tag(conn: sqlite3.Connection, tag_id: int) -> dict:
    get_tag(conn, tag_id)
    count = conn.execute("SELECT COUNT(*) FROM video_tags WHERE tag_id = ?", (tag_id,)).fetchone()[0]
    conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
    conn.commit()
    return {"deleted": tag_id, "videos": count}


def video_tags(conn: sqlite3.Connection, video_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT t.id, t.name FROM tags t JOIN video_tags vt ON vt.tag_id = t.id "
        "WHERE vt.video_id = ? ORDER BY t.name COLLATE NOCASE",
        (video_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def set_video_tags(conn: sqlite3.Connection, video_id: int, tag_ids: list[int]) -> list[dict]:
    """Setzt die vollständige Tag-Liste eines Videos."""
    if conn.execute("SELECT 1 FROM videos WHERE id = ?", (video_id,)).fetchone() is None:
        raise AppError(404, "errors.video_not_found")
    wanted = set(tag_ids)
    if wanted:
        marks = ",".join("?" * len(wanted))
        found = {r[0] for r in conn.execute(f"SELECT id FROM tags WHERE id IN ({marks})", list(wanted))}
        unknown = wanted - found
        if unknown:
            raise AppError(400, "errors.tags_unknown", {"ids": ", ".join(map(str, sorted(unknown)))})
    current = {r[0] for r in conn.execute("SELECT tag_id FROM video_tags WHERE video_id = ?", (video_id,))}
    now = db.now_iso()
    for tid in current - wanted:
        conn.execute("DELETE FROM video_tags WHERE video_id = ? AND tag_id = ?", (video_id, tid))
    for tid in wanted - current:
        conn.execute(
            "INSERT INTO video_tags(video_id, tag_id, added_at) VALUES (?, ?, ?)", (video_id, tid, now)
        )
    conn.commit()
    return video_tags(conn, video_id)


# So viele Zeilen zeigt die SQL-Konsole höchstens an, „Alle auswählen“ muss dort funktionieren
MAX_BULK = 400_000


def bulk_tags(conn: sqlite3.Connection, video_ids: list[int], add: list[int], remove: list[int]) -> dict:
    """Tags für mehrere Videos auf einmal hinzufügen bzw. entfernen (Mehrfachauswahl)."""
    vids = sorted(set(video_ids))
    add_set, remove_set = set(add), set(remove)
    if not vids:
        raise AppError(400, "errors.no_videos_selected")
    if len(vids) > MAX_BULK:
        raise AppError(400, "errors.too_many_videos", {"max": MAX_BULK})
    if not add_set and not remove_set:
        raise AppError(400, "errors.no_tags_given")
    if add_set & remove_set:
        raise AppError(400, "errors.tag_add_and_remove")
    for ids, table in ((vids, "videos"), (sorted(add_set | remove_set), "tags")):
        found = set()
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            found |= {r[0] for r in conn.execute(
                f"SELECT id FROM {table} WHERE id IN ({','.join('?' * len(chunk))})", chunk)}
        unknown = set(ids) - found
        if unknown:
            raise AppError(400 if table == "tags" else 404, f"errors.{table}_unknown",
                           {"ids": ", ".join(map(str, sorted(unknown)[:10]))})
    now = db.now_iso()
    added = removed = 0
    for tid in add_set:
        cur = conn.executemany(
            "INSERT OR IGNORE INTO video_tags(video_id, tag_id, added_at) VALUES (?, ?, ?)",
            [(v, tid, now) for v in vids])
        added += cur.rowcount
    for tid in remove_set:
        cur = conn.executemany("DELETE FROM video_tags WHERE video_id = ? AND tag_id = ?", [(v, tid) for v in vids])
        removed += cur.rowcount
    conn.commit()
    return {"videos": len(vids), "added": added, "removed": removed}


def video_tags_for(conn: sqlite3.Connection, video_ids: list[int]) -> dict[int, list[str]]:
    """Tag-Namen für mehrere Videos, alphabetisch sortiert."""
    result: dict[int, list[str]] = {}
    for start in range(0, len(video_ids), 500):
        chunk = video_ids[start:start + 500]
        if not chunk:
            continue
        marks = ",".join("?" * len(chunk))
        for r in conn.execute(
            f"SELECT vt.video_id, t.name FROM video_tags vt JOIN tags t ON t.id = vt.tag_id "
            f"WHERE vt.video_id IN ({marks}) ORDER BY t.name COLLATE NOCASE",
            chunk,
        ):
            result.setdefault(r[0], []).append(r[1])
    return result
