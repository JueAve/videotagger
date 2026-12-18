import json

from videotagger.config import DEFAULT_PORT, load_config


def test_new_config_uses_8421(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setenv("VIDEOTAGGER_CONFIG", str(path))
    assert load_config().port == DEFAULT_PORT == 8421
    assert json.loads(path.read_text())["port"] == 8421


def test_old_default_config_is_migrated(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"port": 8000, "database": None, "ffmpeg_path": None}))
    monkeypatch.setenv("VIDEOTAGGER_CONFIG", str(path))
    assert load_config().port == 8421
    assert json.loads(path.read_text())["port"] == 8421


def test_custom_config_is_kept(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"port": 8000, "database": "/x/v.db", "ffmpeg_path": None}))
    monkeypatch.setenv("VIDEOTAGGER_CONFIG", str(path))
    assert load_config().port == 8000
