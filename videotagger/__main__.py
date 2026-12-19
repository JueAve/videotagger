"""Start mit: python -m videotagger [--open]"""
from __future__ import annotations

import argparse
import logging
import socket
import sys
import json
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from . import __version__
from .app import code_fingerprint, create_app
from .config import load_config, setup_logging

HOST = "127.0.0.1"  # nur vom eigenen Rechner erreichbar (Spezifikation 10)


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        # Wie Uvicorn: Port aus TIME_WAIT nach einem Neustart gilt als frei.
        # Unter Windows bedeutet SO_REUSEADDR etwas anderes (Port teilen), dort nicht setzen.
        if sys.platform != "win32":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((HOST, port))
        except OSError:
            return False
        return True


def _running_videotagger(port: int) -> dict | None:
    """Angaben von /api/system, wenn auf dem Port bereits ein VideoTagger antwortet, sonst None."""
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/system", timeout=2) as r:
            info = json.load(r)
    except Exception:
        return None
    return info if isinstance(info, dict) and "version" in info else None


def _stop_running(port: int) -> bool:
    """Laufenden VideoTagger über /api/shutdown beenden und warten, bis der Port frei ist."""
    origin = f"http://{HOST}:{port}"
    req = urllib.request.Request(
        f"{origin}/api/shutdown", data=b"{}", method="POST",
        headers={"Content-Type": "application/json", "Origin": origin},
    )
    try:
        with urllib.request.urlopen(req, timeout=5):
            pass
    except Exception:
        return False
    for _ in range(50):
        if _port_free(port):
            return True
        time.sleep(0.2)
    return False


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
    url = f"http://{HOST}:{cfg.port}"
    if not _port_free(cfg.port):
        running = _running_videotagger(cfg.port)
        if running and running.get("version") == __version__ and running.get("build") == code_fingerprint():
            # Zweiter Start desselben Stands (z. B. Doppelklick aufs AppImage): nur den Browser öffnen
            log.info("VideoTagger läuft bereits unter %s", url)
            if args.open:
                webbrowser.open(url)
            return
        if running:
            # Anderer Stand (z. B. altes AppImage oder Start vor „git pull“): beenden und diesen starten
            log.info("Unter %s läuft noch ein anderer Stand von VideoTagger (Version %s), er wird beendet",
                     url, running.get("version"))
            if not _stop_running(cfg.port):
                log.error("Der laufende VideoTagger ließ sich nicht beenden. Bitte unter Einstellungen "
                          "„VideoTagger beenden“ wählen und danach neu starten.")
                sys.exit(1)
        else:
            log.error(
                "Port %d ist bereits belegt. Anderen Port in %s eintragen oder mit --port starten, "
                "z. B.: python -m videotagger --port 8422", cfg.port, cfg.config_file or "config.json",
            )
            sys.exit(1)
    app = create_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=cfg.port, log_level="warning"))
    app.state.request_shutdown = lambda: setattr(server, "should_exit", True)
    log.info("VideoTagger läuft unter %s", url)
    if args.open:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    server.run()
    log.info("VideoTagger beendet")


if __name__ == "__main__":
    main()
