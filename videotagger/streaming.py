"""FFmpeg-Streams für Remux und Transkodierung (Spezifikation 5.2).

Pro Browser-Tab läuft höchstens ein FFmpeg-Prozess. Er wird beendet, sobald die
Verbindung abbricht, neu gesprungen wird oder das Video wechselt.
"""
from __future__ import annotations

import asyncio
import logging
import subprocess
import threading
from typing import AsyncIterator

from .video import start_ffmpeg

log = logging.getLogger("videotagger.streaming")

CHUNK = 256 * 1024


def _stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()  # plattformunabhängig, keine Unix-Signale
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
    if proc.stdout:
        try:
            proc.stdout.close()
        except OSError:
            pass


class StreamRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._procs: dict[str, subprocess.Popen] = {}

    def stop_tab(self, tab: str) -> bool:
        with self._lock:
            proc = self._procs.pop(tab, None)
        if proc is None:
            return False
        _stop(proc)
        return True

    def stop_all(self) -> None:
        with self._lock:
            procs = list(self._procs.values())
            self._procs.clear()
        for p in procs:
            _stop(p)

    def active(self) -> int:
        with self._lock:
            return sum(1 for p in self._procs.values() if p.poll() is None)

    def start(self, tab: str, args: list[str]) -> subprocess.Popen:
        self.stop_tab(tab)
        proc = start_ffmpeg(args)
        with self._lock:
            old = self._procs.get(tab)
            self._procs[tab] = proc
        if old is not None and old is not proc:
            _stop(old)
        return proc

    async def iterate(self, tab: str, proc: subprocess.Popen) -> AsyncIterator[bytes]:
        try:
            while True:
                data = await asyncio.to_thread(proc.stdout.read, CHUNK)  # type: ignore[union-attr]
                if not data:
                    break
                yield data
        finally:
            with self._lock:
                if self._procs.get(tab) is proc:
                    del self._procs[tab]
            await asyncio.to_thread(_stop, proc)
