"""Übersetzungen: Sprachdateien vollständig, kein Text im Code, Sprachwahl und Rückfall auf Deutsch."""
import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

from videotagger import i18n
from videotagger.search import OPERATORS

PACKAGE = Path(i18n.__file__).parent
STATIC = PACKAGE / "static"
PAGES = sorted(STATIC.glob("*.html"))
SCRIPTS = sorted((STATIC / "js").glob("*.js"))
BUNDLED = {"de", "en", "es", "fr"}
SOURCE = i18n.flatten(i18n.catalogs()["de"])
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node nicht installiert")


def language(client, code):
    return client.put("/api/settings", json={"language": code})


# ----- Sprachdateien ----------------------------------------------------------
def test_bundled_languages_are_installed():
    assert BUNDLED <= set(i18n.catalogs())
    names = {lang["code"]: lang["name"] for lang in i18n.installed()}
    assert (names["de"], names["en"], names["fr"], names["es"]) == ("Deutsch", "English", "Français", "Español")


@pytest.mark.parametrize("code", sorted(i18n.catalogs()))
def test_language_file_matches_german(code):
    result = i18n.check_language(code)
    assert not result["unknown"] and not result["placeholders"], result
    if code in BUNDLED:  # weitere Sprachen dürfen unvollständig sein, dafür gibt es den Rückfall
        assert not result["missing"], result


@pytest.mark.parametrize("code, forms", [("de", {"one", "other"}), ("en", {"one", "other"}),
                                         ("fr", {"one", "many", "other"}), ("es", {"one", "many", "other"})])
def test_plural_forms_are_complete(code, forms):
    # Fehlt eine Form, zeigt i18next für diese Zahlen den deutschen Text
    found: dict[str, set] = {}
    for key in i18n.flatten(i18n.catalogs()[code]):
        if m := re.fullmatch(r"(.+)_(one|many|other)", key):
            found.setdefault(m[1], set()).add(m[2])
    assert found and all(have == forms for have in found.values()), found


def test_markup_only_in_html_keys():
    for code in BUNDLED:
        for key, text in i18n.flatten(i18n.catalogs()[code]).items():
            if "_html" not in key:
                assert not re.search(r"</?(a|b|code|strong|span|p|div)\b", text), (code, key)


def test_operators_in_texts_are_understood_by_search():
    for code in BUNDLED:
        for name in ("and", "or", "not"):
            assert OPERATORS[i18n.translate(code, f"search.operator_{name}")] == name.upper()


# ----- Code und Texte getrennt ------------------------------------------------
def _without_comments(js: str) -> str:
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    return re.sub(r"(^|\s)//.*$", "", js, flags=re.M)


def _sources() -> str:
    files = [*PAGES, *SCRIPTS, *PACKAGE.glob("*.py")]
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_every_used_key_exists_and_every_key_is_used():
    areas = "|".join(k for k in i18n.catalogs()["de"] if k != "_meta")
    names = {re.sub(r"_(one|other)$", "", k) for k in SOURCE}
    used, prefixes = set(), set()
    for m in re.finditer(rf"(?<![\w./])(?:{areas})\.[a-z0-9_]+(?:\$?\{{)?", _sources()):
        key = m.group(0)
        if key.endswith("{"):
            prefixes.add(key.rstrip("${"))
        elif m.string[m.end():m.end() + 1] in ('"', "'", ";", "`"):
            used.add(key)
    prefixes.add("errors.")  # tagging.py: errors.{table}_unknown
    assert not {k for k in used if k not in names and not k.endswith((".py", ".js"))}
    unused = {n for n in names if n not in used and not any(n.startswith(p) for p in prefixes - {"errors."})}
    assert unused <= {"errors.videos_unknown", "errors.tags_unknown"}, unused


class _Texts(HTMLParser):
    """Sammelt sichtbare Texte und Attribute, die fest in der Seite stehen."""

    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        self.found += [v for k, v in attrs if k in ("title", "placeholder", "aria-label", "label")]

    def handle_data(self, data):
        if re.search(r"[A-Za-zÄÖÜäöüß]", data):
            self.found.append(data.strip())


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_pages_contain_no_texts(page):
    parser = _Texts()
    parser.feed(page.read_text(encoding="utf-8"))
    allowed = {"VideoTagger", "M3U", "CSV"}
    assert [t for t in parser.found if t not in allowed and not t.startswith("SELECT ")] == []


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_scripts_contain_no_german_texts(script):
    code = _without_comments(script.read_text(encoding="utf-8"))
    assert re.findall(r".*[äöüÄÖÜß„“].*", code) == []
    # Meldungen und Dialoge bekommen nie einen festen Text
    assert re.findall(r"(?:toast|confirmBox|promptBox|showMessage)\(\s*[\"`]\w.*", code) == []


