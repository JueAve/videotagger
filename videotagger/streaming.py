"""FFmpeg-Streams für Remux und Transkodierung (Spezifikation 5.2).

Pro Browser-Tab läuft höchstens ein FFmpeg-Prozess. Er wird beendet, sobald die
Verbindung abbricht, neu gesprungen wird oder das Video wechselt.
"""
from __future__ import annotations

import asyncio
import logging
import queue
import subprocess
import threading
from typing import AsyncIterator

from .video import start_ffmpeg

log = logging.getLogger("videotagger.streaming")

CHUNK = 256 * 1024
# Bis zu 64 × 256 KB (16 MB) werden zwischengepuffert, danach bremst FFmpeg.
QUEUE_CHUNKS = 64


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
        """Liefert die Ausgabe von FFmpeg an den Browser.

        Ein eigener Lese-Thread leert die Pipe ständig. Unter Windows ist der
        Pipe-Puffer nur 4 KB groß: Ohne diesen Thread wartet FFmpeg bei jedem
        Senden an den Browser und liefert die Daten zu langsam.
        """
        chunks: queue.Queue[bytes | None] = queue.Queue(maxsize=QUEUE_CHUNKS)
        stop = threading.Event()

        def reader() -> None:
            try:
                while not stop.is_set():
                    data = proc.stdout.read(CHUNK)  # type: ignore[union-attr]
                    if not data:
                        break
                    while not stop.is_set():
                        try:
                            chunks.put(data, timeout=0.5)
                            break
                        except queue.Full:
                            continue
            except (OSError, ValueError):
                pass
            finally:
                try:
                    chunks.put_nowait(None)
                except queue.Full:
                    pass

        thread = threading.Thread(target=reader, name=f"stream-{tab}", daemon=True)
        thread.start()
        try:
            while True:
                try:
                    data = chunks.get_nowait()
                except queue.Empty:
                    data = await asyncio.to_thread(chunks.get)
                if data is None:
                    break
                yield data
        finally:
            stop.set()
            with self._lock:
                if self._procs.get(tab) is proc:
                    del self._procs[tab]
            await asyncio.to_thread(_stop, proc)
