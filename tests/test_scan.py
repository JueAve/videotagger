import os
import shutil

from conftest import needs_ffmpeg, run_scan

pytestmark = needs_ffmpeg


def _videos(client):
    return {v["filename"]: v for v in client.get("/api/videos/untagged?page=1").json()["items"]}


def test_scan_finds_supported_files_and_skips_hidden(client, library_dir):
    assert client.post("/api/folders", json={"path": str(library_dir)}).status_code == 201
    status = run_scan(client)
    assert status["new"] == 4  # film.mp4, serie.mkv, hevc.mkv, kaputt.mkv
    assert status["errors"] == 1
    vids = _videos(client)
    assert set(vids) == {"film.mp4", "serie.mkv", "hevc.mkv", "kaputt.mkv"}
    assert vids["kaputt.mkv"]["status"] == "error"

    film = client.get(f"/api/videos/{vids['film.mp4']['id']}").json()
    assert film["container"] == "mp4" and film["video_codec"] == "h264" and film["audio_codec"] == "aac"
    assert film["width"] == 320 and abs(film["duration_s"] - 3) < 0.5
    assert film["delivery"] == "direct"
    assert client.get(f"/api/videos/{vids['serie.mkv']['id']}").json()["delivery"] == "remux"
    hevc = client.get(f"/api/videos/{vids['hevc.mkv']['id']}").json()
    assert (hevc["video_codec"], hevc["audio_codec"], hevc["delivery"]) == ("hevc", "ac3", "transcode")


