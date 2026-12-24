# VideoTagger

**English** | [Deutsch](README.de.md)

A local web application for managing, playing and tagging a video collection on Linux and Windows.
Your videos stay where they are and are only modified if you explicitly cut them in the player. Paths, technical properties and tags are stored in an
SQLite database. The server only listens on your own computer, and nothing is uploaded anywhere.

The interface is available in English, German, French and Spanish. [Adding another language](#adding-a-new-language) takes a single file and no code.

## What VideoTagger is not

VideoTagger is not a media server, a streaming platform or a replacement for Plex, Jellyfin or Kodi. It does not organize movies and TV shows by title, fetch metadata or download posters. It does not manage a media library for multiple users or devices.

It is a personal tool for managing your own video files: finding, tagging, rating, searching and playing them — wherever they are stored. Your files remain yours, in their original folders, without being moved into a managed library.

## Download

Get the latest version from the [releases page](https://github.com/JueAve/videotagger/releases/latest). Python and FFmpeg are included, there is nothing to install.

| System | File | How to start |
|---|---|---|
| Windows | `VideoTagger-<version>-windows-x64.zip` | Unzip, then double-click `VideoTagger.bat` |
| Linux | `VideoTagger-<version>-x86_64.AppImage` | Make it executable, then double-click it |

The server starts and your browser opens <http://127.0.0.1:8421>. To stop it, use **Settings → System → Quit VideoTagger**.

### Windows: ZIP package

The ZIP contains the official Python for Windows, signed by the Python Software Foundation (NuGet package "python"), all required packages and
FFmpeg/FFprobe. No internet connection is needed. You can also quit by closing the console window. The database and settings are stored in your user profile, so
a new version can simply replace the folder. Windows SmartScreen may ask for confirmation on the first start because the file was downloaded from the internet.
The FFmpeg files (from conda-forge) are not digitally signed.

### Linux: AppImage

```bash
chmod +x VideoTagger-*-x86_64.AppImage   # or in the file manager: Properties → allow executing as a program
./VideoTagger-*-x86_64.AppImage          # double-clicking works too
```

Starting the same version a second time only opens the browser. If a different version is still running, it is stopped and the new one takes over.
The database and settings are stored in `~/.local/share/videotagger` and `~/.config/videotagger`, so the AppImage file can be replaced at any time.
If it does not start (e.g. in containers without FUSE), try `./VideoTagger-*-x86_64.AppImage --appimage-extract-and-run`.

## Running from source

Requirements:

- Python 3.11 or newer
- FFmpeg and FFprobe
  - Linux: `sudo apt install ffmpeg` (or your distribution's package manager)
  - Windows: `winget install Gyan.FFmpeg`, or unpack an archive and set its path in `config.json`

**The easy way:** double-click `start.bat` on Windows or run `./start.sh` on Linux. The first start creates a virtual environment (`.venv`) and
installs the required packages, which needs an internet connection once. Then the server starts and the browser opens.

Manually:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m videotagger --open
```

## Files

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

## Usage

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

The moon/sun icon at the top right switches between light and dark mode. Until you choose one, VideoTagger follows your system setting.

**Language**: choose the interface language under **Settings → Language**. "Automatic" (the default) follows your browser's language and falls back to
German if there is no translation for it. The choice is stored in the database and applies to the interface and to error messages.
Two things are the same in every language: the column names in CSV exports (German, e.g. `pfad` for path and `bewertung` for rating), so that files can be imported
anywhere, and the log file (German).

### Player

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

### Search syntax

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

### Export

The search page exports all results of the current search in the chosen sort order:

- **M3U**: extended playlist (UTF-8) with the original paths, e.g. for VLC or mpv.
- **CSV**: overview with technical details (UTF-8 with BOM, semicolons, decimal commas) that opens directly in LibreOffice Calc and Excel.

The file name comes from the search: `rating:>3 AND ABC` becomes `Rating_above_3_AND_ABC.m3u`. Without a search expression, and for exports from the SQL
console, it is `videotagger-<date>-<time>`. Missing videos are never exported. SQL results can be exported if they have an `id` column from `videos`.

### CSV import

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

### Playback

| Method | When | How |
|---|---|---|
| Direct | MP4/WebM with codecs the browser supports | The file itself, with HTTP range requests |
| Remux | e.g. MKV with H.264/AAC | FFmpeg copies the streams into fragmented MP4 |
| Transcoding | e.g. HEVC, AC3, DTS | Only the affected stream is re-encoded (H.264 veryfast or AAC) |

### Recognising moved files

Each video gets a fingerprint (size + SHA-256 of the first and last 4 MiB), so renamed or moved files keep their tags. Root folders that cannot be reached
(e.g. unmounted drives) are skipped during a scan, and their videos are not marked as missing.

## Adding a new language

All texts are in [`videotagger/locales/`](videotagger/locales), one JSON file per language in the [i18next format](https://www.i18next.com/misc/json-format).
A language is available as soon as its file is in that folder. You do not need to change any code.

**1. Copy an existing file.** Use `en.json` as a template and name the copy after the language code, e.g. `it.json` for Italian or `pt-BR.json` for Brazilian Portuguese:

```bash
cp videotagger/locales/en.json videotagger/locales/it.json
```

**2. Fill in `_meta`** at the top of the new file. `name` is the language's own name, as shown in the settings. `locale` controls how dates and numbers are formatted.

```json
"_meta": {
  "name": "Italiano",
  "locale": "it-IT"
}
```

**3. Translate the texts** to the right of the colon, and save the file as UTF-8:

```json
"cancel": "Annulla",
"page": "Pagina {{page}} di {{pages}}"
```

- Do not change the keys on the left (`"cancel"`).
- Keep placeholders such as `{{page}}` or `{{count, number}}` exactly as they are. You may move them within the sentence.
- HTML tags such as `<strong>` are only allowed in keys that end in `_html`.
- Keep the search operators in the texts as `AND`, `OR` and `NOT`. The search does not understand translated operators, apart from the German ones.
- Keys that end in `_one`, `_many` or `_other` are plural forms. If your language needs others (`_zero`, `_two`, `_few`), add them. `_other` is always required.
  [This table](https://www.unicode.org/cldr/charts/latest/supplemental/language_plural_rules.html) shows which forms each language uses.

**4. Check the file:**

```bash
python -m videotagger.i18n
```

This lists missing texts, unknown keys and placeholders that do not match. The output is in German: `vollständig` means complete, `fehlt` means missing,
`unbekannter Schlüssel` means unknown key, and `andere Platzhalter als im Deutschen` means that the placeholders differ from the German file.

**5. Restart VideoTagger** and choose the language under **Settings → Language**. If it is not listed, the file name is not a valid language code or the file is not valid JSON;
the log file gives the reason.

The translation does not have to be complete. Missing or empty texts fall back to the base language (`pt` for `pt-BR`) and then to German.

**Where is the folder in the downloads?** In the Windows ZIP, it is `python\Lib\site-packages\videotagger\locales`. The AppImage is read-only, so
[run VideoTagger from source](#running-from-source) to try out a new language. A new version replaces the folder, so keep a copy of your file. Better still, contribute it with
a pull request, and it will be included in the next version.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The tests create small sample videos with FFmpeg. Code comments, log messages and the [changelog](CHANGELOG.md) are in German.

To build the packages on Linux or in WSL, run `./release.sh` (AppImage), `./release.sh windows` (Windows ZIP) or `./release.sh alle` (both). On Windows, `release.bat` builds the ZIP
using WSL. The results are in `dist/`. Python for the AppImage and FFmpeg come from conda-forge; if conda.anaconda.org is blocked, the script uses the mirror repo.prefix.dev, or your own mirror with
`CONDA_KANAL=https://… ./release.sh`. For a Git tag `v*`, GitHub Actions builds both packages and attaches them to the release.

## License

VideoTagger is free for everyone and dedicated to the public domain under [CC0 1.0](LICENSE). You may use, change, share and sell it for any purpose, without asking and without
naming the author. There is no warranty. By opening a pull request, you agree to release your contribution under CC0 1.0 as well.

### Third-party software

The only restrictions come from third-party software, which keeps its own licenses. VideoTagger uses:

| Software | License | Used for |
|---|---|---|
| [Python](https://www.python.org) | PSF License 2.0 | Runtime |
| [SQLite](https://www.sqlite.org) | Public domain | Database |
| [FFmpeg](https://ffmpeg.org) (GPL build) | GPL 2.0 or later | Reading, playing and cutting videos |
| [x264](https://www.videolan.org/developers/x264.html), [x265](https://www.x265.org) | GPL 2.0 or later | Video encoders used by FFmpeg |
| [FastAPI](https://fastapi.tiangolo.com) | MIT | Web framework |
| [Uvicorn](https://uvicorn.dev) | BSD-3-Clause | Web server |
| [platformdirs](https://github.com/tox-dev/platformdirs) | MIT | Folders for settings and data |
| [Send2Trash](https://github.com/arsenetar/send2trash) | BSD-3-Clause | Moving files to the trash |
| [i18next](https://www.i18next.com) | MIT ([text](videotagger/static/vendor/i18next.LICENSE.txt)) | Translations in the browser |
| [AppImage runtime](https://github.com/AppImage/type2-runtime) | MIT | Starts the AppImage |

FFmpeg is a separate program that VideoTagger only starts. If you pass on the AppImage or the Windows ZIP, the terms of the included software apply, above all the GPL for FFmpeg.

**Other Python packages** that the ones above need or that come with Python: Starlette, h11, click, idna (BSD-3-Clause); Pydantic, pydantic-core, AnyIO, annotated-doc, annotated-types, typing-inspection, pip, setuptools, wheel (MIT); typing-extensions (PSF 2.0); opentelemetry-api (Apache 2.0); packaging (Apache 2.0 or BSD-2-Clause).

**Development and building only**, not included in the downloads: pytest, pefile, appimagetool (MIT); HTTPX, micromamba (BSD-3-Clause). Python for the AppImage, FFmpeg and their libraries are
packages from [conda-forge](https://conda-forge.org).

<details>
<summary><b>Libraries included in the AppImage and the Windows ZIP with FFmpeg and Python</b></summary>

The Windows ZIP contains only some of them. The list can change slightly with each build. `PACKAGES.txt` in each download lists the exact versions and origins.

| License | Libraries |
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
| Microsoft license terms | Microsoft UCRT, Microsoft Visual C++ runtime |
| MIT | Brotli, Expat, fontconfig, HarfBuzz, ICU, Intel GmmLib, Intel Media Driver, Intel VPL, libdeflate, libdovi, libdrm, libffi, libpciaccess, libunwind, liburing, libva, libxml2, Little CMS, oneAPI Level Zero, Pixman, pugixml, Wayland, X.Org client libraries, XCB, XKeyboardConfig |
| MIT AND MIT-open-group AND HPND AND HPND-sell-variant AND ISC | libxkbcommon |
| MIT-style (GLVND) | GLVND |
| OFL-1.1 | Inconsolata, Source Code Pro |
| Public domain | IANA tz database |
| Tcl/Tk license | Tcl/Tk |
| Ubuntu-font-1.0 | Ubuntu Font |
| X11 AND BSD-3-Clause | ncurses |
| Zlib | SDL, zlib |

</details>

The license texts are in the `Lizenzen` folder of the Windows ZIP and under `usr/share/licenses` in the AppImage (visible after `--appimage-extract`). Those of the Python packages are
in the `*.dist-info` folders under `site-packages`.
