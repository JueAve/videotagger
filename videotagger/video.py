"""Videoanalyse mit FFprobe und Auslieferungswege (Spezifikation 3.3 und 5.2)."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
import threading
from dataclasses import dataclass

from . import i18n
from .paths import long_path

log = logging.getLogger("videotagger.video")

FINGERPRINT_CHUNK = 4 * 1024 * 1024  # 4 MiB

# Vom Browser abspielbar (Firefox und Chrome)
BROWSER_VIDEO = {"h264", "vp8", "vp9", "av1"}
BROWSER_AUDIO = {"aac", "mp3", "opus", "vorbis"}
# Ohne Neukodierung in fragmentiertes MP4 kopierbar
MP4_COPY_VIDEO = {"h264", "vp9", "av1"}
MP4_COPY_AUDIO = {"aac", "mp3", "opus"}

STREAM_BUFFER = 1024 * 1024
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


def fingerprint(path: str, size: int) -> str:
    """Dateigröße plus SHA-256 über die ersten und letzten 4 MiB."""
    h = hashlib.sha256()
    with open(long_path(path), "rb") as f:
        if size <= 2 * FINGERPRINT_CHUNK:
            h.update(f.read())
        else:
            h.update(f.read(FINGERPRINT_CHUNK))
            f.seek(size - FINGERPRINT_CHUNK)
            h.update(f.read(FINGERPRINT_CHUNK))
    return f"{size}:{h.hexdigest()}"


@dataclass
class ProbeResult:
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    container: str | None = None
    video_codec: str | None = None
    audio_codec: str | None = None


class ProbeError(Exception):
    pass


def probe(ffprobe: str, path: str, timeout: float = 60) -> ProbeResult:
    """Liest Laufzeit, Auflösung, Container und Codecs aus."""
    cmd = [
        ffprobe, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", long_path(path),
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProbeError(str(exc)) from exc
    if proc.returncode != 0:
        raise ProbeError(proc.stderr.decode("utf-8", "replace").strip()[:500])
    try:
        data = json.loads(proc.stdout.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise ProbeError(t("errors.probe_invalid", detail=exc)) from exc

    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    v = next(
        (s for s in streams
         if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")),
        None,
    )
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None and a is None:
        raise ProbeError(t("errors.probe_no_streams"))

    duration = fmt.get("duration") or (v or {}).get("duration")
    try:
        duration_s = float(duration) if duration is not None else None
    except ValueError:
        duration_s = None
    return ProbeResult(
        duration_s=duration_s,
        width=(v or {}).get("width"),
        height=(v or {}).get("height"),
        container=_container_name(fmt.get("format_name"), path),
        video_codec=(v or {}).get("codec_name"),
        audio_codec=(a or {}).get("codec_name"),
    )


def _container_name(format_name: str | None, path: str) -> str | None:
    """FFprobe liefert z. B. 'mov,mp4,m4a,3gp,3g2,mj2' bzw. 'matroska,webm'."""
    if not format_name:
        return None
    ext = os.path.splitext(path)[1].lower()
    if format_name.startswith("mov,mp4"):
        return "mov" if ext == ".mov" else "mp4"
    if format_name == "matroska,webm":
        return "webm" if ext == ".webm" else "matroska"
    return format_name.split(",")[0]


# ---------------------------------------------------------------------------
# Auslieferungswege
# ---------------------------------------------------------------------------
DIRECT, REMUX, TRANSCODE = "direct", "remux", "transcode"


def delivery_mode(container: str | None, video_codec: str | None, audio_codec: str | None) -> str:
    v_ok = video_codec is None or video_codec in BROWSER_VIDEO
    a_ok = audio_codec is None or audio_codec in BROWSER_AUDIO
    if container == "mp4" and video_codec in {"h264", "av1", "vp9"} and audio_codec in {None, "aac", "mp3", "opus"}:
        return DIRECT
    if container == "webm" and video_codec in {"vp8", "vp9", "av1"} and audio_codec in {None, "opus", "vorbis"}:
        return DIRECT
    if v_ok and a_ok and (video_codec is None or video_codec in MP4_COPY_VIDEO) \
            and (audio_codec is None or audio_codec in MP4_COPY_AUDIO):
        return REMUX
    return TRANSCODE


def ffmpeg_stream_args(
    ffmpeg: str, path: str, start: float, video_codec: str | None, audio_codec: str | None
) -> list[str]:
    """Argumentliste für fragmentiertes MP4 auf stdout. Nur betroffene Spuren werden neu kodiert."""
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin"]
    if start > 0:
        args += ["-ss", f"{start:.3f}"]
    args += ["-i", long_path(path), "-map", "0:v:0?", "-map", "0:a:0?", "-sn", "-dn"]
    if video_codec in MP4_COPY_VIDEO:
        args += ["-c:v", "copy"]
    else:
        # Keyframe spätestens alle 50 Bilder: kurze Fragmente und schnelleres Springen
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                 "-g", "50", "-pix_fmt", "yuv420p"]
    if audio_codec in MP4_COPY_AUDIO:
        args += ["-c:a", "copy"]
    else:
        args += ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
    args += [
        "-avoid_negative_ts", "make_zero",
        "-max_muxing_queue_size", "4096",
        # Fragmente höchstens 1 s lang, auch bei langen Keyframe-Abständen im Original.
        # Sonst kommen die Daten in großen Blöcken (oft 10 s) und die Wiedergabe ruckelt.
        "-frag_duration", "1000000",
        "-movflags", "frag_keyframe+empty_moov+default_base_moof",
        "-f", "mp4", "pipe:1",
    ]
    return args


def start_ffmpeg(args: list[str]) -> subprocess.Popen:
    # Aufruf mit Argumentliste, ohne Shell (Spezifikation 10)
    proc = subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=STREAM_BUFFER,
        creationflags=_NO_WINDOW,
    )
    # Fehlermeldungen von FFmpeg (loglevel error) ins Log schreiben
    threading.Thread(target=_log_stderr, args=(proc, args), daemon=True).start()
    return proc


def _log_stderr(proc: subprocess.Popen, args: list[str]) -> None:
    lines = []
    for raw in proc.stderr:
        line = raw.decode("utf-8", "replace").rstrip()
        if line and len(lines) < 20:
            lines.append(line)
    proc.stderr.close()
    code = proc.wait()
    # -9/-15 bzw. 1 nach Abbruch durch uns (Spulen, Seitenwechsel) ist normal
    if lines and code not in (-9, -15):
        log.warning("FFmpeg-Fehler (Exitcode %s) bei %s:\n%s", code, args[args.index("-i") + 1], "\n".join(lines))
