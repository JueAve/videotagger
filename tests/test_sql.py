import json
import re
from pathlib import Path

import pytest

from videotagger import database as db
from videotagger.errors import AppError
import sqlite3

from videotagger import sqlconsole
from videotagger.sqlconsole import export_query, run_query, schema


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "videos.db"
    db.init_db(p)
    c = db.connect(p)
    c.execute("INSERT INTO tags(name, created_at) VALUES ('A', 'x')")
    c.commit()
    c.close()
    return p


def test_select(path):
    r = run_query(path, "SELECT id, name FROM tags")
    assert r["columns"] == ["id", "name"] and r["rows"] == [[1, "A"]] and r["row_count"] == 1


@pytest.mark.parametrize("query", [
    "DELETE FROM tags",
    "UPDATE tags SET name = 'B'",
    "INSERT INTO tags(name, created_at) VALUES ('B', 'x')",
    "DROP TABLE tags",
    "CREATE TABLE x(a)",
    "ATTACH DATABASE '/tmp/x.db' AS x",
    "PRAGMA user_version = 99",
    "PRAGMA journal_mode = DELETE",
    "WITH t AS (SELECT 1) DELETE FROM tags",
    "REPLACE INTO tags(name, created_at) VALUES ('B', 'x')",
    "INSERT OR REPLACE INTO tags(id, name, created_at) VALUES (1, 'B', 'x')",
    "VACUUM INTO '/tmp/kopie.db'",
    "VACUUM",
    "ALTER TABLE tags RENAME TO t2",
    "BEGIN",
    "PRAGMA table_info(tags)",
    "PRAGMA wal_checkpoint",
    "EXPLAIN SELECT 1",
    "VALUES (1)",
    "  -- Kommentar\n  DROP TABLE tags",
    "/* SELECT */ DELETE FROM tags",
    "drop table tags",
    "DrOp TaBlE tags",
    "SELECT * FROM tags WHERE name = '' OR 1=1; DROP TABLE tags --'",
    "SELECT load_extension('x')",
])
def test_writes_rejected(path, query):
    with pytest.raises(AppError) as e:
        run_query(path, query)
    assert e.value.status == 400
    assert "nur SELECT" in e.value.message or "eine Abfrage" in e.value.message, e.value.message
    c = db.connect(path)
    assert c.execute("SELECT COUNT(*) FROM tags").fetchone()[0] == 1
    assert c.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    c.close()


def test_multiple_statements_rejected(path):
    with pytest.raises(AppError) as e:
        run_query(path, "SELECT 1; DELETE FROM tags")
    assert "eine Abfrage" in e.value.message


def _numbers(count):
    return f"WITH RECURSIVE n(id) AS (SELECT 1 UNION ALL SELECT id+1 FROM n LIMIT {count}) SELECT id FROM n"


def test_no_row_limit(client):
    r = client.post("/api/sql", json={"query": _numbers(25_000)}).json()
    assert r["row_count"] == 25_000 and r["rows"] == [[i] for i in range(1, 25_001)]


def test_export_has_no_row_limit(path):
    assert len(export_query(path, _numbers(120_000))[2]) == 120_000


@pytest.mark.parametrize("run", [run_query, export_query])
def test_huge_result_is_an_error_not_cut_off(path, monkeypatch, run):
    monkeypatch.setattr(sqlconsole, "MAX_RESULT_SIZE", 100 * sqlconsole.ROW_SIZE)
    run(path, _numbers(100))
    with pytest.raises(AppError) as e:
        run(path, _numbers(101))
    assert e.value.status == 413 and e.value.key == "sql_errors.too_large"


def test_timeout(path, monkeypatch):
    import videotagger.sqlconsole as sc
    monkeypatch.setattr(sc, "TIMEOUT_S", 0.2)
    with pytest.raises(AppError) as e:
        run_query(path, "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) SELECT count(*) FROM n")
    assert e.value.status == 408


@pytest.mark.parametrize("query", ["DELETE FROM tags", "SELECT 1; DELETE FROM tags", "PRAGMA user_version = 1"])
def test_export_rejects_writes(path, query):
    with pytest.raises(AppError):
        export_query(path, query)
    c = db.connect(path)
    assert c.execute("SELECT COUNT(*) FROM tags").fetchone()[0] == 1
    c.close()


