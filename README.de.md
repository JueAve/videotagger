# VideoTagger

[English](README.md) | **Deutsch**

Lokale Webanwendung zum Verwalten, Abspielen und Verschlagworten einer Videosammlung unter Linux und Windows.
Videos bleiben an ihrem Ort und werden nur verändert, wenn man sie im Player ausdrücklich schneidet. Pfade, technische Eigenschaften und Tags liegen in einer SQLite-Datenbank.

## Was VideoTagger nicht ist

VideoTagger ist kein Medienserver, keine Streaming-Plattform und kein Ersatz für Plex, Jellyfin oder Kodi. Es ordnet Filme und Serien nicht nach Titel, ruft keine Metadaten ab und lädt keine Poster herunter. Es verwaltet keine Mediathek für mehrere Benutzer oder Geräte.

Es ist ein persönliches Werkzeug für die eigenen Videodateien: finden, taggen, bewerten, suchen und abspielen – egal, wo sie liegen. Die Dateien bleiben deine, in ihren ursprünglichen Ordnern, und werden nicht in eine verwaltete Mediathek verschoben.

## Voraussetzungen

- Python 3.11 oder neuer
- FFmpeg und FFprobe
  - Linux: `sudo apt install ffmpeg` (bzw. Paketmanager der Distribution)
  - Windows: `winget install Gyan.FFmpeg` oder Archiv entpacken und den Pfad in `config.json` angeben

## Installation und Start

**Am einfachsten:** unter Windows `start.bat` doppelklicken, unter Linux `./start.sh` ausführen.
Beim ersten Start wird automatisch eine virtuelle Umgebung (`.venv`) angelegt und die benötigten
Pakete werden installiert (einmalig Internetverbindung nötig). Danach startet der Server und der Browser öffnet sich.

Manuell:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m videotagger --open
```

Die Anwendung läuft unter <http://127.0.0.1:8421> und ist nur vom eigenen Rechner erreichbar.

### Windows: ZIP-Paket

`VideoTagger-<version>-windows-x64.zip` enthält alles, was nötig ist: das offizielle, von der Python Software Foundation
signierte Python für Windows (NuGet-Paket „python“), alle Pakete und FFmpeg/FFprobe. Keine Installation, keine Internetverbindung:
entpacken und `VideoTagger.bat` doppelklicken. Beendet wird über **Einstellungen → System → VideoTagger beenden** oder durch
Schließen des Fensters. Datenbank und Einstellungen liegen wie bei `start.bat` im Benutzerprofil, eine neue Version kann den
Ordner also einfach ersetzen. Hinweis: Die FFmpeg-Dateien (conda-forge) sind nicht digital signiert.

Selbst bauen: unter Windows `release.bat` (braucht WSL), unter Linux `./release.sh windows`; Ergebnis in `dist/`. GitHub Actions baut das ZIP, testet es auf Windows und hängt es bei
einem Tag `v*` an das Release.

### Linux: AppImage

`VideoTagger-<version>-x86_64.AppImage` enthält Python, alle Pakete und FFmpeg, eine Installation ist nicht nötig:

```bash
chmod +x VideoTagger-*-x86_64.AppImage   # oder im Dateimanager: Eigenschaften → „Als Programm ausführen“
./VideoTagger-*-x86_64.AppImage          # Doppelklick geht auch
```

Der Server startet und der Browser öffnet sich. Ein zweiter Start desselben Stands öffnet nur den Browser. Läuft noch ein
anderer Stand (z. B. ein älteres AppImage oder ein Start vor `git pull`), wird er beendet und der neue übernimmt. Beendet wird über
**Einstellungen → System → VideoTagger beenden**. Datenbank und Einstellungen liegen wie sonst in `~/.local/share/videotagger`
bzw. `~/.config/videotagger`, die AppImage-Datei kann also jederzeit ersetzt werden. Startet es nicht (z. B. ohne FUSE
in Containern), hilft `./VideoTagger-*-x86_64.AppImage --appimage-extract-and-run`.

Selbst bauen: `./release.sh` (auch in WSL; Ergebnis in `dist/`, `./release.sh alle` baut zusätzlich das Windows-ZIP). Python und
FFmpeg kommen von conda-forge; ist conda.anaconda.org gesperrt (Firmennetz), nimmt das Skript den Spiegel repo.prefix.dev. Einen
eigenen Spiegel gibt man mit `CONDA_KANAL=https://… ./release.sh` vor. Bei einem Git-Tag `v*` baut GitHub Actions das AppImage
und hängt es an das Release.

