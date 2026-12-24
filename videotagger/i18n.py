"""Übersetzungen: Sprachdateien laden, Sprache einer Anfrage bestimmen, Texte nachschlagen.

Alle Texte für Nutzer liegen in ``locales/<sprache>.json`` (Format von i18next). Eine Sprache gilt als
installiert, sobald ihre Datei dort liegt; Code muss dafür nicht geändert werden. Die Oberfläche übersetzt
i18next im Browser. Der Server braucht nur einfache Meldungen mit Platzhaltern (``{{name}}``), Mehrzahl und
Zahlenformate gibt es deshalb nur im Browser.

Fehlt ein Text, gilt der Reihe nach: gewählte Sprache (``pt-BR``), Grundsprache (``pt``), Deutsch, Schlüssel.
Log-Meldungen bleiben unabhängig von der Einstellung deutsch.

``python -m videotagger.i18n`` listet auf, was in den Sprachdateien fehlt oder nicht passt.
"""
from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from starlette.types import ASGIApp, Receive, Scope, Send

log = logging.getLogger("videotagger.i18n")

LOCALES_DIR = Path(__file__).parent / "locales"
DEFAULT_LANGUAGE = "de"  # Quellsprache, enthält alle Texte
AUTO = "auto"  # Einstellung „language“: Sprache des Browsers

_CODE_RE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})*")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*(\w+)\s*(?:,[^}]*)?\}\}")
_PLURAL_RE = re.compile(r"_(zero|one|two|few|many|other)$")

_current: ContextVar[str] = ContextVar("videotagger_language", default=DEFAULT_LANGUAGE)


# ---------------------------------------------------------------------------
# Sprachdateien
# ---------------------------------------------------------------------------
def load_catalogs(folder: Path) -> dict[str, dict]:
    """Alle Sprachdateien eines Ordners. Eine beschädigte Datei wird übersprungen, außer der deutschen."""
    result: dict[str, dict] = {}
    for path in sorted(folder.glob("*.json")):
        try:
            if not _CODE_RE.fullmatch(path.stem):
                raise ValueError("Dateiname ist kein Sprachkürzel wie „it“ oder „pt-BR“")
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("_meta", {}), dict):
                raise ValueError("Aufbau passt nicht")
            result[path.stem] = data
        except (OSError, ValueError) as exc:
            if path.stem == DEFAULT_LANGUAGE:
                raise
            log.warning("Sprachdatei %s wird nicht verwendet: %s", path.name, exc)
    return result


@lru_cache(maxsize=1)
def catalogs() -> dict[str, dict]:
    return load_catalogs(LOCALES_DIR)


def flatten(data: dict, prefix: str = "") -> dict[str, str]:
    """Verschachtelte Texte als „bereich.schluessel“, ohne die Angaben unter ``_meta``."""
    result: dict[str, str] = {}
    for key, value in data.items():
        if key == "_meta" and not prefix:
            continue
        if isinstance(value, dict):
            result.update(flatten(value, f"{prefix}{key}."))
        else:
            result[prefix + key] = value
    return result


@lru_cache(maxsize=None)
def _texts(code: str) -> dict[str, str]:
    return flatten(catalogs()[code])


def installed() -> list[dict[str, str]]:
    """Installierte Sprachen mit ihrem Eigennamen, nach Namen sortiert."""
    languages = [{"code": code, "name": str(data.get("_meta", {}).get("name") or code)}
                 for code, data in catalogs().items()]
    return sorted(languages, key=lambda lang: lang["name"].casefold())


# ---------------------------------------------------------------------------
# Sprache bestimmen und Texte nachschlagen
# ---------------------------------------------------------------------------
def chain(code: str) -> list[str]:
    """Sprachen, in denen der Reihe nach gesucht wird, z. B. pt-BR, pt, de."""
    return [c for c in dict.fromkeys((code, code.split("-")[0], DEFAULT_LANGUAGE)) if c in catalogs()]


def _accepted(header: str) -> list[str]:
    """Sprachen aus Accept-Language, die bevorzugte zuerst."""
    weighted = []
    for part in header.split(","):
        code, _, params = part.partition(";")
        m = re.fullmatch(r"\s*q\s*=\s*([\d.]+)\s*", params)
        try:
            weight = float(m.group(1)) if m else 1.0
        except ValueError:
            weight = 0.0
        if code.strip() and weight > 0:
            weighted.append((weight, code.strip().lower()))
    return [code for _, code in sorted(weighted, key=lambda w: -w[0])]


