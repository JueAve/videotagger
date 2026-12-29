"""SQL-Konsole (Spezifikation 7.3).

Schutz gegen Änderungen und SQL-Injection in drei Stufen:

1. Vorprüfung des Textes: Erlaubt ist genau eine Anweisung, die mit SELECT
   oder WITH beginnt. Schlüsselwörter wie DROP, UPDATE, DELETE, INSERT, ALTER,
   ATTACH oder PRAGMA werden außerhalb von Zeichenketten, Bezeichnern in
   Anführungszeichen und Kommentaren abgewiesen.
2. Ein Authorizer lässt in SQLite nur die Operationen zu, die ein SELECT
   braucht (Lesen, Funktionen, Rekursion); alles andere wird verweigert.
3. Die Verbindung ist im Nur-Lese-Modus (mode=ro) geöffnet.

Nicht aktive Videoordner, ihre Videos und deren Tag-Zuordnungen blenden temporäre Views aus (_hide_disabled).

Keine feste Zeilengrenze, Abbruch nach 10 Sekunden. Nur Ergebnisse, die den Speicher
von Server oder Browser sprengen würden, werden mit einer Meldung abgewiesen.
"""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Callable

from . import database as db, i18n
from .errors import AppError

TIMEOUT_S = 10.0
MAX_CELL = 2000
# Notbremse für versehentlich riesige Ergebnisse (z. B. FROM videos, videos): Textzeichen insgesamt,
# dazu ein Grundbetrag je Zeile. Entspricht höchstens 400.000 Zeilen; mehr kann auch der Browser
# nicht in einer scrollbaren Tabelle darstellen (begrenzte Elementhöhe).
MAX_RESULT_SIZE = 100_000_000
ROW_SIZE = 250

# Allowlist: SQLite fragt für jede Teiloperation einer Anweisung nach. Eine
# SELECT-Abfrage braucht nur diese Aktionen, alles andere wird verweigert.
_ALLOW = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}

# Eingebaute pragma_…()-Tabellenfunktionen, die in einem SELECT nur etwas
# nachschlagen, z. B. SELECT * FROM pragma_table_info('videos').
_INFO_PRAGMAS = {"table_info", "table_xinfo", "index_list", "index_info", "index_xinfo", "foreign_key_list"}

_ALLOWED_START = {"SELECT", "WITH"}
# Schlüsselwörter, die nur in ändernden Anweisungen vorkommen. REPLACE fehlt
# absichtlich, weil replace() auch eine Textfunktion ist; REPLACE INTO scheitert
# an der Prüfung des ersten Worts.
_FORBIDDEN = {
    "DROP", "UPDATE", "DELETE", "INSERT", "UPSERT", "ALTER", "CREATE", "ATTACH", "DETACH",
    "VACUUM", "REINDEX", "ANALYZE", "PRAGMA", "BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT", "RELEASE",
}


def _authorizer(action, arg1, arg2, dbname, source):
    if action in _ALLOW:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and arg2 is not None and (arg1 or "").lower() in _INFO_PRAGMAS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _words(query: str) -> list[str]:
    """Wörter der Abfrage in Großbuchstaben, ohne Zeichenketten, Bezeichner in
    Anführungszeichen und Kommentare. Ein Semikolon wird als ";" geliefert."""
    words: list[str] = []
    i, n = 0, len(query)
    while i < n:
        c = query[i]
        if c in "'\"`":
            # Zeichenkette oder Bezeichner; verdoppeltes Zeichen ist ein Escape
            j = i + 1
            while j < n:
                if query[j] == c:
                    if j + 1 < n and query[j + 1] == c:
                        j += 2
                        continue
                    break
                j += 1
            if j >= n:
                raise AppError(400, "sql_errors.error", {"detail": i18n.t("sql_errors.string_open")})
            i = j + 1
        elif c == "[":
            j = query.find("]", i + 1)
            if j < 0:
                raise AppError(400, "sql_errors.error", {"detail": i18n.t("sql_errors.identifier_open")})
            i = j + 1
        elif query.startswith("--", i):
            j = query.find("\n", i)
            i = n if j < 0 else j + 1
        elif query.startswith("/*", i):
            j = query.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c == ";":
            words.append(";")
            i += 1
        elif c.isalpha() or c == "_":
            j = i + 1
            while j < n and (query[j].isalnum() or query[j] in "_$"):
                j += 1
            words.append(query[i:j].upper())
            i = j
        else:
            i += 1
    return words