## Dateien

| Datei | Linux | Windows |
|---|---|---|
| Konfiguration | `~/.config/videotagger/config.json` | `%APPDATA%\VideoTagger\config.json` |
| Datenbank | `~/.local/share/videotagger/videos.db` | `%LOCALAPPDATA%\VideoTagger\videos.db` |
| Log-Datei | `~/.local/state/videotagger/videotagger.log` | `%LOCALAPPDATA%\VideoTagger\Logs\videotagger.log` |

`config.json` enthält nur Port, Datenbankpfad und optional den FFmpeg-Pfad (Ordner oder Pfad zu `ffmpeg`):

```json
{ "port": 8421, "database": null, "ffmpeg_path": null }
```

Ist der Port belegt, bricht der Start mit einem Hinweis ab. Dann einen anderen Port in `config.json` eintragen
oder einmalig mit `--port` starten, z. B. `python -m videotagger --port 8422` bzw. `./start.sh --port 8422`.

Ordner, Dateiendungen und alle anderen Einstellungen werden in der Anwendung gepflegt und in der Datenbank gespeichert.

## Bedienung

1. **Einstellungen → Videoordner**: Stammverzeichnisse eintragen (z. B. `/mnt/videos`, `D:\Videos`, `\\nas\serien`) und Scan starten.
2. **Dashboard**: zeigt Gesamtzahl, getaggte und ungetaggte Videos. Ein Klick auf ein Video öffnet den Player.
   Der **Schnellfilter** über der Liste hat zwei Haken: „mit Tag“ angehakt zeigt nur Videos mit Tag, nicht angehakt nur Videos ohne
   Tag; „mit Bewertung“ entsprechend nur bewertete bzw. nur unbewertete Videos. Beide Haken wirken zusammen, anfangs sind beide aus
   (ungetaggte, unbewertete Videos). Die Liste zeigt dazu die Tags und die Bewertung jedes Videos. Die Haken werden in der Datenbank
   gespeichert. „Taggen starten“ öffnet das erste Video aus dem Filter.
3. **Player**: Bewertung mit 1 bis 5 Sternen per Klick (wird sofort gespeichert, erneuter Klick auf denselben Stern entfernt sie). Tags eingeben (Autovervollständigung, neue Tags nach Rückfrage), dann „Speichern und nächstes“ (`Strg`+`Enter`).
   „Speichern und nächstes“, „Überspringen“ und das Löschen öffnen danach das nächste Video aus dem Schnellfilter des Dashboards
   (z. B. bei „mit Tag“ und ohne „mit Bewertung“ das nächste getaggte, noch unbewertete Video) in der Sortierung des Dashboards.
   **Mehrere Videos auf einmal taggen**: Im Dashboard und in der Suche Videos per Checkbox auswählen (Umschalt+Klick wählt einen
   Bereich, die Kopf-Checkbox die ganze Seite). Unten erscheint eine Leiste: Tags eingeben (Enter), dann „Hinzufügen“ oder „Entfernen“.
   Neue Tags werden nach Rückfrage angelegt. `Esc` hebt die Auswahl auf.
