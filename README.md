# VideoTagger

**English** | [Deutsch](README.de.md)

A local web application for managing, playing and tagging a video collection on Linux and Windows.
Your videos stay where they are and are only modified if you explicitly cut them in the player. Paths, technical properties and tags are stored in an
SQLite database. The server only listens on your own computer, and nothing is uploaded anywhere.

The interface is available in English, German, French and Spanish. [Adding another language](#adding-a-new-language) takes a single file and no code.

![Dashboard: number of tagged and untagged videos, quick filter and video list with tags and ratings](docs/images/dashboard-en.png)

![Player: video with tags, suggestions and star rating next to it](docs/images/player-en.png)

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

## Usage

1. Add your video folders under **Settings → Video folders** and start a scan.
2. Choose "Start tagging" on the **dashboard**.
3. Add tags and a rating in the **player**, then go to the next video with "Save and next" (`Ctrl`+`Enter`).
4. Find videos on the **search** page with expressions such as `holiday AND (beach OR mountains) AND rating:>=4`, and export the results as an M3U playlist or CSV file.

The **[user guide](docs/usage.md)** covers everything else: keyboard shortcuts, tagging several videos at once, [cutting and deleting](docs/usage.md#player), the [search syntax](docs/usage.md#search-syntax),
[CSV import](docs/usage.md#csv-import) and [where settings and the database are stored](docs/usage.md#files-and-configuration).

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