@pytest.mark.parametrize("query", [
    "SELECT 'DROP TABLE tags; DELETE FROM tags' AS text",
    'SELECT name AS "update", name AS [delete] FROM tags',
    "SELECT id FROM tags -- danach DELETE FROM tags",
    "SELECT id /* DROP */ FROM tags;",
    "WITH t AS (SELECT id FROM tags) SELECT * FROM t",
    "SELECT replace(name, 'A', 'B') FROM tags",
    "select v.id, t.name from videos v left join video_tags vt on vt.video_id = v.id left join tags t on t.id = vt.tag_id",
    "SELECT * FROM pragma_table_info('tags')",
])
def test_selects_allowed(path, query):
    run_query(path, query)


def test_authorizer_blocks_writes_without_precheck(path):
    """Auch wenn die Textprüfung umgangen würde, verweigert SQLite selbst."""
    c = db.connect(path)
    c.set_authorizer(sqlconsole._authorizer)
    for q in ["DELETE FROM tags", "UPDATE tags SET name = 'B'", "DROP TABLE tags",
              "INSERT INTO tags(name, created_at) VALUES ('B', 'x')", "PRAGMA user_version = 99"]:
        with pytest.raises(sqlite3.DatabaseError):
            c.execute(q)
    c.set_authorizer(None)
    assert c.execute("SELECT COUNT(*) FROM tags").fetchone()[0] == 1
    c.close()


@pytest.mark.parametrize("query, column", [
    ("SELECT id FROM videos", 0),
    ("SELECT * FROM videos", 0),
    ("SELECT filename, v.ID FROM videos v", 1),
    ("SELECT t.id, v.id FROM videos v JOIN video_tags vt ON vt.video_id = v.id JOIN tags t ON t.id = vt.tag_id", 1),
    ("SELECT t.name, v.* FROM tags t JOIN video_tags vt ON vt.tag_id = t.id JOIN videos v ON v.id = vt.video_id", 1),
    ("SELECT * FROM v_onlytag WHERE tag = 'ABC'", 0),
    ("WITH x AS (SELECT * FROM videos) SELECT * FROM x", 0),
    ("SELECT id FROM videos WHERE rating = 1 UNION SELECT id FROM videos WHERE rating = 5", 0),
    # Spalte „id“, aber keine oder nicht sicher Video-IDs
    ("SELECT id, name FROM tags", None),
    ("SELECT * FROM tags videos", None),
    ("SELECT t.id, v.filename FROM videos v JOIN video_tags vt ON vt.video_id = v.id JOIN tags t ON t.id = vt.tag_id", None),
    ("SELECT vt.tag_id AS id FROM videos v JOIN video_tags vt ON vt.video_id = v.id", None),
    ("WITH videos AS (SELECT id FROM tags) SELECT id FROM videos", None),
    ("SELECT id FROM videos UNION SELECT id FROM tags", None),
    ("SELECT id FROM (SELECT t.id FROM tags t)", None),
    ("SELECT 1 AS id", None),
    ("SELECT filename FROM videos", None),
])
def test_video_column_only_for_ids_from_videos(path, query, column):
    conn, _ = sqlconsole._open(path)
    columns = [d[0] for d in conn.execute(query).description]
    assert sqlconsole._video_column(conn, query, columns) == column
    conn.close()