4. **Tags**: Übersicht mit Anzahl, Umbenennen, Zusammenführen, Beschreibung, Löschen. Ein Klick auf einen Tag öffnet die Suche.
5. **Suche**: Tags mit `UND`, `ODER`, `NICHT` und Klammern kombinieren, dazu Filter für Dateiname, Tag-Status, Ordner und fehlende Videos.
   Filter und Sortierung auch nach Bewertung. Mit „Löschen“ am Ende einer Trefferzeile wird nach Rückfrage nur der Eintrag eines Videos
   aus der Datenbank entfernt (mit Tags und Bewertung); die Datei bleibt unverändert liegen und wird beim nächsten Scan wieder als neues,
   ungetaggtes Video aufgenommen. Die Datei selbst löscht der Knopf im Player (Papierkorb). Daneben eine **SQL-Konsole** für freie Abfragen. Erlaubt ist nur SELECT (auch mit WITH); INSERT, UPDATE, DELETE, DROP, PRAGMA und andere ändernde Befehle werden abgewiesen.

Oben rechts in der Menüleiste schaltet das Mond-/Sonnensymbol zwischen hellem und dunklem Modus um. Die Wahl wird in der
Datenbank gespeichert und gilt damit in jedem Browser; solange nichts gewählt ist, folgt VideoTagger der Systemeinstellung.

**Sprache**: Unter **Einstellungen → Sprache** stehen alle installierten Sprachen zur Wahl, mitgeliefert sind Deutsch, Englisch,
Französisch und Spanisch. „Automatisch“ (Standard) folgt der Sprache des Browsers; gibt es dafür keine Übersetzung, gilt Deutsch. Die
Wahl wird in der Datenbank gespeichert und gilt für Oberfläche und Fehlermeldungen. In jeder Sprache gleich bleiben die Spaltennamen im
CSV-Export (`pfad`, `bewertung` …), damit sich die Dateien überall wieder importieren lassen, und die Log-Datei (Deutsch). Suchausdrücke
funktionieren unabhängig von der Sprache mit `UND`/`ODER`/`NICHT` und `AND`/`OR`/`NOT`; die englische, französische und spanische
Oberfläche zeigt die englischen Operatoren.

### Suchsyntax

| Ausdruck | Ergebnis |
|---|---|
| `A UND B` | Videos mit beiden Tags |
| `A ODER B` | Videos mit mindestens einem der Tags |
| `A UND B UND NICHT C` | Videos mit A und B, aber ohne C |
| `A UND (B ODER C)` | Videos mit A und mindestens einem von B oder C |
| `ABC UND bewertung:3` | Videos mit Tag ABC und genau 3 Sternen |
| `bewertung:3-5`, `bewertung:>=4`, `bewertung:keine` | Bereich, Mindestbewertung, nicht bewertet |
| `"Road Trip" ODER urlaub` | Tag-Namen mit Leerzeichen in Anführungszeichen, Groß-/Kleinschreibung egal |

Rangfolge: NICHT vor UND vor ODER. `AND`, `OR`, `NOT` werden ebenfalls akzeptiert, ebenso `rating:` für `bewertung:` und `none` für `keine`.

### Export

Auf der Suchseite lassen sich alle Treffer der aktuellen Suche exportieren, in der gewählten Sortierung:

- **M3U**: erweiterte Playlist (UTF-8) mit den Originalpfaden, z. B. für VLC oder mpv.
- **CSV**: Übersicht mit technischen Details (UTF-8 mit BOM, Semikolon, Dezimalkomma), öffnet sich direkt in LibreOffice Calc und Excel.

Der Dateiname ergibt sich aus der Suchanfrage, z. B. wird aus `bewertung:>3 AND ABC` die Datei
`Bewertung_groesser_3_AND_ABC.m3u`. Ohne Suchanfrage (und beim Export aus der SQL-Konsole) heißt die Datei
`videotagger-<Datum>-<Uhrzeit>`.

Fehlende Videos werden nie exportiert. In der SQL-Konsole können Ergebnisse mit einer Spalte `id` (aus `videos`) genauso exportiert werden.

### CSV importieren

