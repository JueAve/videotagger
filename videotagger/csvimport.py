"""Import einer exportierten und bearbeiteten CSV-Übersicht (Gegenstück zu ``playlist.to_csv``).

Übernommen werden nur Tags und Bewertung, alle anderen Spalten dienen der Zuordnung. Zeilen werden
über den Pfad zugeordnet, sonst über Dateiname und Größe (Sammlung liegt inzwischen woanders).
Stammt die CSV von einem anderen Rechner, gibt ``folder_map`` zu jedem Ordner der CSV den Ordner auf
diesem Rechner an; die Pfade werden darauf umgeschrieben, auch zwischen Linux und Windows.
Videos, die noch nicht in der Datenbank stehen, deren Datei aber vorhanden ist, werden als „fehlend“
angelegt; der nächste Scan findet sie über den Pfad und ergänzt alle Eigenschaften.

Videodateien werden nie angefasst, Zeilen die in der CSV fehlen ändern nichts an der Datenbank.
"""
from __future__ import annotations

import base64
import binascii
import csv
import io
import os
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import database as db
from .errors import AppError
from .folders import check_new_path
from .paths import canonical_folder, folder_reachable, is_within, long_path, normkey
from .playlist import CSV_COLUMNS
from .tagging import clean_name, video_tags_for

MODES = ("replace", "add")
MAX_BYTES = 50 * 1024 * 1024
MAX_LISTED = 200  # höchstens so viele Änderungen bzw. Probleme an das Frontend schicken

NOT_FOUND = "Video nicht in der Datenbank gefunden"

# Exportiert wird die Größe in MB mit einer Nachkommastelle
_SIZE_TOLERANCE = 0.051


@dataclass
class _Row:
    line: int
    path: str
    filename: str
    folder: str
    size_mb: float | None
    imported: str
    tags: str | None  # None: Spalte fehlt in der CSV
    rating: str | None
    # Pfad und Ordner wie in der CSV; path und folder werden ggf. auf diesen Rechner umgeschrieben
    csv_path: str = ""
    csv_folder: str = ""


@dataclass
class _Target:
    """Ein Video, das geändert (id gesetzt) oder neu angelegt (id None) wird."""
    row: _Row
    id: int | None
    filename: str
    path: str
    tags_before: list[str] = field(default_factory=list)
    tags_after: list[str] = field(default_factory=list)
    rating_before: int | None = None
    rating_after: int | None = None
    root: str = ""  # Stammverzeichnis eines neuen Videos
    size_bytes: int = 0


class _RowError(Exception):
    """Zeile kann nicht übernommen werden; der Rest der Datei schon."""


