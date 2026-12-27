import os

import pytest

from videotagger import library, trash
from videotagger.errors import AppError

from conftest import needs_ffmpeg, run_scan


@pytest.fixture
def fake_trash(monkeypatch, tmp_path):
    """Papierkorb nachbilden: Datei wird in einen eigenen Ordner verschoben."""
    bin_dir = tmp_path / "papierkorb"
    bin_dir.mkdir()
    moved = []

    def move(path):
        target = bin_dir / os.path.basename(path)
        os.replace(path, target)
        moved.append(target)

    monkeypatch.setattr(trash, "move_to_trash", move)
    return moved


@needs_ffmpeg
def test_delete_moves_file_and_removes_row(client, library_dir, fake_trash):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    ids = {v["filename"]: v["id"] for v in client.get("/api/videos/untagged").json()["items"]}
    vid = ids["serie.mkv"]
    tag = client.post("/api/tags", json={"name": "Weg"}).json()
    client.put(f"/api/videos/{vid}/tags", json={"tag_ids": [tag["id"]]})
    client.put(f"/api/videos/{vid}/rating", json={"rating": 2})

    r = client.request("DELETE", f"/api/videos/{vid}", json={"tab": "t1"})
    assert r.status_code == 200, r.text
    assert r.json() == {"id": vid, "filename": "serie.mkv", "trashed": True, "deleted": False}
    assert not (library_dir / "a" / "serie.mkv").exists()
    assert [p.name for p in fake_trash] == ["serie.mkv"]
    assert client.get(f"/api/videos/{vid}").status_code == 404
    assert client.get("/api/tags").json()[0]["videos"] == 0
    assert client.request("DELETE", f"/api/videos/{vid}", json={}).status_code == 404
    # Erneuter Scan findet die Datei nicht mehr und meldet sie nicht als fehlend
    run_scan(client)
    assert client.get("/api/stats").json()["missing"] == 0


@needs_ffmpeg
def test_delete_failure_keeps_everything(client, library_dir, monkeypatch):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    vid = client.get("/api/videos/untagged").json()["items"][0]["id"]

    def refuse(path):
        raise AppError(409, "Kein Papierkorb")

    monkeypatch.setattr(trash, "move_to_trash", refuse)
    r = client.request("DELETE", f"/api/videos/{vid}", json={"tab": "t1"})
    assert r.status_code == 409
    assert client.get(f"/api/videos/{vid}").status_code == 200


def test_delete_missing_file_only_removes_row(client, tmp_path, fake_trash):
    from videotagger import database as db

    conn = db.connect(client.app.state.cfg.database)
    conn.execute("INSERT INTO folders(id, path, enabled, added_at) VALUES (1, ?, 1, 'x')", (str(tmp_path),))
    conn.execute("INSERT INTO videos(id, folder_id, path, filename, size_bytes, imported_at, status) "
                 "VALUES (7, 1, ?, 'weg.mkv', 1, 'x', 'missing')", (str(tmp_path / "weg.mkv"),))
    conn.commit()
    assert library.delete_video(conn, 7) == {"id": 7, "filename": "weg.mkv", "trashed": False, "deleted": False}
    assert fake_trash == []