Unter **Einstellungen → Videoordner → CSV importieren…** (auch über „CSV importieren…“ auf der Suchseite) werden die Videos einer
exportierten CSV-Datei wie mit „Ordner hinzufügen“ aufgenommen, zusammen mit Tags und Bewertung. Die CSV darf vorher in Calc oder
Excel bearbeitet worden sein. Eine Vorschau zeigt alle Änderungen, erst „Importieren“ schreibt in die Datenbank. Danach startet ein
Scan, der die technischen Details ergänzt und wie bei jedem neuen Ordner auch die übrigen Videos darin aufnimmt.

**Von einem anderen Rechner, z. B. von Linux nach Windows:** Nach dem Wählen der CSV listet VideoTagger die Ordner aus der Datei auf.
Dahinter den Ordner eintragen, in dem dieselben Videos auf diesem Rechner liegen, z. B. `D:\Videos` für `/mnt/videos`. Unterordner und
Dateinamen müssen gleich sein. „Gefunden“ zeigt, wie viele Dateien dort vorhanden sind; fehlende Dateien werden übersprungen.

- Übernommen werden nur die Spalten `tags` (mit Komma getrennt, Tags mit Komma in Anführungszeichen: `"Berlin, 2024", urlaub`) und
  `bewertung` (1 bis 5 oder leer). Die Spalten `pfad`, `ordner`, `dateiname` und `groesse_mb` dienen der Zuordnung, deshalb nicht ändern.
- Videos, die schon in der Datenbank sind, werden nicht doppelt angelegt. Ihre Tags und Bewertung werden wie in der CSV ersetzt (eine
  leere Zelle entfernt sie, eine fehlende Spalte ändert nichts) oder mit **Nur ergänzen** erweitert. Liegen sie in einem anderen Ordner,
  werden sie über Dateiname und Größe erkannt.
- Videos, die nicht in der CSV stehen, behalten Tags und Bewertung. Videodateien werden nie umbenannt, verschoben oder gelöscht.
- Beim Speichern in Excel das Format „CSV UTF-8“ wählen, sonst gehen Sonderzeichen verloren.

In den Einstellungen lässt sich ein automatischer Scan beim Programmstart einschalten.

Videos starten nach dem Laden automatisch. Blockiert der Browser den Ton beim direkten Öffnen, startet das Video
stumm und der Ton geht mit „Ton einschalten“ oder der ersten Bedienung der Seite an. „Speichern und nächstes“
lädt das nächste Video ohne Neuladen der Seite, es läuft dann direkt mit Ton.

Tasten im Player: `Leertaste` Play/Pause, `←`/`→` 10 Sekunden spulen, `0`–`9` zu 0–90 % springen, `F` Vollbild, `M` Stumm,
`T` Tag-Eingabe, `I`/`O` Anfang/Ende eines Schnittbereichs, `X` Bereich zum Entfernen vormerken, `Strg`+`Enter` speichern und nächstes Video, `?` zeigt alle Tasten. Bis zu 24 zuletzt und häufig verwendete
Tags lassen sich per Klick hinzufügen: vorne die zuletzt verwendeten (der zuletzt gespeicherte ganz links), danach die
häufigsten. Die zugewiesenen Tags stehen alphabetisch. Die Videogröße lässt sich mit dem Griff zwischen Video und Seitenleiste ändern und wird gespeichert
(Doppelklick auf den Griff stellt die Standardgröße wieder her).

Mit **‹ Zurück / Vor ›** unter dem Video (oder `Bild↑`/`Bild↓`) blättert man durch alle Videos, getaggt oder nicht, in der Sortierung des Dashboards.

