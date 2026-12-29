"""Tabellen: lange Dateinamen bleiben in der Karte, Datum und Zahlen brechen nicht um."""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "videotagger" / "static"


def _rule(css: str, selector: str) -> str:
    m = re.search(r"(?:^|[,}\n]\s*)" + re.escape(selector) + r"[^{]*\{([^}]*)\}", css)
    assert m, selector
    return m.group(1)


def test_long_filenames_may_wrap():
    # Ohne Umbruchstelle drückt ein langer Dateiname die Spalte „Importdatum“ aus der Karte.
    css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
    assert "overflow-wrap: anywhere" in _rule(css, "td.name")
    assert "white-space: nowrap" in _rule(css, "td.date")
    assert "white-space: nowrap" in _rule(css, "td.num")


def test_video_tables_mark_filename_and_date_cells():
    dashboard = (STATIC / "js" / "dashboard.js").read_text(encoding="utf-8")
    assert '<td class="name">${esc(v.filename)}' in dashboard
    assert '<td class="date">${fmtDate(v.imported_at)}</td>' in dashboard
    search = (STATIC / "js" / "search.js").read_text(encoding="utf-8")
    assert '<td class="name">${esc(v.filename)}' in search


def test_long_tag_names_may_wrap_in_dashboard():
    css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
    assert "overflow-wrap: anywhere" in _rule(css, "td.tags")
    dashboard = (STATIC / "js" / "dashboard.js").read_text(encoding="utf-8")
    assert '<td class="tags small">' in dashboard


def test_sql_result_keeps_checkboxes_visible():
    # Breite Ergebnisse scrollen waagerecht, die Checkboxen links dürfen dabei nicht verschwinden
    css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
    rule = _rule(css, "#sql-result td.sel, #sql-result th.sel")
    assert "position: sticky" in rule and "left: 0" in rule
    search = (STATIC / "js" / "search.js").read_text(encoding="utf-8")
    assert "scrollLeft = scroll.left" in search
