# CLAUDE.md – VideoTagger

Lokale Webanwendung (FastAPI + SQLite + Vanilla-JS) zum Verwalten, Abspielen und Taggen einer Videosammlung
unter Linux und Windows. Läuft nur auf `127.0.0.1:8421`. Bedienung und Funktionsumfang: siehe `docs/bedienung.md`
(Englisch: `docs/usage.md`).

## Grundregeln

- **Videodateien werden nie ungefragt verändert oder endgültig gelöscht.** Löschen heißt: Datenbankeintrag entfernen und Datei
  über `trash.py` (send2trash) in den Papierkorb. Kein `os.remove`/`unlink` auf Videos.
  Zwei Ausnahmen. Erstens „Video löschen“ im Player, wenn in den Einstellungen `delete_permanently` eingeschaltet ist und die
  Rückfrage das endgültige Löschen nennt (`trash.delete_permanently`). Diese Einstellung steht nur im Speicher (`app.state`), nie in der
  Datenbank, und ist nach jedem Start aus; nicht in `DEFAULT_SETTINGS` aufnehmen. Zweitens der Schnitteditor
  (`cutting.py`), und nur auf ausdrückliche Bestätigung im Player: Er schreibt das Ergebnis erst in eine Zwischendatei und legt das Original danach in den Papierkorb oder als `<Name>.bak` daneben.
  Nur wenn der Nutzer beides abschaltet (Einstellungen `cut_backup` aus, `cut_trash` aus), überschreibt das Ergebnis das
  Original per `os.replace` und es ist endgültig weg. Standard bleibt der Papierkorb.
- **Keine Texte im Code**: Alles, was Nutzer in der Oberfläche sehen (auch Fehlermeldungen), steht als Schlüssel in
  `videotagger/locales/*.json`. Deutsch (`de.json`) ist die Quellsprache; neue oder geänderte Texte im selben PR auch in `en`, `fr`
  und `es` ergänzen (siehe „Übersetzungen“). Im Deutschen typografische Anführungszeichen „…“, Gedankenstrich –, `Strg` statt `Ctrl`.
- Log-Meldungen, Docstrings und Kommentare sind Deutsch. README und Bedienungsanleitung gibt es je zweimal mit gleichem
  Inhalt: `README.md` (Startseite auf GitHub) und `docs/usage.md` auf Englisch, `README.de.md` und `docs/bedienung.md` auf Deutsch.
  Änderungen immer in beiden Sprachen. Die README bleibt kurz, Details gehören in die Anleitung.
- Screenshots in `docs/images/` sind öffentlich: nur mit erfundenen Beispielvideos aufnehmen, nie mit echten Dateinamen oder Pfaden.
- Commit-Nachrichten und PR-Titel auf Deutsch, kurz, aus Nutzersicht
  (z. B. „Player: Tag-Knöpfe alphabetisch sortieren“). Branch-Namen kurz und deutsch (`mehrfach-taggen`).
- Neue Funktionen in `docs/bedienung.md` und `docs/usage.md` beschreiben und in `CHANGELOG.md` eintragen (siehe unten).
- VideoTagger steht unter CC0 1.0 (`LICENSE`): gemeinfrei, kein Copyright-Vermerk. Einschränkungen nur durch Drittanbieter (FFmpeg usw.), deren Lizenztexte bleiben. Drittsoftware steht mit Lizenz in beiden READMEs („Drittsoftware“/„Third-party software“), neue dort ergänzen. Keine neuen Abhängigkeiten ohne Rückfrage, auch wegen ihrer Lizenz. Sie müssen auch in die Pakete (AppImage, Windows-ZIP) passen.

## Befehle

```bash
pip install -r requirements-dev.txt
python -m pytest -q                       # ca. 10 s, braucht ffmpeg/ffprobe (sonst werden Tests übersprungen)
python -m pytest tests/test_search.py -q  # einzelne Datei
python -m videotagger --port 8422         # Entwicklungsserver, eigener Port neben einer laufenden Instanz
```

Kein Build-Schritt fürs Frontend, kein Linter konfiguriert. Python ≥ 3.11.

## Aufbau

