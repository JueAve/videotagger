from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videotagger.app import create_app
from videotagger.config import Config

BASE = "http://127.0.0.1:8000"
HEADERS = {"Origin": BASE}

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg/FFprobe nicht installiert")


def _make(path: Path, vcodec: list[str], acodec: list[str], seconds: int = 3) -> None:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=320x240:rate=25",
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
         *vcodec, *acodec, "-shortest", str(path)],
        check=True,
    )


@pytest.fixture(scope="session")
def sample_videos(tmp_path_factory) -> dict[str, Path]:
    """Drei Testvideos aus der Abnahme von Phase 1."""
    if not HAS_FFMPEG:
        pytest.skip("FFmpeg nicht installiert")
    d = tmp_path_factory.mktemp("samples")
    files = {
        "mp4": d / "film.mp4",
        "mkv_h264": d / "serie.mkv",
        "mkv_hevc": d / "hevc.mkv",
    }
    _make(files["mp4"], ["-c:v", "libx264", "-pix_fmt", "yuv420p"], ["-c:a", "aac"])
    _make(files["mkv_h264"], ["-c:v", "libx264", "-pix_fmt", "yuv420p"], ["-c:a", "aac"])
    _make(files["mkv_hevc"], ["-c:v", "libx265", "-pix_fmt", "yuv420p", "-x265-params", "log-level=error"],
          ["-c:a", "ac3"])
    return files


@pytest.fixture
def cfg(tmp_path) -> Config:
    return Config(port=8000, database=tmp_path / "db" / "videos.db", log_file=None)


@pytest.fixture
def client(cfg):
    app = create_app(cfg)
    with TestClient(app, base_url=BASE, headers=HEADERS) as c:
        yield c


@pytest.fixture
def library_dir(tmp_path, sample_videos) -> Path:
    root = tmp_path / "videos"
    (root / "a").mkdir(parents=True)
    (root / "b").mkdir()
    (root / ".hidden").mkdir()
    shutil.copy(sample_videos["mp4"], root / "a" / "film.mp4")
    shutil.copy(sample_videos["mkv_h264"], root / "a" / "serie.mkv")
    shutil.copy(sample_videos["mkv_hevc"], root / "b" / "hevc.mkv")
    shutil.copy(sample_videos["mp4"], root / ".hidden" / "versteckt.mp4")
    (root / "b" / "notiz.txt").write_text("kein Video")
    (root / "b" / "kaputt.mkv").write_bytes(b"\x00" * 1000)
    return root


def run_scan(client) -> dict:
    r = client.post("/api/scan", json={})
    assert r.status_code == 202, r.text
    client.app.state.scanner.wait(60)
    status = client.get("/api/scan").json()
    assert status["state"] == "done", status
    return status
