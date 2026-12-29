import csv
import io

import pytest

from videotagger import database as db
from videotagger import playlist
from videotagger.search import SearchParams

from conftest import needs_ffmpeg, run_scan


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "videos.db"
    db.init_db(path)
    c = db.connect(path)
    c.execute("INSERT INTO folders(id, path, enabled, added_at) VALUES (1, '/v', 1, 'x')")
    c.executemany(
        "INSERT INTO videos(id, folder_id, path, filename, size_bytes, file_last_change_at, duration_s, width, height, "
        "container, video_codec, audio_codec, status, imported_at) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (1, "/v/Übersee – Teil 1.mkv", "Übersee – Teil 1.mkv", 1572864000, "2025-06-01T10:00:00+00:00",
             5025.4, 1920, 1080, "matroska", "hevc", "ac3", "ok", "2026-12-18T09:00:00+00:00"),
            (2, "/v/b;c.mp4", "b;c.mp4", 1048576, None, 59.6, 640, 360, "mp4", "h264", "aac", "ok",
             "2026-12-18T09:00:00+00:00"),
            (3, "/v/=formel.mp4", "=formel.mp4", 10, None, None, None, None, None, None, None, "ok",
             "2026-12-18T09:00:00+00:00"),
            (4, "/v/weg.mp4", "weg.mp4", 10, None, 10, None, None, None, None, None, "missing",
             "2026-12-18T09:00:00+00:00"),
        ],
    )
    c.execute("INSERT INTO tags(id, name, created_at) VALUES (1, 'urlaub', 'x'), (2, 'Ärger', 'x'), (3, 'Berge', 'x')")
    c.executemany("INSERT INTO video_tags VALUES (?, ?, 'x')", [(1, 1), (1, 2), (1, 3), (4, 1)])
    c.execute("UPDATE videos SET rating = 4, file_created_at = '2024-03-05T12:00:00+00:00' WHERE id = 1")
    c.commit()
    yield c
    c.close()


def test_m3u(conn):
    rows = playlist.rows_for_search(conn, SearchParams(sort="name"))
    text = playlist.to_m3u(rows).decode("utf-8")
    lines = text.splitlines()
    assert lines[0] == "#EXTM3U"
    assert "#EXTINF:60,b;c.mp4" in lines and "/v/b;c.mp4" in lines
    assert "#EXTINF:5025,Übersee – Teil 1.mkv" in lines
    assert "#EXTINF:-1,=formel.mp4" in lines
    assert "weg.mp4" not in text  # fehlende nie exportieren


def test_missing_never_exported_even_if_requested(conn):
    rows = playlist.rows_for_search(conn, SearchParams(q="urlaub", missing=True))
    assert [r["id"] for r in rows] == [1]


def test_csv(conn):
    data = playlist.to_csv(playlist.rows_for_search(conn, SearchParams(sort="name", dir="desc")))
    assert data.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))
    assert rows[0] == playlist.CSV_COLUMNS
    first = dict(zip(rows[0], rows[1]))
    assert first == {
        "dateiname": "Übersee – Teil 1.mkv", "pfad": "/v/Übersee – Teil 1.mkv", "ordner": "/v",
        "groesse_mb": "1500,0", "laufzeit": "01:23:45", "aufloesung": "1920x1080", "container": "matroska",
        "video_codec": "hevc", "audio_codec": "ac3", "tags": "Ärger, Berge, urlaub",
        "importdatum": "2026-12-18", "geaendert": "2025-06-01", "bewertung": "4",
        "erstellt": "2024-03-05",
    }
    second = dict(zip(rows[0], rows[2]))
    assert second["dateiname"] == "b;c.mp4" and second["groesse_mb"] == "1,0" and second["laufzeit"] == "00:01:00"
    assert dict(zip(rows[0], rows[3]))["dateiname"] == "'=formel.mp4"
    assert second["erstellt"] == ""
    assert len(rows) == 4


