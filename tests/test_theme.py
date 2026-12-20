"""Hell/Dunkel-Umschalter: Skript in jeder Seite, Farben hängen am data-theme-Attribut."""
from pathlib import Path

from fastapi.testclient import TestClient

STATIC = Path(__file__).resolve().parent.parent / "videotagger" / "static"


def test_every_page_loads_theme_script_in_head():
    for page in STATIC.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        head = html.split("</head>")[0]
        assert '<script src="/js/theme.js"></script>' in head, page.name


def test_dark_colors_follow_data_theme():
    css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
    assert ':root[data-theme="dark"]' in css
    # Die Systemeinstellung wertet nur noch theme.js aus, sonst wirkt der Umschalter nicht
    assert "prefers-color-scheme" not in css


def test_nav_has_theme_toggle():
    js = (STATIC / "js" / "common.js").read_text(encoding="utf-8")
    assert 'id="theme-toggle"' in js
    assert "toggleTheme" in js


def test_theme_script_is_served_uncached(client: TestClient):
    r = client.get("/js/theme.js")
    assert r.status_code == 200
    assert "vt-theme" in r.text
    assert r.headers["cache-control"] == "no-cache"


def test_light_theme_keeps_saved_stars_colored():
    # Die graue Sternfarbe im hellen Modus darf vergebene Sterne (.on) nicht überdecken,
    # sonst ist die gespeicherte Bewertung beim Öffnen eines Videos unsichtbar.
    css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
    for line in css.splitlines():
        if line.startswith(':root:not([data-theme="dark"])') and ".stars .star" in line:
            assert ".star:not(.on)" in line, line


def test_settings_store_theme(client):
    assert client.get("/api/settings").json()["theme"] == "auto"
    assert client.put("/api/settings", json={"theme": "dark"}).json()["theme"] == "dark"
    assert client.get("/api/settings").json()["theme"] == "dark"
    assert client.put("/api/settings", json={"theme": "lila"}).status_code == 400


def test_theme_choice_is_saved_in_database():
    js = (STATIC / "js" / "theme.js").read_text(encoding="utf-8")
    assert '"/api/settings"' in js
    assert "JSON.stringify({ theme })" in js