def resolve(setting: str | None, accept_language: str = "") -> str:
    """Sprache einer Anfrage: Einstellung, sonst Sprache des Browsers, sonst Deutsch."""
    if setting in catalogs():
        return setting
    by_code = {code.lower(): code for code in catalogs()}
    for wanted in _accepted(accept_language):
        base = wanted.split("-")[0]
        related = (code for low, code in by_code.items() if low.split("-")[0] == base)
        found = by_code.get(wanted) or by_code.get(base) or next(related, None)
        if found:
            return found
    return DEFAULT_LANGUAGE


def translate(language: str, key: str, params: dict[str, Any] | None = None) -> str:
    text = next((found for code in chain(language) if (found := _texts(code).get(key))), key)
    values = params or {}
    return _PLACEHOLDER_RE.sub(lambda m: str(values.get(m.group(1), m.group(0))), text)


def t(key: str, **params: Any) -> str:
    """Text in der Sprache der laufenden Anfrage."""
    return translate(_current.get(), key, params)


class LanguageMiddleware:
    """Legt die Sprache für die Dauer einer Anfrage fest."""

    def __init__(self, app: ASGIApp, setting: Callable[[], str]):
        self.app = app
        self.setting = setting

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        accept = next((v.decode("latin-1") for k, v in scope["headers"] if k == b"accept-language"), "")
        token = _current.set(resolve(self.setting(), accept))
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)


def browser_script() -> str:
    """JavaScript mit den Texten für den Browser. Wird im <head> geladen, damit die Seite sofort in der
    richtigen Sprache erscheint."""
    language = _current.get()
    data = {
        "language": language,
        "locale": catalogs()[language].get("_meta", {}).get("locale") or language,
        "fallback": DEFAULT_LANGUAGE,
        "languages": installed(),
        "resources": {code: {"translation": catalogs()[code]} for code in chain(language)},
    }
    return f"window.VT_I18N = {json.dumps(data, ensure_ascii=True)};\n"


# ---------------------------------------------------------------------------
# Prüfung für Übersetzer
# ---------------------------------------------------------------------------
def _base(key: str) -> str:
    return _PLURAL_RE.sub("", key)


def check_language(code: str, data: dict[str, dict] | None = None) -> dict[str, list[str]]:
    """Vergleicht eine Sprachdatei mit der deutschen: fehlende und unbekannte Schlüssel, falsche Platzhalter."""
    data = catalogs() if data is None else data
    source, texts = flatten(data[DEFAULT_LANGUAGE]), flatten(data[code])
    plural_forms = {_base(k) for k in source if _PLURAL_RE.search(k)}
    # Welche Mehrzahlformen es gibt, hängt von der Sprache ab; „_other“ braucht jede
    wanted = {f"{_base(k)}_other" if _base(k) in plural_forms else k for k in source}
    wanted_placeholders = {k: set(_PLACEHOLDER_RE.findall(source[k])) for k in wanted}
    known = {k for k in texts if (f"{_base(k)}_other" if _base(k) in plural_forms else k) in wanted}
    wrong = []
    for key in sorted(known):
        reference = f"{_base(key)}_other" if _base(key) in plural_forms else key
        if texts[key] and set(_PLACEHOLDER_RE.findall(texts[key])) != wanted_placeholders[reference]:
            wrong.append(key)
    return {
        "missing": sorted(k for k in wanted if not texts.get(k)),
        "unknown": sorted(set(texts) - known),
        "placeholders": wrong,
    }


def main() -> int:
    labels = {"missing": "fehlt (es gilt Deutsch)", "unknown": "unbekannter Schlüssel",
              "placeholders": "andere Platzhalter als im Deutschen"}
    problems = 0
    for lang in installed():
        result = check_language(lang["code"])
        count = sum(map(len, result.values()))
        problems += count
        print(f"{lang['code']} ({lang['name']}): " + ("vollständig" if not count else f"{count} Hinweise"))
        for kind, keys in result.items():
            for key in keys:
                print(f"  {key}: {labels[kind]}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