| Datei | Zuständig für |
|---|---|
| `videotagger/__main__.py` | Start, Port-Prüfung, Browser öffnen, Beenden |
| `videotagger/app.py` | `create_app(cfg)`: alle Routen `/api/...`, Pydantic-Modelle, statische Dateien |
| `videotagger/database.py` | Verbindung, Schema, Migrationen, Einstellungen |
| `videotagger/dbbackup.py` | Stündliche Sicherung der Datenbank nach `backups/` (nur bei geändertem Hash, höchstens 25) |
| `videotagger/security.py` | Middleware: nur localhost, Schreibzugriffe nur als JSON vom eigenen Origin |
| `scanner.py`, `video.py`, `streaming.py` | Hintergrund-Scan, FFprobe, Direkt/Remux/Transkodierung über FFmpeg |
| `library.py`, `tagging.py`, `search.py` | Dashboard/Player-Abfragen, Tags, Suchsprache (UND/ODER/NICHT, `bewertung:`) |
| `sqlconsole.py`, `playlist.py` | SQL-Konsole (nur SELECT), Export M3U/CSV |
| `csvimport.py` | Import bearbeiteter CSV-Exporte (Vorschau, Zuordnung, Tags und Bewertung) |
| `folders.py`, `paths.py`, `trash.py` | Stammverzeichnisse, plattformabhängige Pfade, Papierkorb |
| `i18n.py`, `locales/*.json` | Übersetzungen: Sprachdateien, Sprache der Anfrage, Rückfall auf Deutsch, Prüfung |
| `cutting.py` | Schnitteditor: Bereiche ohne Neukodierung entfernen, Datei ersetzen |
| `videotagger/static/` | Je Seite eine HTML-Datei + `js/<seite>.js`; gemeinsame Helfer in `js/common.js`, Stil in `css/app.css` |

Kommentare wie „(Spezifikation 7.3)“ verweisen auf `Projektspezifikation.pdf` (liegt nicht im Repository).

## Konventionen im Code

- **Start und laufende Instanz**: `__main__.py` fragt bei belegtem Port `/api/system` ab. Läuft derselbe Stand
  (gleiche `version` und `build` = `code_fingerprint()`), wird nur der Browser geöffnet. Läuft ein anderer Stand
  (älteres AppImage, Start vor `git pull`), wird er über `/api/shutdown` beendet und der neue startet. Belegt ein
  fremdes Programm den Port, bricht der Start mit Hinweis ab. Dieses Verhalten nicht entfernen; Tests in `tests/test_shutdown.py`.
- **Kein Cache für das Frontend**: statische Dateien (HTML, CSS, JS) gehen mit `Cache-Control: no-cache` raus, damit nach
  einem Update nie alter Stand im Browser hängt. Kein langes Caching und kein Service Worker einführen.
- **Fehler**: fachliche Fehler als `raise AppError(status, "errors.schluessel", {"platzhalter": wert})`; die Antwort enthält die
  übersetzte Meldung in `error` (zeigt das Frontend direkt an) und den Schlüssel in `code`.
- **Übersetzungen**: Im Browser übersetzt i18next (`static/vendor/`, unverändert beigelegt). `t()` für reinen Text, `te()` für Text in
  HTML-Vorlagen und Attributen, `tHtml()` nur für Schlüssel mit `_html`. In HTML-Seiten `data-i18n`, `data-i18n-html`, `data-i18n-attr`.
  Mehrzahl über `count` und `_one`/`_other` (Französisch, Spanisch zusätzlich `_many`), Zahlen mit `{{count, number}}`, Sortierung und
  Datum mit `LOCALE`. Auf dem Server `i18n.t()`, dort nur einfache Platzhalter. Variablen im Frontend nicht `t` nennen, wenn
  darin übersetzt wird. Sprachdateien prüfen: `python -m videotagger.i18n`; Tests in `tests/test_i18n.py`.
  Spaltennamen im CSV-Export und `UND`/`ODER`/`NICHT` der Suche sind Datenformat, nicht übersetzen.
- **Datenbank**: Verbindung pro Anfrage über `conn=Conn`, Parameter immer mit `?`, nie per f-String.
  Schemaänderungen nur als **neuer Eintrag am Ende von `MIGRATIONS`** in `database.py`, bestehende nie ändern
  (Nutzer haben echte Datenbanken). Neue Einstellungen in `DEFAULT_SETTINGS`.
- **FFmpeg/FFprobe** immer mit Argumentliste aufrufen, nie über eine Shell. Pfade kommen aus `cfg.ffmpeg`/`cfg.ffprobe`.
- **Pfade**: Windows-Laufwerke, UNC-Pfade (`\\nas\...`), lange Pfade und Groß-/Kleinschreibung beachten,
  Vergleiche über `paths.normkey`/`is_within`. Nicht erreichbare Stammverzeichnisse sind kein Fehler.
- **Frontend**: Vanilla-JS ohne Framework und ohne Build; API-Aufrufe über `api(method, url, body)` aus `common.js`,
  Nutzerdaten im HTML immer mit `esc()`. Tastenkürzel im Player auch in der `?`-Hilfe und in beiden Anleitungen (`docs/`) ergänzen.
- **Sicherheit**: Die Middleware in `security.py` und die drei Schutzstufen der SQL-Konsole nicht aufweichen.
  Änderungen daran brauchen Tests in `tests/test_security.py` bzw. `tests/test_sql.py`.

## Tests

- Jede Änderung mit Test; API-Tests über die Fixtures in `tests/conftest.py` (`client`, `library_dir`, `run_scan`).
  Der `client` schickt den nötigen `Origin`-Header bereits mit.
