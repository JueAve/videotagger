"""Schnitteditor: Bereiche entfernen, Datei ersetzen, Original in Papierkorb oder .bak."""
import os
import subprocess

import pytest

from videotagger import trash
from videotagger.cutting import keep_segments
from videotagger.video import probe

from conftest import needs_ffmpeg, run_scan


def test_keep_segments_merges_and_clamps():
    assert keep_segments([(2, 4)], 10) == [(0, 2), (4, 10)]
    assert keep_segments([(3, 5), (4, 6), (0, 1)], 10) == [(1, 3), (6, 10)]
    assert keep_segments([(-5, 2), (8, 99)], 10) == [(2, 8)]
    assert keep_segments([(0, 10)], 10) == []
    assert keep_segments([(5, 5), (7, 6)], 10) == [(0, 10)]


@pytest.fixture
def fake_trash(monkeypatch, tmp_path):
    bin_dir = tmp_path / "papierkorb"
    bin_dir.mkdir()
    moved = []

    def move(path):
        target = bin_dir / os.path.basename(path)
        os.replace(path, target)
        moved.append(target)

    monkeypatch.setattr(trash, "move_to_trash", move)
    return moved


@pytest.fixture
def cut_library(tmp_path):
    """Ein 8-Sekunden-Video mit Keyframe jede Sekunde, damit Schnitte ohne Neukodierung genau sind."""
    if subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0:
        pytest.skip("FFmpeg nicht installiert")
    root = tmp_path / "schnitt"
    root.mkdir()
    for name in ("lang.mp4", "lang.mkv"):
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y",
             "-f", "lavfi", "-i", "testsrc=duration=8:size=160x120:rate=25",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
             "-c:v", "libx264", "-g", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
             str(root / name)],
            check=True,
        )
    return root


def _setup(client, root, name="lang.mp4"):
    client.post("/api/folders", json={"path": str(root)})
    run_scan(client)
    vid = next(v["id"] for v in client.get("/api/videos/untagged").json()["items"] if v["filename"] == name)
    tag = client.post("/api/tags", json={"name": "Bleibt"}).json()
    client.put(f"/api/videos/{vid}/tags", json={"tag_ids": [tag["id"]]})
    client.put(f"/api/videos/{vid}/rating", json={"rating": 4})
    return vid


@needs_ffmpeg
def test_cut_replaces_file_and_trashes_original(client, cut_library, fake_trash):
    vid = _setup(client, cut_library)
    before = client.get(f"/api/videos/{vid}").json()

    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[2, 4], [6, 8]], "tab": "t1"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["segments"] == 2
    assert data["trashed"] is True and data["backup"] is None
    assert 3.5 < data["duration_after"] < 4.6

    # Original im Papierkorb, neue Datei am alten Pfad, keine Reste im Ordner
    assert [p.name for p in fake_trash] == ["lang.mp4"]
    assert probe("ffprobe", str(fake_trash[0])).duration_s > 7.5
    assert sorted(os.listdir(cut_library)) == ["lang.mkv", "lang.mp4"]
    assert probe("ffprobe", str(cut_library / "lang.mp4")).duration_s == pytest.approx(data["duration_after"])

    # Datenbank aktualisiert, Tags und Bewertung erhalten
    after = data["video"]
    assert after["id"] == vid and after["path"] == before["path"]
    assert after["duration_s"] == pytest.approx(data["duration_after"])
    assert after["size_bytes"] < before["size_bytes"]
    assert after["fingerprint"] != before["fingerprint"]
    assert [t["name"] for t in after["tags"]] == ["Bleibt"]
    assert after["rating"] == 4

    # Ein neuer Scan erkennt die geschnittene Datei als dasselbe Video
    run_scan(client)
    again = client.get(f"/api/videos/{vid}").json()
    assert again["fingerprint"] == after["fingerprint"] and again["status"] == "ok"
    assert again["file_created_at"] == after["file_created_at"]


