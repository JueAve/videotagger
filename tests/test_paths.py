"""Erstelldatum von Dateien (plattformabhängig)."""
import os
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from videotagger import paths


def test_file_created_is_not_mtime(tmp_path):
    before = time.time()
    f = tmp_path / "Übersee – Teil 1.mp4"
    f.write_bytes(b"x")
    os.utime(f, (1_000_000_000, 1_000_000_000))
    created = paths.file_created(str(f), os.stat(f))
    if created is None:
        pytest.skip("Dateisystem liefert kein Erstelldatum")
    assert before - 5 <= created <= time.time() + 5


@pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("stat"), reason="nur Linux")
def test_file_created_matches_stat_command(tmp_path):
    f = tmp_path / "film.mp4"
    f.write_bytes(b"x")
    expected = int(subprocess.run(["stat", "-c", "%W", str(f)], capture_output=True, text=True, check=True).stdout)
    created = paths.file_created(str(f), os.stat(f))
    assert (0 if created is None else int(created)) == expected


def test_file_created_sources(monkeypatch, tmp_path):
    missing = str(tmp_path / "gibtsnicht.mp4")
    # Windows/macOS: Wert aus os.stat, 0 heißt unbekannt
    assert paths.file_created(missing, SimpleNamespace(st_birthtime=5.0, st_ctime=9.0)) == 5.0
    assert paths.file_created(missing, SimpleNamespace(st_birthtime=0.0, st_ctime=9.0)) is None
    # sonst nie st_ctime, das wäre unter Linux die letzte Änderung der Metadaten
    monkeypatch.setattr(paths, "IS_WINDOWS", False)
    assert paths.file_created(missing, SimpleNamespace(st_ctime=9.0)) is None
    # Windows mit Python 3.11 kennt st_birthtime noch nicht
    monkeypatch.setattr(paths, "IS_WINDOWS", True)
    assert paths.file_created(missing, SimpleNamespace(st_ctime=9.0)) == 9.0
