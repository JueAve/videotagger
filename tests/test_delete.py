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
    assert r.json() == {"id": vid, "filename": "serie.mkv", "trashed": True}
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
    assert library.delete_video(conn, 7) == {"id": 7, "filename": "weg.mkv", "trashed": False}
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
