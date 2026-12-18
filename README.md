# VideoTagger

Lokale Webanwendung zum Verwalten, Abspielen und Verschlagworten einer Videosammlung unter Linux und Windows.
Videos bleiben an ihrem Ort und werden nie verändert. Pfade, technische Eigenschaften und Tags liegen in einer SQLite-Datenbank.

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

Die Anwendung läuft unter <http://127.0.0.1:8000> und ist nur vom eigenen Rechner erreichbar.

## Dateien

| Datei | Linux | Windows |
|---|---|---|
| Konfiguration | `~/.config/videotagger/config.json` | `%APPDATA%\VideoTagger\config.json` |
| Datenbank | `~/.local/share/videotagger/videos.db` | `%LOCALAPPDATA%\VideoTagger\videos.db` |
| Log-Datei | `~/.local/state/videotagger/videotagger.log` | `%LOCALAPPDATA%\VideoTagger\Logs\videotagger.log` |

`config.json` enthält nur Port, Datenbankpfad und optional den FFmpeg-Pfad (Ordner oder Pfad zu `ffmpeg`):

```json
{ "port": 8000, "database": null, "ffmpeg_path": null }
```

Ordner, Dateiendungen und alle anderen Einstellungen werden in der Anwendung gepflegt und in der Datenbank gespeichert.

## Bedienung

1. **Einstellungen → Videoordner**: Stammverzeichnisse eintragen (z. B. `/mnt/videos`, `D:\Videos`, `\\nas\serien`) und Scan starten.
2. **Dashboard**: zeigt Gesamtzahl, getaggte und ungetaggte Videos. Ein Klick auf ein ungetaggtes Video öffnet den Player.
3. **Player**: Tags eingeben (Autovervollständigung, neue Tags nach Rückfrage), dann „Speichern und nächstes“ (`Strg`+`Enter`).
4. **Tags**: Übersicht mit Anzahl, Umbenennen, Zusammenführen, Beschreibung, Löschen. Ein Klick auf einen Tag öffnet die Suche.
5. **Suche**: Tags mit `UND`, `ODER`, `NICHT` und Klammern kombinieren, dazu Filter für Dateiname, Tag-Status, Ordner und fehlende Videos.
   Daneben eine **SQL-Konsole** für freie, nur lesende Abfragen.

### Suchsyntax

| Ausdruck | Ergebnis |
|---|---|
| `A UND B` | Videos mit beiden Tags |
| `A ODER B` | Videos mit mindestens einem der Tags |
| `A UND B UND NICHT C` | Videos mit A und B, aber ohne C |
| `A UND (B ODER C)` | Videos mit A und mindestens einem von B oder C |
| `"Road Trip" ODER urlaub` | Tag-Namen mit Leerzeichen in Anführungszeichen, Groß-/Kleinschreibung egal |

Rangfolge: NICHT vor UND vor ODER. `AND`, `OR`, `NOT` werden ebenfalls akzeptiert.

Tasten im Player: `Leertaste` Play/Pause, `←`/`→` 10 Sekunden spulen, `F` Vollbild, `M` Stumm.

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

## Stand

Phase 1 (Grundanwendung) und Phase 2 (Suchsystem) laut Spezifikation v1.1. Export (Phase 3) folgt.