**Video löschen** (Knopf im Player oder `Entf`): Nach einer Rückfrage wird das Video mit seinen Tags und der Bewertung aus der
Datenbank entfernt und die Datei in den Papierkorb verschoben; danach öffnet sich das nächste Video aus dem Schnellfilter. Endgültig gelöscht
wird nie: Gibt es keinen Papierkorb (z. B. Netzlaufwerk unter Windows), bleibt die Datei unverändert und es erscheint ein Hinweis.
Kann unter Linux auf dem Laufwerk der Datei kein Papierkorb angelegt werden (z. B. Cryptomator oder andere FUSE-Laufwerke),
landet sie im Papierkorb im Home-Verzeichnis; bei großen Dateien dauert das Kopieren dorthin etwas.

**Schneiden** (Bereich „Schneiden“ unter dem Video, ähnlich Avidemux): An die gewünschte Stelle spulen und mit `I` bzw.
„[ Anfang“ den Anfang, mit `O` bzw. „Ende ]“ das Ende eines Bereichs setzen. „✂ Entfernen“ (`X`) merkt ihn zum
Herausschneiden vor (rot im Balken), „Nur das behalten“ merkt alles davor und danach vor. Fehlt der Anfang, gilt der Videoanfang,
fehlt das Ende, das Videoende. Mehrere Bereiche sind möglich, × nimmt einen wieder heraus. „Schnitt speichern…“ schneidet nach
einer Rückfrage mit FFmpeg ohne Neukodierung und ersetzt die Datei; Tags und Bewertung bleiben erhalten. Weil nicht neu kodiert wird,
beginnt jeder behaltene Abschnitt am Keyframe vor dem gewählten Anfang, also unter Umständen ein bis zwei Sekunden früher.
Das Original kommt in den Papierkorb. Mit dem Haken „Sicherheitskopie (.bak)“ bleibt es stattdessen als
`<Name>.bak` (z. B. `Urlaub.mp4.bak`) neben dem Video liegen; der Scanner ignoriert diese Dateien. Wer den Haken
„Sonst Original in den Papierkorb“ abschaltet (und keine Sicherheitskopie wählt), dem überschreibt die geschnittene Datei
das Original in einem Schritt; es ist dann endgültig gelöscht, die Rückfrage weist darauf hin. Anfangs ist die Sicherheitskopie
aus und der Papierkorb an. Beide Haken werden in der Datenbank gespeichert und lassen sich auch unter Einstellungen → Schneiden ändern.

### Wiedergabe

| Weg | Wann | Umsetzung |
|---|---|---|
| Direkt | MP4/WebM mit browsertauglichen Codecs | Datei mit HTTP-Range |
| Remux | z. B. MKV mit H.264/AAC | FFmpeg kopiert die Spuren in fragmentiertes MP4 |
| Transkodierung | z. B. HEVC, AC3, DTS | nur die betroffene Spur wird neu kodiert (H.264 veryfast bzw. AAC) |

### Wiedererkennung

Jedes Video erhält einen Fingerabdruck (Größe + SHA-256 über die ersten und letzten 4 MiB).
Umbenannte oder verschobene Dateien behalten so ihre Tags. Nicht erreichbare Stammverzeichnisse
(z. B. ausgehängte Platten) werden beim Scan übersprungen, ihre Videos werden nicht als fehlend markiert.

## Entwicklung

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Die Tests erzeugen kleine Testvideos mit FFmpeg (MP4 H.264/AAC, MKV H.264/AAC, MKV HEVC/AC3).

### Übersetzungen

