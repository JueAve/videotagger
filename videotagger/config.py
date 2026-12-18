"""Konfiguration und plattformabhängige Verzeichnisse (Spezifikation 2.1 und 11).

config.json enthält nur Port, Datenbankpfad und optional den FFmpeg-Pfad.
Alle übrigen Einstellungen liegen in der Datenbank.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

import platformdirs

IS_WINDOWS = sys.platform == "win32"
APP_NAME = "VideoTagger" if IS_WINDOWS else "videotagger"

log = logging.getLogger("videotagger")

DEFAULT_PORT = 8421
OLD_DEFAULT_PORT = 8000  # Standard bis Version 0.1, wird in unveränderten config.json umgestellt


def config_dir() -> Path:
    # Linux: ~/.config/videotagger, Windows: %APPDATA%\VideoTagger
    return Path(platformdirs.user_config_dir(APP_NAME, appauthor=False, roaming=True))


def data_dir() -> Path:
    # Linux: ~/.local/share/videotagger, Windows: %LOCALAPPDATA%\VideoTagger
    return Path(platformdirs.user_data_dir(APP_NAME, appauthor=False, roaming=False))


def log_dir() -> Path:
    if IS_WINDOWS:
        # %LOCALAPPDATA%\VideoTagger\Logs
        return Path(platformdirs.user_log_dir(APP_NAME, appauthor=False))
    # ~/.local/state/videotagger
    return Path(platformdirs.user_state_dir(APP_NAME, appauthor=False))


@dataclass
class Config:
    port: int = DEFAULT_PORT
    database: Path = None  # type: ignore[assignment]
    ffmpeg_path: str | None = None
    log_file: Path | None = None
    config_file: Path | None = None

    def __post_init__(self) -> None:
        if self.database is None:
            self.database = data_dir() / "videos.db"
        self.database = Path(self.database)

    # ----- FFmpeg ---------------------------------------------------------
    def _tool(self, name: str) -> str | None:
        exe = name + (".exe" if IS_WINDOWS else "")
        if self.ffmpeg_path:
            p = Path(self.ffmpeg_path).expanduser()
            candidates = [p / exe] if p.is_dir() else [p.parent / exe]
            for c in candidates:
                if c.is_file():
                    return str(c)
        return shutil.which(name)

    @property
    def ffmpeg(self) -> str | None:
        return self._tool("ffmpeg")

    @property
    def ffprobe(self) -> str | None:
        return self._tool("ffprobe")


def load_config(path: Path | None = None) -> Config:
    """Lädt config.json. Legt beim ersten Start eine Standarddatei an."""
    path = Path(os.environ.get("VIDEOTAGGER_CONFIG") or path or config_dir() / "config.json")
    data: dict = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("config.json nicht lesbar (%s), Standardwerte werden verwendet", exc)
        # Automatisch angelegte config.json der Vorversion auf den neuen Standardport umstellen
        if data == {"port": OLD_DEFAULT_PORT, "database": None, "ffmpeg_path": None}:
            data["port"] = DEFAULT_PORT
            try:
                path.write_text(json.dumps(data, indent=2), encoding="utf-8")
                log.info("Standardport in config.json auf %d geändert", DEFAULT_PORT)
            except OSError:
                pass
    else:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"port": DEFAULT_PORT, "database": None, "ffmpeg_path": None}, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            log.warning("config.json konnte nicht angelegt werden: %s", exc)
    db = data.get("database")
    return Config(
        port=int(data.get("port") or DEFAULT_PORT),
        database=Path(db).expanduser() if db else None,  # type: ignore[arg-type]
        ffmpeg_path=data.get("ffmpeg_path") or None,
        log_file=log_dir() / "videotagger.log",
        config_file=path,
    )


def setup_logging(cfg: Config) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if cfg.log_file:
        try:
            cfg.log_file.parent.mkdir(parents=True, exist_ok=True)
            handlers.append(
                RotatingFileHandler(cfg.log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
            )
        except OSError:
            pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )
