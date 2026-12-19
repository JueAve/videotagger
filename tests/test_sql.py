import pytest

from videotagger import database as db
from videotagger.errors import AppError
import sqlite3

from videotagger import sqlconsole
from videotagger.sqlconsole import MAX_ROWS, run_query, schema, video_ids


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
    assert r["columns"] == ["id", "name"] and r["rows"] == [[1, "A"]] and not r["truncated"]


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


def test_row_limit(path):
    r = run_query(path, "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n LIMIT 5000) SELECT x FROM n")
    assert r["row_count"] == MAX_ROWS and r["truncated"]


def test_timeout(path, monkeypatch):
    import videotagger.sqlconsole as sc
    monkeypatch.setattr(sc, "TIMEOUT_S", 0.2)
    with pytest.raises(AppError) as e:
        run_query(path, "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) SELECT count(*) FROM n")
    assert e.value.status == 408


@pytest.mark.parametrize("query", ["DELETE FROM tags", "SELECT 1; DELETE FROM tags", "PRAGMA user_version = 1"])
def test_export_rejects_writes(path, query):
    with pytest.raises(AppError):
        video_ids(path, query)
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


def test_unterminated_string(path):
    with pytest.raises(AppError) as e:
        run_query(path, "SELECT 'abc")
    assert "nicht abgeschlossen" in e.value.message


def test_schema(path):
    c = db.connect(path)
    names = {t["name"] for t in schema(c)}
    assert {"videos", "tags", "video_tags", "folders", "settings"} <= names
