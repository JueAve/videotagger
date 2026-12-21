from conftest import needs_ffmpeg, run_scan


def test_filter_setting_default_and_partial_update(client):
    assert client.get("/api/settings").json()["dashboard_filter"] == {
        "tag_with": False, "tag_without": True, "rating_with": True, "rating_without": True,
    }
    r = client.put("/api/settings", json={"dashboard_filter": {"tag_with": True}})
    assert r.status_code == 200
    assert r.json()["dashboard_filter"] == {
        "tag_with": True, "tag_without": True, "rating_with": True, "rating_without": True,
    }
    client.put("/api/settings", json={"dashboard_filter": {"rating_without": False}})
    # Bleibt in der Datenbank gespeichert
    assert client.get("/api/settings").json()["dashboard_filter"] == {
        "tag_with": True, "tag_without": True, "rating_with": True, "rating_without": False,
    }
    assert client.put("/api/settings", json={"dashboard_filter": {"tag_with": "vielleicht"}}).status_code == 422


@needs_ffmpeg
def test_dashboard_quick_filter(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    ids = {v["filename"]: v["id"] for v in client.get("/api/videos/untagged").json()["items"]}
    tag = client.post("/api/tags", json={"name": "Urlaub"}).json()
    client.put(f"/api/videos/{ids['film.mp4']}/tags", json={"tag_ids": [tag["id"]]})
    client.put(f"/api/videos/{ids['film.mp4']}/rating", json={"rating": 4})
    client.put(f"/api/videos/{ids['serie.mkv']}/rating", json={"rating": 2})

    def names(**flags):
        r = client.get("/api/videos/dashboard", params=flags)
        assert r.status_code == 200
        return {v["filename"] for v in r.json()["items"]}

    everything = set(ids)
    # Standard: ohne Tag, Bewertung egal
    assert names() == everything - {"film.mp4"}
    assert names(tag_with=True, tag_without=True) == everything
    assert names(tag_with=True, tag_without=False) == {"film.mp4"}
    assert names(tag_with=True, tag_without=True, rating_with=True, rating_without=False) == {"film.mp4", "serie.mkv"}
    assert names(tag_with=True, tag_without=True, rating_with=False, rating_without=True) == everything - {"film.mp4", "serie.mkv"}
    assert names(tag_without=True, rating_with=True, rating_without=False) == {"serie.mkv"}
    # Kein Haken in einer Gruppe: keine Treffer
    assert names(tag_with=False, tag_without=False) == set()

    item = next(v for v in client.get("/api/videos/dashboard", params={"tag_with": True}).json()["items"]
                if v["filename"] == "film.mp4")
    assert item["rating"] == 4 and item["tags"] == "Urlaub"
    assert client.get("/api/videos/dashboard", params={"sort": "x"}).status_code == 400


def test_dashboard_has_quick_filter(client):
    html = client.get("/").text
    for key in ("tag_with", "tag_without", "rating_with", "rating_without"):
        assert f'data-filter="{key}"' in html
    js = client.get("/js/dashboard.js").text
    assert "/api/videos/dashboard" in js and "dashboard_filter" in js