@pytest.mark.parametrize("query, expected", [
    ("SELECT id FROM videos ORDER BY id", [11, 12]),
    ("SELECT v.id, v.filename, GROUP_CONCAT(t.name, ', ') AS tags, v.rating, v.path FROM videos v "
     "LEFT JOIN video_tags vt ON vt.video_id = v.id LEFT JOIN tags t ON t.id = vt.tag_id "
     "GROUP BY v.id ORDER BY v.filename COLLATE NOCASE;", [11, 12]),
    ("SELECT filename, path FROM videos ORDER BY id", [11, 12]),
    ("SELECT f.path, v.path FROM videos v JOIN folders f ON f.id = v.folder_id ORDER BY v.id", [11, 12]),
    ("SELECT video_id FROM video_tags", [11]),
    ("SELECT v.id AS id, v.filename FROM videos v ORDER BY 1", [11, 12]),
    ("WITH x AS (SELECT id, filename FROM videos) SELECT * FROM x ORDER BY id", [11, 12]),
    ("SELECT id, filename FROM (SELECT * FROM videos) ORDER BY id", [11, 12]),
    ("SELECT t.name, v.id FROM tags t LEFT JOIN videos v ON v.id = 99", [None]),
    # nicht sicher zuzuordnen
    ("SELECT id, name FROM tags", None),
    ("SELECT t.id, v.filename FROM videos v JOIN video_tags vt ON vt.video_id = v.id JOIN tags t ON t.id = vt.tag_id", None),
    ("SELECT path FROM folders", None),
    ("SELECT filename FROM videos", None),
])
def test_rows_are_matched_to_videos(path, query, expected):
    c = db.connect(path)
    c.execute("INSERT INTO folders(id, path, added_at) VALUES (1, '/v', 'x')")
    c.executemany("INSERT INTO videos(id, folder_id, path, filename, size_bytes, imported_at) VALUES (?, 1, ?, ?, 1, 'x')",
                  [(11, "/v/a.mp4", "a.mp4"), (12, "/v/b.mp4", "b.mp4")])
    c.execute("INSERT INTO video_tags(video_id, tag_id, added_at) VALUES (11, 1, 'x')")
    c.commit()
    c.close()
    assert run_query(path, query)["video_ids"] == expected
    assert export_query(path, query)[0] == [i for i in expected or [] if i is not None]  # Export wie Ankreuzen


def test_unterminated_string(path):
    with pytest.raises(AppError) as e:
        run_query(path, "SELECT 'abc")
    assert "nicht abgeschlossen" in e.value.message


def test_schema(path):
    c = db.connect(path)
    names = {t["name"] for t in schema(c)}
    assert {"videos", "tags", "video_tags", "folders", "settings"} <= names


def test_view_onlytag(path):
    c = db.connect(path)
    c.executemany("INSERT INTO tags(id, name, created_at) VALUES (?, ?, 'x')", [(10, "ABC"), (11, "XYZ")])
    c.executemany(
        "INSERT INTO videos(id, path, filename, size_bytes, imported_at) VALUES (?, ?, ?, 1, 'x')",
        [(i, f"/v/{i}.mp4", f"{i}.mp4") for i in (1, 2, 3, 4)])
    # 1: nur ABC, 2: ABC und XYZ, 3: nur XYZ, 4: ohne Tag
    c.executemany("INSERT INTO video_tags(video_id, tag_id, added_at) VALUES (?, ?, 'x')",
                  [(1, 10), (2, 10), (2, 11), (3, 11)])
    c.commit()
    assert "v_onlytag" in {t["name"] for t in schema(c)}
    c.close()
    result = run_query(path, "select * from v_onlytag where tag='ABC'")
    assert result["columns"] == ["id", "filename", "tag", "rating", "status", "path"]
    assert [r[:3] for r in result["rows"]] == [[1, "1.mp4", "ABC"]]
    # Groß-/Kleinschreibung egal, Export über die Spalte id möglich
    assert export_query(path, "SELECT * FROM v_onlytag WHERE tag = 'abc'")[0] == [1]
    assert sorted(export_query(path, "SELECT * FROM v_onlytag")[0]) == [1, 3]


def test_disabled_folders_are_hidden(path):
    c = db.connect(path)
    c.execute("INSERT INTO folders(id, path, enabled, added_at) VALUES (1, '/an', 1, 'x'), (2, '/aus', 0, 'x')")
    # 3: Ordner entfernt, Video als „fehlend“ behalten
    c.executemany(
        "INSERT INTO videos(id, folder_id, path, filename, size_bytes, status, imported_at) VALUES (?, ?, ?, ?, 1, ?, 'x')",
        [(1, 2, "/aus/1.mp4", "1.mp4", "ok"), (2, 1, "/an/2.mp4", "2.mp4", "ok"), (3, None, "/weg/3.mp4", "3.mp4", "missing")])
    c.executemany("INSERT INTO video_tags(video_id, tag_id, added_at) VALUES (?, 1, 'x')", [(1,), (2,)])
    c.commit()

    def rows(query):
        return run_query(path, query)["rows"]

    assert rows("SELECT id FROM videos ORDER BY id") == [[2], [3]]
    assert rows("SELECT v.id FROM VIDEOS v JOIN video_tags vt ON vt.video_id = v.id") == [[2]]
    assert rows("SELECT id FROM v_onlytag") == [[2]]
    assert rows("SELECT video_id FROM video_tags") == [[2]]
    assert rows("SELECT path FROM folders") == [["/an"]]
    assert export_query(path, "SELECT id FROM videos ORDER BY id")[0] == [2, 3]
    assert run_query(path, "SELECT * FROM videos ORDER BY id")["video_ids"] == [2, 3]  # Ankreuzen geht weiterhin
    assert rows("SELECT id FROM main.videos ORDER BY id") == [[1], [2], [3]]
    c.execute("UPDATE folders SET enabled = 1")
    c.commit()
    c.close()
    assert rows("SELECT id FROM videos ORDER BY id") == [[1], [2], [3]]


