"""Plattformabhängige Pfadregeln (Spezifikation 2.1 und 3.1)."""
from __future__ import annotations

import os
import stat
import sys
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
    import ctypes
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


def folder_reachable(path: str) -> bool:
    try:
        return stat.S_ISDIR(os.stat(long_path(path)).st_mode)
    except OSError:
        return False
