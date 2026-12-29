import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from videotagger import database as db, dbbackup
from videotagger.app import create_app

START = datetime(2026, 12, 29, 12, 0, 0)


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "videos.db"
    db.init_db(path)
    return path


def _add_tag(path, name):
    with closing(db.connect(path)) as conn:
        conn.execute("INSERT INTO tags(name, created_at) VALUES (?, ?)", (name, db.now_iso()))
        conn.commit()


def _tags(path):
    with closing(sqlite3.connect(path)) as conn:
        return [r[0] for r in conn.execute("SELECT name FROM tags ORDER BY id")]


def _names(path):
    return [p.name for _, p in dbbackup.list_backups(path)]


def test_backup_only_when_changed(db_path):
    first = dbbackup.create_backup(db_path, START)
    assert first == db_path.parent / "backups" / "videos_2026-12-29_12-00-00.db"
    assert dbbackup.create_backup(db_path, START + timedelta(hours=1)) is None
    # Neustart ohne Änderung ist keine Änderung
    db.init_db(db_path)
    assert dbbackup.create_backup(db_path, START + timedelta(hours=2)) is None
    _add_tag(db_path, "Urlaub")
    second = dbbackup.create_backup(db_path, START + timedelta(hours=3))
    assert _tags(second) == ["Urlaub"] and _tags(first) == []
    assert dbbackup.create_backup(db_path, START + timedelta(hours=4)) is None
    # Keine Zwischendateien
    assert sorted(p.name for p in first.parent.iterdir()) == [first.name, second.name]


def test_backup_contains_changes_still_in_wal(db_path):
    with closing(db.connect(db_path)) as conn:
        conn.execute("INSERT INTO tags(name, created_at) VALUES ('Offen', ?)", (db.now_iso(),))
        conn.commit()
        assert (db_path.parent / "videos.db-wal").stat().st_size > 0
        assert _tags(dbbackup.create_backup(db_path, START)) == ["Offen"]
        # Das Übertragen aus der WAL-Datei ändert den Inhalt nicht
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        assert dbbackup.create_backup(db_path, START + timedelta(hours=1)) is None


def test_keeps_at_most_25_and_deletes_only_oldest_backups(db_path):
    folder = dbbackup.backup_dir(db_path)
    folder.mkdir()
    foreign = [folder / "eigene-kopie.db", folder / "andere_2020-01-01_00-00-00.db"]
    for f in foreign:
        f.write_text("x")
    for i in range(27):
        _add_tag(db_path, f"Tag {i}")
        assert dbbackup.create_backup(db_path, START + timedelta(hours=i))
    names = _names(db_path)
    assert len(names) == 25
    assert names[0] == "videos_2026-12-29_14-00-00.db"
    assert all(f.exists() for f in foreign)
    # Ohne Änderung wird auch nichts gelöscht
    assert dbbackup.create_backup(db_path, START + timedelta(hours=30)) is None
    assert _names(db_path) == names


def test_failed_backup_keeps_existing_ones(db_path):
    dbbackup.create_backup(db_path, START)
    db_path.write_bytes(b"kaputt" * 1000)
    for suffix in ("-wal", "-shm"):
        db_path.with_name(db_path.name + suffix).unlink(missing_ok=True)
    with pytest.raises(sqlite3.Error):
        dbbackup.create_backup(db_path, START + timedelta(hours=1))
    db_path.unlink()
    with pytest.raises(sqlite3.Error):
        dbbackup.create_backup(db_path, START + timedelta(hours=2))
    assert not db_path.exists()
    assert [p.name for p in dbbackup.backup_dir(db_path).iterdir()] == ["videos_2026-12-29_12-00-00.db"]


def test_first_check_waits_until_last_backup_is_an_hour_old(db_path):
    scheduler = dbbackup.BackupScheduler(db_path)
    assert scheduler.first_delay(START) == 0
    dbbackup.create_backup(db_path, START)
    assert scheduler.first_delay(START + timedelta(minutes=20)) == 40 * 60
    assert scheduler.first_delay(START + timedelta(hours=5)) == 0
    assert scheduler.first_delay(START - timedelta(days=1)) == 0


def _wait_for(condition):
    end = time.monotonic() + 10
    while not condition() and time.monotonic() < end:
        time.sleep(0.02)
    assert condition()


def test_scheduler_repeats_and_survives_errors(db_path, monkeypatch):
    calls = []

    def fake(path):
        calls.append(path)
        raise OSError("Laufwerk voll")

    monkeypatch.setattr(dbbackup, "INTERVAL_S", 0.01)
    monkeypatch.setattr(dbbackup, "create_backup", fake)
    scheduler = dbbackup.BackupScheduler(db_path)
    scheduler.start()
    _wait_for(lambda: len(calls) >= 3)
    scheduler.stop()
    assert not scheduler._thread.is_alive()


def test_app_backs_up_while_running(cfg):
    with TestClient(create_app(cfg)):
        _wait_for(lambda: dbbackup.list_backups(cfg.database))
