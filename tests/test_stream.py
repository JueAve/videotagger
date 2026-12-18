from conftest import needs_ffmpeg, run_scan

pytestmark = needs_ffmpeg


def _ids(client):
    return {v["filename"]: v["id"] for v in client.get("/api/videos/untagged").json()["items"]}


def test_direct_stream_supports_range(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    vid = _ids(client)["film.mp4"]
    r = client.get(f"/api/videos/{vid}/stream", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    assert r.headers["content-type"] == "video/mp4"


def test_remux_and_transcode_stream_fmp4(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    ids = _ids(client)
    for name, mode in (("serie.mkv", "remux"), ("hevc.mkv", "transcode")):
        r = client.get(f"/api/videos/{ids[name]}/stream?t=1&tab=test")
        assert r.status_code == 200, r.text
        assert r.headers["x-delivery"] == mode
        assert r.content[4:8] == b"ftyp" and b"moof" in r.content
    assert client.app.state.streams.active() == 0


def test_one_ffmpeg_per_tab(client, library_dir):
    client.post("/api/folders", json={"path": str(library_dir)})
    run_scan(client)
    ids = _ids(client)
    streams = client.app.state.streams
    from videotagger.video import ffmpeg_stream_args
    cfg = client.app.state.cfg
    p1 = streams.start("tab1", ffmpeg_stream_args(cfg.ffmpeg, str(library_dir / "b" / "hevc.mkv"), 0, "hevc", "ac3"))
    p2 = streams.start("tab1", ffmpeg_stream_args(cfg.ffmpeg, str(library_dir / "b" / "hevc.mkv"), 1, "hevc", "ac3"))
    assert p1.poll() is not None  # alter Prozess beendet
    assert client.post("/api/streams/stop", json={"tab": "tab1"}).json()["stopped"] is True
    assert p2.poll() is not None
    assert ids