@needs_ffmpeg
def test_cut_with_backup_keeps_original_as_bak(client, cut_library, fake_trash):
    vid = _setup(client, cut_library, "lang.mkv")
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[0, 3]], "backup": True})
    assert r.status_code == 200, r.text
    assert r.json()["backup"].endswith("lang.mkv.bak")
    assert fake_trash == []
    assert probe("ffprobe", str(cut_library / "lang.mkv.bak")).duration_s > 7.5
    # MKV springt ohne Neukodierung zum vorherigen Keyframe mit Index-Eintrag, daher etwas länger
    assert 4.5 < probe("ffprobe", str(cut_library / "lang.mkv")).duration_s < 6.5
    # Zweiter Schnitt: Sicherheitskopie bekommt einen freien Namen
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[0, 1]], "backup": True})
    assert r.json()["backup"].endswith("lang.mkv.1.bak")
    # .bak-Dateien sind keine Videos für den Scanner
    run_scan(client)
    names = [v["filename"] for v in client.get("/api/videos/untagged").json()["items"]]
    assert not any(n.endswith(".bak") for n in names)


@needs_ffmpeg
def test_cut_uses_backup_setting_by_default(client, cut_library, fake_trash):
    vid = _setup(client, cut_library)
    assert client.get("/api/settings").json()["cut_backup"] is False
    assert client.put("/api/settings", json={"cut_backup": True}).json()["cut_backup"] is True
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[5, 8]]})
    assert r.status_code == 200, r.text
    assert r.json()["backup"] and fake_trash == []


@needs_ffmpeg
def test_cut_rejects_invalid_requests(client, cut_library, fake_trash):
    vid = _setup(client, cut_library)
    size = (cut_library / "lang.mp4").stat().st_size
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": []})
    assert r.status_code == 400
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[0, 100]]})
    assert r.status_code == 400 and "ganze Video" in r.json()["error"]
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[20, 30]]})
    assert r.status_code == 400
    assert client.post("/api/videos/9999/cut", json={"remove": [[0, 1]]}).status_code == 404
    assert (cut_library / "lang.mp4").stat().st_size == size and fake_trash == []


@needs_ffmpeg
def test_failed_cut_leaves_original(client, cut_library, fake_trash, monkeypatch):
    vid = _setup(client, cut_library)
    size = (cut_library / "lang.mp4").stat().st_size
    from videotagger import cutting

    def broken(*args, **kwargs):
        return ["ffmpeg", "-v", "error", "-i", "/gibt/es/nicht.mp4", "-f", "null", "-"]

    monkeypatch.setattr(cutting, "_segment_args", broken)
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[2, 4]]})
    assert r.status_code == 500 and "unverändert" in r.json()["error"]
    assert (cut_library / "lang.mp4").stat().st_size == size
    assert sorted(os.listdir(cut_library)) == ["lang.mkv", "lang.mp4"]
    assert fake_trash == []


def test_cut_requires_json_origin(client):
    r = client.post("/api/videos/1/cut", json={"remove": [[0, 1]]}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403



@needs_ffmpeg
def test_cut_without_trash_keeps_original(client, cut_library, monkeypatch):
    from videotagger.errors import AppError

    def no_trash(path):
        raise AppError(409, "Für dieses Laufwerk gibt es keinen Papierkorb.")

    monkeypatch.setattr(trash, "move_to_trash", no_trash)
    vid = _setup(client, cut_library)
    size = (cut_library / "lang.mp4").stat().st_size
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[2, 4]]})
    assert r.status_code == 409 and "Sicherheitskopie" in r.json()["error"]
    assert (cut_library / "lang.mp4").stat().st_size == size
    assert sorted(os.listdir(cut_library)) == ["lang.mkv", "lang.mp4"]


