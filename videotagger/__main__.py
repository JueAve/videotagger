"""Start mit: python -m videotagger [--open]"""
from __future__ import annotations

import argparse
import logging
import threading
import webbrowser

import uvicorn

from .app import create_app
from .config import load_config, setup_logging

HOST = "127.0.0.1"  # nur vom eigenen Rechner erreichbar (Spezifikation 10)


def main() -> None:
    parser = argparse.ArgumentParser(prog="videotagger", description="VideoTagger starten")
    parser.add_argument("--open", action="store_true", help="Browser nach dem Start öffnen")
    parser.add_argument("--port", type=int, help="Port (überschreibt config.json)")
    args = parser.parse_args()

    cfg = load_config()
    if args.port:
        cfg.port = args.port
    setup_logging(cfg)
    log = logging.getLogger("videotagger")
    log.info("Datenbank: %s", cfg.database)
    app = create_app(cfg)
    url = f"http://{HOST}:{cfg.port}"
    log.info("VideoTagger läuft unter %s", url)
    if args.open:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    uvicorn.run(app, host=HOST, port=cfg.port, log_level="warning")


if __name__ == "__main__":
    main()
