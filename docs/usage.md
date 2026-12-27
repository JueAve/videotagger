# Using VideoTagger

**English** | [Deutsch](bedienung.md) | [Back to the README](../README.md)

**Contents:** [Overview](#overview) · [Player](#player) · [Search syntax](#search-syntax) · [Export](#export) · [CSV import](#csv-import) · [Playback](#playback) · [Recognising moved files](#recognising-moved-files) · [Files and configuration](#files-and-configuration)

## Overview

1. **Settings → Video folders**: add your root folders (e.g. `/mnt/videos`, `D:\Videos`, `\\nas\series`) and start a scan.
2. **Dashboard**: shows the number of all, tagged and untagged videos. Click a video to open the player.
   The **quick filter** above the list has two checkboxes. "with tag" shows only tagged videos when checked and only untagged videos when unchecked;
   "with rating" does the same for ratings. Both apply together, and both start unchecked (untagged, unrated videos). The list also shows
   the tags and rating of each video. The checkboxes are stored in the database. "Start tagging" opens the first video from the filter.
3. **Player**: click 1 to 5 stars to rate a video (saved immediately; clicking the same star again removes the rating). Enter tags with autocompletion
   (new tags are created after a confirmation), then choose "Save and next" (`Ctrl`+`Enter`). "Save and next", "Skip" and deleting a video all continue
   with the next video from the dashboard's quick filter, in the dashboard's sort order.
4. **Tagging several videos at once**: select videos with the checkboxes on the dashboard or the search page (Shift+click selects a range, the checkbox in the
   header selects the whole page). A bar appears at the bottom: type tags, press Enter, then choose "Add" or "Remove". `Esc` clears the selection.
5. **Tags**: overview with counts; rename, merge, describe and delete tags. Click a tag to search for it.
6. **Search**: combine tags with `AND`, `OR`, `NOT` and parentheses, and filter by file name, tag status, rating, folder and missing videos.
   "Delete" at the end of a result row asks first and then removes only the database entry (with its tags and rating). The file stays where it is, and the next
   scan adds it again as a new, untagged video. To delete the file itself, use the button in the player.
   The **SQL console** next to the tag search runs your own queries. Only SELECT (including WITH) is allowed; anything that changes data is rejected.
   All result rows are shown, with no fixed limit. A query is cancelled after 10 seconds, and extremely large results (from about 400,000 rows, fewer with
   a lot of text) are rejected with a message instead of being cut off.
   Once a query has run successfully, "Save…" stores it in the database under a name. Saved queries appear below the input field: click one to load and run it,
   or click "×" to delete it (asks first). To change one, run the edited version and save it under the same name; you are asked before it is replaced.

The moon/sun icon at the top right switches between light and dark mode. Until you choose one, VideoTagger follows your system setting.

**Language**: choose the interface language under **Settings → Language**. "Automatic" (the default) follows your browser's language and falls back to
German if there is no translation for it. The choice is stored in the database and applies to the interface and to error messages.
Two things are the same in every language: the column names in CSV exports (German, e.g. `pfad` for path and `bewertung` for rating), so that files can be imported
anywhere, and the log file (German).

The settings also have an option to scan automatically when the program starts.

## Player

Videos start automatically. If the browser blocks sound when a page is opened directly, the video starts muted, and sound comes on with "Turn sound on" or
your first interaction with the page.

| Key | Action |
|---|---|
| `Space` | Play/pause |
| `←` / `→` | Back/forward 10 seconds |
| `0`–`9` | Jump to 0–90% |
| `F` / `M` | Full screen / mute |
| `T` | Focus the tag input |
| `Page Up` / `Page Down` | Previous/next video |
| `I` / `O` | Set the start/end of a cut range |
| `X` | Mark the range for removal |
| `Ctrl`+`Enter` | Save and next |
| `Delete` | Delete the video |
| `?` | Show all keys |

Up to 24 recently and frequently used tags can be added with a click. Drag the handle between the video and the sidebar to change the video size;
double-click it to restore the default.

**‹ Previous / Next ›** below the video moves through all videos, tagged or not, in the dashboard's sort order.

**Delete video**: after a confirmation, the video is removed from the database with its tags and rating, and the file is moved to the trash. This button never deletes
a file permanently: if there is no trash (e.g. on a network drive in Windows), the file stays unchanged and a message appears. If no trash can be created on
the file's drive under Linux (e.g. Cryptomator or other FUSE drives), the file goes to the trash in your home directory, which can take a while for large files.

**Cut**: go to a position and set the start of a range with `I` and its end with `O`. "✂ Remove" (`X`) marks the range for removal, "Keep only
this" marks everything before and after it. Without a start, the range begins at the start of the video; without an end, it runs to the end. You can mark several ranges.
"Save cut…" asks for confirmation, cuts with FFmpeg without re-encoding and replaces the file. Tags and rating are kept. Because nothing is re-encoded, each remaining section
starts at the keyframe before the chosen position, possibly a second or two early.

By default, the original goes to the trash. With "Backup copy (.bak)" it stays next to the video as `<name>.bak` instead (e.g. `Holiday.mp4.bak`), which the scanner ignores.
**If you turn off both the backup copy and the trash option, the original is overwritten and permanently lost**; the confirmation says so. Both options are also under Settings.

## Search syntax

| Expression | Result |
|---|---|
| `A AND B` | Videos with both tags |
| `A OR B` | Videos with at least one of the tags |
| `A AND B AND NOT C` | Videos with A and B but without C |
| `A AND (B OR C)` | Videos with A and at least one of B or C |
| `ABC AND rating:3` | Videos with the tag ABC and exactly 3 stars |
| `rating:3-5`, `rating:>=4`, `rating:none` | Range, minimum rating, not rated |
| `"Road Trip" OR holiday` | Quotation marks for tag names with spaces; upper and lower case do not matter |

NOT binds tighter than AND, and AND tighter than OR. The German forms `UND`, `ODER`, `NICHT`, `bewertung:` and `keine` work in every language too.

## Export

The search page exports all results of the current search in the chosen sort order:

- **M3U**: extended playlist (UTF-8) with the original paths, e.g. for VLC or mpv.
- **CSV**: overview with technical details (UTF-8 with BOM, semicolons, decimal commas) that opens directly in LibreOffice Calc and Excel.

The file name comes from the search: `rating:>3 AND ABC` becomes `Rating_above_3_AND_ABC.m3u`. Without a search expression, and for exports from the SQL
console, it is `videotagger-<date>-<time>`. Missing videos are never exported. SQL results can be exported if they have an `id` column from `videos`.

## CSV import

**Settings → Video folders → Import CSV…** adds the videos of an exported CSV file together with their tags and ratings. You may edit the file in Calc or Excel
first. A preview shows all changes, and nothing is written until you choose "Import". A scan then fills in the technical details and, as with any
new folder, also adds the other videos in it.

**From another computer, e.g. from Linux to Windows:** after you choose the CSV, VideoTagger lists the folders it contains. Next to each one, enter the folder that holds the same
videos on this computer, e.g. `D:\Videos` for `/mnt/videos`. Subfolders and file names must be the same. "Found" shows how many files exist there;
missing files are skipped.

- Only the columns `tags` (separated by commas; tags containing a comma in quotation marks: `"Berlin, 2024", holiday`) and `bewertung` (rating, 1 to 5 or empty) are
  imported. The columns `pfad`, `ordner`, `dateiname` and `groesse_mb` identify the video, so do not change them.
- Videos that are already in the database are not added twice. Their tags and rating are replaced by those in the CSV (an empty cell removes them, a missing column
  changes nothing), or only extended with **Only add**. Videos in a different folder are recognised by file name and size.
- Videos that are not in the CSV keep their tags and rating. Video files are never renamed, moved or deleted.
- When saving in Excel, choose the format "CSV UTF-8", otherwise special characters are lost.

## Playback

| Method | When | How |
|---|---|---|
| Direct | MP4/WebM with codecs the browser supports | The file itself, with HTTP range requests |
| Remux | e.g. MKV with H.264/AAC | FFmpeg copies the streams into fragmented MP4 |
| Transcoding | e.g. HEVC, AC3, DTS | Only the affected stream is re-encoded (H.264 veryfast or AAC) |

## Recognising moved files

Each video gets a fingerprint (size + SHA-256 of the first and last 4 MiB), so renamed or moved files keep their tags. Root folders that cannot be reached
(e.g. unmounted drives) are skipped during a scan, and their videos are not marked as missing.

The scan also stores each file's creation date. The dashboard and the search can sort by it. It is also shown in the dashboard list and in the player's details
("File created"), exported in the CSV column `erstellt`, and available in the SQL console as `videos.file_created_at` (UTC). It is the date kept by the file system:
after copying a file to another drive or cutting it, this is usually the time of the copy or cut. Existing videos get the date on the next scan.

Some drives do not provide a creation date on Linux, e.g. Cryptomator vaults and some network drives. VideoTagger then stores the modification date
instead and sorts by it. The dashboard shows it in grey, the player adds "(date modified)". In the SQL console, `videos.file_created_source` tells where the date
comes from: `file` (real creation date) or `mtime` (modification date as a substitute). In the CSV export `erstellt` then stays empty; the modification date is in
`geaendert`.

## Files and configuration

| File | Linux | Windows |
|---|---|---|
| Configuration | `~/.config/videotagger/config.json` | `%APPDATA%\VideoTagger\config.json` |
| Database | `~/.local/share/videotagger/videos.db` | `%LOCALAPPDATA%\VideoTagger\videos.db` |
| Log file | `~/.local/state/videotagger/videotagger.log` | `%LOCALAPPDATA%\VideoTagger\Logs\videotagger.log` |

`config.json` only holds the port, the database path and optionally the FFmpeg path (a folder or the path to `ffmpeg`):

```json
{ "port": 8421, "database": null, "ffmpeg_path": null }
```

If the port is used by another program, VideoTagger stops with a message. Set a different port in `config.json`, or use `--port` for a single start,
e.g. `python -m videotagger --port 8422` or `./start.sh --port 8422`.

Folders, file extensions and all other settings are managed in the application and stored in the database.