- Testvideos erzeugt `conftest.py` mit FFmpeg (MP4, MKV/H.264, MKV/HEVC+AC3); keine Videodateien einchecken.
- Vor dem Commit `python -m pytest -q` komplett grün.

## CHANGELOG.md

- Jede Änderung, die Nutzer bemerken, bekommt im selben PR einen Eintrag in `CHANGELOG.md` unter **`## <version>` dieses PRs**
  (siehe „Versionen und Pakete“). Reine Refactorings, Tests und interne Aufräumarbeiten brauchen keinen Eintrag; der
  Abschnitt der neuen Version entsteht trotzdem, dann mit „Geändert“ und einem kurzen Satz, was sich intern geändert hat.
- Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Unterabschnitte in dieser Reihenfolge:
  „Hinzugefügt“, „Geändert“, „Veraltet“, „Entfernt“, „Behoben“, „Sicherheit“. Nur Unterabschnitte anlegen, die Einträge haben.
- Einträge auf Deutsch, ein Satz pro Punkt, aus Nutzersicht formuliert („Player: …“, „Suche: …“), nicht als Code-Beschreibung.
- Bestehende Einträge veröffentlichter Versionen nicht nachträglich ändern.
- Neue Versionsabschnitte stehen ganz oben, direkt unter der Einleitung. Kein Abschnitt „Unveröffentlicht“ mehr.
  Den Git-Tag `v<version>` setzt der Projektinhaber selbst, er löst die GitHub-Release-Builds aus.

## Versionen und Pakete

- **Jeder PR setzt seine eigene Version**, ohne dass man darum bitten muss: `__version__` in `videotagger/__init__.py`
  auf `<heutiges Datum>_<Nummer dieses PRs>`, dazu der passende Abschnitt `## <version>` in `CHANGELOG.md`. So trägt
  jedes AppImage/ZIP nach `git pull` und `release.sh` eine neue Versionsnummer.
- **Versionsschema `<JJJJ-MM-TT>_<PR>`**: Datum des PRs und seine Nummer, z. B. `2026-12-19_29`. Vor dem Setzen die
  nächste freie PR-Nummer prüfen (höchste Issue-/PR-Nummer + 1, `gh api "repos/jueave/videotagger/issues?state=all&per_page=1"`);
  bekommt der PR beim Öffnen doch eine andere Nummer, Version und Changelog sofort im selben PR nachziehen.
  Keine Semantic-Versioning-Nummern (`0.1.0`) mehr.
  Git-Tag dazu: `v<version>`, z. B. `v2026-12-19_29`.
- `pyproject.toml` bekommt die PEP-440-Form `__paketversion__` (`2026.12.19.29`), die `__init__.py` aus `__version__`
  ableitet. Die Zeile `__version__ = "…"` in `__init__.py` nicht umformatieren, die Build-Skripte lesen sie per `sed`.
- Die Version steht **nur** in `videotagger/__init__.py` (`__version__`). `pyproject.toml`, die Build-Skripte und die
  Versionsanzeige in der Menüleiste lesen sie von dort. Nirgends sonst eine Versionsnummer eintragen.
- `packaging/appimage/build.sh` und `packaging/windows/build.sh` bauen die Pakete nach `dist/`. Beide legen über
  `packaging/lizenzen.py` die Lizenztexte von FFmpeg und den Bibliotheken bei (GPL, Pflicht beim Weitergeben). GitHub Actions baut sie
  bei einem Tag `v*` und hängt sie ans Release. Wer Dateien im Paket oder Abhängigkeiten ändert, prüft die Build-Skripte mit.
- **Dateinamen der Pakete enthalten immer die Version:** `dist/VideoTagger-<version>-x86_64.AppImage` und
  `dist/VideoTagger-<version>-windows-x64.zip`, `<version>` aus `__init__.py`. Gilt für `release.sh`, `release.bat` und die
  GitHub-Release-Builds (alle nutzen dieselben Build-Skripte). Namen nicht ohne Version erzeugen oder umbenennen.
- **Release-Skripte im Wurzelordner, nicht löschen oder verschieben:** `release.sh` (Linux) baut das AppImage nach `dist/`
  (`./release.sh windows` das Windows-ZIP, `./release.sh alle` beides), `release.bat` (Windows, über WSL) baut das komplette
  Windows-ZIP nach `dist/`. Beide rufen nur die Build-Skripte unter `packaging/` auf. Nicht unter `build/` ablegen: `build/`
  steht in `.gitignore`, dort landen nur Zwischenstände. `.gitattributes` hält `*.sh` auf LF, sonst scheitern sie in WSL.
- `start.sh`/`start.bat` prüfen die Pakete per Import-Liste. Neue Abhängigkeit dort ebenfalls eintragen.
