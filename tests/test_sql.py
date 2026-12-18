import pytest

from videotagger import database as db
from videotagger.errors import AppError
from videotagger.sqlconsole import MAX_ROWS, run_query, schema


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
])
def test_writes_rejected(path, query):
    with pytest.raises(AppError) as e:
        run_query(path, query)
    assert "nur lesende" in e.value.message, e.value.message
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


def test_pragma_table_info_allowed(path):
    assert run_query(path, "PRAGMA table_info(tags)")["row_count"] == 4
    assert run_query(path, "PRAGMA user_version")["rows"] == [[db.SCHEMA_VERSION]]


def test_schema(path):
    c = db.connect(path)
    names = {t["name"] for t in schema(c)}
    assert {"videos", "tags", "video_tags", "folders", "settings"} <= names
