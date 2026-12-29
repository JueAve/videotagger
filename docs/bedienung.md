# VideoTagger bedienen

[English](usage.md) | **Deutsch** | [Zurück zur README](../README.de.md)

**Inhalt:** [Überblick](#überblick) · [Player](#player) · [Suchsyntax](#suchsyntax) · [Export](#export) · [CSV importieren](#csv-importieren) · [Wiedergabe](#wiedergabe) · [Wiedererkennung](#wiedererkennung) · [Dateien und Konfiguration](#dateien-und-konfiguration)

## Überblick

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
   Das geht auch in der SQL-Konsole, wenn das Ergebnis die Spalte `id` oder `path` aus `videos` oder `v_onlytag` enthält, z. B.
   `SELECT id, filename FROM videos WHERE height >= 720`. Die Kopf-Checkbox wählt dort alle Ergebniszeilen. Nach dem Taggen wird die Abfrage
   neu ausgeführt. Lassen sich die Zeilen keinem Video sicher zuordnen (z. B. bei IDs aus `tags`), gibt es keine Checkboxen, und ein Hinweis über dem Ergebnis nennt den Grund.
4. **Tags**: Übersicht mit Anzahl, Umbenennen, Zusammenführen, Beschreibung, Löschen. Ein Klick auf einen Tag öffnet die Suche.
   Videos in nicht aktiven Videoordnern zählen nicht mit; vor dem Löschen und Zusammenführen nennt die Rückfrage sie eigens.
5. **Suche**: Tags mit `UND`, `ODER`, `NICHT` und Klammern kombinieren, dazu Filter für Dateiname, Tag-Status, Ordner und fehlende Videos.
   Filter und Sortierung auch nach Bewertung. Eine Seite zeigt bis zu 5000 Treffer. Mit „Löschen“ am Ende einer Trefferzeile wird nach Rückfrage nur der Eintrag eines Videos
   aus der Datenbank entfernt (mit Tags und Bewertung); die Datei bleibt unverändert liegen und wird beim nächsten Scan wieder als neues,
   ungetaggtes Video aufgenommen. Die Datei selbst löscht der Knopf im Player (Papierkorb). Daneben eine **SQL-Konsole** für freie Abfragen. Erlaubt ist nur SELECT (auch mit WITH); INSERT, UPDATE, DELETE, DROP, PRAGMA und andere ändernde Befehle werden abgewiesen. Angezeigt werden alle Ergebniszeilen, ohne feste Obergrenze. Nach 10 Sekunden bricht eine Abfrage ab, und extrem große Ergebnisse (ab etwa 400.000 Zeilen, bei viel Text früher) werden mit einer Meldung abgewiesen statt gekürzt.
   Der View `v_onlytag` enthält alle Videos mit genau einem Tag: `SELECT * FROM v_onlytag WHERE tag = 'ABC'` liefert die Videos, die nur den Tag „ABC“ und
   keinen weiteren haben (Groß-/Kleinschreibung egal). Die Abfrage steht auch unter „Beispielabfragen…“.
   Videoordner, die in den Einstellungen nicht „Aktiv“ sind, erscheinen samt ihren Videos weder in der Suche noch in der SQL-Konsole
   (`folders`, `videos`, `video_tags`, `v_onlytag`). Tags und Bewertungen bleiben erhalten und sind wieder da, sobald der Ordner aktiv ist.
   Wer in der SQL-Konsole trotzdem alles abfragen will, schreibt `main.` vor die Tabelle: `SELECT * FROM main.videos`.
   Eine erfolgreich ausgeführte Abfrage lässt sich mit „Speichern…“ unter einem Namen in der Datenbank ablegen. Gespeicherte Abfragen stehen unter dem
   Eingabefeld: Ein Klick lädt die Abfrage und führt sie aus, „×“ löscht sie nach Rückfrage. Wer sie ändern will, führt die geänderte Fassung aus und
   speichert sie unter demselben Namen; vor dem Ersetzen wird gefragt.

Oben rechts in der Menüleiste schaltet das Mond-/Sonnensymbol zwischen hellem und dunklem Modus um. Die Wahl wird in der
Datenbank gespeichert und gilt damit in jedem Browser; solange nichts gewählt ist, folgt VideoTagger der Systemeinstellung.

**Sprache**: Unter **Einstellungen → Sprache** stehen alle installierten Sprachen zur Wahl, mitgeliefert sind Deutsch, Englisch,
Französisch und Spanisch. „Automatisch“ (Standard) folgt der Sprache des Browsers; gibt es dafür keine Übersetzung, gilt Deutsch. Die
Wahl wird in der Datenbank gespeichert und gilt für Oberfläche und Fehlermeldungen. In jeder Sprache gleich bleiben die Spaltennamen im
CSV-Export (`pfad`, `bewertung` …), damit sich die Dateien überall wieder importieren lassen, und die Log-Datei (Deutsch). Suchausdrücke
funktionieren unabhängig von der Sprache mit `UND`/`ODER`/`NICHT` und `AND`/`OR`/`NOT`; die englische, französische und spanische
Oberfläche zeigt die englischen Operatoren.

In den Einstellungen lässt sich ein automatischer Scan beim Programmstart einschalten.

## Player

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
Datenbank entfernt und die Datei in den Papierkorb verschoben; danach öffnet sich das nächste Video aus dem Schnellfilter.
Gibt es keinen Papierkorb (z. B. Netzlaufwerk unter Windows), bleibt die Datei unverändert und es erscheint ein Hinweis.
Kann unter Linux auf dem Laufwerk der Datei kein Papierkorb angelegt werden (z. B. Cryptomator oder andere FUSE-Laufwerke),
landet sie im Papierkorb im Home-Verzeichnis; bei großen Dateien dauert das Kopieren dorthin etwas.

**Ohne Papierkorb löschen**: Unter **Einstellungen → Löschen** lässt sich „Sofort endgültig löschen, ohne Papierkorb“ wählen. „Video löschen“
löscht die Datei dann sofort und unwiederbringlich, auch auf Laufwerken ohne Papierkorb; die Rückfrage weist darauf hin. Aus Sicherheitsgründen wird
diese Wahl nicht gespeichert: Sie gilt, bis VideoTagger beendet wird (nicht nur der Browser), danach ist wieder „In den Papierkorb löschen“ eingestellt.
Für den Schnitteditor gilt sie nicht, er hat eine eigene Auswahl.

**Schneiden** (Bereich „Schneiden“ unter dem Video, ähnlich Avidemux): An die gewünschte Stelle spulen und mit `I` bzw.
„[ Anfang“ den Anfang, mit `O` bzw. „Ende ]“ das Ende eines Bereichs setzen. „✂ Entfernen“ (`X`) merkt ihn zum
Herausschneiden vor (rot im Balken), „Nur das behalten“ merkt alles davor und danach vor. Fehlt der Anfang, gilt der Videoanfang,
fehlt das Ende, das Videoende. Mehrere Bereiche sind möglich, × nimmt einen wieder heraus. „Schnitt speichern…“ schneidet nach
einer Rückfrage mit FFmpeg ohne Neukodierung und ersetzt die Datei; Tags und Bewertung bleiben erhalten. Weil nicht neu kodiert wird,
beginnt jeder behaltene Abschnitt am Keyframe vor dem gewählten Anfang, also unter Umständen ein bis zwei Sekunden früher.
Was mit dem Original geschieht, bestimmt die Auswahl „Original“; es gilt immer genau eine der drei Möglichkeiten:

- **In den Papierkorb** (Standard): Das Original wird in den Papierkorb verschoben.
- **Sicherheitskopie (.bak)**: Es bleibt als `<Name>.bak` (z. B. `Urlaub.mp4.bak`) neben dem Video liegen; der Scanner ignoriert diese Dateien.
- **Endgültig löschen**: Die geschnittene Datei überschreibt das Original in einem Schritt; es ist dann unwiederbringlich weg, die Rückfrage weist darauf hin.

Die Wahl wird in der Datenbank gespeichert und lässt sich auch unter **Einstellungen → Schneiden** ändern.

## Suchsyntax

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

## Export

Auf der Suchseite lassen sich alle Treffer der aktuellen Suche exportieren, in der gewählten Sortierung:

- **M3U**: erweiterte Playlist (UTF-8) mit den Originalpfaden, z. B. für VLC oder mpv.
- **CSV**: Übersicht mit technischen Details (UTF-8 mit BOM, Semikolon, Dezimalkomma), öffnet sich direkt in LibreOffice Calc und Excel.

Der Dateiname ergibt sich aus der Suchanfrage, z. B. wird aus `bewertung:>3 AND ABC` die Datei
`Bewertung_groesser_3_AND_ABC.m3u`. Ohne Suchanfrage (und beim Export aus der SQL-Konsole) heißt die Datei
`videotagger-<Datum>-<Uhrzeit>`.

Fehlende Videos werden nie exportiert.

In der **SQL-Konsole** stehen die Knöpfe M3U und CSV über dem Ergebnis. Exportiert wird immer die angezeigte Abfrage:

- Enthält das Ergebnis Videos (erkennbar an den Checkboxen, also mit der Spalte `id` oder `path` aus `videos`), entstehen dieselbe Playlist und
  dieselbe CSV-Übersicht wie bei der Suche, in der Reihenfolge des Ergebnisses und mit jedem Video nur einmal.
- Bei anderen Ergebnissen, z. B. der Anzahl Videos je Tag, enthält die CSV die Tabelle, wie sie angezeigt wird. Eine Playlist gibt es dann nicht.

## CSV importieren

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

## Wiedergabe

| Weg | Wann | Umsetzung |
|---|---|---|
| Direkt | MP4/WebM mit browsertauglichen Codecs | Datei mit HTTP-Range |
| Remux | z. B. MKV mit H.264/AAC | FFmpeg kopiert die Spuren in fragmentiertes MP4 |
| Transkodierung | z. B. HEVC, AC3, DTS | nur die betroffene Spur wird neu kodiert (H.264 veryfast bzw. AAC) |

## Wiedererkennung

Jedes Video erhält einen Fingerabdruck (Größe + SHA-256 über die ersten und letzten 4 MiB).
Umbenannte oder verschobene Dateien behalten so beim nächsten Scan ihre Tags und ihre Bewertung, auch wenn sie in einen
anderen eingetragenen Videoordner verschoben wurden. Nicht erreichbare oder völlig leere Stammverzeichnisse
(z. B. ausgehängte Platten) werden beim Scan übersprungen, ihre Videos werden nicht als fehlend markiert.

- **Alter Ordner jetzt leer oder nicht erreichbar**: VideoTagger kann nicht erkennen, ob die Videos verschoben wurden oder nur das
  Laufwerk fehlt. Das Video am neuen Ort übernimmt Tags und Bewertung, der alte Eintrag bleibt zusätzlich stehen. Wird der alte
  Ordner nicht mehr gebraucht, lässt er sich unter **Einstellungen → Videoordner** samt seinen Einträgen entfernen.
- **Mehrere gleiche Kopien**: Haben sie verschiedene Tags oder Bewertungen, entscheidet der Dateiname. Ist auch der nicht eindeutig,
  erscheint das Video unter **Einstellungen → Zuordnung prüfen**.
- **Nur kopiert**: Liegt das Original noch am alten Ort, ist die Kopie ein neues Video ohne Tags. Wird das Original später gelöscht,
  übernimmt die Kopie beim nächsten Scan dessen Tags und Bewertung, sofern sie selbst noch keine hat.

Der Scan speichert zu jeder Datei zwei Daten, beide in UTC in der Tabelle `videos`:

| | SQL-Konsole | Player | CSV-Export |
|---|---|---|---|
| Erstelldatum | `file_created_at` | „Datei erstellt“ | `erstellt` |
| Letzte Änderung | `file_last_change_at` | „Datei geändert“ | `geaendert` |

Das Erstelldatum ist das Datum, das das Dateisystem führt: Wird eine Datei auf ein anderes Laufwerk kopiert oder geschnitten, gilt
dort meist der Zeitpunkt des Kopierens bzw. Schneidens. Manche Laufwerke liefern unter Linux keines, z. B. Cryptomator-Tresore und
einige Netzlaufwerke; dann bleibt es leer. Dashboard und Suche können nach dem Erstelldatum sortieren. Fehlt es, zählt dabei das
Änderungsdatum, das Dashboard zeigt es dann grau.

## Dateien und Konfiguration

| Datei | Linux | Windows |
|---|---|---|
| Konfiguration | `~/.config/videotagger/config.json` | `%APPDATA%\VideoTagger\config.json` |
| Datenbank | `~/.local/share/videotagger/videos.db` | `%LOCALAPPDATA%\VideoTagger\videos.db` |
| Sicherungen der Datenbank | `~/.local/share/videotagger/backups/` | `%LOCALAPPDATA%\VideoTagger\backups\` |
| Log-Datei | `~/.local/state/videotagger/videotagger.log` | `%LOCALAPPDATA%\VideoTagger\Logs\videotagger.log` |

`config.json` enthält nur Port, Datenbankpfad und optional den FFmpeg-Pfad (Ordner oder Pfad zu `ffmpeg`):

```json
{ "port": 8421, "database": null, "ffmpeg_path": null }
```

Ist der Port belegt, bricht der Start mit einem Hinweis ab. Dann einen anderen Port in `config.json` eintragen
oder einmalig mit `--port` starten, z. B. `python -m videotagger --port 8422` bzw. `./start.sh --port 8422`.

Ordner, Dateiendungen und alle anderen Einstellungen werden in der Anwendung gepflegt und in der Datenbank gespeichert
(Ausnahme: endgültiges Löschen, das nach jedem Start neu eingeschaltet werden muss).

### Datenbank sichern und wiederherstellen

Solange VideoTagger läuft, sichert es die Datenbank jede Stunde in den Ordner `backups` neben der Datenbank, z. B. als
`videos_2026-12-29_17-00-00.db`. Eine neue Sicherung entsteht nur, wenn sich der Inhalt (Hash) seit der letzten geändert hat. Liegt die
letzte Sicherung beim Start mindestens eine Stunde zurück, wird sofort geprüft. Es bleiben höchstens 25 Sicherungen, danach wird die
älteste gelöscht. Gesichert wird nur die Datenbank (Tags, Bewertungen, Einstellungen), nicht die Videos.

Zum Wiederherstellen VideoTagger beenden, `videos.db` sowie, falls vorhanden, `videos.db-wal` und `videos.db-shm` an einen anderen Ort
verschieben, die gewünschte Sicherung an die Stelle von `videos.db` kopieren und VideoTagger wieder starten.
