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