Alle Texte liegen in `videotagger/locales/<sprache>.json`, eine Datei je Sprache, im Format von
[i18next](https://www.i18next.com/misc/json-format). i18next selbst liegt in `videotagger/static/vendor/` bei, es wird nichts nachgeladen.

**Neue Sprache ergänzen** (ohne Codeänderung):

1. `en.json` oder `de.json` als `<sprache>.json` kopieren. Der Dateiname ist das Sprachkürzel, z. B. `it.json` oder `pt-BR.json`.
2. Unter `_meta` den Eigennamen (`name`, erscheint in der Auswahl) und die Schreibweise für Datum und Zahlen (`locale`, z. B. `it-IT`) eintragen.
3. Die Texte rechts vom Doppelpunkt übersetzen. Schlüssel und Platzhalter wie `{{name}}` bleiben unverändert, HTML-Auszeichnung gibt es
   nur in Schlüsseln mit `_html`. Die Endungen `_one`, `_many` und `_other` sind Mehrzahlformen; welche eine Sprache braucht, zeigt
   [diese Übersicht](https://www.unicode.org/cldr/charts/latest/supplemental/language_plural_rules.html).
4. `python -m videotagger.i18n` ausführen: listet fehlende und unbekannte Schlüssel und falsche Platzhalter auf.
5. VideoTagger neu starten. Die Sprache steht jetzt unter Einstellungen → Sprache.

Im Windows-ZIP liegt der Ordner unter `python\Lib\site-packages\videotagger\locales`. Das AppImage ist schreibgeschützt; dort für eine
eigene Sprache aus dem Quellcode starten. Eine neue Version ersetzt den Ordner, eigene Sprachdateien also aufheben oder als Pull Request beitragen.

Eine Datei darf unvollständig sein: Fehlt ein Text oder ist er leer, gilt erst die Grundsprache (`pt` für `pt-BR`), dann Deutsch.

## Stand

Phasen 1 bis 3 laut Spezifikation v1.1: Grundanwendung, Suchsystem, Export und Komfortfunktionen.

## Lizenz

VideoTagger ist für alle frei und mit [CC0 1.0](LICENSE) in die Gemeinfreiheit entlassen. Jeder darf es für jeden Zweck nutzen, ändern, weitergeben und verkaufen, ohne zu
fragen und ohne den Autor zu nennen. Es gibt keine Gewährleistung. Wer einen Pull Request öffnet, stellt seinen Beitrag ebenfalls unter CC0 1.0.

### Drittsoftware

Einschränkungen kommen nur von Drittanbietern, deren Software ihre eigenen Lizenzen behält. VideoTagger verwendet:

| Software | Lizenz | Wofür |
|---|---|---|
| [Python](https://www.python.org) | PSF License 2.0 | Laufzeitumgebung |
| [SQLite](https://www.sqlite.org) | Gemeinfrei | Datenbank |
| [FFmpeg](https://ffmpeg.org) (GPL-Variante) | GPL 2.0 oder neuer | Videos einlesen, abspielen und schneiden |
| [x264](https://www.videolan.org/developers/x264.html), [x265](https://www.x265.org) | GPL 2.0 oder neuer | Video-Encoder, die FFmpeg nutzt |
| [FastAPI](https://fastapi.tiangolo.com) | MIT | Web-Framework |
| [Uvicorn](https://uvicorn.dev) | BSD-3-Clause | Webserver |
| [platformdirs](https://github.com/tox-dev/platformdirs) | MIT | Ordner für Einstellungen und Daten |
| [Send2Trash](https://github.com/arsenetar/send2trash) | BSD-3-Clause | Dateien in den Papierkorb verschieben |
| [i18next](https://www.i18next.com) | MIT ([Text](videotagger/static/vendor/i18next.LICENSE.txt)) | Übersetzungen im Browser |
| [AppImage-Laufzeit](https://github.com/AppImage/type2-runtime) | MIT | Startet das AppImage |

FFmpeg ist ein eigenes Programm, VideoTagger ruft es nur auf. Wer das AppImage oder das Windows-ZIP weitergibt, muss die Bedingungen der enthaltenen Software einhalten, vor allem die GPL für FFmpeg.

**Weitere Python-Pakete**, die von den genannten benötigt werden oder zu Python gehören: Starlette, h11, click, idna (BSD-3-Clause); Pydantic, pydantic-core, AnyIO, annotated-doc, annotated-types, typing-inspection, pip, setuptools, wheel (MIT); typing-extensions (PSF 2.0); opentelemetry-api (Apache 2.0); packaging (Apache 2.0 oder BSD-2-Clause).

**Nur für Entwicklung und Paketbau**, nicht in den Downloads enthalten: pytest, pefile, appimagetool (MIT); HTTPX, micromamba (BSD-3-Clause). Python für das AppImage, FFmpeg und deren Bibliotheken
sind Pakete von [conda-forge](https://conda-forge.org).

<details>
<summary><b>Bibliotheken, die mit FFmpeg und Python im AppImage und im Windows-ZIP liegen</b></summary>

Das Windows-ZIP enthält nur einen Teil davon. Die Liste kann sich mit jedem Paketbau leicht ändern; genaue Versionen und Herkunft stehen in `PACKAGES.txt` im jeweiligen Download.

| Lizenz | Bibliotheken |
|---|---|
| 0BSD | XZ Utils (liblzma) |
| AFL-2.1 OR GPL-2.0-or-later | D-Bus |
| Apache-2.0 | Abseil, LERC, oneTBB, OpenCL Headers, OpenSSL, OpenVINO, Shaderc, SPIRV-Tools, Vulkan Loader |
| Apache-2.0 OR BSD-3-Clause | Highway |
| Apache-2.0 WITH LLVM-exception | Thread Composability Manager |
| BSD-2-Clause | AOM, dav1d, mpdecimal, ocl-icd, OpenH264, SVT-AV1 |
| BSD-3-Clause | DejaVu Sans Mono, FLAC, glslang, hwloc, libcap, libjxl, libuuid, libvpx, Ogg, Opus, PCRE2, Protocol Buffers, Snappy, Vorbis, WebP, Zstandard |
| bzip2 license | bzip2 |
| GPL-2.0-only OR FTL | FreeType |
| GPL-2.0-or-later | x264, x265 |
| GPL-2.0-or-later OR LGPL-3.0-or-later | GMP |
| GPL-3.0-only | GNU Binutils (ld), Readline |
| GPL-3.0-only WITH GCC-exception-3.1 | GCC runtime libraries |
| HPND | LibTIFF |
| IJG AND BSD-3-Clause AND Zlib | libjpeg-turbo |
| ISC | libass, Mozilla CA certificates |
| LGPL-2.0-only | LAME |
| LGPL-2.0-or-later | Graphite2 |
| LGPL-2.1-only | libiconv, libnsl, mpg123 |
| LGPL-2.1-only OR MPL-1.1 | cairo |
| LGPL-2.1-or-later | ALSA, FriBidi, GdkPixbuf, gettext (libintl), GLib, libplacebo, librsvg, libsndfile, libusb, libxcrypt, Pango, PulseAudio client, systemd (libsystemd, libudev) |
| libpng license | libpng |
| Microsoft-Lizenzbedingungen | Microsoft UCRT, Microsoft Visual C++ runtime |
| MIT | Brotli, Expat, fontconfig, HarfBuzz, ICU, Intel GmmLib, Intel Media Driver, Intel VPL, libdeflate, libdovi, libdrm, libffi, libpciaccess, libunwind, liburing, libva, libxml2, Little CMS, oneAPI Level Zero, Pixman, pugixml, Wayland, X.Org client libraries, XCB, XKeyboardConfig |
| MIT AND MIT-open-group AND HPND AND HPND-sell-variant AND ISC | libxkbcommon |
| MIT-style (GLVND) | GLVND |
| OFL-1.1 | Inconsolata, Source Code Pro |
| Gemeinfrei | IANA tz database |
| Tcl/Tk license | Tcl/Tk |
| Ubuntu-font-1.0 | Ubuntu Font |
| X11 AND BSD-3-Clause | ncurses |
| Zlib | SDL, zlib |

</details>

Die Lizenztexte liegen im Windows-ZIP im Ordner `Lizenzen`, im AppImage unter `usr/share/licenses` (sichtbar nach `--appimage-extract`). Die der Python-Pakete stehen
in den Ordnern `*.dist-info` unter `site-packages`.
