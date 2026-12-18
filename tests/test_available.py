from conftest import needs_ffmpeg, run_scan


@needs_ffmpeg
def test_detail_reports_unreachable_file(client, library_dir, tmp_path):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    vid = client.get("/api/videos/untagged").json()["items"][0]
    assert client.get(f"/api/videos/{vid['id']}").json()["available"] is True
    # Tresor gesperrt: Datei verschwindet, Datenbank weiß noch nichts davon
    moved = tmp_path / "weg.bin"
    (library_dir / "a" / "film.mp4").rename(moved)
    d = client.get(f"/api/videos/{vid['id']}").json()
    assert d["available"] is False and d["status"] != "missing"
    assert client.get(f"/api/videos/{vid['id']}/stream").status_code == 404
    moved.rename(library_dir / "a" / "film.mp4")
    assert client.get(f"/api/videos/{vid['id']}").json()["available"] is True
