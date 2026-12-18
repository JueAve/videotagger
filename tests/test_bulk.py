from conftest import needs_ffmpeg, run_scan


@needs_ffmpeg
def test_bulk_add_and_remove(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    items = client.get("/api/videos/untagged").json()["items"]
    ids = [v["id"] for v in items]
    a = client.post("/api/tags", json={"name": "Urlaub"}).json()["id"]
    b = client.post("/api/tags", json={"name": "Strand"}).json()["id"]
    client.put(f"/api/videos/{ids[0]}/tags", json={"tag_ids": [a]})

    r = client.post("/api/videos/tags", json={"video_ids": ids[:3], "add": [a, b]})
    assert r.json() == {"videos": 3, "added": 5, "removed": 0}  # ids[0] hatte Urlaub schon
    tags = {t["name"]: t["videos"] for t in client.get("/api/tags").json()}
    assert tags == {"Urlaub": 3, "Strand": 3}
    assert client.get("/api/stats").json()["untagged"] == len(ids) - 3

    r = client.post("/api/videos/tags", json={"video_ids": ids[:2], "remove": [b]})
    assert r.json() == {"videos": 2, "added": 0, "removed": 2}
    assert [t["name"] for t in client.get(f"/api/videos/{ids[0]}").json()["tags"]] == ["Urlaub"]


def test_bulk_validation(client):
    t = client.post("/api/tags", json={"name": "x"}).json()["id"]
    assert client.post("/api/videos/tags", json={"video_ids": [], "add": [t]}).status_code == 400
    assert client.post("/api/videos/tags", json={"video_ids": [1]}).status_code == 400
    assert client.post("/api/videos/tags", json={"video_ids": [999], "add": [t]}).status_code == 404
    assert client.post("/api/videos/tags", json={"video_ids": [1], "add": [t], "remove": [t]}).status_code == 400
    r = client.post("/api/videos/tags", json={"video_ids": [1], "add": [t]}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
