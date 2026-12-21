from conftest import needs_ffmpeg, run_scan

from videotagger import database as db


def test_filter_setting_default_and_partial_update(client):
    assert client.get("/api/settings").json()["dashboard_filter"] == {"tagged": False, "rated": False}
    r = client.put("/api/settings", json={"dashboard_filter": {"tagged": True}})
    assert r.status_code == 200
    assert r.json()["dashboard_filter"] == {"tagged": True, "rated": False}
    client.put("/api/settings", json={"dashboard_filter": {"rated": True}})
    # Bleibt in der Datenbank gespeichert
    assert client.get("/api/settings").json()["dashboard_filter"] == {"tagged": True, "rated": True}
    assert client.put("/api/settings", json={"dashboard_filter": {"tagged": "vielleicht"}}).status_code == 422


def test_old_four_checkbox_setting_is_ignored(client, cfg):
    # Gespeicherter Wert der früheren Fassung mit vier Haken
    conn = db.connect(cfg.database)
    db.set_setting(conn, "dashboard_filter",
                   {"tag_with": True, "tag_without": True, "rating_with": True, "rating_without": True})
    conn.commit()
    conn.close()
    assert client.get("/api/settings").json()["dashboard_filter"] == {"tagged": False, "rated": False}
    r = client.put("/api/settings", json={"dashboard_filter": {"rated": True}})
    assert r.json()["dashboard_filter"] == {"tagged": False, "rated": True}


@needs_ffmpeg
def test_dashboard_quick_filter(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    ids = {v["filename"]: v["id"] for v in client.get("/api/videos/untagged").json()["items"]}
    tag = client.post("/api/tags", json={"name": "Urlaub"}).json()
    client.put(f"/api/videos/{ids['film.mp4']}/tags", json={"tag_ids": [tag["id"]]})
    client.put(f"/api/videos/{ids['film.mp4']}/rating", json={"rating": 4})
    client.put(f"/api/videos/{ids['hevc.mkv']}/tags", json={"tag_ids": [tag["id"]]})
    client.put(f"/api/videos/{ids['serie.mkv']}/rating", json={"rating": 2})

    def names(**flags):
        r = client.get("/api/videos/dashboard", params=flags)
        assert r.status_code == 200
        return {v["filename"] for v in r.json()["items"]}

    # Standard: ohne Tag, ohne Bewertung
    assert names() == {"kaputt.mkv"}
    assert names(tagged=True, rated=True) == {"film.mp4"}
    assert names(tagged=True, rated=False) == {"hevc.mkv"}
    assert names(tagged=False, rated=True) == {"serie.mkv"}

    item = client.get("/api/videos/dashboard", params={"tagged": True, "rated": True}).json()["items"][0]
    assert item["rating"] == 4 and item["tags"] == "Urlaub"
    assert client.get("/api/videos/dashboard", params={"sort": "x"}).status_code == 400


def test_dashboard_has_two_checkboxes(client):
    html = client.get("/").text
    assert html.count("data-filter=") == 2
    assert 'data-filter="tagged"' in html and 'data-filter="rated"' in html
    js = client.get("/js/dashboard.js").text
    assert "/api/videos/dashboard" in js and "dashboard_filter" in js


@needs_ffmpeg
def test_next_follows_saved_quick_filter(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    items = client.get("/api/videos/untagged", params={"sort": "path"}).json()["items"]
    ids = [v["id"] for v in items]  # film.mp4, serie.mkv, hevc.mkv, kaputt.mkv
    tag = client.post("/api/tags", json={"name": "Urlaub"}).json()
    for i in (ids[0], ids[2], ids[3]):
        client.put(f"/api/videos/{i}/tags", json={"tag_ids": [tag["id"]]})

    def nxt(after=None):
        params = {"sort": "path"} if after is None else {"after": after, "sort": "path"}
        return client.get("/api/videos/dashboard/next", params=params).json()["id"]

    # Standard (ohne Tag, ohne Bewertung): nur serie.mkv passt
    assert nxt() == ids[1]
    # Filter „mit Tag, ohne Bewertung“
    client.put("/api/settings", json={"dashboard_filter": {"tagged": True, "rated": False}})
    assert nxt() == ids[0]
    # Erstes Video bewerten: es fällt aus dem Filter, weiter geht es mit dem nächsten getaggten
    client.put(f"/api/videos/{ids[0]}/rating", json={"rating": 3})
    assert nxt(ids[0]) == ids[2]
    assert nxt(ids[2]) == ids[3]
    # Am Ende wieder von vorn, das aktuelle Video zählt nicht
    assert nxt(ids[3]) == ids[2]
    client.put(f"/api/videos/{ids[2]}/rating", json={"rating": 4})
    client.put(f"/api/videos/{ids[3]}/rating", json={"rating": 5})
    assert nxt(ids[3]) is None
    assert client.get("/api/videos/dashboard/next", params={"sort": "x"}).status_code == 400


def test_player_uses_quick_filter_for_next(client):
    js = client.get("/js/player.js").text
    assert "/api/videos/dashboard/next" in js and "/api/videos/untagged/next" not in js
