# VideoTagger

[English](README.md) | **Deutsch**

Lokale Webanwendung zum Verwalten, Abspielen und Verschlagworten einer Videosammlung unter Linux und Windows.
Videos bleiben an ihrem Ort und werden nur verändert, wenn man sie im Player ausdrücklich schneidet. Pfade, technische Eigenschaften und Tags liegen in einer SQLite-Datenbank.

![Dashboard: Zahl der getaggten und ungetaggten Videos, Schnellfilter und Videoliste mit Tags und Bewertung](docs/images/dashboard-de.png)

![Player: Video, daneben Tags, Vorschläge und Bewertung mit Sternen](docs/images/player-de.png)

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

## Bedienung

1. Unter **Einstellungen → Videoordner** die eigenen Ordner eintragen und einen Scan starten.
2. Im **Dashboard** „Taggen starten“ wählen.
3. Im **Player** Tags und Bewertung vergeben und mit „Speichern und nächstes“ (`Strg`+`Enter`) weiter zum nächsten Video.
4. In der **Suche** Videos mit Ausdrücken wie `urlaub UND (strand ODER berge) UND bewertung:>=4` finden und die Treffer als M3U-Playlist oder CSV exportieren.

Alles Weitere steht in der **[Bedienungsanleitung](docs/bedienung.md)**: Tasten, mehrere Videos auf einmal taggen, [schneiden und löschen](docs/bedienung.md#player), die [Suchsyntax](docs/bedienung.md#suchsyntax),
[CSV importieren](docs/bedienung.md#csv-importieren) und [wo Einstellungen und Datenbank liegen](docs/bedienung.md#dateien-und-konfiguration).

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
