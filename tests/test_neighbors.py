from videotagger import database as db

from conftest import needs_ffmpeg, run_scan


@needs_ffmpeg
def test_neighbors_follow_sort_and_include_tagged(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    items = client.get("/api/videos/untagged", params={"sort": "path"}).json()["items"]
    ids = [v["id"] for v in items]
    names = [v["filename"] for v in items]
    assert names == ["film.mp4", "serie.mkv", "hevc.mkv", "kaputt.mkv"]
    # Mittleres Video taggen: bleibt beim Blättern erreichbar
    tag = client.post("/api/tags", json={"name": "x"}).json()
    client.put(f"/api/videos/{ids[1]}/tags", json={"tag_ids": [tag["id"]]})

    def nb(i, **p):
        return client.get(f"/api/videos/{i}/neighbors", params=p).json()

    assert nb(ids[0]) == {"prev": None, "next": ids[1]}
    assert nb(ids[1]) == {"prev": ids[0], "next": ids[2]}
    assert nb(ids[3]) == {"prev": ids[2], "next": None}
    assert nb(ids[0], sort="path", dir="desc") == {"prev": ids[1], "next": None}
    assert client.get(f"/api/videos/{ids[0]}/neighbors", params={"sort": "x"}).status_code == 400
    assert nb(9999) == {"prev": None, "next": None}


@needs_ffmpeg
def test_sort_by_creation_date(client, cfg, library_dir):
    """Dashboard, Suche und Vor/Zurück in derselben Reihenfolge; ohne Erstelldatum gilt als ältestes."""
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    conn = db.connect(cfg.database)
    for name, created in (("film.mp4", "2022-01-01T00:00:00+00:00"), ("serie.mkv", None),
                          ("hevc.mkv", "2020-01-01T00:00:00+00:00"), ("kaputt.mkv", None)):
        conn.execute("UPDATE videos SET file_created_at = ? WHERE filename = ?", (created, name))
    conn.commit()
    conn.close()

    for direction in ("asc", "desc"):
        p = {"sort": "created", "dir": direction}
        items = client.get("/api/videos/dashboard", params=p).json()["items"]
        ids = [v["id"] for v in items]
        dated = [v["filename"] for v in items if v["file_created_at"]]
        assert dated == (["hevc.mkv", "film.mp4"] if direction == "asc" else ["film.mp4", "hevc.mkv"])
        undated = items[:2] if direction == "asc" else items[2:]
        assert {v["filename"] for v in undated} == {"serie.mkv", "kaputt.mkv"}
        assert [v["id"] for v in client.get("/api/search", params=p).json()["items"]] == ids

        # Vor/Zurück erreicht jedes Video, auch die ohne Datum
        for i, vid in enumerate(ids):
            assert client.get(f"/api/videos/{vid}/neighbors", params=p).json() == {
                "prev": ids[i - 1] if i else None, "next": ids[i + 1] if i < 3 else None}
