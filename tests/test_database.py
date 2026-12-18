import sqlite3

from videotagger import database as db


def test_migrations_and_pragmas(tmp_path):
    path = tmp_path / "x" / "videos.db"
    db.init_db(path)
    db.init_db(path)  # zweiter Start ist idempotent
    conn = db.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"folders", "videos", "tags", "video_tags", "settings"} <= tables
    assert db.get_setting(conn, "page_size") == 50


def test_readonly_connection(tmp_path):
    path = tmp_path / "videos.db"
    db.init_db(path)
    ro = db.connect(path, readonly=True)
    try:
        ro.execute("DELETE FROM tags")
        raise AssertionError("Schreiben darf nicht möglich sein")
    except sqlite3.OperationalError:
        pass
