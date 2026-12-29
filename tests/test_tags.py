import pytest

from conftest import needs_ffmpeg, run_scan
from videotagger import database as db, tagging


def test_tag_name_rules(client):
    for bad in ["", "   ", "x" * 65, "a(b", 'zitat"', "UND", "oder", "Not"]:
        assert client.post("/api/tags", json={"name": bad}).status_code == 400, bad
    r = client.post("/api/tags", json={"name": "  Road Trip  "})
    assert r.status_code == 201 and r.json()["name"] == "Road Trip"


def test_tag_names_case_insensitive_unique(client):
    client.post("/api/tags", json={"name": "Urlaub"})
    assert client.post("/api/tags", json={"name": "urlaub"}).status_code == 409
    client.post("/api/tags", json={"name": "Ärger"})
    r = client.post("/api/tags", json={"name": "ärger"})
    assert r.status_code == 409 and r.json()["tag"]["name"] == "Ärger"


def test_rename_and_description(client):
    t = client.post("/api/tags", json={"name": "alt"}).json()
    r = client.patch(f"/api/tags/{t['id']}", json={"name": "Neu", "description": "Beschreibung"})
    assert r.json()["name"] == "Neu" and r.json()["description"] == "Beschreibung"
    # nur Schreibweise ändern ist erlaubt
    assert client.patch(f"/api/tags/{t['id']}", json={"name": "neu"}).json()["name"] == "neu"


@needs_ffmpeg
def test_merge_and_delete(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    ids = [v["id"] for v in client.get("/api/videos/untagged").json()["items"]]
    a = client.post("/api/tags", json={"name": "Strand"}).json()
    b = client.post("/api/tags", json={"name": "Meer"}).json()
    client.put(f"/api/videos/{ids[0]}/tags", json={"tag_ids": [a["id"], b["id"]]})
    client.put(f"/api/videos/{ids[1]}/tags", json={"tag_ids": [a["id"]]})
    r = client.patch(f"/api/tags/{a['id']}", json={"name": "meer"})
    assert r.status_code == 409 and r.json()["merge_target"]["id"] == b["id"]
    r = client.patch(f"/api/tags/{a['id']}", json={"name": "meer", "merge": True})
    assert r.status_code == 200 and r.json()["merged_into"] == b["id"]
    tags = client.get("/api/tags").json()
    assert [(t["name"], t["videos"]) for t in tags] == [("Meer", 2)]
    r = client.delete(f"/api/tags/{b['id']}")
    assert r.json()["videos"] == 2
    assert client.get("/api/stats").json()["tagged"] == 0


@needs_ffmpeg
def test_assign_and_next_untagged(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    items = client.get("/api/videos/untagged?sort=name&dir=asc").json()["items"]
    names = [v["filename"] for v in items]
    assert names == sorted(names, key=str.lower)
    first, second = items[0]["id"], items[1]["id"]
    # ohne after: erstes ungetaggtes Video („Taggen starten“)
    assert client.get("/api/videos/untagged/next?sort=name&dir=asc").json()["id"] == first
    t = client.post("/api/tags", json={"name": "Fertig"}).json()
    assert client.put(f"/api/videos/{first}/tags", json={"tag_ids": [t["id"]]}).status_code == 200
    assert client.get(f"/api/videos/untagged/next?after={first}&sort=name&dir=asc").json()["id"] == second
    # absteigend: nach dem letzten wieder von vorn
    desc = client.get("/api/videos/untagged?sort=name&dir=desc").json()["items"]
    last = desc[-1]["id"]
    assert client.get(f"/api/videos/untagged/next?after={last}&sort=name&dir=desc").json()["id"] == desc[0]["id"]
    assert client.put(f"/api/videos/{first}/tags", json={"tag_ids": [999]}).status_code == 400
    stats = client.get("/api/stats").json()
    assert (stats["tagged"], stats["untagged"]) == (1, 3)


def test_counts_skip_disabled_folders(tmp_path):
    db.init_db(tmp_path / "v.db")
    c = db.connect(tmp_path / "v.db")
    c.execute("INSERT INTO folders(id, path, enabled, added_at) VALUES (1, '/an', 1, 'x'), (2, '/aus', 0, 'x')")
    c.executemany(
        "INSERT INTO videos(id, folder_id, path, filename, size_bytes, status, imported_at) VALUES (?, ?, ?, 'v', 1, ?, 'x')",
        [(1, 1, "/an/1", "ok"), (2, 1, "/an/2", "missing"), (3, 2, "/aus/3", "ok"), (4, 2, "/aus/4", "missing")])
    c.execute("INSERT INTO tags(id, name, created_at) VALUES (1, 'A', 'x'), (2, 'B', 'x')")
    c.executemany("INSERT INTO video_tags(video_id, tag_id, added_at) VALUES (?, ?, 'x')",
                  [(1, 1), (2, 1), (3, 1), (4, 1), (3, 2)])
    c.commit()

    def counts():
        return [(t["name"], t["videos"], t["hidden"]) for t in tagging.list_tags(c)]

    assert counts() == [("A", 1, 1), ("B", 0, 1)]
    c.execute("UPDATE folders SET enabled = 1")
    assert counts() == [("A", 2, 0), ("B", 1, 0)]
    c.close()