def check_query(query: str) -> str:
    """Prüft die Abfrage vor der Ausführung und gibt sie bereinigt zurück."""
    query = (query or "").strip()
    if not query:
        raise AppError(400, "sql_errors.empty")
    words = _words(query)
    while words and words[-1] == ";":  # abschließende Semikolons sind harmlos
        words.pop()
    if not words:
        raise AppError(400, "sql_errors.empty")
    if ";" in words:
        raise AppError(400, "sql_errors.error", {"detail": i18n.t("sql_errors.one_query")})
    bad = next((w for w in words if w in _FORBIDDEN), None)
    if bad:
        raise AppError(400, "sql_errors.error", {"detail": i18n.t("sql_errors.forbidden", keyword=bad)})
    if words[0] not in _ALLOWED_START:
        raise AppError(400, "sql_errors.error", {"detail": i18n.t("sql_errors.read_only")})
    return query


def _sql_error(exc: Exception) -> AppError:
    msg = str(exc)
    if "not authorized" in msg or "authorization denied" in msg or "readonly" in msg:
        msg = i18n.t("sql_errors.read_only")
    elif "one statement" in msg:
        msg = i18n.t("sql_errors.one_query")
    return AppError(400, "sql_errors.error", {"detail": msg})


# Gleichnamige temporäre Views verdecken die Tabellen. COALESCE behält Videos ohne Ordner (entfernter
# Ordner) und verhindert, dass „SELECT * FROM videos“ über den Ordner-Index läuft und nach Ordnern sortiert ist.
_VISIBLE = """
CREATE TEMP VIEW folders AS SELECT * FROM main.folders WHERE enabled = 1;
CREATE TEMP VIEW videos AS SELECT * FROM main.videos
    WHERE COALESCE(folder_id, -1) NOT IN (SELECT id FROM main.folders WHERE enabled = 0);
CREATE TEMP VIEW video_tags AS SELECT * FROM main.video_tags
    WHERE video_id NOT IN (SELECT v.id FROM main.videos v JOIN main.folders f ON f.id = v.folder_id
                           WHERE f.enabled = 0);
"""


def _hide_disabled(conn: sqlite3.Connection) -> None:
    """Blendet nicht aktive Videoordner samt Videos für diese Verbindung aus. Die Datenbank bleibt unberührt,
    temporäre Views gibt es nur in der Verbindung. Wer sie doch braucht, schreibt main.videos."""
    conn.executescript(_VISIBLE)
    # Views der Datenbank (v_onlytag) lesen immer die Tabellen in main, deshalb hier ebenfalls neu anlegen
    for (sql,) in conn.execute("SELECT sql FROM main.sqlite_master WHERE type = 'view'").fetchall():
        conn.execute(re.sub(r"^CREATE\s+VIEW", "CREATE TEMP VIEW", sql, flags=re.IGNORECASE))


def _open(db_path: Path) -> tuple[sqlite3.Connection, Callable[[], bool]]:
    """Nur-Lese-Verbindung mit Authorizer und Zeitlimit.
    Gibt die Verbindung und eine Funktion „Zeitlimit überschritten?“ zurück."""
    conn = db.connect(db_path, readonly=True)
    conn.row_factory = None
    _hide_disabled(conn)
    conn.set_authorizer(_authorizer)
    deadline = time.monotonic() + TIMEOUT_S
    state = {"timed_out": False}

    def progress() -> int:
        if time.monotonic() > deadline:
            state["timed_out"] = True
            return 1
        return 0

    conn.set_progress_handler(progress, 10_000)
    return conn, lambda: state["timed_out"]


def _cell(value):
    if isinstance(value, bytes):
        return i18n.t("sql_errors.bytes", size=len(value))
    if isinstance(value, str) and len(value) > MAX_CELL:
        return value[:MAX_CELL] + "…"
    return value


def _fetch(cur: sqlite3.Cursor, convert: Callable[[tuple], list]) -> list[list]:
    """Alle Zeilen, jeweils mit ``convert`` umgewandelt. Zu große Ergebnisse sind ein Fehler, damit
    nie unbemerkt Zeilen fehlen."""
    rows, size = [], 0
    for raw in cur:
        row = convert(raw)
        size += ROW_SIZE + sum(len(v) for v in row if isinstance(v, str))
        if size > MAX_RESULT_SIZE:
            raise AppError(413, "sql_errors.too_large")
        rows.append(row)
    return rows