# ---------------------------------------------------------------------------
# Datei lesen
# ---------------------------------------------------------------------------
def decode_upload(content: str) -> bytes:
    if len(content) > MAX_BYTES * 4 // 3 + 4:
        raise AppError(413, "Die CSV-Datei ist zu groß (höchstens 50 MB).")
    try:
        return base64.b64decode(content, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AppError(400, "Die Datei konnte nicht übertragen werden.") from exc


def _decode(data: bytes) -> tuple[str, bool]:
    """Text und ob er in UTF-8/UTF-16 vorlag. Excel speichert „CSV“ sonst als Windows-1252."""
    try:
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            return data.decode("utf-16"), True
        return data.decode("utf-8-sig"), True
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252"), False
    except UnicodeDecodeError as exc:
        raise AppError(400, "Die Datei ist keine lesbare CSV-Datei. Bitte als „CSV UTF-8“ speichern.") from exc


def _unescape(value: str) -> str:
    """Nimmt den Schutz vor Formel-Injektion aus dem Export wieder weg."""
    return value[1:] if len(value) > 1 and value[0] == "'" and value[1] in "=+-@\t\r" else value


def _header(cells: list[str]) -> list[str]:
    return [c.strip().lstrip("\ufeff").casefold() for c in cells]


def _size(value: str) -> float | None:
    value = re.sub(r"\s", "", value)
    if "," in value:
        value = value.replace(".", "").replace(",", ".")
    try:
        return float(value)
    except ValueError:
        return None


def _basename(path: str) -> str:
    """Dateiname auch für Pfade des jeweils anderen Betriebssystems."""
    return re.split(r"[\\/]", path)[-1]


def parse(data: bytes) -> tuple[list[_Row], bool]:
    text, unicode_ok = _decode(data)
    if "\0" in text:
        raise AppError(400, "Die Datei ist keine CSV-Datei.")
    lines = text.splitlines()
    first = 0
    forced = None
    # „sep=;“ schreibt Excel bzw. mancher Nutzer als erste Zeile
    if lines and (m := re.fullmatch(r'"?sep=(.)"?', lines[0].strip(), re.IGNORECASE)):
        forced, first = m.group(1), 1
        text = text.split("\n", 1)[1] if "\n" in text else ""
    head = lines[first] if len(lines) > first else ""
    delimiter = forced or max(
        ";,\t", key=lambda d: len(set(_header(next(csv.reader([head], delimiter=d), []))) & set(CSV_COLUMNS)))

    rows: list[_Row] = []
    # Zeilennummer wie in der Tabellenkalkulation, auch bei Umbrüchen innerhalb einer Zelle
    line = first
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        header = _header(next(reader, []))
        line += 1
        _check_header(header)
        index = {name: header.index(name) for name in CSV_COLUMNS if name in header}

        for cells in reader:
            line += 1
            if not any(c.strip() for c in cells):
                continue

            def cell(name: str) -> str:
                # Excel lässt leere Zellen am Zeilenende teilweise weg
                i = index.get(name)
                return cells[i] if i is not None and i < len(cells) else ""

            path = cell("pfad").strip()
            folder = cell("ordner").strip()
            rows.append(_Row(
                line=line,
                path=path,
                filename=_basename(path) if path else _unescape(cell("dateiname").strip()),
                folder=folder,
                size_mb=_size(cell("groesse_mb")),
                imported=cell("importdatum").strip(),
                tags=_unescape(cell("tags").strip()) if "tags" in index else None,
                rating=cell("bewertung").strip() if "bewertung" in index else None,
                csv_path=path,
                csv_folder=folder,
            ))
    except csv.Error as exc:
        raise AppError(400, f"Die CSV-Datei ist nach Zeile {line} beschädigt, vermutlich fehlt ein "
                            f"Anführungszeichen.") from exc
    if not rows:
        raise AppError(400, "Die CSV-Datei enthält keine Videos.")
    return rows, unicode_ok


def _check_header(header: list[str]) -> None:
    double = [c for c in CSV_COLUMNS if header.count(c) > 1]
    if double:
        raise AppError(400, f"Die Spalte „{double[0]}“ kommt mehrfach vor.")
    if "pfad" not in header and not {"dateiname", "groesse_mb"} <= set(header):
        raise AppError(400, "Das ist keine exportierte CSV-Datei: In der ersten Zeile fehlt die Spalte „pfad“ "
                            "(oder „dateiname“ zusammen mit „groesse_mb“).")
    if "tags" not in header and "bewertung" not in header:
        raise AppError(400, "Die CSV-Datei enthält weder die Spalte „tags“ noch „bewertung“.")


def split_tags(text: str, current: list[str]) -> list[str]:
    """Zerlegt die Tag-Liste einer Zelle.

    Tags mit Komma stehen im Export in Anführungszeichen. Ältere Exporte kennen das nicht, deshalb
    werden auch Tags mit Komma erkannt, die das Video bereits hat (``current``).
    """
    parts: list[tuple[str, bool]] = []
    pos = 0
    pattern = re.compile(r'\s*(?:"([^"]*)"\s*(?=,|$)|([^,]*))(?:,|$)')
    while pos < len(text):
        m = pattern.match(text, pos)
        quoted = m.group(1) is not None
        parts.append((" ".join((m.group(1) if quoted else m.group(2)).split("\n")).strip(), quoted))
        pos = m.end()

    with_comma = {re.sub(r"\s*,\s*", ",", t).casefold(): t for t in current if "," in t}
    result: list[str] = []
    i = 0
    while i < len(parts):
        name, size = parts[i][0], 1
        for end in range(len(parts), i + 1, -1) if with_comma else ():
            if any(quoted for _, quoted in parts[i:end]):
                continue
            known = with_comma.get(",".join(p for p, _ in parts[i:end]).casefold())
            if known:
                name, size = known, end - i
                break
        if name:
            result.append(name)
        i += size
    return result


def _parse_rating(value: str) -> int | None:
    if not value:
        return None
    m = re.fullmatch(r"([0-5])(?:[.,]0+)?", value)
    if m is None:
        raise _RowError(f"Ungültige Bewertung „{value}“, erlaubt sind 1 bis 5 oder leer")
    return int(m.group(1)) or None


def _imported_at(value: str) -> str:
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(value, fmt).astimezone(timezone.utc).isoformat()
        except (ValueError, OSError, OverflowError):
            continue
    return db.now_iso()


# ---------------------------------------------------------------------------
# Zuordnen und Änderungen berechnen
# ---------------------------------------------------------------------------
def _name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def _relative_parts(path: str, folder: str) -> list[str] | None:
    """Pfadteile unterhalb von folder; beide in der Schreibweise des Rechners, der exportiert hat."""
    if folder.startswith("/"):  # Linux: „\\“ ist ein normales Zeichen in Dateinamen
        parts, root = path.split("/"), folder.rstrip("/").split("/")
        same = parts[:len(root)] == root
    else:
        parts, root = re.split(r"[\\/]", path), re.split(r"[\\/]", folder.rstrip("\\/"))
        same = [p.casefold() for p in parts[:len(root)]] == [p.casefold() for p in root]
    rest = parts[len(root):]
    return rest if same and rest and ".." not in rest else None


def _map_folders(rows: list[_Row], folder_map: dict[str, str]) -> list[dict]:
    """Schreibt die Pfade auf die Ordner dieses Rechners um und beschreibt jeden Ordner der CSV."""
    result: dict[str, dict] = {}
    for row in rows:
        if not row.csv_folder:
            continue
        info = result.get(row.csv_folder)
        if info is None:
            info = result[row.csv_folder] = _folder_info(row.csv_folder, folder_map.get(row.csv_folder, "").strip())
        info["videos"] += 1
        if not info["mapped"]:
            continue
        rest = _relative_parts(row.path, row.csv_folder) if row.path else [row.filename]
        if rest:
            row.folder = info["target"]
            row.path = os.path.join(info["target"], *rest)
    return list(result.values())


def _folder_info(csv_folder: str, wanted: str) -> dict:
    info = {"csv": csv_folder, "target": wanted, "mapped": False, "videos": 0, "found": 0, "error": None}
    if not wanted:
        if os.path.isabs(csv_folder) and folder_reachable(csv_folder):
            info["target"] = csv_folder
        else:
            info["error"] = "Diesen Ordner gibt es hier nicht. Bitte angeben, wo die Videos auf diesem Rechner liegen."
        return info
    path = os.path.expanduser(wanted)
    if not os.path.isabs(path):
        info["error"] = "Bitte einen absoluten Pfad angeben."
    elif "\0" in path or not folder_reachable(path):
        info["error"] = "Der Ordner existiert nicht oder ist nicht erreichbar."
    else:
        info["target"], info["mapped"] = canonical_folder(path), True
    return info


def _common_tail(a: str, b: str) -> int:
    """Anzahl gleicher Pfadteile von hinten, unabhängig vom Betriebssystem."""
    count = 0
    for x, y in zip(reversed(re.split(r"[\\/]+", a)), reversed(re.split(r"[\\/]+", b))):
        if _name_key(x) != _name_key(y):
            break
        count += 1
    return count


class _Matcher:
    def __init__(self, conn: sqlite3.Connection, rows: list[_Row]):
        self.conn = conn
        self.by_path: dict[str, sqlite3.Row] = {}
        self.by_name: dict[str, list[sqlite3.Row]] = {}
        csv_paths = {normkey(r.path) for r in rows if r.path}
        for v in conn.execute("SELECT id, path, filename, size_bytes, status, rating FROM videos"):
            key = normkey(v["path"])
            self.by_path[key] = v
            # Videos mit eigener Zeile in der CSV kommen für andere Zeilen nicht in Frage
            if v["status"] != "missing" and key not in csv_paths:
                self.by_name.setdefault(_name_key(v["filename"]), []).append(v)
        self.roots = [r["path"] for r in conn.execute("SELECT path FROM folders")]
        self.extensions = {e.lower() for e in db.get_setting(conn, "extensions")}
        self.new_roots: list[str] = []
        self._csv_roots: dict[str, str | _RowError] = {}

    def find(self, row: _Row) -> tuple[_Target, bool]:
        """Ziel der Zeile und ob es nur über Name und Größe gefunden wurde."""
        if row.path and (v := self.by_path.get(normkey(row.path))):
            return self._existing(row, v), False
        problem = None
        if row.path:
            try:
                target = self._new(row)
                if target is not None:
                    return target, False
            except _RowError as exc:
                problem = exc
        v = self._by_name(row)
        if v is not None:
            return self._existing(row, v), True
        if problem is None and row.path != row.csv_path:
            problem = _RowError(f"Datei nicht vorhanden: {row.path}")
        raise problem or _RowError(NOT_FOUND)

    @staticmethod
    def _existing(row: _Row, v: sqlite3.Row) -> _Target:
        return _Target(row, v["id"], v["filename"], v["path"], rating_before=v["rating"])

    def _by_name(self, row: _Row) -> sqlite3.Row | None:
        if row.size_mb is None:
            return None
        found = [v for v in self.by_name.get(_name_key(row.filename), [])
                 if abs(v["size_bytes"] / (1024 * 1024) - row.size_mb) <= _SIZE_TOLERANCE]
        if len(found) < 2:
            return found[0] if found else None
        # Mehrere gleiche Dateien: der Eintrag mit den meisten gleichen Unterordnern, wenn eindeutig
        ranked = sorted(((_common_tail(row.path, v["path"]), v["id"], v) for v in found), reverse=True)
        if ranked[0][0] == ranked[1][0]:
            raise _RowError("Mehrere Videos mit diesem Namen und dieser Größe, Zuordnung nicht eindeutig")
        return ranked[0][2]

    def _new(self, row: _Row) -> _Target | None:
        """Noch unbekanntes Video, dessen Datei vorhanden ist; None, wenn es sie hier nicht gibt."""
        if not os.path.isabs(row.path):
            return None
        path = os.path.normpath(row.path)
        root = next((r for r in self.roots if is_within(path, r)), None)
        if root is None:
            if not row.folder or not os.path.isabs(row.folder) or not is_within(path, row.folder):
                return None
            root = self._csv_root(row.folder)
            if root is None:
                return None
            path = os.path.join(root, os.path.relpath(path, os.path.normpath(row.folder)))
            if v := self.by_path.get(normkey(path)):  # Ordner war über einen Link angegeben
                return self._existing(row, v)
        try:
            st = os.stat(long_path(path))
        except (OSError, ValueError):
            return None
        if not os.path.isfile(long_path(path)):
            return None
        if os.path.splitext(path)[1].lower() not in self.extensions:
            raise _RowError("Dateiendung ist in den Einstellungen nicht eingetragen")
        return _Target(row, None, os.path.basename(path), path, root=root, size_bytes=st.st_size)

    def _csv_root(self, folder: str) -> str | None:
        """Stammverzeichnis aus der Spalte „ordner“, das noch eingetragen werden muss."""
        if folder not in self._csv_roots:
            result: str | _RowError | None = None
            if folder_reachable(folder):
                try:
                    result = check_new_path(self.conn, folder)
                    known = next((r for r in self.new_roots if normkey(r) == normkey(result)), None)
                    if known is None and any(is_within(result, r) or is_within(r, result) for r in self.new_roots):
                        result = _RowError(f"Der Ordner {folder} überschneidet sich mit einem anderen Ordner der CSV")
                    else:
                        result = known or result
                except AppError as exc:
                    result = _RowError(exc.message.rstrip("."))
            self._csv_roots[folder] = result
        result = self._csv_roots[folder]
        if isinstance(result, _RowError):
            raise result
        return result

    def use_root(self, root: str) -> None:
        if root not in self.roots and root not in self.new_roots:
            self.new_roots.append(root)


@dataclass
class _Plan:
    targets: list[_Target]
    problems: list[dict]
    new_tags: list[str]
    new_folders: list[str]
    folders: list[dict]
    by_name: int
    rows: int
    unicode_ok: bool


def _resolve_tags(names: list[str], known: dict[str, str], pending: dict[str, str]) -> list[str]:
    result: dict[str, str] = {}
    for name in names:
        key = name.casefold()
        if key not in known and key not in pending:
            try:
                pending[key] = clean_name(name)
            except AppError as exc:
                raise _RowError(f"Tag „{name[:80]}“: {exc.message.rstrip('.')}") from exc
        result.setdefault(key, known.get(key) or pending[key])
    return list(result.values())


def _build_plan(conn: sqlite3.Connection, data: bytes, mode: str, folder_map: dict[str, str]) -> _Plan:
    if mode not in MODES:
        raise AppError(400, f"Unbekannte Importart: {mode}")
    rows, unicode_ok = parse(data)
    folders = _map_folders(rows, folder_map)
    by_folder = {f["csv"]: f for f in folders}
    matcher = _Matcher(conn, rows)
    problems: list[dict] = []

    def problem(row: _Row, message: str) -> None:
        problems.append({"line": row.line, "name": row.csv_path or row.filename, "message": message})

    matched: list[tuple[_Target, bool]] = []
    first_line: dict[str, int] = {}
    for row in rows:
        try:
            target, via_name = matcher.find(row)
        except _RowError as exc:
            problem(row, str(exc))
            continue
        if row.csv_folder:
            by_folder[row.csv_folder]["found"] += 1
        key = normkey(target.path)
        if key in first_line:
            problem(row, f"Video kommt mehrfach vor, es gilt Zeile {first_line[key]}")
            continue
        first_line[key] = row.line
        matched.append((target, via_name))

    current = video_tags_for(conn, [t.id for t, _ in matched if t.id is not None])
    known = {r["name"].casefold(): r["name"] for r in conn.execute("SELECT name FROM tags")}
    new_tags: dict[str, str] = {}
    targets: list[_Target] = []
    by_name = 0
    for t, via_name in matched:
        t.tags_before = current.get(t.id, []) if t.id is not None else []
        pending = dict(new_tags)
        try:
            tags = None if t.row.tags is None else _resolve_tags(
                split_tags(t.row.tags, t.tags_before), known, pending)
            rating = t.rating_before if t.row.rating is None else _parse_rating(t.row.rating)
        except _RowError as exc:
            problem(t.row, str(exc))
            continue
        new_tags = pending
        if tags is None:
            t.tags_after = t.tags_before
        elif mode == "add":
            t.tags_after = t.tags_before + [n for n in tags if n not in t.tags_before]
        else:
            t.tags_after = tags
        t.rating_after = t.rating_before if mode == "add" and t.rating_before is not None else rating
        if t.id is None:
            matcher.use_root(t.root)
        targets.append(t)
        by_name += via_name
    problems.sort(key=lambda p: p["line"])
    return _Plan(targets, problems, sorted(new_tags.values(), key=str.casefold), matcher.new_roots,
                 folders, by_name, len(rows), unicode_ok)


def _summary(plan: _Plan) -> dict:
    changes = []
    totals = {"tags_added": 0, "tags_removed": 0, "ratings_set": 0, "ratings_removed": 0}
    created = changed = 0
    for t in plan.targets:
        added = [n for n in t.tags_after if n not in t.tags_before]
        removed = [n for n in t.tags_before if n not in t.tags_after]
        rated = t.rating_before != t.rating_after
        if t.id is None:
            created += 1
        elif added or removed or rated:
            changed += 1
        else:
            continue
        totals["tags_added"] += len(added)
        totals["tags_removed"] += len(removed)
        if rated:
            totals["ratings_set" if t.rating_after else "ratings_removed"] += 1
        if len(changes) < MAX_LISTED:
            changes.append({"line": t.row.line, "filename": t.filename, "path": t.path, "new": t.id is None,
                            "tags_added": added, "tags_removed": removed,
                            "rating_before": t.rating_before, "rating_after": t.rating_after})
    return {
        "rows": plan.rows,
        "created": created,
        "changed": changed,
        "unchanged": len(plan.targets) - created - changed,
        "matched_by_name": plan.by_name,
        **totals,
        "new_tags": plan.new_tags,
        "new_folders": plan.new_folders,
        "folders": plan.folders,
        "changes": changes,
        "problems": plan.problems[:MAX_LISTED],
        "problem_count": len(plan.problems),
        "not_found": sum(p["message"] == NOT_FOUND for p in plan.problems),
        "unicode": plan.unicode_ok,
    }


def preview(conn: sqlite3.Connection, data: bytes, mode: str = "replace",
            folder_map: dict[str, str] | None = None) -> dict:
    """Was der Import ändern würde, ohne etwas zu schreiben."""
    return _summary(_build_plan(conn, data, mode, folder_map or {}))


def apply(conn: sqlite3.Connection, data: bytes, mode: str = "replace",
          folder_map: dict[str, str] | None = None) -> dict:
    """Führt den Import in einer einzigen Transaktion aus: ganz oder gar nicht."""
    try:
        conn.execute("BEGIN IMMEDIATE")
        plan = _build_plan(conn, data, mode, folder_map or {})
        _write(conn, plan)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return _summary(plan)


def _write(conn: sqlite3.Connection, plan: _Plan) -> None:
    now = db.now_iso()
    conn.executemany("INSERT INTO folders(path, enabled, added_at) VALUES (?, 1, ?)",
                     [(p, now) for p in plan.new_folders])
    conn.executemany("INSERT INTO tags(name, created_at) VALUES (?, ?)", [(n, now) for n in plan.new_tags])
    folder_ids = {r["path"]: r["id"] for r in conn.execute("SELECT id, path FROM folders")}
    tag_ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM tags")}
    for t in plan.targets:
        vid = t.id
        if vid is None:
            # Ohne mtime und Fingerabdruck: der nächste Scan erfasst die Datei vollständig
            vid = conn.execute(
                "INSERT INTO videos(folder_id, path, filename, size_bytes, status, imported_at, rating) "
                "VALUES (?, ?, ?, ?, 'missing', ?, ?)",
                (folder_ids[t.root], t.path, t.filename, t.size_bytes, _imported_at(t.row.imported), t.rating_after),
            ).lastrowid
        elif t.rating_before != t.rating_after:
            conn.execute("UPDATE videos SET rating = ? WHERE id = ?", (t.rating_after, vid))
        conn.executemany("DELETE FROM video_tags WHERE video_id = ? AND tag_id = ?",
                         [(vid, tag_ids[n]) for n in t.tags_before if n not in t.tags_after])
        conn.executemany("INSERT INTO video_tags(video_id, tag_id, added_at) VALUES (?, ?, ?)",
                         [(vid, tag_ids[n], now) for n in t.tags_after if n not in t.tags_before])