def test_app_errors_use_keys():
    for path in PACKAGE.glob("*.py"):
        for key in re.findall(r"AppError\(\s*[\w.]+,\s*f?\"([^\"]*)\"", path.read_text(encoding="utf-8")):
            assert key in SOURCE or "{" in key, (path.name, key)


def test_every_page_loads_texts_before_other_scripts():
    for page in PAGES:
        sources = re.findall(r'<script src="([^"]+)"', page.read_text(encoding="utf-8"))
        assert sources[:4] == ["/api/i18n.js", "/vendor/i18next.min.js", "/js/i18n.js", "/js/theme.js"], page.name


# ----- Sprache bestimmen --------------------------------------------------------
@pytest.mark.parametrize("setting, header, expected", [
    ("auto", "", "de"),
    ("auto", "en-US,en;q=0.9,de;q=0.5", "en"),
    ("auto", "it, fr;q=0.8, en;q=0.9", "en"),
    ("auto", "ja", "de"),
    ("auto", "en;q=0, es", "es"),
    ("auto", "fr;q=kaputt, ;;,", "fr"),
    ("fr", "en", "fr"),
    ("xx", "es-MX", "es"),  # Sprachdatei wurde entfernt
])
def test_resolve(setting, header, expected):
    assert i18n.resolve(setting, header) == expected


def test_setting_overrides_browser(client):
    english = {"Accept-Language": "en-GB,en;q=0.9"}
    assert client.get("/api/settings").json()["language"] == "auto"
    assert client.get("/api/videos/99").json()["error"] == "Video nicht gefunden."
    r = client.get("/api/videos/99", headers=english).json()
    assert r == {"error": "Video not found.", "code": "errors.video_not_found"}
    assert language(client, "fr").json()["language"] == "fr"
    assert client.get("/api/videos/99", headers=english).json()["error"] == "Vidéo introuvable."
    assert language(client, "auto").status_code == 200
    assert client.get("/api/videos/99", headers=english).json()["error"] == "Video not found."


def test_language_is_saved_in_database(client, cfg):
    from fastapi.testclient import TestClient

    from videotagger.app import create_app

    language(client, "es")
    with TestClient(create_app(cfg), base_url="http://127.0.0.1:8000") as other:
        assert other.get("/api/videos/99").json()["error"] == "Vídeo no encontrado."


def test_unknown_language_is_rejected(client):
    assert language(client, "xx").status_code == 400
    assert language(client, "../de").status_code == 400
    assert client.get("/api/settings").json()["language"] == "auto"


def test_nested_messages_are_translated(client):
    language(client, "en")
    check = client.get("/api/search/check", params={"q": "a OR AND"}).json()
    assert check["error"]["message"] == "A tag is expected here, not the operator AND."
    r = client.post("/api/sql", json={"query": "DROP TABLE videos"})
    assert r.json()["error"] == "SQL error: DROP is not allowed. The SQL console only allows SELECT queries."
    r = client.get("/api/search", headers={"Host": "example.org"})
    assert (r.status_code, r.json()["error"]) == (403, "Host not allowed")
    name = client.get("/api/export/search.csv", params={"q": "rating:>=4"}).headers["content-disposition"]
    assert "Rating_at_least_4.csv" in name


def test_log_stays_german(client, caplog):
    language(client, "en")
    client.get("/api/videos/99/stream")
    assert "Video nicht gefunden." in caplog.text


# ----- Neue Sprache ohne Codeänderung -------------------------------------------
@pytest.fixture
def locales(tmp_path, monkeypatch):
    folder = tmp_path / "locales"
    shutil.copytree(i18n.LOCALES_DIR, folder)

    def clear():
        i18n.catalogs.cache_clear()
        i18n._texts.cache_clear()

    monkeypatch.setattr(i18n, "LOCALES_DIR", folder)
    clear()
    yield folder
    monkeypatch.undo()
    clear()


