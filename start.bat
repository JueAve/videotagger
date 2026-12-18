@echo off
rem VideoTagger unter Windows starten und den Browser öffnen
cd /d "%~dp0"
python -m videotagger --open
if errorlevel 1 pause
