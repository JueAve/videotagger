"""SQL-Konsole (Spezifikation 7.3).

Freie Abfragen laufen über eine eigene SQLite-Verbindung im Nur-Lese-Modus
(mode=ro). Schreibende Befehle sind damit technisch ausgeschlossen. Zusätzlich
verweigert ein Authorizer ATTACH/DETACH und alle schreibenden Operationen.
Höchstens 1.000 Ergebniszeilen, Abbruch nach 10 Sekunden.
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from . import database as db
from .errors import AppError

MAX_ROWS = 1000
TIMEOUT_S = 10.0
MAX_CELL = 2000

_DENY = {
    sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH,
    sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE,
    sqlite3.SQLITE_CREATE_TABLE, sqlite3.SQLITE_CREATE_INDEX, sqlite3.SQLITE_CREATE_VIEW,
    sqlite3.SQLITE_CREATE_TRIGGER, sqlite3.SQLITE_CREATE_TEMP_TABLE, sqlite3.SQLITE_CREATE_TEMP_VIEW,
    sqlite3.SQLITE_CREATE_TEMP_INDEX, sqlite3.SQLITE_CREATE_TEMP_TRIGGER,
    sqlite3.SQLITE_DROP_TABLE, sqlite3.SQLITE_DROP_INDEX, sqlite3.SQLITE_DROP_VIEW,
    sqlite3.SQLITE_DROP_TRIGGER, sqlite3.SQLITE_DROP_TEMP_TABLE, sqlite3.SQLITE_DROP_TEMP_VIEW,
    sqlite3.SQLITE_DROP_TEMP_INDEX, sqlite3.SQLITE_DROP_TEMP_TRIGGER,
    sqlite3.SQLITE_ALTER_TABLE, sqlite3.SQLITE_REINDEX, sqlite3.SQLITE_ANALYZE,
    sqlite3.SQLITE_CREATE_VTABLE, sqlite3.SQLITE_DROP_VTABLE, sqlite3.SQLITE_TRANSACTION,
    sqlite3.SQLITE_SAVEPOINT,
}


_INFO_PRAGMAS = {"table_info", "table_xinfo", "index_list", "index_info", "index_xinfo", "foreign_key_list"}


def _authorizer(action, arg1, arg2, dbname, source):
    if action in _DENY:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA:
        # Nur Abfragen erlauben, keine PRAGMAs, die Einstellungen ändern
        if (arg1 or "").lower() in _INFO_PRAGMAS or arg2 is None:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _cell(value):
    if isinstance(value, bytes):
        return f"<{len(value)} Bytes>"
    if isinstance(value, str) and len(value) > MAX_CELL:
        return value[:MAX_CELL] + "…"
    return value


def run_query(db_path: Path, query: str) -> dict:
    query = (query or "").strip()
    if not query:
        raise AppError(400, "Bitte eine Abfrage eingeben.")
    conn = db.connect(db_path, readonly=True)
    conn.row_factory = None
    try:
        conn.set_authorizer(_authorizer)
        deadline = time.monotonic() + TIMEOUT_S
        timed_out = False

        def progress() -> int:
            nonlocal timed_out
            if time.monotonic() > deadline:
                timed_out = True
                return 1
            return 0

        conn.set_progress_handler(progress, 10_000)
        started = time.monotonic()
        try:
            cur = conn.execute(query)
            rows = cur.fetchmany(MAX_ROWS + 1)
        except sqlite3.OperationalError as exc:
            if timed_out:
                raise AppError(408, f"Abfrage nach {int(TIMEOUT_S)} Sekunden abgebrochen.") from exc
            msg = str(exc)
            if "not authorized" in msg or "readonly" in msg:
                msg = "Die SQL-Konsole erlaubt nur lesende Abfragen (SELECT)."
            raise AppError(400, f"SQL-Fehler: {msg}") from exc
        except (sqlite3.DatabaseError, sqlite3.Warning, sqlite3.ProgrammingError) as exc:
            msg = str(exc)
            if "not authorized" in msg or "readonly" in msg:
                msg = "Die SQL-Konsole erlaubt nur lesende Abfragen (SELECT)."
            elif "one statement" in msg:
                msg = "Bitte nur eine Abfrage auf einmal ausführen."
            raise AppError(400, f"SQL-Fehler: {msg}") from exc
        columns = [d[0] for d in cur.description] if cur.description else []
        truncated = len(rows) > MAX_ROWS
        rows = rows[:MAX_ROWS]
        return {
            "columns": columns,
            "rows": [[_cell(v) for v in r] for r in rows],
            "row_count": len(rows),
            "truncated": truncated,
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


EXPORT_MAX_ROWS = 100_000


def video_ids(db_path: Path, query: str) -> list[int]:
    """IDs aus der Spalte „id“ einer Abfrage, für den Export wie Suchergebnisse."""
    query = (query or "").strip()
    if not query:
        raise AppError(400, "Bitte eine Abfrage eingeben.")
    conn = db.connect(db_path, readonly=True)
    conn.row_factory = None
    try:
        conn.set_authorizer(_authorizer)
        deadline = time.monotonic() + TIMEOUT_S
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
        try:
            cur = conn.execute(query)
            columns = [d[0].lower() for d in cur.description] if cur.description else []
            if "id" not in columns:
                raise AppError(400, "Für den Export braucht das Ergebnis eine Spalte „id“ aus der Tabelle videos.")
            idx = columns.index("id")
            return [r[idx] for r in cur.fetchmany(EXPORT_MAX_ROWS) if isinstance(r[idx], int)]
        except sqlite3.Error as exc:
            raise AppError(400, f"SQL-Fehler: {exc}") from exc
    finally:
        conn.close()
