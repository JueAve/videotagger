import csv
import io
import sqlite3

from videotagger import database as db
from videotagger import search as s

from conftest import needs_ffmpeg, run_scan


def test_migration_from_version_1_keeps_data(tmp_path):
    path = tmp_path / "alt.db"
    conn = sqlite3.connect(path)
    conn.executescript(db.MIGRATIONS[0] + "; PRAGMA user_version = 1;")
    conn.execute("INSERT INTO folders VALUES (1, '/v', 1, 'x')")
    conn.execute("INSERT INTO videos(id, folder_id, path, filename, size_bytes, imported_at) "
                 "VALUES (1, 1, '/v/a.mkv', 'a.mkv', 1, 'x')")
    conn.commit()
    conn.close()
    db.init_db(path)
    c = db.connect(path)
    assert c.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert tuple(c.execute("SELECT filename, rating FROM videos").fetchone()) == ("a.mkv", None)
    try:
        c.execute("UPDATE videos SET rating = 6")
        raise AssertionError("CHECK fehlt")
    except sqlite3.IntegrityError:
        pass


@needs_ffmpeg
def test_rating_api_and_search(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    ids = {v["filename"]: v["id"] for v in client.get("/api/videos/untagged").json()["items"]}
    assert client.put(f"/api/videos/{ids['film.mp4']}/rating", json={"rating": 5}).json()["rating"] == 5
    assert client.put(f"/api/videos/{ids['serie.mkv']}/rating", json={"rating": 3}).status_code == 200
    assert client.put(f"/api/videos/{ids['serie.mkv']}/rating", json={"rating": 0}).status_code == 400
    assert client.put(f"/api/videos/{ids['serie.mkv']}/rating", json={"rating": 6}).status_code == 400
    assert client.put("/api/videos/9999/rating", json={"rating": 3}).status_code == 404
    assert client.get(f"/api/videos/{ids['film.mp4']}").json()["rating"] == 5

    def names(**params):
        return [v["filename"] for v in client.get("/api/search", params=params).json()["items"]]

    assert names(min_rating=4) == ["film.mp4"]
    assert names(min_rating=3, sort="rating", dir="desc") == ["film.mp4", "serie.mkv"]
    assert set(names(min_rating=0)) == {"hevc.mkv", "kaputt.mkv"}
    assert client.get("/api/search", params={"min_rating": 9}).status_code == 400
    # Bewertung löschen
    assert client.put(f"/api/videos/{ids['film.mp4']}/rating", json={"rating": None}).json()["rating"] is None
    assert names(min_rating=4) == []
    r = client.get("/api/export/search.csv", params={"min_rating": 3})
    assert r.headers["x-export-count"] == "1"
    rows = list(csv.DictReader(io.StringIO(r.text.lstrip("\ufeff")), delimiter=";"))
    assert [row["bewertung"] for row in rows] == ["3"]


def test_player_shows_rating_between_tags_and_save_button():
    # Die Sterne stehen unter den Tags, direkt über dem Speichern-Knopf.
    from pathlib import Path

    html = (Path(__file__).resolve().parent.parent / "videotagger" / "static" / "player.html").read_text(encoding="utf-8")
    tags = html.index('id="recent-chips"')
    stars = html.index('id="stars"')
    save = html.index('id="btn-save"')
    assert tags < stars < save
