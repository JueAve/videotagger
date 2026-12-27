"""Plattformabhängige Pfadregeln (Spezifikation 2.1 und 3.1)."""
from __future__ import annotations

import ctypes
import os
import stat
import struct
import sys
from functools import lru_cache
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

_FILE_ATTRIBUTE_HIDDEN = 0x2
_FILE_ATTRIBUTE_SYSTEM = 0x4
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def normkey(path: str) -> str:
    """Schlüssel für Pfadvergleiche: unter Windows ohne Groß-/Kleinschreibung."""
    return os.path.normcase(os.path.normpath(path))


def is_within(child: str, parent: str) -> bool:
    """True, wenn child gleich parent ist oder darin liegt."""
    c, p = normkey(child), normkey(parent)
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:  # unterschiedliche Laufwerke unter Windows
        return False


def _unc_for_mapped_drive(path: str) -> str:
    """Wandelt Z:\\... in \\\\server\\freigabe\\... um, wenn Z: ein Netzlaufwerk ist."""
    if not IS_WINDOWS or len(path) < 2 or path[1] != ":":
        return path
    from ctypes import wintypes

    drive = path[:2]
    buf_len = wintypes.DWORD(1024)
    buf = ctypes.create_unicode_buffer(buf_len.value)
    mpr = ctypes.WinDLL("mpr")
    result = mpr.WNetGetConnectionW(drive, buf, ctypes.byref(buf_len))
    if result != 0:  # kein Netzlaufwerk
        return path
    return buf.value.rstrip("\\") + path[2:]


def canonical_folder(path: str) -> str:
    """Absoluter, aufgelöster Pfad für ein neues Stammverzeichnis."""
    raw = os.path.expanduser(path.strip())
    if IS_WINDOWS:
        raw = _unc_for_mapped_drive(os.path.abspath(raw))
    resolved = str(Path(raw).resolve())
    if IS_WINDOWS and resolved.startswith("\\\\?\\"):
        resolved = resolved[4:]
        if resolved.startswith("UNC\\"):
            resolved = "\\\\" + resolved[4:]
    return resolved


def is_hidden(entry: os.DirEntry) -> bool:
    if entry.name.startswith("."):
        return True
    if IS_WINDOWS:
        try:
            attrs = entry.stat(follow_symlinks=False).st_file_attributes  # type: ignore[attr-defined]
        except OSError:
            return False
        return bool(attrs & (_FILE_ATTRIBUTE_HIDDEN | _FILE_ATTRIBUTE_SYSTEM))
    return False


def is_link(entry: os.DirEntry) -> bool:
    """Symbolische Links und (unter Windows) Junctions werden nicht verfolgt."""
    if entry.is_symlink():
        return True
    if IS_WINDOWS:
        is_junction = getattr(entry, "is_junction", None)
        if is_junction and is_junction():
            return True
        try:
            attrs = entry.stat(follow_symlinks=False).st_file_attributes  # type: ignore[attr-defined]
        except OSError:
            return False
        return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)
    return False


def long_path(path: str) -> str:
    """Unter Windows Präfix für Pfade über 260 Zeichen."""
    if not IS_WINDOWS or len(path) < 248 or path.startswith("\\\\?\\"):
        return path
    if path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


_AT_FDCWD = -100
_AT_SYMLINK_NOFOLLOW = 0x100
_STATX_BTIME = 0x800


@lru_cache(maxsize=1)
def _libc_statx():
    """Funktion statx der C-Bibliothek oder None (kein Linux, zu alte Bibliothek)."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        func = ctypes.CDLL(None, use_errno=True).statx
    except (OSError, AttributeError):
        return None
    func.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p]
    func.restype = ctypes.c_int
    return func


def file_created(path: str, st: os.stat_result) -> float | None:
    """Erstelldatum der Datei als Zeitstempel oder None, wenn das Dateisystem keines liefert.

    Windows und macOS liefern es in os.stat mit, st ist dessen Ergebnis. Unter Linux kennt
    Python es nicht (st_ctime ist dort die letzte Änderung der Metadaten), deshalb statx.
    """
    created = getattr(st, "st_birthtime", None)
    if created is None and IS_WINDOWS:
        created = st.st_ctime  # Python 3.11: unter Windows das Erstelldatum
    if created is None:
        statx = _libc_statx()
        if statx is None:
            return None
        buf = ctypes.create_string_buffer(256)  # struct statx
        if statx(_AT_FDCWD, os.fsencode(path), _AT_SYMLINK_NOFOLLOW, _STATX_BTIME, buf) != 0:
            return None
        if not struct.unpack_from("=I", buf, 0)[0] & _STATX_BTIME:  # stx_mask
            return None
        sec, nsec = struct.unpack_from("=qI", buf, 80)  # stx_btime
        created = sec + nsec / 1e9
    return created if created > 0 else None  # manche Dateisysteme melden 0 statt „unbekannt“


def folder_reachable(path: str) -> bool:
    try:
        return stat.S_ISDIR(os.stat(long_path(path)).st_mode)
    except OSError:
        return False
