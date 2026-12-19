@echo off
rem VideoTagger starten (Windows-Paket: Python und FFmpeg liegen in diesem Ordner).
rem Doppelklick startet den Server und oeffnet den Browser. Beenden ueber
rem Einstellungen - System - "VideoTagger beenden" oder dieses Fenster schliessen.
setlocal
cd /d "%~dp0"
set "PATH=%~dp0ffmpeg;%PATH%"
set "PYTHONNOUSERSITE=1"
set "PYTHONHOME="
set "PYTHONPATH="
"%~dp0python\python.exe" -m videotagger --open %*
if errorlevel 1 pause