def _video_column(conn: sqlite3.Connection, query: str, columns: list[str]) -> int | None:
    """Nummer der Spalte „id“ (oder „video_id“ aus video_tags), deren Werte sicher Video-IDs sind, sonst None.

    „SELECT id FROM tags“ hat auch eine Spalte „id“, die Tag-IDs würden aber fremde Videos treffen. Die Herkunft einer Spalte verrät
    SQLite mit full_column_names („videos.id“). Dafür läuft die Abfrage in einer leeren Kopie des Schemas
    im Speicher, das kostet auch bei großen Datenbanken fast nichts. Im Zweifel None.
    """
    if not any(c.lower() in ("id", "video_id") for c in columns):
        return None
    reads: set[tuple[str, str]] = set()

    def authorizer(action, arg1, arg2, dbname, source):
        if action == sqlite3.SQLITE_READ:
            reads.add(((arg1 or "").lower(), (arg2 or "").lower()))
        return _authorizer(action, arg1, arg2, dbname, source)

    probe = sqlite3.connect(":memory:")
    try:
        for (sql,) in conn.execute(
            "SELECT sql FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY type"
        ).fetchall():
            probe.execute(sql)
        sources = {name: {c[1].lower() for c in probe.execute(f"PRAGMA table_info({name})")}
                   for name in ("videos", "v_onlytag")}
        probe.execute("PRAGMA short_column_names = OFF")
        probe.execute("PRAGMA full_column_names = ON")
        probe.set_authorizer(authorizer)
        probe.set_progress_handler(lambda: 1, 1_000_000)  # Abfragen ohne Tabelle rechnen auch hier
        names = [d[0].lower() for d in probe.execute(query).description]
    except (sqlite3.Error, sqlite3.Warning):
        return None
    finally:
        probe.close()
    # UNION & Co. benennen die Spalten nach dem ersten SELECT, die anderen können fremde IDs liefern
    if {"UNION", "INTERSECT", "EXCEPT"} & set(_words(query)) and any(
            table != "videos" and column in ("id", "tag_id", "folder_id") for table, column in reads):
        return None
    for i, name in enumerate(names):
        prefix, _, column = name.rpartition(".")
        if (prefix, column) == ("video_tags", "video_id") and ("video_tags", "video_id") in reads:
            return i
        # Ohne videos.id heißt nur etwas anderes „videos“ (WITH videos AS …, FROM tags videos)
        if column != "id" or ("videos", "id") not in reads:
            continue
        # „SELECT v.*“ nennt den Alias statt der Tabelle: an den vollständigen Spalten erkennen
        found = {n[len(prefix) + 1:] for n in names if n.startswith(prefix + ".")}
        if prefix in sources or (prefix and any(cols <= found for cols in sources.values())):
            return i
    return None


def _lookup(conn: sqlite3.Connection, key: str, value: str, keys: set) -> dict:
    """Spalte ``value`` aus videos zu den Werten der Spalte ``key`` (feste Namen, keine Eingaben)."""
    found, wanted = {}, list(keys)
    for start in range(0, len(wanted), 500):
        chunk = wanted[start:start + 500]
        found.update(conn.execute(
            f"SELECT {key}, {value} FROM main.videos WHERE {key} IN ({','.join('?' * len(chunk))})", chunk))
    return found


def _row_videos(conn: sqlite3.Connection, query: str, columns: list[str], rows: list[list]) -> list[int | None] | None:
    """Video-ID zu jeder Ergebniszeile (None = kein Video) zum Ankreuzen und Taggen in der Oberfläche.
    None statt Liste, wenn das Ergebnis keine Videos enthält oder sie sich nicht sicher zuordnen lassen."""
    column = _video_column(conn, query, columns)
    if column is not None:
        return [r[column] if isinstance(r[column], int) else None for r in rows]
    names = [c.lower() for c in columns]
    try:
        # Der Pfad ist in videos eindeutig
        for i in (i for i, n in enumerate(names) if n == "path"):
            ids = _lookup(conn, "path", "id", {r[i] for r in rows if isinstance(r[i], str)})
            if ids:
                return [ids.get(r[i]) for r in rows]
        # IDs unklarer Herkunft (v.id AS id, WITH …) nur, wenn in jeder Zeile der Dateiname dazu passt
        if "filename" in names:
            name = names.index("filename")
            for i in (i for i, n in enumerate(names) if n in ("id", "video_id")):
                files = _lookup(conn, "id", "filename", {r[i] for r in rows if isinstance(r[i], int)})
                if files and all(r[i] is None or (r[i] in files and files[r[i]] == r[name]) for r in rows):
                    return [r[i] for r in rows]
    except sqlite3.Error:  # z. B. Zeitlimit: Ergebnis trotzdem anzeigen, nur ohne Ankreuzen
        pass
    return None


