"""Tag-Suche (Spezifikation 7.1 und 7.2).

Der Suchausdruck wird in einen Syntaxbaum übersetzt und daraus parametrisiertes
SQL erzeugt. Benutzereingaben werden nie direkt in SQL eingesetzt.

Grammatik (Rangfolge NICHT vor UND vor ODER):

    oder    := und ( ODER und )*
    und     := nicht ( UND nicht )*
    nicht   := NICHT nicht | primaer
    primaer := "(" oder ")" | TAG
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Union

from . import i18n
from .errors import AppError
from .tagging import video_tags_for

OPERATORS = {
    "UND": "AND", "AND": "AND",
    "ODER": "OR", "OR": "OR",
    "NICHT": "NOT", "NOT": "NOT",
}
MAX_DEPTH = 64

# Bewertungsbedingung in der Suchsyntax, z. B. bewertung:3, bewertung:3-5, bewertung:>=4, bewertung:keine
RATING_RE = re.compile(r"^(?:bewertung|rating|sterne):(.*)$", re.IGNORECASE)


def parse_rating(spec: str) -> tuple[int, int] | None:
    """Wandelt eine Bewertungsangabe in einen Bereich (von, bis) um.
    None bedeutet „nicht bewertet“. Ungültige Angaben lösen ValueError aus."""
    spec = spec.strip().lower().replace(" ", "")
    if spec in ("keine", "none", "0", "ohne"):
        return None
    m = re.fullmatch(r"([1-5])", spec)
    if m:
        n = int(m.group(1))
        return n, n
    m = re.fullmatch(r"([1-5])-([1-5])", spec)
    if m and int(m.group(1)) <= int(m.group(2)):
        return int(m.group(1)), int(m.group(2))
    m = re.fullmatch(r"(>=|<=|>|<)([0-5])|([1-5])\+", spec)
    if m:
        if m.group(3):
            return int(m.group(3)), 5
        op, n = m.group(1), int(m.group(2))
        lo, hi = {">=": (n, 5), ">": (n + 1, 5), "<=": (1, n), "<": (1, n - 1)}[op]
        lo = max(lo, 1)
        if lo <= hi <= 5:
            return lo, hi
    raise ValueError(spec)


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------
@dataclass
class Token:
    kind: str  # LPAREN, RPAREN, AND, OR, NOT, TAG, END
    value: str
    start: int
    end: int


class SearchSyntaxError(Exception):
    def __init__(self, message: str, start: int, end: int):
        super().__init__(message)
        self.message = message
        self.start = start
        self.end = end


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c == "(":
            tokens.append(Token("LPAREN", c, i, i + 1))
            i += 1
        elif c == ")":
            tokens.append(Token("RPAREN", c, i, i + 1))
            i += 1
        elif c == '"':
            end = text.find('"', i + 1)
            if end == -1:
                raise SearchSyntaxError(i18n.t("query_errors.quote_open"), i, n)
            name = text[i + 1:end].strip()
            if not name:
                raise SearchSyntaxError(i18n.t("query_errors.quote_empty"), i, end + 1)
            tokens.append(Token("TAG", name, i, end + 1))
            i = end + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '()"':
                j += 1
            word = text[i:j]
            op = OPERATORS.get(word.upper())
            if op is None and RATING_RE.match(word):
                op = "RATING"
            tokens.append(Token(op or "TAG", word, i, j))
            i = j
    tokens.append(Token("END", "", n, n))
    return tokens


# ---------------------------------------------------------------------------
# Syntaxbaum
# ---------------------------------------------------------------------------
@dataclass
class TagNode:
    name: str
    start: int
    end: int
    tag_id: int | None = None


@dataclass
class RatingNode:
    low: int | None  # None = nicht bewertet
    high: int | None


@dataclass
class NotNode:
    child: "Node"


@dataclass
class BinNode:
    op: str  # AND oder OR
    children: list["Node"] = field(default_factory=list)


Node = Union[TagNode, RatingNode, NotNode, BinNode]


class Parser:
    def __init__(self, text: str):
        self.tokens = tokenize(text)
        self.pos = 0
        self.depth = 0

    @property
    def tok(self) -> Token:
        return self.tokens[self.pos]

    def advance(self) -> Token:
        t = self.tokens[self.pos]
        self.pos += 1
        return t

    def parse(self) -> Node | None:
        if self.tok.kind == "END":
            return None
        node = self.parse_or()
        if self.tok.kind != "END":
            t = self.tok
            if t.kind == "RPAREN":
                raise SearchSyntaxError(i18n.t("query_errors.paren_unopened"), t.start, t.end)
            prev = self.tokens[self.pos - 1]
            raise SearchSyntaxError(
                i18n.t("query_errors.operator_missing", left=prev.value, right=t.value),
                prev.start, t.end,
            )
        return node

    def parse_or(self) -> Node:
        children = [self.parse_and()]
        while self.tok.kind == "OR":
            self.advance()
            children.append(self.parse_and())
        return children[0] if len(children) == 1 else BinNode("OR", children)

    def parse_and(self) -> Node:
        children = [self.parse_not()]
        while self.tok.kind == "AND":
            self.advance()
            children.append(self.parse_not())
        return children[0] if len(children) == 1 else BinNode("AND", children)

    def parse_not(self) -> Node:
        if self.tok.kind == "NOT":
            self.advance()
            self._enter()
            child = self.parse_not()
            self.depth -= 1
            return NotNode(child)
        return self.parse_primary()

    def parse_primary(self) -> Node:
        t = self.tok
        if t.kind == "LPAREN":
            self.advance()
            self._enter()
            if self.tok.kind == "RPAREN":
                raise SearchSyntaxError(i18n.t("query_errors.paren_empty"), t.start, self.tok.end)
            node = self.parse_or()
            if self.tok.kind != "RPAREN":
                raise SearchSyntaxError(i18n.t("query_errors.paren_unclosed"), t.start, self.tok.start)
            self.advance()
            self.depth -= 1
            return node
        if t.kind == "TAG":
            self.advance()
            return TagNode(t.value, t.start, t.end)
        if t.kind == "RATING":
            self.advance()
            try:
                rng = parse_rating(RATING_RE.match(t.value).group(1))
            except ValueError:
                raise SearchSyntaxError(
                    i18n.t("query_errors.rating"), t.start, t.end) from None
            return RatingNode(*(rng or (None, None)))
        if t.kind == "END":
            prev = self.tokens[self.pos - 1] if self.pos else t
            raise SearchSyntaxError(i18n.t("query_errors.incomplete"), prev.start, t.end)
        if t.kind == "RPAREN":
            raise SearchSyntaxError(i18n.t("query_errors.tag_before_paren"), t.start, t.end)
        raise SearchSyntaxError(
            i18n.t("query_errors.tag_expected", operator=i18n.t(f"search.operator_{t.kind.lower()}")), t.start, t.end
        )

    def _enter(self) -> None:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            t = self.tok
            raise SearchSyntaxError(i18n.t("query_errors.too_deep"), t.start, t.end)


def parse(text: str) -> Node | None:
    return Parser(text or "").parse()


def tag_nodes(node: Node | None) -> list[TagNode]:
    if node is None:
        return []
    if isinstance(node, TagNode):
        return [node]
    if isinstance(node, RatingNode):
        return []
    if isinstance(node, NotNode):
        return tag_nodes(node.child)
    return [t for c in node.children for t in tag_nodes(c)]


def resolve_tags(conn: sqlite3.Connection, node: Node | None) -> list[TagNode]:
    """Ordnet Tag-Namen ohne Rücksicht auf Groß-/Kleinschreibung zu.
    Gibt die unbekannten Tags zurück."""
    by_name = {r["name"].casefold(): r["id"] for r in conn.execute("SELECT id, name FROM tags")}
    unknown = []
    for t in tag_nodes(node):
        t.tag_id = by_name.get(t.name.casefold())
        if t.tag_id is None:
            unknown.append(t)
    return unknown


def to_sql(node: Node, params: list) -> str:
    """Erzeugt eine WHERE-Bedingung für die Tabelle videos (Alias v)."""
    if isinstance(node, TagNode):
        if node.tag_id is None:
            return "0"  # unbekannter Tag: kein Video besitzt ihn
        params.append(node.tag_id)
        return "EXISTS (SELECT 1 FROM video_tags vt WHERE vt.video_id = v.id AND vt.tag_id = ?)"
    if isinstance(node, RatingNode):
        if node.low is None:
            return "v.rating IS NULL"
        params.extend([node.low, node.high])
        return "v.rating BETWEEN ? AND ?"
    if isinstance(node, NotNode):
        return f"NOT ({to_sql(node.child, params)})"
    joiner = f" {node.op} "
    return "(" + joiner.join(to_sql(c, params) for c in node.children) + ")"


# ---------------------------------------------------------------------------
# Suche mit Filtern
# ---------------------------------------------------------------------------
SORTS = {
    "name": "v.filename COLLATE NOCASE",
    "path": "v.path COLLATE NOCASE",
    "duration": "v.duration_s",
    "imported": "v.imported_at",
    # ohne Erstelldatum (z. B. Cryptomator unter Linux) zählt das Änderungsdatum, wie in library.SORTS
    "created": "COALESCE(v.file_created_at, v.file_last_change_at, '')",
    "size": "v.size_bytes",
    "rating": "COALESCE(v.rating, 0)",
}


@dataclass
class SearchParams:
    q: str = ""
    name: str = ""
    status: str = "all"  # all, tagged, untagged
    folder: int | None = None
    missing: bool = False
    min_rating: int | None = None  # 1 bis 5, 0 = nur unbewertete
    rating: str = ""  # wie in der Suchsyntax: 3, 3-5, >=4, keine
    sort: str = "path"
    dir: str = "asc"


def _register_functions(conn: sqlite3.Connection) -> None:
    # LIKE und lower() behandeln in SQLite nur ASCII; casefold kann auch Umlaute
    conn.create_function("vt_casefold", 1, lambda s: s.casefold() if isinstance(s, str) else s,
                         deterministic=True)


def build_where(conn: sqlite3.Connection, p: SearchParams) -> tuple[str, list, list[TagNode]]:
    """WHERE-Bedingung (für FROM videos v LEFT JOIN folders f) samt Parametern."""
    try:
        tree = parse(p.q)
    except SearchSyntaxError as exc:
        raise AppError(400, exc.message, position={"start": exc.start, "end": exc.end}) from exc
    unknown = resolve_tags(conn, tree)

    clauses: list[str] = []
    params: list = []
    if p.missing:
        clauses.append("(f.enabled = 1 OR (v.folder_id IS NULL AND v.status = 'missing'))")
    else:
        clauses.append("f.enabled = 1 AND v.status != 'missing'")
    if tree is not None:
        clauses.append(to_sql(tree, params))
    if p.name.strip():
        _register_functions(conn)
        clauses.append("instr(vt_casefold(v.filename), ?) > 0")
        params.append(p.name.strip().casefold())
    if p.status == "tagged":
        clauses.append("EXISTS (SELECT 1 FROM video_tags vt WHERE vt.video_id = v.id)")
    elif p.status == "untagged":
        clauses.append("NOT EXISTS (SELECT 1 FROM video_tags vt WHERE vt.video_id = v.id)")
    elif p.status != "all":
        raise AppError(400, "errors.tag_status_unknown", {"status": p.status})
    if p.min_rating is not None:
        if p.min_rating == 0:
            clauses.append("v.rating IS NULL")
        elif 1 <= p.min_rating <= 5:
            clauses.append("v.rating >= ?")
            params.append(p.min_rating)
        else:
            raise AppError(400, "errors.rating_min_range")
    if p.rating.strip():
        try:
            rng = parse_rating(p.rating)
        except ValueError:
            raise AppError(400, "errors.rating_invalid", {"rating": p.rating}) from None
        clauses.append(to_sql(RatingNode(*(rng or (None, None))), params))
    if p.folder is not None:
        clauses.append("v.folder_id = ?")
        params.append(p.folder)
    return " AND ".join(clauses), params, unknown


def order_by(p: SearchParams) -> str:
    col = SORTS.get(p.sort)
    if col is None:
        raise AppError(400, "errors.sort_unknown", {"sort": p.sort})
    if p.dir not in ("asc", "desc"):
        raise AppError(400, "errors.sort_dir_unknown", {"dir": p.dir})
    d = p.dir.upper()
    return f"{col} {d}, v.id {d}"


# Treffer pro Seite. Fester Wert statt der Einstellung page_size, die nur für Dashboard und fehlende Videos gilt.
PAGE_SIZE = 5000

FROM = "FROM videos v LEFT JOIN folders f ON f.id = v.folder_id"


def search(conn: sqlite3.Connection, p: SearchParams, page: int = 1, page_size: int = PAGE_SIZE) -> dict:
    where, params, unknown = build_where(conn, p)
    total = conn.execute(f"SELECT COUNT(*) {FROM} WHERE {where}", params).fetchone()[0]
    page = max(page, 1)
    rows = conn.execute(
        f"""SELECT v.id, v.filename, v.path, f.path AS folder, v.duration_s, v.size_bytes,
                   v.imported_at, v.status, v.rating
            {FROM} WHERE {where} ORDER BY {order_by(p)} LIMIT ? OFFSET ?""",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    items = [dict(r) for r in rows]
    tags = video_tags_for(conn, [i["id"] for i in items])
    for item in items:
        item["tags"] = tags.get(item["id"], [])
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
        "unknown_tags": [{"name": t.name, "start": t.start, "end": t.end} for t in unknown],
    }


def check(conn: sqlite3.Connection, q: str) -> dict:
    """Prüft einen Ausdruck für die Markierung im Eingabefeld."""
    try:
        tree = parse(q)
    except SearchSyntaxError as exc:
        return {"ok": False, "error": {"message": exc.message, "start": exc.start, "end": exc.end},
                "unknown_tags": []}
    unknown = resolve_tags(conn, tree)
    return {"ok": True, "error": None,
            "unknown_tags": [{"name": t.name, "start": t.start, "end": t.end} for t in unknown]}