def test_rescan_does_not_duplicate(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    status = run_scan(client)
    assert status["new"] == 0 and status["changed"] == 0
    assert client.get("/api/stats").json()["total"] == 4


def test_renamed_file_keeps_tags(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    vid = _videos(client)["serie.mkv"]["id"]
    tag = client.post("/api/tags", json={"name": "Urlaub"}).json()
    client.put(f"/api/videos/{vid}/tags", json={"tag_ids": [tag["id"]]})

    os.rename(library_dir / "a" / "serie.mkv", library_dir / "b" / "serie umbenannt.mkv")
    status = run_scan(client)
    assert status["moved"] == 1 and status["new"] == 0 and status["missing"] == 0
    v = client.get(f"/api/videos/{vid}").json()
    assert v["filename"] == "serie umbenannt.mkv" and v["status"] == "ok"
    assert [t["name"] for t in v["tags"]] == ["Urlaub"]


def test_missing_file_is_marked_and_keeps_tags(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    vid = _videos(client)["film.mp4"]["id"]
    tag = client.post("/api/tags", json={"name": "Doku"}).json()
    client.put(f"/api/videos/{vid}/tags", json={"tag_ids": [tag["id"]]})
    os.remove(library_dir / "a" / "film.mp4")
    status = run_scan(client)
    assert status["missing"] == 1
    stats = client.get("/api/stats").json()
    assert stats["missing"] == 1 and stats["total"] == 3 and stats["tagged"] == 0
    missing = client.get("/api/missing").json()
    assert missing["items"][0]["tag_count"] == 1
    assert client.delete(f"/api/missing/{vid}").json()["removed"] == 1
    assert client.get("/api/stats").json()["missing"] == 0


def test_unreachable_folder_is_skipped(client, library_dir, tmp_path):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    moved = tmp_path / "ausgehaengt"
    shutil.move(library_dir, moved)
    status = run_scan(client)
    assert status["skipped_folders"] == [str(library_dir)]
    assert status["missing"] == 0
    assert client.get("/api/stats").json()["missing"] == 0


def test_empty_mountpoint_is_skipped(client, library_dir, tmp_path):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    shutil.move(library_dir, tmp_path / "weg")
    library_dir.mkdir()  # leerer Einhängepunkt
    status = run_scan(client)
    assert status["missing"] == 0 and status["skipped_folders"]


def test_ambiguous_fingerprint_goes_to_review(client, library_dir, tmp_path):
    client.post("/api/folders", json={"path": str(library_dir)})
    original = tmp_path / "original.mp4"
    shutil.copy(library_dir / "a" / "film.mp4", original)
    shutil.copy(original, library_dir / "b" / "kopie.mp4")
    run_scan(client)
    vids = _videos(client)
    film_id = vids["film.mp4"]["id"]
    tag = client.post("/api/tags", json={"name": "Original"}).json()
    client.put(f"/api/videos/{film_id}/tags", json={"tag_ids": [tag["id"]]})
    os.remove(library_dir / "a" / "film.mp4")
    os.remove(library_dir / "b" / "kopie.mp4")
    run_scan(client)
    shutil.copy(original, library_dir / "a" / "neu.mp4")
    status = run_scan(client)
    assert status["new"] == 1 and status["moved"] == 0
    review = client.get("/api/review").json()
    assert len(review) == 1 and len(review[0]["candidates"]) == 2
    new_id = review[0]["video_id"]
    created = client.get(f"/api/videos/{new_id}").json()["file_created_at"]
    r = client.post("/api/review", json={"video_id": new_id, "missing_id": film_id})
    assert r.status_code == 200
    v = client.get(f"/api/videos/{film_id}").json()
    assert v["filename"] == "neu.mp4" and v["status"] == "ok" and v["tags"][0]["name"] == "Original"
    assert v["file_created_at"] == created
    assert client.get(f"/api/videos/{new_id}").status_code == 404
    # die zweite, weiterhin fehlende Kopie bleibt als Kandidat sichtbar
    review = client.get("/api/review").json()
    assert [r["video_id"] for r in review] == [film_id] and len(review[0]["candidates"]) == 1


def test_folder_rules(client, library_dir, tmp_path):
    assert client.post("/api/folders", json={"path": str(tmp_path / "gibtsnicht")}).status_code == 400
    assert client.post("/api/folders", json={"path": "relativ/pfad"}).status_code == 400
    assert client.post("/api/folders", json={"path": str(library_dir)}).status_code == 201
    assert client.post("/api/folders", json={"path": str(library_dir)}).status_code == 409
    assert client.post("/api/folders", json={"path": str(library_dir / "a")}).status_code == 409
    assert client.post("/api/folders", json={"path": str(tmp_path)}).status_code == 409


def test_disabled_folder_hidden_from_dashboard(client, library_dir):
    fid = client.post("/api/folders", json={"path": str(library_dir)}).json()["id"]
    run_scan(client)
    assert client.patch(f"/api/folders/{fid}", json={"enabled": False}).status_code == 200
    assert client.get("/api/stats").json()["total"] == 0
    assert client.get("/api/videos/untagged").json()["total"] == 0


def test_relocate_folder_rewrites_paths(client, library_dir, tmp_path):
    fid = client.post("/api/folders", json={"path": str(library_dir)}).json()["id"]
    run_scan(client)
    new_root = tmp_path / "neu"
    shutil.move(library_dir, new_root)
    r = client.patch(f"/api/folders/{fid}", json={"path": str(new_root)})
    assert r.status_code == 200 and r.json()["videos_updated"] == 4
    status = run_scan(client)
    assert status["new"] == 0 and status["missing"] == 0 and status["changed"] == 0


def test_delete_folder_keep_videos_then_readd(client, library_dir):
    fid = client.post("/api/folders", json={"path": str(library_dir)}).json()["id"]
    run_scan(client)
    vid = _videos(client)["film.mp4"]["id"]
    tag = client.post("/api/tags", json={"name": "Behalten"}).json()
    client.put(f"/api/videos/{vid}/tags", json={"tag_ids": [tag["id"]]})
    r = client.request("DELETE", f"/api/folders/{fid}", json={"delete_videos": False})
    assert r.status_code == 200
    assert client.get("/api/stats").json()["missing"] == 4
    client.post("/api/folders", json={"path": str(library_dir)})
    status = run_scan(client)
    assert status["new"] == 0
    assert client.get("/api/stats").json()["missing"] == 0
    assert [t["name"] for t in client.get(f"/api/videos/{vid}").json()["tags"]] == ["Behalten"]


def test_delete_folder_with_videos(client, library_dir):
    fid = client.post("/api/folders", json={"path": str(library_dir)}).json()["id"]
    run_scan(client)
    client.request("DELETE", f"/api/folders/{fid}", json={"delete_videos": True})
    assert client.get("/api/stats").json() == {
        "total": 0, "untagged": 0, "tagged": 0, "missing": 0, "errors": 0, "folders": 0}


def _set_created(monkeypatch, value):
    """Lässt den Scanner für jede Datei dieses Erstelldatum sehen (None: Dateisystem liefert keines)."""
    monkeypatch.setattr("videotagger.scanner.file_created", lambda path, st: value)


def test_scan_stores_file_creation_date(client, library_dir, monkeypatch):
    _set_created(monkeypatch, 1577934245.0)  # 2020-01-02 03:04:05 UTC
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    vids = _videos(client)
    for v in vids.values():  # auch bei der nicht analysierbaren Datei
        assert client.get(f"/api/videos/{v['id']}").json()["file_created_at"] == "2020-01-02T03:04:05+00:00"

    # umbenannte Datei: Datum der Datei am neuen Ort
    os.rename(library_dir / "a" / "serie.mkv", library_dir / "b" / "neu.mkv")
    _set_created(monkeypatch, 1609556645.0)  # 2021-01-02 03:04:05 UTC
    assert run_scan(client)["moved"] == 1
    v = client.get(f"/api/videos/{vids['serie.mkv']['id']}").json()
    assert v["filename"] == "neu.mkv" and v["file_created_at"] == "2021-01-02T03:04:05+00:00"


def test_rescan_fills_in_creation_date(client, library_dir, monkeypatch):
    """Bestand aus älteren Versionen: Datum nachtragen, ohne die Dateien neu zu analysieren."""
    _set_created(monkeypatch, None)
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    url = f"/api/videos/{_videos(client)['film.mp4']['id']}"
    # Laufwerk ohne Erstelldatum (z. B. Cryptomator): Änderungsdatum als gekennzeichneter Ersatz
    v = client.get(url).json()
    assert v["mtime"] and (v["file_created_at"], v["file_created_source"]) == (v["mtime"], "mtime")

    _set_created(monkeypatch, 1577934245.0)
    status = run_scan(client)
    assert status["changed"] == 0 and status["new"] == 0
    assert client.get(url).json()["file_created_at"] == "2020-01-02T03:04:05+00:00"
    assert client.get(url).json()["file_created_source"] == "file"

    # Laufwerk liefert vorübergehend kein Datum: das gespeicherte bleibt
    _set_created(monkeypatch, None)
    run_scan(client)
    assert client.get(url).json()["file_created_at"] == "2020-01-02T03:04:05+00:00"
    assert client.get(url).json()["file_created_source"] == "file"


def test_substitute_date_follows_modification_date(client, library_dir, monkeypatch):
    _set_created(monkeypatch, None)
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    vid = _videos(client)["film.mp4"]["id"]
    os.utime(library_dir / "a" / "film.mp4", (1577934245, 1577934245))
    assert run_scan(client)["changed"] == 1
    v = client.get(f"/api/videos/{vid}").json()
    assert (v["file_created_at"], v["file_created_source"]) == ("2020-01-02T03:04:05+00:00", "mtime")
    # genau die Abfrage, die vorher leer blieb
    r = client.post("/api/sql", json={"query": "SELECT filename FROM videos WHERE file_created_at IS NOT NULL"})
    assert r.status_code == 200 and len(r.json()["rows"]) == 4