def test_delete_requires_json_origin(client):
    r = client.request("DELETE", "/api/videos/1", json={}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_real_send2trash_never_deletes_permanently(tmp_path, monkeypatch):
    """Ohne Papierkorb muss ein Fehler kommen, die Datei bleibt liegen."""
    f = tmp_path / "x.mkv"
    f.write_bytes(b"1")
    monkeypatch.setattr(trash, "_no_recycle_bin", lambda p: True)
    with pytest.raises(AppError) as e:
        trash.move_to_trash(str(f))
    assert e.value.status == 409 and f.exists()


@pytest.mark.skipif(os.name == "nt" or __import__("sys").platform == "darwin", reason="nur Linux")
def test_fallback_to_home_trash_when_volume_trash_fails(tmp_path, monkeypatch):
    """Cryptomator/FUSE: .Trash-1000 lässt sich nicht anlegen (Errno 17)."""
    import send2trash

    def broken(path):
        raise FileExistsError(17, "File exists", b"/mnt/vault/.Trash-1000")

    monkeypatch.setattr(send2trash, "send2trash", broken)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    src_dir = tmp_path / "vault"
    src_dir.mkdir()
    for _ in range(2):
        (src_dir / "film ä.mkv").write_bytes(b"123")
        trash.move_to_trash(str(src_dir / "film ä.mkv"))
        assert not (src_dir / "film ä.mkv").exists()
    files = sorted(p.name for p in (tmp_path / "data" / "Trash" / "files").iterdir())
    assert files == ["film ä 2.mkv", "film ä.mkv"]
    info = (tmp_path / "data" / "Trash" / "info" / "film ä.mkv.trashinfo").read_text()
    assert "Path=" + str(src_dir).replace(" ", "%20") in info and "%C3%A4" in info


@needs_ffmpeg
def test_delete_from_search_keeps_file(client, library_dir, fake_trash):
    """Löschen aus der Trefferliste der Suche: nur der Datenbankeintrag verschwindet, die Datei bleibt."""
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    tag = client.post("/api/tags", json={"name": "Krimi"}).json()
    hits = client.get("/api/videos/untagged").json()["items"]
    client.post("/api/videos/tags", json={"video_ids": [v["id"] for v in hits], "add": [tag["id"]], "remove": []})
    before = client.get("/api/search", params={"q": "Krimi"}).json()
    hit = before["items"][0]

    r = client.request("DELETE", f"/api/videos/{hit['id']}", json={"tab": "suche", "keep_file": True})
    assert r.status_code == 200, r.text
    assert r.json()["trashed"] is False
    assert fake_trash == []
    assert os.path.isfile(hit["path"])
    after = client.get("/api/search", params={"q": "Krimi"}).json()
    assert after["total"] == before["total"] - 1
    assert hit["id"] not in [v["id"] for v in after["items"]]
    assert client.get(f"/api/videos/{hit['id']}").status_code == 404
    # Ein neuer Scan nimmt die Datei wieder auf, ohne Tags
    run_scan(client)
    again = client.get("/api/search", params={"name": hit["filename"]}).json()["items"]
    assert [v["tags"] for v in again] == [[]]


def _add_video(client, path) -> int:
    from videotagger import database as db

    path.write_bytes(b"123")
    conn = db.connect(client.app.state.cfg.database)
    conn.execute("INSERT OR IGNORE INTO folders(id, path, enabled, added_at) VALUES (1, ?, 1, 'x')", (str(path.parent),))
    vid = conn.execute("INSERT INTO videos(folder_id, path, filename, size_bytes, imported_at) "
                       "VALUES (1, ?, ?, 3, 'x')", (str(path), path.name)).lastrowid
    conn.commit()
    conn.close()
    return vid


def test_delete_permanently_when_enabled(client, tmp_path, fake_trash):
    f = tmp_path / "weg.mkv"
    vid = _add_video(client, f)
    assert client.get("/api/settings").json()["delete_permanently"] is False
    assert client.put("/api/settings", json={"delete_permanently": True}).json()["delete_permanently"] is True
    r = client.request("DELETE", f"/api/videos/{vid}", json={"permanent": True})
    assert r.json() == {"id": vid, "filename": "weg.mkv", "trashed": False, "deleted": True}
    assert not f.exists() and fake_trash == []
    assert client.get(f"/api/videos/{vid}").status_code == 404


@pytest.mark.parametrize("enabled, confirmed", [(False, True), (True, False)])
def test_delete_permanently_needs_setting_and_confirmation(client, tmp_path, fake_trash, enabled, confirmed):
    """Ist es nur eingeschaltet oder nur bestätigt (z. B. Neustart dazwischen), gilt der Papierkorb."""
    vid = _add_video(client, tmp_path / "film.mkv")
    client.put("/api/settings", json={"delete_permanently": enabled})
    r = client.request("DELETE", f"/api/videos/{vid}", json={"permanent": confirmed})
    assert r.json()["trashed"] is True and r.json()["deleted"] is False
    assert [p.name for p in fake_trash] == ["film.mkv"]


def test_delete_permanently_is_never_stored(client, cfg):
    """Nach einem Neustart mit derselben Datenbank gilt wieder der Papierkorb."""
    from contextlib import closing

    from fastapi.testclient import TestClient

    from conftest import BASE, HEADERS
    from videotagger import database as db
    from videotagger.app import create_app

    client.put("/api/settings", json={"delete_permanently": True})
    # Andere Einstellungen ändern die Wahl nicht
    assert client.put("/api/settings", json={"theme": "dark"}).json()["delete_permanently"] is True
    with closing(db.connect(cfg.database)) as conn:
        assert "delete_permanently" not in [r[0] for r in conn.execute("SELECT key FROM settings")]
    with TestClient(create_app(cfg), base_url=BASE, headers=HEADERS) as restarted:
        assert restarted.get("/api/settings").json()["delete_permanently"] is False


def test_delete_permanently_failure_keeps_everything(client, tmp_path, fake_trash, monkeypatch):
    f = tmp_path / "film.mkv"
    vid = _add_video(client, f)
    client.put("/api/settings", json={"delete_permanently": True})

    def refuse(path):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(trash.os, "remove", refuse)
    monkeypatch.setattr(trash.time, "sleep", lambda s: None)
    r = client.request("DELETE", f"/api/videos/{vid}", json={"permanent": True})
    assert r.status_code == 409 and r.json()["code"] == "errors.delete_denied"
    assert f.exists() and fake_trash == []
    assert client.get(f"/api/videos/{vid}").status_code == 200
