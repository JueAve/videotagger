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
   This also works in the SQL console if the result contains the `id` or `path` column from `videos` or `v_onlytag`, e.g.
   `SELECT id, filename FROM videos WHERE height >= 720`. There, the checkbox in the header selects all result rows. After tagging, the query runs again.
   If the rows cannot be matched to videos reliably (for example ids from `tags`), there are no checkboxes, and a note above the result gives the reason.
5. **Tags**: overview with counts; rename, merge, describe and delete tags. Click a tag to search for it.
   Videos in video folders that are not active are not counted; before you delete or merge a tag, the confirmation mentions them separately.
6. **Search**: combine tags with `AND`, `OR`, `NOT` and parentheses, and filter by file name, tag status, rating, folder and missing videos.
   Each page shows up to 5,000 results.
   "Delete" at the end of a result row asks first and then removes only the database entry (with its tags and rating). The file stays where it is, and the next
   scan adds it again as a new, untagged video. To delete the file itself, use the button in the player.
   The **SQL console** next to the tag search runs your own queries. Only SELECT (including WITH) is allowed; anything that changes data is rejected.
   All result rows are shown, with no fixed limit. A query is cancelled after 10 seconds, and extremely large results (from about 400,000 rows, fewer with
   a lot of text) are rejected with a message instead of being cut off.
   The view `v_onlytag` contains all videos with exactly one tag: `SELECT * FROM v_onlytag WHERE tag = 'ABC'` returns the videos that have the tag "ABC" and
   no other (upper and lower case do not matter). The query is also listed under "Example queries…".
   Once a query has run successfully, "Save…" stores it in the database under a name. Saved queries appear below the input field: click one to load and run it,
   or click "×" to delete it (asks first). To change one, run the edited version and save it under the same name; you are asked before it is replaced.
   Video folders that are not "Active" in the settings are hidden together with their videos, both in the search and in the SQL console
   (`folders`, `videos`, `video_tags`, `v_onlytag`). Tags and ratings are kept and return as soon as the folder is active again.
   To query everything in the SQL console anyway, put `main.` before the table: `SELECT * FROM main.videos`.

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

**Delete video**: after a confirmation, the video is removed from the database with its tags and rating, and the file is moved to the trash.
If there is no trash (e.g. on a network drive in Windows), the file stays unchanged and a message appears. If no trash can be created on
the file's drive under Linux (e.g. Cryptomator or other FUSE drives), the file goes to the trash in your home directory, which can take a while for large files.

**Delete without the trash**: under **Settings → Delete** you can choose "Delete permanently right away, without the trash". "Delete video" then deletes the file immediately
and irrecoverably, even on drives without a trash; the confirmation says so. For safety, this choice is not saved: it applies until you quit VideoTagger (not just
the browser), after that "Move to the trash" is selected again. It does not affect the cut editor, which has its own setting.

**Cut**: go to a position and set the start of a range with `I` and its end with `O`. "✂ Remove" (`X`) marks the range for removal, "Keep only
this" marks everything before and after it. Without a start, the range begins at the start of the video; without an end, it runs to the end. You can mark several ranges.
"Save cut…" asks for confirmation, cuts with FFmpeg without re-encoding and replaces the file. Tags and rating are kept. Because nothing is re-encoded, each remaining section
starts at the keyframe before the chosen position, possibly a second or two early.

The "Original" selection determines what happens to the original; exactly one of the three options always applies:

- **Move to trash** (default): the original is moved to the trash.
- **Backup copy (.bak)**: it stays next to the video as `<name>.bak` (e.g. `Holiday.mp4.bak`); the scanner ignores these files.
- **Delete permanently**: the cut file overwrites the original in one step; it is then irrecoverably lost, and the confirmation says so.

The choice is stored in the database and can also be changed under **Settings → Cut**.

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
console, it is `videotagger-<date>-<time>`. Missing videos are never exported.

In the **SQL console**, the M3U and CSV buttons are above the result. The export always uses the query whose result is shown:

- If the result contains videos (it then has checkboxes, i.e. the `id` or `path` column from `videos`), you get the same playlist and the same CSV overview as
  in the search, in the order of the result and with each video only once.
- For other results, such as the number of videos per tag, the CSV contains the table as shown. There is no playlist in that case.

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

Each video gets a fingerprint (size + SHA-256 of the first and last 4 MiB), so renamed or moved files keep their tags and rating
at the next scan, even if they were moved to another of your video folders. Root folders that cannot be reached or are completely empty
(e.g. unmounted drives) are skipped during a scan, and their videos are not marked as missing.

- **Old folder now empty or unreachable**: VideoTagger cannot tell whether the videos were moved or the drive is just not connected. The video in
  the new place gets the tags and rating, and the old entry stays as well. If you no longer need the old folder, remove it together with its
  entries under **Settings → Video folders**.
- **Several identical copies**: if their tags or ratings differ, the file name decides. If that is not unique either, the video appears under
  **Settings → Check matches**.
- **Only copied**: while the original is still in its old place, the copy is a new video without tags. If the original is deleted later, the
  copy takes over its tags and rating at the next scan, provided it has none of its own.

The scan stores two dates for each file, both in UTC in the table `videos`:

| | SQL console | Player | CSV export |
|---|---|---|---|
| Creation date | `file_created_at` | "File created" | `erstellt` |
| Last change | `file_last_change_at` | "File modified" | `geaendert` |

The creation date is the one kept by the file system: after copying a file to another drive or cutting it, this is usually the time of the copy or cut. Some drives do
not provide one on Linux, e.g. Cryptomator vaults and some network drives; it then stays empty. The dashboard and the search can sort by the creation date. If it is
missing, the modification date is used for sorting, and the dashboard shows it in grey.

## Files and configuration

| File | Linux | Windows |
|---|---|---|
| Configuration | `~/.config/videotagger/config.json` | `%APPDATA%\VideoTagger\config.json` |
| Database | `~/.local/share/videotagger/videos.db` | `%LOCALAPPDATA%\VideoTagger\videos.db` |
| Database backups | `~/.local/share/videotagger/backups/` | `%LOCALAPPDATA%\VideoTagger\backups\` |
| Log file | `~/.local/state/videotagger/videotagger.log` | `%LOCALAPPDATA%\VideoTagger\Logs\videotagger.log` |

`config.json` only holds the port, the database path and optionally the FFmpeg path (a folder or the path to `ffmpeg`):

```json
{ "port": 8421, "database": null, "ffmpeg_path": null }
```

If the port is used by another program, VideoTagger stops with a message. Set a different port in `config.json`, or use `--port` for a single start,
e.g. `python -m videotagger --port 8422` or `./start.sh --port 8422`.

Folders, file extensions and all other settings are managed in the application and stored in the database
(except permanent deletion, which has to be turned on again after every start).

### Backing up and restoring the database

While VideoTagger is running, it backs up the database every hour to the `backups` folder next to the database, e.g. as
`videos_2026-12-29_17-00-00.db`. A new backup is only created if the content (hash) has changed since the last one. If the last backup is
at least an hour old at startup, the check runs right away. At most 25 backups are kept, after that the oldest one is deleted.
Only the database is backed up (tags, ratings, settings), not the videos.

To restore a backup, quit VideoTagger, move `videos.db` and, if present, `videos.db-wal` and `videos.db-shm` somewhere else, copy the
backup you want to where `videos.db` was, and start VideoTagger again.