def run_query(db_path: Path, query: str) -> dict:
    query = check_query(query)
    conn, timed_out = _open(db_path)
    try:
        started = time.monotonic()
        try:
            cur = conn.execute(query)
            rows = _fetch(cur, lambda r: [_cell(v) for v in r])
        except (sqlite3.Error, sqlite3.Warning) as exc:
            if timed_out():
                raise AppError(408, "sql_errors.timeout", {"seconds": int(TIMEOUT_S)}) from exc
            raise _sql_error(exc) from exc
        columns = [d[0] for d in cur.description] if cur.description else []
        return {
            "columns": columns,
            "video_ids": _row_videos(conn, query, columns, rows),
            "rows": rows,
            "row_count": len(rows),
            "elapsed_ms": round((time.monotonic() - started) * 1000, 1),
        }
    finally:
        conn.close()


def schema(conn: sqlite3.Connection) -> list[dict]:
    tables = []
    for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ):
        cols = [
            {"name": c["name"], "type": c["type"], "pk": bool(c["pk"])}
            for c in conn.execute(f'PRAGMA table_info("{row["name"]}")')
        ]
        tables.append({"name": row["name"], "columns": cols})
    return tables


def video_ids(db_path: Path, query: str) -> list[int]:
    """IDs aus der Spalte „id“ einer Abfrage, für den Export wie Suchergebnisse."""
    query = check_query(query)
    conn, timed_out = _open(db_path)
    try:
        try:
            cur = conn.execute(query)
            columns = [d[0].lower() for d in cur.description] if cur.description else []
            if "id" not in columns:
                raise AppError(400, "sql_errors.id_column")
            idx = columns.index("id")
            return [i for (i,) in _fetch(cur, lambda r: [r[idx]]) if isinstance(i, int)]
        except (sqlite3.Error, sqlite3.Warning) as exc:
            if timed_out():
                raise AppError(408, "sql_errors.timeout", {"seconds": int(TIMEOUT_S)}) from exc
            raise _sql_error(exc) from exc
    finally:
        conn.close()


# ----- Gespeicherte Abfragen --------------------------------------------------
MAX_NAME = 100


def _check_runnable(db_path: Path, query: str) -> str:
    """Speicherbar ist nur, was die Konsole auch ausführen würde. EXPLAIN übersetzt die Abfrage mit
    denselben Schutzstufen (Tabellen, Spalten, Syntax), ohne sie noch einmal ganz laufen zu lassen."""
    query = check_query(query)
    conn, _ = _open(db_path)
    try:
        conn.execute("EXPLAIN " + query).fetchall()
    except (sqlite3.Error, sqlite3.Warning) as exc:
        raise _sql_error(exc) from exc
    finally:
        conn.close()
    return query


def list_saved(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT id, name, query, created_at, updated_at FROM saved_queries").fetchall()
    return sorted((dict(r) for r in rows), key=lambda r: r["name"].casefold())


def save_query(conn: sqlite3.Connection, db_path: Path, name: str, query: str, overwrite: bool = False) -> dict:
    """Speichert eine Abfrage unter einem Namen. Ein vorhandener Name (ohne Rücksicht auf
    Groß-/Kleinschreibung, auch bei Umlauten) wird nur mit ``overwrite`` ersetzt."""
    name = (name or "").strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise AppError(400, "sql_errors.name_length", {"max": MAX_NAME})
    query = _check_runnable(db_path, query)
    now = db.now_iso()
    with conn:
        conn.execute("BEGIN IMMEDIATE")  # Namensprüfung und Schreiben gehören zusammen
        existing = next((r for r in list_saved(conn) if r["name"].casefold() == name.casefold()), None)
        if existing and not overwrite:
            raise AppError(409, "sql_errors.name_exists", {"name": existing["name"]})
        if existing:
            query_id = existing["id"]
            conn.execute("UPDATE saved_queries SET name = ?, query = ?, updated_at = ? WHERE id = ?",
                         (name, query, now, query_id))
        else:
            query_id = conn.execute(
                "INSERT INTO saved_queries(name, query, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (name, query, now, now)).lastrowid
    return dict(conn.execute("SELECT * FROM saved_queries WHERE id = ?", (query_id,)).fetchone())


def delete_saved(conn: sqlite3.Connection, query_id: int) -> dict:
    with conn:
        if not conn.execute("DELETE FROM saved_queries WHERE id = ?", (query_id,)).rowcount:
            raise AppError(404, "sql_errors.saved_not_found")
    return {"ok": True}