@pytest.mark.parametrize("q, name", [
    ("bewertung:>3 AND ABC", "Bewertung_groesser_3_AND_ABC"),
    ("rating:>=4 und urlaub", "Bewertung_groesser_gleich_4_UND_urlaub"),
    ("sterne:<3 OR bewertung:<=2", "Bewertung_kleiner_3_OR_Bewertung_kleiner_gleich_2"),
    ("bewertung:3-5", "Bewertung_3_bis_5"),
    ("bewertung:4+", "Bewertung_groesser_gleich_4"),
    ("bewertung:keine", "Bewertung_keine"),
    ('("Mein Urlaub" ODER Berge) NICHT Ärger', "Mein_Urlaub_ODER_Berge_NICHT_Aerger"),
    ('a/b:c*?|"', "a_b_c"),  # ungültige Syntax: Text wird nur bereinigt
    ("   ", ""),
])
def test_name_from_query(q, name):
    assert playlist.name_from_query(q) == name


def test_export_filename():
    assert playlist.export_filename("m3u", "bewertung:>3 AND ABC") == "Bewertung_groesser_3_AND_ABC.m3u"
    assert playlist.export_filename("csv", "").startswith("videotagger-")
    assert len(playlist.export_filename("m3u", "x" * 500)) == playlist.MAX_NAME_LEN + 4
    assert playlist.content_disposition("ABC.m3u") == 'attachment; filename="ABC.m3u"'
    assert playlist.content_disposition("日本_AND_x.m3u") == (
        "attachment; filename=\"AND_x.m3u\"; filename*=UTF-8''%E6%97%A5%E6%9C%AC_AND_x.m3u")


def test_rows_for_ids_keeps_order(conn):
    assert [r["id"] for r in playlist.rows_for_ids(conn, [3, 1, 4, 3, 99, "x"])] == [3, 1]


@needs_ffmpeg
def test_export_api(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    r = client.get("/api/export/search.m3u", params={"sort": "name"})
    assert r.status_code == 200 and r.headers["x-export-count"] == "4"
    assert 'attachment; filename="videotagger-' in r.headers["content-disposition"]
    assert str(library_dir / "a" / "film.mp4") in r.text
    r = client.get("/api/export/search.csv", params={"q": "Unbekannt"})
    assert r.headers["x-export-count"] == "0"
    assert r.headers["content-disposition"] == 'attachment; filename="Unbekannt.csv"'
    r = client.get("/api/export/search.m3u", params={"q": "bewertung:>3 AND ABC"})
    assert r.headers["content-disposition"] == 'attachment; filename="Bewertung_groesser_3_AND_ABC.m3u"'
    assert client.get("/api/export/search.pdf").status_code == 400
    r = client.post("/api/export/sql", json={"query": "SELECT id FROM videos WHERE filename LIKE '%.mkv' ORDER BY id DESC", "format": "m3u"})
    assert r.status_code == 200 and r.headers["x-export-count"] == "3"
    r = client.post("/api/export/sql", json={"query": "SELECT path FROM videos WHERE filename = 'film.mp4'", "format": "m3u"})
    assert r.headers["x-export-count"] == "1" and str(library_dir / "a" / "film.mp4") in r.text
    r = client.post("/api/export/sql", json={"query": "SELECT path FROM videos", "format": "csv"})
    assert r.headers["x-export-count"] == "4" and r.content.decode("utf-8-sig").startswith("dateiname;pfad;")
    r = client.post("/api/export/sql", json={"query": "DELETE FROM videos", "format": "csv"})
    assert r.status_code == 400


def test_export_sql_result_without_videos(client):
    tag = client.post("/api/tags", json={"name": "=ABC"}).json()
    query = "SELECT id, name, 1.5 AS wert, NULL AS leer, 'a;b' AS text FROM tags"
    r = client.post("/api/export/sql", json={"query": query, "format": "csv"})
    assert r.status_code == 200 and r.headers["x-export-count"] == "1"
    assert r.content.decode("utf-8-sig") == f"id;name;wert;leer;text\r\n{tag['id']};'=ABC;1,5;;\"a;b\"\r\n"
    long = client.post("/api/export/sql", json={"query": "SELECT replace(hex(zeroblob(3000)), '00', 'x') AS lang", "format": "csv"})
    assert "x" * 3000 in long.text  # in der Tabelle gekürzt, im Export nicht
    # Die Tag-ID darf keine Playlist mit dem Video gleicher ID ergeben
    r = client.post("/api/export/sql", json={"query": query, "format": "m3u"})
    assert r.status_code == 400 and r.json()["code"] == "sql_errors.no_videos"
    assert client.post("/api/export/sql", json={"query": query, "format": "pdf"}).status_code == 400


def test_scan_on_start_setting(client):
    r = client.put("/api/settings", json={"scan_on_start": True})
    assert r.json()["scan_on_start"] is True