@needs_ffmpeg
def test_cut_without_trash_deletes_original_when_chosen(client, cut_library, fake_trash):
    vid = _setup(client, cut_library)
    assert client.get("/api/settings").json()["cut_trash"] is True
    assert client.put("/api/settings", json={"cut_trash": False}).json()["cut_trash"] is False
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[2, 4]]})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["deleted"] is True and data["trashed"] is False and data["backup"] is None
    # Nicht im Papierkorb, keine Sicherheitskopie, nur die geschnittene Datei bleibt
    assert fake_trash == []
    assert sorted(os.listdir(cut_library)) == ["lang.mkv", "lang.mp4"]
    assert 5.5 < probe("ffprobe", str(cut_library / "lang.mp4")).duration_s < 6.6


@needs_ffmpeg
def test_cut_backup_wins_over_disabled_trash(client, cut_library, fake_trash):
    vid = _setup(client, cut_library)
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[0, 2]], "backup": True, "trash": False})
    assert r.status_code == 200, r.text
    assert r.json()["backup"].endswith("lang.mp4.bak") and r.json()["deleted"] is False
    assert (cut_library / "lang.mp4.bak").exists() and fake_trash == []


@needs_ffmpeg
def test_cut_trash_request_overrides_setting(client, cut_library, fake_trash):
    vid = _setup(client, cut_library)
    client.put("/api/settings", json={"cut_trash": False})
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[0, 2]], "trash": True})
    assert r.status_code == 200, r.text
    assert r.json()["trashed"] is True and [p.name for p in fake_trash] == ["lang.mp4"]


def test_cut_panel_is_compact():
    """Schneiden-Bereich: Knöpfe in einer Zeile, Auswahl und Speichern in der zweiten (platzsparend)."""
    from pathlib import Path

    html = (Path(__file__).resolve().parent.parent / "videotagger" / "static" / "player.html").read_text(encoding="utf-8")
    panel = html[html.index('id="cut"'):html.index("</details>")]
    rows = panel.split('class="cut-row')[1:]
    assert len(rows) == 2
    for el in ('id="cut-in"', 'id="cut-out"', 'id="cut-remove"', 'id="cut-keep"', 'id="cut-list"'):
        assert el in rows[0], el
    for el in ('id="cut-original"', 'id="cut-reset"', 'id="cut-save"'):
        assert el in rows[1], el
    # Kein eigener Absatz mehr für den Hinweis
    assert "<p" not in panel


def test_cut_original_is_single_choice():
    """Einstellungen und Player: genau eine von drei Möglichkeiten, vorgewählt ist der Papierkorb."""
    import re
    from pathlib import Path

    static = Path(__file__).resolve().parent.parent / "videotagger" / "static"
    for page in ("settings.html", "player.html"):
        inputs = re.findall(r'<input [^>]*name="cut-original"[^>]*>', (static / page).read_text(encoding="utf-8"))
        assert all('type="radio"' in i for i in inputs), page
        assert [re.search(r'value="(\w+)"', i)[1] for i in inputs] == ["trash", "backup", "permanent"], page
        assert [" checked" in i for i in inputs] == [True, False, False], page


@needs_ffmpeg
@pytest.mark.parametrize("backup, to_trash, result", [
    (False, True, "trashed"), (True, True, "backup"), (False, False, "deleted"),
])
def test_cut_original_choices(client, cut_library, fake_trash, backup, to_trash, result):
    """Jede Auswahl setzt beide Einstellungen zusammen, der Schnitt richtet sich danach."""
    vid = _setup(client, cut_library)
    s = client.put("/api/settings", json={"cut_backup": backup, "cut_trash": to_trash}).json()
    assert (s["cut_backup"], s["cut_trash"]) == (backup, to_trash)
    r = client.post(f"/api/videos/{vid}/cut", json={"remove": [[0, 2]]})
    assert r.status_code == 200, r.text
    assert [k for k in ("trashed", "backup", "deleted") if r.json()[k]] == [result]
