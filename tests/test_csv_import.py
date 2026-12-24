import base64
import csv
import io
import shutil

import pytest

from videotagger import csvimport
from videotagger import database as db
from videotagger.errors import AppError

from conftest import needs_ffmpeg, run_scan

MB = 1024 * 1024


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "videos.db"
    db.init_db(path)
    c = db.connect(path)
    c.execute("INSERT INTO folders(id, path, enabled, added_at) VALUES (1, '/v', 1, 'x')")
    c.executemany(
        "INSERT INTO videos(id, folder_id, path, filename, size_bytes, status, imported_at, rating) "
        "VALUES (?, 1, ?, ?, ?, 'ok', 'x', ?)",
        [(1, "/v/a.mp4", "a.mp4", 10 * MB, 4), (2, "/v/x/b.mp4", "b.mp4", 20 * MB, None),
         (3, "/v/y/b.mp4", "b.mp4", 20 * MB, None), (4, "/v/c.mp4", "c.mp4", 30 * MB, None)])
    c.execute("INSERT INTO tags(id, name, created_at) VALUES (1, 'Urlaub', 'x'), (2, 'Berlin, 2024', 'x'), (3, 'Ärger', 'x')")
    c.execute("INSERT INTO video_tags VALUES (1, 1, 'x'), (1, 2, 'x')")
    c.commit()
    yield c
    c.close()


def state(conn, vid):
    tags = [r[0] for r in conn.execute(
        "SELECT t.name FROM tags t JOIN video_tags vt ON vt.tag_id = t.id WHERE vt.video_id = ? ORDER BY t.name", (vid,))]
    return tags, conn.execute("SELECT rating FROM videos WHERE id = ?", (vid,)).fetchone()[0]


def make(*lines, header="pfad;tags;bewertung"):
    return "\r\n".join([header, *lines]).encode("utf-8")


def test_replace_and_unlisted_videos_untouched(conn):
    conn.execute("INSERT INTO video_tags VALUES (4, 1, 'x')")
    conn.commit()
    data = make("/v/a.mp4;ärger, Neu;", "/v/x/b.mp4;URLAUB;5")
    before = csvimport.preview(conn, data)
    assert state(conn, 1) == (["Berlin, 2024", "Urlaub"], 4)  # Vorschau schreibt nichts
    result = csvimport.apply(conn, data)
    assert result == before
    assert state(conn, 1) == (["Neu", "Ärger"], None)
    assert state(conn, 2) == (["Urlaub"], 5)
    assert state(conn, 4) == (["Urlaub"], None)
    assert result["changed"] == 2 and result["new_tags"] == ["Neu"]
    assert (result["tags_added"], result["tags_removed"]) == (3, 2)
    assert (result["ratings_set"], result["ratings_removed"]) == (1, 1)
    again = csvimport.preview(conn, data)
    assert (again["changed"], again["unchanged"]) == (0, 2)


def test_add_keeps_existing(conn):
    csvimport.apply(conn, make("/v/a.mp4;Neu;1", "/v/c.mp4;;3"), mode="add")
    assert state(conn, 1) == (["Berlin, 2024", "Neu", "Urlaub"], 4)
    assert state(conn, 4) == ([], 3)


def test_missing_columns_leave_values(conn):
    csvimport.apply(conn, make("/v/a.mp4;2", header="Pfad;Bewertung"))
    assert state(conn, 1) == (["Berlin, 2024", "Urlaub"], 2)
    csvimport.apply(conn, make("/v/a.mp4;Urlaub", header="pfad;tags"))
    assert state(conn, 1) == (["Urlaub"], 2)


@pytest.mark.parametrize("text, current, expected", [
    ("a, b,c", [], ["a", "b", "c"]),
    ('"Berlin, 2024", b', [], ["Berlin, 2024", "b"]),
    ("Berlin, 2024, b", ["Berlin, 2024"], ["Berlin, 2024", "b"]),  # Export älterer Versionen
    ("Berlin, 2024", [], ["Berlin", "2024"]),
    (" , a,, ", [], ["a"]),
    ("", ["x"], []),
])
def test_split_tags(text, current, expected):
    assert csvimport.split_tags(text, current) == expected


