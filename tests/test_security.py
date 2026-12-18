from fastapi.testclient import TestClient

from videotagger.app import create_app


def test_foreign_host_rejected(cfg):
    with TestClient(create_app(cfg), base_url="http://evil.example:8000") as c:
        assert c.get("/api/stats").status_code == 403


def test_localhost_allowed(cfg):
    with TestClient(create_app(cfg), base_url="http://localhost:8000") as c:
        assert c.get("/api/stats").status_code == 200
        assert c.get("/").status_code == 200


def test_write_needs_same_origin_json(cfg):
    with TestClient(create_app(cfg), base_url="http://127.0.0.1:8000") as c:
        assert c.post("/api/tags", json={"name": "x"}).status_code == 403  # kein Origin
        h = {"Origin": "http://evil.example"}
        assert c.post("/api/tags", json={"name": "x"}, headers=h).status_code == 403
        h = {"Origin": "http://127.0.0.1:8000"}
        assert c.post("/api/tags", data="name=x", headers={**h, "Content-Type": "application/x-www-form-urlencoded"}).status_code == 415
        assert c.post("/api/tags", json={"name": "x"}, headers=h).status_code == 201


def test_no_stream_by_path(client):
    assert client.get("/api/videos/1/stream").status_code == 404
