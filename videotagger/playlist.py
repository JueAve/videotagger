"""Export als M3U-Playlist oder CSV-Übersicht (Spezifikation 8).

Exportiert werden immer alle Treffer in der gewählten Sortierung. Fehlende
Videos werden nie exportiert, Videodateien werden nicht kopiert.
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3
import unicodedata
from datetime import datetime
from typing import Iterable
from urllib.parse import quote

from . import i18n
from .search import FROM, RATING_RE, SearchParams, SearchSyntaxError, build_where, order_by, tokenize
from .tagging import video_tags_for

CSV_COLUMNS = [
    "dateiname", "pfad", "ordner", "groesse_mb", "laufzeit", "aufloesung", "container",
    "video_codec", "audio_codec", "tags", "importdatum", "geaendert", "bewertung",
    "erstellt",
]

_SELECT = """SELECT v.id, v.filename, v.path, f.path AS folder, v.size_bytes, v.duration_s,
                    v.width, v.height, v.container, v.video_codec, v.audio_codec,
                    v.imported_at, v.file_last_change_at, v.rating, v.file_created_at"""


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


def _tag(name: str) -> str:
    """Tags mit Komma in Anführungszeichen, damit sie beim Import ein Tag bleiben."""
    return f'"{name}"' if "," in name else name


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
            _text(", ".join(_tag(t) for t in r["tags"])),
            _date(r["imported_at"]),
            _date(r["file_last_change_at"]),
            r["rating"] or "",
            _date(r["file_created_at"]),
        ])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _table_cell(value) -> object:
    if value is None:
        return ""
    if isinstance(value, float):
        return str(value).replace(".", ",")
    return _text(value) if isinstance(value, str) else value


def table_to_csv(columns: list[str], rows: list[list]) -> bytes:
    """Beliebige Tabelle (Ergebnis der SQL-Konsole ohne Videos) im selben CSV-Format wie to_csv."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow([_text(c) for c in columns])
    w.writerows([_table_cell(v) for v in row] for row in rows)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


MAX_NAME_LEN = 120
_RATING_OPS = [(">=", "gte"), ("<=", "lte"), (">", "gt"), ("<", "lt")]
_UMLAUTE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def _rating_words(spec: str) -> str:
    """bewertung:>3 → „Bewertung_groesser_3“, bewertung:3-5 → „Bewertung_3_bis_5“ (je nach Sprache)."""
    spec = spec.strip().replace(" ", "")
    for op, name in _RATING_OPS:
        if spec.startswith(op):
            return i18n.t(f"export.rating_{name}", value=spec[len(op):])
    if spec.endswith("+"):
        return i18n.t("export.rating_gte", value=spec[:-1])
    low, dash, high = spec.partition("-")
    if dash:
        return i18n.t("export.rating_range", low=low, high=high)
    return i18n.t("export.rating", value=spec)


def name_from_query(q: str) -> str:
    """Lesbarer Dateiname (ohne Endung) aus dem Suchausdruck, z. B.
    „bewertung:>3 AND ABC“ → „Bewertung_groesser_3_AND_ABC“. Leer, wenn nichts übrig bleibt."""
    try:
        words = []
        for t in tokenize(q):
            if t.kind in ("AND", "OR", "NOT"):
                words.append(t.value.upper())
            elif t.kind == "RATING":
                words.append(_rating_words(RATING_RE.match(t.value).group(1)))
            elif t.kind == "TAG":
                words.append(t.value)
        text = " ".join(words)
    except SearchSyntaxError:
        text = q
    # In Dateinamen unter Windows und Linux verbotene oder störende Zeichen
    text = re.sub(r'[<>:"/\\|?*()\x00-\x1f\s]+', "_", text.translate(_UMLAUTE))
    text = re.sub(r"_+", "_", text).strip("._ ")
    return text[:MAX_NAME_LEN].rstrip("._ ")


def _ascii(name: str) -> str:
    """Ersatzname nur aus ASCII-Zeichen für ältere Programme."""
    base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9._+=,-]", "_", base)).strip("._") or "videotagger"


def export_filename(fmt: str, q: str = "") -> str:
    """Dateiname des Exports: aus der Suchanfrage, sonst „videotagger-<Datum>-<Uhrzeit>“."""
    base = name_from_query(q) or f"videotagger-{datetime.now().strftime('%Y-%m-%d-%H%M')}"
    return f"{base}.{fmt}"


def content_disposition(filename: str) -> str:
    """Header für den Download, auch mit Tags in Nicht-ASCII-Schrift (RFC 6266/5987)."""
    if filename.isascii():
        return f'attachment; filename="{filename}"'
    stem, _, ext = filename.rpartition(".")
    return f'attachment; filename="{_ascii(stem)}.{ext}"; filename*=UTF-8\'\'{quote(filename, safe="")}'
