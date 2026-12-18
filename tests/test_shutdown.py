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
