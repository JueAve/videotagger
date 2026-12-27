import sqlite3

from videotagger import database as db, search, tagging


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


def _insert_video(conn, path: str, status: str = "ok") -> int:
    return conn.execute(
        "INSERT INTO videos(folder_id, path, filename, size_bytes, status, imported_at) VALUES (1, ?, ?, 1, ?, 'x')",
        (path, path.rsplit("/", 1)[-1], status),
    ).lastrowid


def test_migration_from_version_2_keeps_data(tmp_path):
    path = tmp_path / "videos.db"
    conn = db.connect(path)
    for idx in range(2):
        conn.executescript(db.MIGRATIONS[idx])
    conn.execute("PRAGMA user_version = 2")
    conn.execute("INSERT INTO folders(id, path, added_at) VALUES (1, '/v', 'x')")
    # Unter Linux dürfen sich Pfade allein in der Groß-/Kleinschreibung unterscheiden
    _insert_video(conn, "/v/film.mp4")
    _insert_video(conn, "/v/Film.mp4")
    conn.commit()
    conn.close()

    db.init_db(path)
    conn = db.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0] == 2
    conn.close()


def test_migration_separates_creation_and_change_date(tmp_path):
    """Version 6 trug ersatzweise das Änderungsdatum als Erstelldatum ein, Version 7 trennt beide."""
    path = tmp_path / "videos.db"
    conn = db.connect(path)
    for idx in range(5):
        conn.executescript(db.MIGRATIONS[idx])
    conn.execute("PRAGMA user_version = 5")
    conn.execute("INSERT INTO folders(id, path, added_at) VALUES (1, '/v', 'x')")
    for name, created, mtime in (("echt", "2020", "2021"), ("tresor", None, "2022"), ("neu", None, None)):
        vid = _insert_video(conn, f"/v/{name}")
        conn.execute("UPDATE videos SET file_created_at = ?, mtime = ? WHERE id = ?", (created, mtime, vid))
    conn.commit()
    conn.executescript(db.MIGRATIONS[5])
    conn.execute("PRAGMA user_version = 6")
    assert conn.execute("SELECT file_created_at FROM videos WHERE filename = 'tresor'").fetchone()[0] == "2022"
    conn.close()

    db.init_db(path)
    conn = db.connect(path)
    rows = {r[0]: tuple(r)[1:] for r in conn.execute("SELECT filename, file_created_at, file_last_change_at FROM videos")}
    assert rows == {"echt": ("2020", "2021"), "tresor": (None, "2022"), "neu": (None, None)}
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(videos)")}
    assert not columns & {"mtime", "file_created_source"}
    conn.close()


def test_sorting_uses_index(tmp_path):
    path = tmp_path / "videos.db"
    db.init_db(path)
    conn = db.connect(path)
    for sort, index in (("path", "idx_videos_path_nocase"), ("name", "idx_videos_filename_nocase")):
        order = search.order_by(search.SearchParams(sort=sort))
        plan = " ".join(r["detail"] for r in conn.execute(
            f"EXPLAIN QUERY PLAN SELECT v.id {search.FROM} "
            f"WHERE f.enabled = 1 AND v.status != 'missing' ORDER BY {order} LIMIT 50"))
        assert index in plan and "TEMP B-TREE" not in plan, plan
    conn.close()


def test_tag_counts_ignore_missing_videos(tmp_path):
    path = tmp_path / "videos.db"
    db.init_db(path)
    conn = db.connect(path)
    conn.execute("INSERT INTO folders(id, path, added_at) VALUES (1, '/v', 'x')")
    videos = [_insert_video(conn, f"/v/{i}.mp4", s) for i, s in enumerate(["ok", "error", "missing"])]
    ids = {n: tagging.create_tag(conn, n)["id"] for n in ("alle", "Fehlt", "leer")}
    for v in videos:
        tagging.set_video_tags(conn, v, [ids["alle"]])
    tagging.set_video_tags(conn, videos[2], [ids["alle"], ids["Fehlt"]])
    assert [(t["name"], t["videos"]) for t in tagging.list_tags(conn)] == [("alle", 2), ("Fehlt", 0), ("leer", 0)]
    conn.close()
