"""SQLite-Datenbank: Verbindungen, Schema und Migrationen (Spezifikation 9).

Die Schemaversion steht in PRAGMA user_version. Beim Öffnen werden fehlende
Migrationen der Reihe nach ausgeführt.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_SETTINGS: dict[str, Any] = {
    "extensions": [".mkv", ".mp4", ".m4v", ".webm", ".avi", ".mov", ".wmv", ".ts", ".mpg", ".mpeg"],
    "page_size": 50,
    "default_sort": "path",
    "scan_on_start": False,
    # Schnitteditor: Original als „<Name>.bak“ behalten statt in den Papierkorb
    "cut_backup": False,
    # Schnitteditor ohne Sicherheitskopie: Original in den Papierkorb (False: endgültig löschen)
    "cut_trash": True,
    # Hell/Dunkel: "auto" folgt der Systemeinstellung
    "theme": "auto",
    # Sprache der Oberfläche: "auto" folgt dem Browser, sonst Name der Datei in locales/ ohne .json
    "language": "auto",
    # Schnellfilter im Dashboard: Haken an = mit Tag bzw. Bewertung, aus = ohne
    "dashboard_filter": {"tagged": False, "rated": False},
}

MIGRATIONS: list[str] = [
    # Version 1: Grundschema
    """
    CREATE TABLE folders (
        id        INTEGER PRIMARY KEY,
        path      TEXT NOT NULL UNIQUE,
        enabled   INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
        added_at  TEXT NOT NULL
    );

    CREATE TABLE videos (
        id           INTEGER PRIMARY KEY,
        folder_id    INTEGER REFERENCES folders(id) ON DELETE CASCADE,
        path         TEXT NOT NULL UNIQUE,
        filename     TEXT NOT NULL,
        size_bytes   INTEGER NOT NULL,
        mtime        TEXT,
        fingerprint  TEXT,
        duration_s   REAL,
        width        INTEGER,
        height       INTEGER,
        container    TEXT,
        video_codec  TEXT,
        audio_codec  TEXT,
        status       TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok', 'missing', 'error')),
        imported_at  TEXT NOT NULL,
        last_seen_at TEXT
    );
    CREATE INDEX idx_videos_filename    ON videos(filename);
    CREATE INDEX idx_videos_fingerprint ON videos(fingerprint);
    CREATE INDEX idx_videos_folder      ON videos(folder_id, status);

    CREATE TABLE tags (
        id          INTEGER PRIMARY KEY,
        name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
        description TEXT,
        created_at  TEXT NOT NULL
    );

    CREATE TABLE video_tags (
        video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
        tag_id   INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
        added_at TEXT NOT NULL,
        PRIMARY KEY (video_id, tag_id)
    );
    CREATE INDEX idx_video_tags_tag ON video_tags(tag_id);

    CREATE TABLE settings (
        key   TEXT PRIMARY KEY,
        value TEXT
    );
    """,
    # Version 2: Bewertung 1 bis 5 Sterne (NULL = nicht bewertet)
    """
    ALTER TABLE videos ADD COLUMN rating INTEGER CHECK (rating BETWEEN 1 AND 5);
    CREATE INDEX idx_videos_rating ON videos(rating);
    """,
    # Version 3: Indizes für die Sortierung nach Pfad und Dateiname (Suche, Vor/Zurück im Player)
    """
    CREATE INDEX idx_videos_path_nocase     ON videos(path COLLATE NOCASE);
    CREATE INDEX idx_videos_filename_nocase ON videos(filename COLLATE NOCASE);
    """,
    # Version 4: Erstelldatum der Datei (NULL = noch nicht erfasst oder vom Dateisystem nicht geliefert)
    """
    ALTER TABLE videos ADD COLUMN file_created_at TEXT;
    """,
    # Version 5: gespeicherte Abfragen der SQL-Konsole
    """
    CREATE TABLE saved_queries (
        id         INTEGER PRIMARY KEY,
        name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
        query      TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    # Version 6: Herkunft des Erstelldatums. 'file' = vom Dateisystem, 'mtime' = Ersatz: Änderungsdatum,
    # weil das Laufwerk kein Erstelldatum liefert (z. B. Cryptomator unter Linux)
    """
    ALTER TABLE videos ADD COLUMN file_created_source TEXT CHECK (file_created_source IN ('file', 'mtime'));
    UPDATE videos SET file_created_source = 'file' WHERE file_created_at IS NOT NULL;
    UPDATE videos SET file_created_at = mtime, file_created_source = 'mtime'
    WHERE file_created_at IS NULL AND mtime IS NOT NULL;
    """,
    # Version 7: zwei getrennte Spalten statt Ersatzdatum. file_created_at enthält nur noch das echte
    # Erstelldatum (sonst NULL), file_last_change_at (bisher mtime) immer die letzte Änderung der Datei.
    """
    UPDATE videos SET file_created_at = NULL WHERE file_created_source = 'mtime';
    ALTER TABLE videos DROP COLUMN file_created_source;
    ALTER TABLE videos RENAME COLUMN mtime TO file_last_change_at;
    """,
    # Version 8: View für die SQL-Konsole: Videos mit genau einem Tag. tags.name direkt durchreichen (kein
    # MAX() o. Ä.), damit der Vergleich mit tag wie bei tags.name Groß-/Kleinschreibung ignoriert.
    """
    CREATE VIEW v_onlytag AS
    SELECT v.id, v.filename, t.name AS tag, v.rating, v.status, v.path
    FROM tags t
    JOIN video_tags vt ON vt.tag_id = t.id
    JOIN videos v ON v.id = vt.video_id
    WHERE NOT EXISTS (
        SELECT 1 FROM video_tags other WHERE other.video_id = vt.video_id AND other.tag_id <> vt.tag_id
    );
    """,
]

SCHEMA_VERSION = len(MIGRATIONS)


def now_iso() -> str:
    """Zeitstempel als ISO-8601 in UTC."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ts_to_iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).replace(microsecond=0).isoformat()


def connect(db_path: Path | str, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=10)
    else:
        conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if not readonly:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def init_db(db_path: Path | str) -> None:
    """Legt die Datenbank an bzw. führt fehlende Migrationen aus."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        migrate(conn)
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (key, json.dumps(value))
            )
        conn.commit()
    finally:
        conn.close()


def migrate(conn: sqlite3.Connection) -> int:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for idx in range(version, SCHEMA_VERSION):
        with conn:
            conn.executescript("BEGIN;" + MIGRATIONS[idx] + f"; PRAGMA user_version = {idx + 1};")
    return conn.execute("PRAGMA user_version").fetchone()[0]


def get_setting(conn: sqlite3.Connection, key: str) -> Any:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return DEFAULT_SETTINGS.get(key)
    return json.loads(row["value"])


def set_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value)),
    )