def test_example_queries_run(path):
    js = (Path(sqlconsole.__file__).parent / "static" / "js" / "search.js").read_text(encoding="utf-8")
    queries = [json.loads(q) for q in re.findall(r'^  \[t\("sql\.example_\w+"\), (".*")\],?$', js, re.M)]
    assert any("v_onlytag" in q for q in queries)
    for query in queries:
        run_query(path, query)


# ----- Gespeicherte Abfragen --------------------------------------------------
def _save(client, name, query, **extra):
    return client.post("/api/sql/saved", json={"name": name, "query": query, **extra})


def test_save_list_and_delete_query(client):
    assert client.get("/api/sql/saved").json() == []
    r = _save(client, "  Zähler ", " SELECT COUNT(*) AS n FROM tags; ")
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Zähler" and r.json()["query"] == "SELECT COUNT(*) AS n FROM tags;"
    _save(client, "alle Tags", "-- Übersicht\nSELECT * FROM tags")
    saved = client.get("/api/sql/saved").json()
    assert [s["name"] for s in saved] == ["alle Tags", "Zähler"]
    for s in saved:  # Gespeichertes läuft unverändert wieder
        assert client.post("/api/sql", json={"query": s["query"]}).status_code == 200
    url = f"/api/sql/saved/{saved[0]['id']}"
    assert client.request("DELETE", url, json={}).status_code == 200
    r = client.request("DELETE", url, json={})
    assert r.status_code == 404 and r.json()["code"] == "sql_errors.saved_not_found"
    assert [s["name"] for s in client.get("/api/sql/saved").json()] == ["Zähler"]


def test_saved_name_is_only_replaced_on_request(client):
    first = _save(client, "Über 5", "SELECT 1").json()
    r = _save(client, "über 5", "SELECT 2")
    assert r.status_code == 409 and r.json()["code"] == "sql_errors.name_exists"
    assert client.get("/api/sql/saved").json()[0]["query"] == "SELECT 1"
    r = _save(client, "über 5", "SELECT 2", overwrite=True)
    assert r.status_code == 200 and r.json()["id"] == first["id"]
    assert [(s["name"], s["query"]) for s in client.get("/api/sql/saved").json()] == [("über 5", "SELECT 2")]


@pytest.mark.parametrize("query", [
    "", "DELETE FROM tags", "SELECT 1; DROP TABLE tags", "SELECT * FROM gibtsnicht", "SELECT FROM",
])
def test_only_runnable_queries_can_be_saved(client, query):
    assert _save(client, "x", query).status_code == 400
    assert client.get("/api/sql/saved").json() == []


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_saved_name_length(client, name):
    r = _save(client, name, "SELECT 1")
    assert r.status_code == 400 and r.json()["code"] == "sql_errors.name_length"


def test_migration_from_version_4_keeps_data(tmp_path):
    p = tmp_path / "videos.db"
    c = db.connect(p)
    for sql in db.MIGRATIONS[:4]:
        c.executescript(sql)
    c.execute("PRAGMA user_version = 4")
    c.execute("INSERT INTO tags(name, created_at) VALUES ('A', 'x')")
    c.commit()
    c.close()
    db.init_db(p)
    c = db.connect(p)
    assert c.execute("SELECT name FROM tags").fetchone()[0] == "A"
    assert sqlconsole.list_saved(c) == []
    c.close()
