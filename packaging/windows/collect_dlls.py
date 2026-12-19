"""Kopiert EXE-Dateien aus einer conda-Umgebung (win-64) samt aller DLLs, die sie brauchen.

Aufruf: collect_dlls.py <conda-prefix> <ziel> ffmpeg.exe ffprobe.exe
System-DLLs von Windows (kernel32 & Co., api-ms-win-*, ucrtbase) werden nicht kopiert.
"""
import os
import shutil
import sys

import pefile

prefix, target, *exes = sys.argv[1:]
index = {}
for d in (os.path.join(prefix, "Library", "bin"), prefix):
    for f in os.listdir(d):
        if f.lower().endswith((".dll", ".exe")):
            index.setdefault(f.lower(), os.path.join(d, f))

SKIP_PREFIX = ("api-ms-win-", "ucrtbase")
need, todo = set(), [e.lower() for e in exes]
while todo:
    name = todo.pop()
    if name in need or name.startswith(SKIP_PREFIX):
        continue
    need.add(name)
    pe = pefile.PE(index[name], fast_load=True)
    pe.parse_data_directories(directories=[
        pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
        pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
    ])
    for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
        for entry in getattr(pe, attr, []):
            dll = entry.dll.decode().lower()
            if dll in index:
                todo.append(dll)

os.makedirs(target, exist_ok=True)
for name in sorted(need):
    shutil.copy2(index[name], os.path.join(target, os.path.basename(index[name])))
size = sum(os.path.getsize(index[n]) for n in need)
print(f"{len(need)} Dateien, {size / 1e6:.0f} MB nach {target}")