def test_new_language_needs_only_a_file(locales, client):
    (locales / "pt.json").write_text(json.dumps({"errors": {"video_not_found": "Vídeo não encontrado.",
                                                            "tag_not_found": ""}}), encoding="utf-8")
    (locales / "pt-BR.json").write_text(json.dumps({"_meta": {"name": "Português (Brasil)"}}), encoding="utf-8")
    i18n.catalogs.cache_clear()
    assert {"code": "pt-BR", "name": "Português (Brasil)"} in i18n.installed()
    assert language(client, "pt-BR").status_code == 200
    # pt-BR → pt → Deutsch; ein leerer Text gilt als fehlend
    assert client.get("/api/videos/99").json()["error"] == "Vídeo não encontrado."
    assert client.delete("/api/tags/99").status_code == 404
    assert i18n.translate("pt-BR", "errors.tag_not_found") == "Tag nicht gefunden."
    assert i18n.translate("pt-BR", "gibt.es.nicht") == "gibt.es.nicht"
    data = json.loads(client.get("/api/i18n.js").text.removeprefix("window.VT_I18N = ").rstrip(";\n"))
    assert (data["language"], data["locale"], list(data["resources"])) == ("pt-BR", "pt-BR", ["pt-BR", "pt", "de"])
    assert i18n.check_language("pt")["missing"]


def test_broken_language_file_is_skipped(locales, caplog):
    (locales / "it.json").write_text("{kaputt", encoding="utf-8")
    (locales / "Notizen.json").write_text("{}", encoding="utf-8")
    i18n.catalogs.cache_clear()
    assert set(i18n.catalogs()) == BUNDLED
    assert "it.json" in caplog.text and "Notizen.json" in caplog.text


# ----- Browser --------------------------------------------------------------------
def test_browser_script(client):
    r = client.get("/api/i18n.js", headers={"Accept-Language": "fr"})
    assert r.headers["content-type"].startswith("text/javascript")
    assert r.headers["cache-control"] == "no-store"
    data = json.loads(r.text.removeprefix("window.VT_I18N = ").rstrip(";\n"))
    assert data["language"] == "fr" and data["locale"] == "fr-FR"
    assert set(data["resources"]) == {"fr", "de"}
    assert {lang["code"] for lang in data["languages"]} >= BUNDLED


@needs_node
def test_i18next_in_browser(client):
    def run(code, *expressions):
        script = "\n".join([
            "globalThis.window = globalThis; globalThis.document = { documentElement: {} };",
            client.get("/api/i18n.js", headers={"Accept-Language": code}).text,
            # sonst hält sich i18next für ein Node-Modul und legt keine globale Variable an
            "const { runInThisContext } = require('vm'), { readFileSync } = require('fs');",
            "globalThis.module = globalThis.exports = undefined;",
            "const load = f => runInThisContext(readFileSync(f, 'utf-8'), f);",
            f"load({json.dumps(str(STATIC / 'vendor' / 'i18next.min.js'))});",
            f"load({json.dumps(str(STATIC / 'js' / 'i18n.js'))});",
            f"console.log(JSON.stringify([{', '.join(expressions)}, document.documentElement.lang]));",
        ])
        out = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, encoding="utf-8")
        assert out.returncode == 0, out.stderr[-1000:]
        return json.loads(out.stdout.splitlines()[-1])

    calls = ("t('common.videos', {count: 0})", "t('common.videos', {count: 1})", "t('common.videos', {count: 12345})",
             "t('common.quoted', {text: '<b>'})", "te('common.quoted', {text: '<b>'})",
             "tHtml('nav.ffmpeg_missing_html', {tools: '<b>'}).slice(0, 24)")
    assert run("de", *calls) == ["0 Videos", "1 Video", "12.345 Videos", "„<b>“", "„&lt;b&gt;“",
                                 "<strong>&lt;b&gt; nicht ", "de"]
    assert run("en", *calls[:3]) == ["0 videos", "1 video", "12,345 videos", "en"]
    french = run("fr", *calls[:3], "t('common.videos', {count: 1000000})")
    assert [re.sub(r"\s", " ", x) for x in french] == ["0 vidéo", "1 vidéo", "12 345 vidéos", "1 000 000 de vidéos", "fr"]
