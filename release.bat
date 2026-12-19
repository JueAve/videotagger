@echo off
rem Windows-ZIP bauen: dist\VideoTagger-<version>-windows-x64.zip (Python, Pakete und FFmpeg, alles drin).
rem Das Build-Skript packaging/windows/build.sh laeuft in WSL (Windows-Subsystem fuer Linux).
rem Einmalig in WSL noetig: sudo apt install python3 python3-venv python3-pip curl unzip bzip2
setlocal
cd /d "%~dp0"
where wsl >nul 2>nul || (echo WSL ist nicht installiert. Einmalig in PowerShell als Admin: wsl --install & goto fehler)
rem Arbeitsordner im Linux-Dateisystem von WSL, das ist deutlich schneller als unter C:\
wsl bash -c "WORK=$HOME/.cache/videotagger-build/windows ./packaging/windows/build.sh" || goto fehler
echo.
echo Fertig. Das ZIP liegt im Ordner dist.
dir /b dist\*.zip
pause
exit /b 0
:fehler
echo.
echo Build fehlgeschlagen.
pause
exit /b 1
