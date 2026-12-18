"""Export als M3U-Playlist oder CSV-Übersicht (Spezifikation 8).

Exportiert werden immer alle Treffer in der gewählten Sortierung. Fehlende
Videos werden nie exportiert, Videodateien werden nicht kopiert.
"""
from __future__ import annotations

import csv
import io
import sqlite3
import unicodedata
from datetime import datetime
from typing import Iterable

from .search import FROM, SearchParams, build_where, order_by
from .tagging import video_tags_for

CSV_COLUMNS = [
    "dateiname", "pfad", "ordner", "groesse_mb", "laufzeit", "aufloesung", "container",
    "video_codec", "audio_codec", "tags", "importdatum", "geaendert", "bewertung",
]

_SELECT = """SELECT v.id, v.filename, v.path, f.path AS folder, v.size_bytes, v.duration_s,
                    v.width, v.height, v.container, v.video_codec, v.audio_codec,
                    v.imported_at, v.mtime, v.rating"""


def rows_for_search(conn: sqlite3.Connection, p: SearchParams) -> list[dict]:
    p = SearchParams(**{**p.__dict__, "missing": False})  # fehlende nie exportieren
    where, params, _unknown = build_where(conn, p)
    rows = conn.execute(f"{_SELECT} {FROM} WHERE {where} ORDER BY {order_by(p)}", params).fetchall()
    return _with_tags(conn, [dict(r) for r in rows])


def rows_for_ids(conn: sqlite3.Connection, ids: Iterable[int]) -> list[dict]:
    """Videos in der Reihenfolge der IDs (z. B. aus der SQL-Konsole), ohne Duplikate."""
    order: list[int] = []
    seen: set[int] = set()
    for i in ids:
        if isinstance(i, int) and i not in seen:
            seen.add(i)
            order.append(i)
    found: dict[int, dict] = {}
    for start in range(0, len(order), 500):
        chunk = order[start:start + 500]
        marks = ",".join("?" * len(chunk))
        for r in conn.execute(
            f"{_SELECT} {FROM} WHERE v.id IN ({marks}) AND v.status != 'missing' AND f.enabled = 1",
            chunk,
        ):
            found[r["id"]] = dict(r)
    return _with_tags(conn, [found[i] for i in order if i in found])


def _with_tags(conn: sqlite3.Connection, rows: list[dict]) -> list[dict]:
    tags = video_tags_for(conn, [r["id"] for r in rows])
    for r in rows:
        r["tags"] = sorted(tags.get(r["id"], []), key=_sort_key)
    return rows


def _sort_key(name: str) -> tuple[str, str]:
    """Alphabetisch wie im Deutschen: „Ärger“ vor „Berge“."""
    base = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return base.casefold(), name


def _clean_line(text: str) -> str:
    return text.replace("\r", " ").replace("\n", " ")


def to_m3u(rows: list[dict]) -> bytes:
    """Erweitertes M3U, UTF-8, absolute Pfade in der Schreibweise des Betriebssystems."""
    lines = ["#EXTM3U"]
    for r in rows:
        secs = int(round(r["duration_s"])) if r["duration_s"] else -1
        lines.append(f"#EXTINF:{secs},{_clean_line(r['filename'])}")
        lines.append(_clean_line(r["path"]))
    return ("\n".join(lines) + "\n").encode("utf-8")


def _hms(seconds: float | None) -> str:
    if seconds is None:
        return ""
    s = int(round(seconds))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _date(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d")
    except ValueError:
        return iso[:10]


def _text(value: str) -> str:
    # Schutz vor Formel-Injektion in Excel/Calc
    if value and value[0] in "=+-@\t\r":
        return "'" + value
    return value


def to_csv(rows: list[dict]) -> bytes:
    """UTF-8 mit BOM, Semikolon als Trennzeichen, Dezimalkomma."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    for r in rows:
        size = f"{r['size_bytes'] / (1024 * 1024):.1f}".replace(".", ",") if r["size_bytes"] is not None else ""
        res = f"{r['width']}x{r['height']}" if r["width"] and r["height"] else ""
        w.writerow([
            _text(r["filename"]),
            r["path"],
            r["folder"] or "",
            size,
            _hms(r["duration_s"]),
            res,
            r["container"] or "",
            r["video_codec"] or "",
            r["audio_codec"] or "",
            _text(", ".join(r["tags"])),
            _date(r["imported_at"]),
            _date(r["mtime"]),
            r["rating"] or "",
        ])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_filename(fmt: str) -> str:
    return f"videotagger-{datetime.now().strftime('%Y-%m-%d-%H%M')}.{fmt}"