def test_moved_library_matches_by_name_and_size(conn):
    header = "dateiname;pfad;groesse_mb;tags"
    data = make(r"a.mp4;D:\alt\a.mp4;10,0;m1", r"b.mp4;D:\alt\y\b.mp4;20,0;m2", r"b.mp4;D:\alt\z\b.mp4;20,0;m3",
                r"c.mp4;D:\alt\c.mp4;31,0;m4", header=header)
    result = csvimport.apply(conn, data)
    assert state(conn, 1)[0] == ["m1"] and state(conn, 3)[0] == ["m2"]
    assert state(conn, 2)[0] == [] and state(conn, 4)[0] == []
    assert result["matched_by_name"] == 2
    assert [p["line"] for p in result["problems"]] == [4, 5]
    assert "nicht eindeutig" in result["problems"][0]["message"]


def test_bad_rows_are_skipped_completely(conn):
    data = make("/v/a.mp4;Neu;9", "/v/c.mp4;UND;3", "/v/x/b.mp4;ok;2,0", "/v/x/b.mp4;doppelt;1", "/v/weg.mp4;x;1")
    result = csvimport.apply(conn, data)
    assert [p["line"] for p in result["problems"]] == [2, 3, 5, 6]
    assert result["not_found"] == 1
    assert result["new_tags"] == ["ok"]
    assert state(conn, 1) == (["Berlin, 2024", "Urlaub"], 4)
    assert state(conn, 2) == (["ok"], 2) and state(conn, 4) == ([], None)


@pytest.mark.parametrize("encode", [
    lambda t: t.encode("utf-8-sig"),
    lambda t: t.encode("cp1252"),
    lambda t: t.replace(";", "\t").encode("utf-16"),
    lambda t: t.replace(";", ",").encode("utf-8"),
    lambda t: ("sep=;\r\n" + t).encode("utf-8"),
])
def test_spreadsheet_formats(conn, encode):
    data = encode("pfad;tags;bewertung\r\n/v/a.mp4;Ärger;5\r\n;;\r\n/v/c.mp4;Übung\r\n")
    csvimport.apply(conn, data)
    assert state(conn, 1) == (["Ärger"], 5)
    assert state(conn, 4) == (["Übung"], None)


@pytest.mark.parametrize("data, message", [
    (b"foo;bar\n1;2\n", "pfad"),
    (b"pfad;ordner\n/v/a.mp4;/v\n", "weder"),
    (b"pfad;tags\n", "keine Videos"),
    (b"", "pfad"),
    (b"\x00\x01\x02", "keine CSV-Datei"),
    (b'pfad;tags\n/v/a.mp4;"offen\n/v/c.mp4;x\n', "Zeile 1"),
    (b"pfad;tags;tags\n/v/a.mp4;x;y\n", "mehrfach"),
])
def test_unusable_file(conn, data, message):
    with pytest.raises(AppError, match=message) as exc:
        csvimport.apply(conn, data)
    assert exc.value.status == 400
    assert state(conn, 1) == (["Berlin, 2024", "Urlaub"], 4)


def post(client, data, url="/api/import/csv", **options):
    return client.post(url, json={"content": base64.b64encode(data).decode(), **options})


def edit(data, changes):
    """CSV wie in einer Tabellenkalkulation bearbeiten: {Dateiname: {Spalte: Wert}}."""
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))
    for r in rows:
        r.update(changes.get(r["dateiname"], {}))
    buf = io.StringIO()
    w = csv.DictWriter(buf, rows[0].keys(), delimiter=";")
    w.writeheader()
    w.writerows(rows)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def videos(client):
    items = client.get("/api/search").json()["items"]
    return {v["filename"]: client.get(f"/api/videos/{v['id']}").json() for v in items}


@needs_ffmpeg
def test_roundtrip_into_new_database(client, library_dir, tmp_path):
    from fastapi.testclient import TestClient

    from conftest import BASE, HEADERS
    from videotagger.app import create_app
    from videotagger.config import Config

    shutil.copy(library_dir / "a" / "film.mp4", library_dir / "=formel.mp4")
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    tag = client.post("/api/tags", json={"name": "Berlin, 2024"}).json()
    client.put(f"/api/videos/{videos(client)['serie.mkv']['id']}/tags", json={"tag_ids": [tag["id"]]})
    exported = client.get("/api/export/search.csv").content
    unchanged = post(client, exported, "/api/import/csv/preview").json()
    assert (unchanged["changed"], unchanged["created"], unchanged["problem_count"]) == (0, 0, 0)

    data = edit(exported, {"film.mp4": {"tags": "Neu", "bewertung": "3", "importdatum": "01.02.2020"}})
    new_cfg = Config(port=8000, database=tmp_path / "neu" / "videos.db", log_file=None)
    with TestClient(create_app(new_cfg), base_url=BASE, headers=HEADERS) as fresh:
        r = post(fresh, data).json()
        assert r["new_folders"] == [str(library_dir)] and r["created"] == r["rows"] == 5
        run_scan(fresh)
        found = videos(fresh)
        assert set(found) == {"film.mp4", "serie.mkv", "hevc.mkv", "kaputt.mkv", "=formel.mp4"}
        film = found["film.mp4"]
        assert [t["name"] for t in film["tags"]] == ["Neu"] and film["rating"] == 3
        assert film["status"] == "ok" and film["video_codec"] == "h264" and film["fingerprint"]
        assert film["imported_at"][:10] in ("2020-01-31", "2020-02-01")
        assert [t["name"] for t in found["serie.mkv"]["tags"]] == ["Berlin, 2024"]
        assert fresh.get("/api/missing").json()["total"] == 0


