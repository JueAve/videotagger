import time



def test_shutdown_calls_server_hook(client):
    assert client.post("/api/shutdown", json={}).status_code == 501
    called = []
    client.app.state.request_shutdown = lambda: called.append(True)
    assert client.post("/api/shutdown", json={}).json() == {"ok": True}
    time.sleep(0.5)
    assert called == [True]


def test_shutdown_needs_local_origin(client):
    client.app.state.request_shutdown = lambda: None
    r = client.post("/api/shutdown", json={}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_second_start_detects_running_instance(client, monkeypatch):
    from videotagger import __main__ as m

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, *a): return client.get("/api/system").content

    monkeypatch.setattr(m.urllib.request, "urlopen", lambda url, timeout: Resp())
    assert m._running_videotagger(8421)
    monkeypatch.setattr(m.urllib.request, "urlopen", lambda url, timeout: (_ for _ in ()).throw(OSError()))
    assert not m._running_videotagger(8421)


def test_system_reports_build(client):
    from videotagger.app import code_fingerprint

    assert client.get("/api/system").json()["build"] == code_fingerprint()


def test_frontend_files_are_revalidated(client):
    r = client.get("/css/app.css")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-cache"
    assert client.get("/css/app.css", headers={"If-None-Match": r.headers["etag"]}).status_code == 304


def _start(cfg, monkeypatch, running, stop_ok=True):
    """main() mit belegtem Port und vorgetäuschtem laufendem VideoTagger ausführen."""
    from videotagger import __main__ as m

    calls = {"stopped": False, "served": False, "browser": False}
    monkeypatch.setattr(m, "load_config", lambda: cfg)
    monkeypatch.setattr(m, "setup_logging", lambda cfg: None)
    monkeypatch.setattr(m, "_port_free", lambda port: False)
    monkeypatch.setattr(m, "_running_videotagger", lambda port: running)
    monkeypatch.setattr(m, "_stop_running", lambda port: calls.__setitem__("stopped", True) or stop_ok)
    monkeypatch.setattr(m.webbrowser, "open", lambda url: calls.__setitem__("browser", True))
    monkeypatch.setattr(m.uvicorn.Server, "run", lambda self: calls.__setitem__("served", True))
    monkeypatch.setattr(m.threading, "Timer", lambda *a, **k: type("T", (), {"start": lambda self: None})())
    monkeypatch.setattr(m.sys, "argv", ["videotagger", "--open"])
    m.main()
    return calls


def test_second_start_same_build_only_opens_browser(cfg, monkeypatch):
    from videotagger import __version__
    from videotagger.app import code_fingerprint

    calls = _start(cfg, monkeypatch, {"version": __version__, "build": code_fingerprint()})
    assert calls == {"stopped": False, "served": False, "browser": True}


def test_start_replaces_other_build(cfg, monkeypatch):
    calls = _start(cfg, monkeypatch, {"version": "0.1.0"})  # älterer Stand ohne „build“
    assert calls["stopped"] and calls["served"] and not calls["browser"]


def test_start_fails_if_other_build_cannot_be_stopped(cfg, monkeypatch):
    import pytest

    with pytest.raises(SystemExit):
        _start(cfg, monkeypatch, {"version": "0.1.0", "build": "anders"}, stop_ok=False)
