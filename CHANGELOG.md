# Changelog

Alle nennenswerten Änderungen an VideoTagger stehen in dieser Datei. Das Format folgt
[Keep a Changelog](https://keepachangelog.com/de/1.1.0/).

Versionen heißen `<JJJJ-MM-TT>_<PR>`: Datum der Veröffentlichung und Nummer des Pull Requests, der sie
veröffentlicht, z. B. `2026-12-19_29`. Die Versionsnummer steht an einer einzigen Stelle, in
`videotagger/__init__.py` (`__version__`). Die Anzeige oben rechts in der Menüleiste, die Build-Skripte für
AppImage und Windows-ZIP und `pyproject.toml` lesen sie von dort.

Jeder Pull Request setzt seine eigene Version (`<Datum>_<Nummer des PRs>`) und trägt hier einen Abschnitt dafür ein.

## 2026-12-29_73

### Geändert
- Einstellungen und Player: Was beim Schneiden mit dem Original geschieht, wählt man jetzt über Radiobuttons (Papierkorb, Sicherheitskopie oder endgültig löschen) statt über zwei voneinander abhängige Haken; die bisherige Wahl bleibt erhalten.

## 2026-12-29_72

### Geändert
- Suche: Die Tag-Suche zeigt jetzt bis zu 5000 Treffer pro Seite statt 50; so viele Videos lassen sich dort auch auf einmal auswählen und taggen.
- Suche: Beim Blättern beginnt die neue Seite oben bei den ersten Treffern.

## 2026-12-29_71

### Geändert
- SQL-Konsole: Der Export als M3U und CSV steht jetzt bei allen Ergebnissen bereit, in denen sich Videos ankreuzen lassen, nicht mehr nur mit einer Spalte `id`.
- SQL-Konsole: Ergebnisse ohne Videos (z. B. Anzahl Videos je Tag) lassen sich als CSV-Tabelle exportieren.

### Behoben
- SQL-Konsole: Der Export enthält keine falschen Videos mehr, wenn die Spalte `id` aus einer anderen Tabelle stammt (z. B. `tags`), und nutzt immer die angezeigte Abfrage statt eines inzwischen geänderten Textes im Eingabefeld.

## 2026-12-29_70

### Behoben
- SQL-Konsole: Bei breiten Ergebnissen bleiben die Checkboxen beim Scrollen nach rechts sichtbar, und eine neu ausgeführte Abfrage beginnt wieder ganz links, sodass die erste Spalte (z. B. `id`) nicht mehr verdeckt ist.

## 2026-12-29_69

### Behoben
- SQL-Konsole: Videos lassen sich jetzt auch bei Abfragen ankreuzen und taggen, die nur den Pfad (`path`) oder die `video_id` aus `video_tags` liefern, die Spalte `id` umbenennen oder `WITH` und Unterabfragen verwenden.
- SQL-Konsole: Gibt es zu einem Ergebnis keine Checkboxen, steht der Grund jetzt über der Tabelle.

## 2026-12-29_68

### Behoben
- Scan: Videos behalten Tags und Bewertung beim Verschieben in einen anderen Videoordner jetzt auch dann, wenn der alte Ordner danach leer, nicht erreichbar oder abgeschaltet ist, wenn es mehrere gleiche Kopien mit denselben Tags und derselben Bewertung gab oder wenn die Datei schon während des Verschiebens am neuen Ort erfasst wurde.
- Einstellungen: „Zuordnung prüfen“ übernimmt die Bewertung der vorhandenen Datei, wenn der fehlende Eintrag keine hat.

## 2026-12-29_67

### Geändert
- SQL-Konsole: Videoordner, die in den Einstellungen nicht „Aktiv“ sind, erscheinen samt ihren Videos und deren Tag-Zuordnungen nicht mehr in den Ergebnissen; mit `main.` vor dem Tabellennamen (`main.videos`) lassen sie sich weiterhin abfragen.
- Suche: Die Ordnerauswahl zeigt nur noch aktive Videoordner.
- Tags: Die Anzahl in der Tag-Übersicht und in den Tag-Vorschlägen zählt nur noch Videos aus aktiven Ordnern; beim Löschen und Zusammenführen nennt die Rückfrage auch die Videos in nicht aktiven Ordnern.

## 2026-12-29_66

### Hinzugefügt
- Datenbank: VideoTagger sichert die Datenbank im laufenden Betrieb jede Stunde in den Ordner `backups` neben der Datenbank, sofern sich ihr Inhalt (Hash) seit der letzten Sicherung geändert hat; es bleiben höchstens 25 Sicherungen, danach wird die älteste gelöscht.

## 2026-12-29_65

### Hinzugefügt
- SQL-Konsole: Videos im Ergebnis lassen sich wie im Dashboard ankreuzen und gemeinsam taggen, sobald das Ergebnis die Spalte `id` aus `videos` oder `v_onlytag` enthält; danach wird die Abfrage neu ausgeführt.

## 2026-12-28_64

### Hinzugefügt
- SQL-Konsole: Der neue View `v_onlytag` liefert Videos mit genau einem Tag, z. B. `SELECT * FROM v_onlytag WHERE tag = 'ABC'`; die Abfrage steht auch in den Beispielabfragen („Videos nur mit Tag 'ABC'“).

## 2026-12-27_63

### Hinzugefügt
- Einstellungen: Unter „Löschen“ lässt sich wählen, ob „Video löschen“ im Player die Datei in den Papierkorb verschiebt (Standard) oder sofort endgültig löscht; das endgültige Löschen wird aus Sicherheitsgründen nicht gespeichert und muss nach jedem Start von VideoTagger neu eingeschaltet werden.

## 2026-12-27_62

### Behoben
- Player: Beim Entfernen eines Tags über das × öffnet sich die Vorschlagsliste nicht mehr, sie erscheint erst beim Klick ins Eingabefeld.

## 2026-12-27_61

### Geändert
- Datenbank: Erstelldatum und Änderungsdatum der Datei stehen in zwei getrennten Spalten: `file_created_at` enthält nur echte Erstelldaten und bleibt sonst leer, `file_last_change_at` (bisher `mtime`) enthält immer das Änderungsdatum. Eigene SQL-Abfragen mit `mtime` müssen angepasst werden.
- Player: Die Details zeigen beide Daten, „Datei erstellt“ und „Datei geändert“.

### Entfernt
- Datenbank: Die Spalte `file_created_source` und das ersatzweise eingetragene Änderungsdatum in `file_created_at`.

## 2026-12-27_60

### Behoben
- Datenbank: Liefert ein Laufwerk kein Erstelldatum (z. B. ein Cryptomator-Tresor unter Linux), steht in `file_created_at` jetzt das Änderungsdatum statt nichts, auch bei vorhandenen Videos und ohne neuen Scan; die neue Spalte `file_created_source` unterscheidet echte Erstelldaten (`file`) vom Ersatz (`mtime`).

## 2026-12-27_59

### Geändert
- SQL-Konsole: Ergebnisse sind nicht mehr auf 1.000 Zeilen begrenzt, auch lange Listen werden vollständig angezeigt und lassen sich flüssig durchblättern.
- SQL-Konsole: Der Export übernimmt alle Videos des Ergebnisses statt höchstens 100.000 Zeilen; nur extrem große Ergebnisse werden mit einer Meldung abgewiesen.

## 2026-12-27_58

### Hinzugefügt
- SQL-Konsole: Erfolgreich ausgeführte Abfragen lassen sich unter einem Namen speichern, mit einem Klick wieder ausführen, ersetzen und löschen.

## 2026-12-27_57

### Behoben
- Dashboard, Suche und Player: Liefert ein Laufwerk kein Erstelldatum (z. B. ein Cryptomator-Tresor unter Linux), zählt stattdessen das Änderungsdatum der Datei; es ist als solches gekennzeichnet.

## 2026-12-27_56

### Hinzugefügt
- Dashboard: Die Liste zeigt das Erstelldatum der Datei und lässt sich danach sortieren; die Reihenfolge gilt auch für Vor/Zurück und „Speichern und nächstes“ im Player.
- Suche: Treffer lassen sich nach dem Erstelldatum der Datei sortieren.
- Export: Die CSV-Datei enthält das Erstelldatum in der neuen letzten Spalte `erstellt`.

## 2026-12-27_55

### Hinzugefügt
- Datenbank: Der Scan speichert jetzt das Erstelldatum jeder Videodatei; der Player zeigt es in den Details als „Datei erstellt“, und in der SQL-Konsole steht es als Spalte `file_created_at` bereit. Vorhandene Videos bekommen es beim nächsten Scan.

## 2026-12-24_54

### Geändert
- Große Sammlungen: Player, Suche und Tag-Seite laden die Tag-Liste deutlich schneller (bei 200.000 Videos vorher rund eine Sekunde).
- Große Sammlungen: Vor/Zurück im Player und die Suche ohne Filter sind bei Sortierung nach Pfad oder Dateiname schneller; die Datenbank wird dafür beim ersten Start einmalig ergänzt.

## 2026-12-24_53

### Geändert
- Anleitung: Die READMEs zeigen jetzt Screenshots von Dashboard und Player und sind kürzer; die ausführliche Bedienungsanleitung steht in `docs/bedienung.md` (Englisch: `docs/usage.md`) und liegt auch im Windows-ZIP.

## 2026-12-24_52

### Geändert
- Anleitung: Beide READMEs erklären jetzt am Anfang, was VideoTagger nicht ist (kein Medienserver, kein Ersatz für Plex, Jellyfin oder Kodi).

## 2026-12-24_51

### Geändert
- Anleitung: Beide READMEs nennen jetzt SQLite und alle andere Drittsoftware mit ihrer Lizenz.

## 2026-12-24_50

### Geändert
- Lizenz: VideoTagger ist jetzt ganz frei (CC0 1.0, gemeinfrei) statt unter der MIT-Lizenz; Einschränkungen gibt es nur noch durch mitgelieferte Programme von Drittanbietern wie FFmpeg.

## 2026-12-24_49

### Hinzugefügt
- Lizenz: VideoTagger steht jetzt unter der MIT-Lizenz; der Hinweis steht auch unter Einstellungen → System.
- Pakete: AppImage und Windows-ZIP enthalten die Lizenztexte und die Herkunft von FFmpeg und allen mitgelieferten Bibliotheken.

### Geändert
- Anleitung: `README.md` ist jetzt Englisch und erklärt Schritt für Schritt, wie man eine neue Sprachdatei erstellt; die deutsche Anleitung steht in `README.de.md`.

## 2026-12-24_48

### Hinzugefügt
- Einstellungen: Die Oberfläche gibt es auf Deutsch, Englisch, Französisch und Spanisch; unter „Sprache“ lässt sich eine installierte Sprache wählen, ohne Wahl gilt die Sprache des Browsers und sonst Deutsch.
- Sprachen: Eine weitere Sprache braucht nur eine Datei in `videotagger/locales/`; fehlende Texte erscheinen auf Deutsch, `python -m videotagger.i18n` zeigt, was noch fehlt.

### Geändert
- Datum, Zahlen und alphabetische Sortierung in der Oberfläche richten sich nach der gewählten Sprache, ebenso der Bewertungsteil im Dateinamen eines Exports.
- SQL-Konsole: Die Spalten der Beispielabfragen „Längste Videos“ und „Videos nach Codec“ heißen in allen Sprachen `duration_min` und `videos`.

## 2026-12-24_47

### Geändert
- Einstellungen: „CSV importieren…“ steht jetzt neben „Ordner hinzufügen“ und nimmt die Videos der CSV wie einen hinzugefügten Ordner auf; für CSV-Dateien von einem anderen Rechner (z. B. von Linux nach Windows) lässt sich angeben, in welchem Ordner die Videos hier liegen.

## 2026-12-24_46

### Hinzugefügt
- Einstellungen: Exportierte und bearbeitete CSV-Dateien lassen sich mit Tags und Bewertungen wieder importieren, in eine bestehende oder eine neue Datenbank; eine Vorschau zeigt vorher alle Änderungen.

### Geändert
- Export: Tags mit Komma stehen in der CSV-Datei in Anführungszeichen, damit sie beim Import ein Tag bleiben.

## 2026-12-22_45

### Behoben
- Pakete bauen: `release.sh` und `release.bat` laufen auch in WSL und in Netzen, die conda.anaconda.org sperren; sie weichen auf den Spiegel repo.prefix.dev aus, brauchen kein `bzip2` mehr und nennen fehlende Programme und gesperrte Adressen beim Namen.

## 2026-12-21_44

### Geändert
- Player: Der Bereich „Schneiden“ ist deutlich flacher; Knöpfe und vorgemerkte Bereiche stehen in einer Zeile, die Haken für Sicherheitskopie und Papierkorb zusammen mit „Schnitt speichern…“ in der zweiten, der Hinweis zum Keyframe-Schnitt erscheint beim Überfahren.

## 2026-12-21_43

### Geändert
- Player: „Speichern und nächstes“, „Überspringen“ und das Löschen öffnen das nächste Video aus dem Schnellfilter des Dashboards statt immer das nächste ungetaggte.
- Dashboard: „Taggen starten“ öffnet das erste Video aus dem Schnellfilter.

## 2026-12-21_42

### Geändert
- Dashboard: Der Schnellfilter hat nur noch zwei Haken, „mit Tag“ und „mit Bewertung“; nicht angehakt zeigt er die Videos ohne Tag bzw. ohne Bewertung.

## 2026-12-21_41

### Behoben
- Dashboard: Lange Dateinamen brechen in der Tabelle um, damit die Spalte „Importdatum“ nicht mehr aus der Karte ragt; das gilt auch für lange Tag-Namen und die Trefferliste der Suche.

## 2026-12-21_40

### Hinzugefügt
- Dashboard: Schnellfilter mit Haken für „Tag: mit / ohne“ und „Bewertung: mit / ohne“; die Auswahl wird in der Datenbank gespeichert.
- Dashboard: Die Videoliste zeigt zu jedem Video die Tags und die Bewertung.

## 2026-12-21_39

### Geändert
- Suche: Der Knopf „Löschen“ in der Trefferliste entfernt nur noch den Eintrag aus der Datenbank, die Datei bleibt liegen; ein späterer Scan nimmt sie wieder als neues Video auf.

## 2026-12-21_38

### Hinzugefügt
- Suche: Jede Trefferzeile hat einen Knopf „Löschen“, der ein einzelnes Video nach Rückfrage aus der Datenbank entfernt und die Datei in den Papierkorb verschiebt.

## 2026-12-20_37

### Hinzugefügt
- Schneiden: Der Papierkorb für das Original lässt sich abschalten; ohne Papierkorb und ohne Sicherheitskopie wird das Original nach Rückfrage endgültig gelöscht, die Wahl wird in der Datenbank gespeichert.

## 2026-12-20_36

### Hinzugefügt
- Player: Einfacher Schnitteditor unter dem Video. Bereiche mit Anfang (`I`) und Ende (`O`) markieren, herausschneiden oder nur behalten; gespeichert wird ohne Neukodierung, die Datei wird ersetzt und Tags und Bewertung bleiben erhalten.
- Schneiden: Das Original kommt in den Papierkorb oder auf Wunsch als Sicherheitskopie `<Name>.bak` neben das Video; die Wahl wird in der Datenbank gespeichert und steht auch unter Einstellungen.

### Geändert
- Die Wahl zwischen hellem und dunklem Modus wird jetzt in der Datenbank gespeichert und gilt damit in jedem Browser und auf jedem Port, nicht mehr nur im Browser.

## 2026-12-20_35

### Geändert
- Player: Die Sternebewertung steht jetzt unter den Tags, direkt über dem Knopf „Speichern“.

## 2026-12-20_34

### Behoben
- Player: Im hellen Modus wird die gespeicherte Bewertung eines Videos beim Öffnen wieder mit gelben Sternen angezeigt; bisher blieben alle Sterne grau.

## 2026-12-20_33

### Geändert
- Player: Die Schnellauswahl „Zuletzt und häufig verwendet“ zeigt die zuletzt verwendeten Tags vorne statt alphabetisch, danach folgen die häufigsten.

## 2026-12-20_32

### Geändert
- Export: M3U- und CSV-Dateien heißen wie die Suchanfrage, z. B. `Bewertung_groesser_3_AND_ABC.m3u` für `bewertung:>3 AND ABC`, statt nur nach Datum und Uhrzeit.

## 2026-12-19_31

### Hinzugefügt
- Menüleiste: Umschalter mit Sonnen-/Mondsymbol für hellen und dunklen Modus; die Wahl bleibt gespeichert, ohne Wahl gilt weiter die Systemeinstellung.

### Geändert
- Jede Änderung bekommt jetzt eine eigene Versionsnummer, sodass ein neu gebautes AppImage oder Windows-ZIP nach einem Update nie mehr den Namen der Vorversion trägt.

## 2026-12-19_29

### Hinzugefügt
- Versionsanzeige rechtsbündig in der Menüleiste auf allen Seiten.
- Dieser Changelog.
- `release.sh` baut das AppImage (und auf Wunsch das Windows-ZIP), `release.bat` baut das Windows-ZIP unter Windows mit WSL, beides nach `dist/`.

### Geändert
- Versionen heißen jetzt `<JJJJ-MM-TT>_<PR>` statt `0.1.0`, das es steht auch in den Dateinamen der Pakete.
- Läuft beim Start noch ein anderer Stand von VideoTagger (z. B. ein älteres AppImage oder ein Start vor `git pull`), wird er beendet und der neue übernimmt, statt nur den Browser mit dem alten Stand zu öffnen.

### Behoben
- Nach einem Update zeigte der Browser teils noch altes CSS und JavaScript aus dem Cache; er prüft die Dateien jetzt bei jedem Aufruf.

## 0.1.0 – 2026-12-19

Erste Version.

### Hinzugefügt
- Grundanwendung nach Spezifikation v1.1: Ordner-Scan, Dashboard mit ungetaggten Videos, Player mit Tagging, Tag-Verwaltung, Einstellungen.
- Suche mit UND/ODER/NICHT, Filtern und SQL-Konsole (inkl. Beispiel für Videos mit bestimmter Tag-Beschreibung).
- M3U- und CSV-Export, Scan beim Start und weitere Komfortfunktionen.
- Bewertung mit 1 bis 5 Sternen, auch in der Suchsyntax und als Filter nach genauen Sternen.
- Player: automatisches Abspielen, änderbare Videogröße, mehr Tag-Vorschläge, Tag-Knöpfe alphabetisch sortiert.
- Player: Knöpfe Zurück/Vor zum Blättern durch alle Videos, dezent unter dem Video.
- Video löschen über einen Knopf im Player; die Datei wandert in den Papierkorb (mit Ausweichen auf den Home-Papierkorb bei FUSE-Laufwerken).
- Mehrere Videos auf einmal taggen.
- Linux-AppImage und Windows-ZIP mit Python, allen Paketen und FFmpeg, gebaut per GitHub Actions; Beenden-Knopf in den Einstellungen.
- `start.bat` legt beim ersten Start eine virtuelle Umgebung an.

### Geändert
- Standardport 8421 statt 8000, mit Hinweis bei belegtem Port.
- Flüssigere Wiedergabe durch großen Pipe-Puffer und 1-Sekunden-Fragmente.
- Wiedergabe: genaue Fehlermeldung statt „Format wird nicht unterstützt“; der Player prüft vor dem Abspielen, ob die Datei erreichbar ist.
- Design aufgefrischt: Farben, Karten, Navigation, Player.

### Sicherheit
- SQL-Konsole erlaubt nur noch `SELECT`, der Schutz gegen Injection wurde verschärft.