@pytest.mark.parametrize("path, folder, expected", [
    ("/mnt/v/a/b.mp4", "/mnt/v", ["a", "b.mp4"]),
    ("/mnt/v/a\\b.mp4", "/mnt/v/", ["a\\b.mp4"]),
    ("/b.mp4", "/", ["b.mp4"]),
    (r"D:\Videos\a\b.mp4", "d:\\videos", ["a", "b.mp4"]),
    (r"D:\b.mp4", "D:\\", ["b.mp4"]),
    (r"\\nas\serien\b.mp4", r"\\nas\serien", ["b.mp4"]),
    ("/mnt/v2/b.mp4", "/mnt/v", None),
    ("/mnt/v/../b.mp4", "/mnt/v", None),
])
def test_relative_parts(path, folder, expected):
    assert csvimport._relative_parts(path, folder) == expected


@needs_ffmpeg
@pytest.mark.parametrize("root, sep", [("/mnt/linux", "/"), ("D:\\Videos", "\\")])
def test_import_from_other_computer(client, library_dir, root, sep):
    """CSV mit fremden Pfaden: der Ordner auf diesem Rechner wird angegeben und wie ein neuer Ordner aufgenommen."""
    lines = [f"{root}{sep}{name.replace('/', sep)};{root};{tags};{rating}" for name, tags, rating in
             [("a/film.mp4", "Urlaub, Neu", 5), ("b/hevc.mkv", "", ""), ("b/weg.mp4", "x", 1)]]
    data = make(*lines, header="pfad;ordner;tags;bewertung")

    before = post(client, data, "/api/import/csv/preview").json()
    assert before["created"] == 0 and before["problem_count"] == 3
    assert before["folders"][0]["target"] == "" and "gibt es hier nicht" in before["folders"][0]["error"]
    for wrong, message in (("relativ", "absoluten"), (str(library_dir / "gibtsnicht"), "nicht erreichbar")):
        r = post(client, data, "/api/import/csv/preview", folders={root: wrong}).json()
        assert message in r["folders"][0]["error"] and r["created"] == 0

    r = post(client, data, folders={root: str(library_dir)}).json()
    assert r["created"] == 2 and r["new_folders"] == [str(library_dir)] and r["new_tags"] == ["Neu", "Urlaub"]
    assert (r["folders"][0]["found"], r["folders"][0]["videos"]) == (2, 3)
    assert "Datei nicht vorhanden" in r["problems"][0]["message"]
    run_scan(client)
    found = videos(client)
    assert set(found) == {"film.mp4", "serie.mkv", "hevc.mkv", "kaputt.mkv"}  # wie „Ordner hinzufügen“
    assert [t["name"] for t in found["film.mp4"]["tags"]] == ["Neu", "Urlaub"] and found["film.mp4"]["rating"] == 5
    assert found["film.mp4"]["path"] == str(library_dir / "a" / "film.mp4")
    # erneuter Import legt nichts doppelt an
    again = post(client, data, folders={root: str(library_dir)}).json()
    assert (again["created"], again["changed"], again["unchanged"]) == (0, 0, 2)


def test_api_errors(client, monkeypatch):
    assert client.post("/api/import/csv", json={"content": "kein base64!"}).status_code == 400
    assert post(client, b"pfad;tags\n/x;y\n", mode="quatsch").status_code == 400
    monkeypatch.setattr(type(client.app.state.scanner), "running", property(lambda self: True))
    r = post(client, b"pfad;tags\n/x;y\n")
    assert r.status_code == 409 and "Scans" in r.json()["error"]
