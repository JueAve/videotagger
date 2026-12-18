@echo off
rem VideoTagger unter Windows starten.
rem Beim ersten Start wird eine virtuelle Umgebung (.venv) angelegt und die
rem benoetigten Pakete werden installiert. Danach startet der Server und der Browser.
setlocal
cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"

if exist "%VENV_PY%" goto check_packages

rem Python suchen: zuerst den Python-Launcher "py", dann "python"
set "BASE_PY="
where py >nul 2>nul && set "BASE_PY=py -3"
if not defined BASE_PY (
  where python >nul 2>nul && set "BASE_PY=python"
)
if not defined BASE_PY goto no_python

%BASE_PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 goto old_python

echo Erster Start: virtuelle Umgebung wird angelegt ...
%BASE_PY% -m venv .venv
if errorlevel 1 goto venv_failed

:check_packages
"%VENV_PY%" -c "import fastapi, uvicorn, platformdirs, send2trash" >nul 2>nul
if not errorlevel 1 goto run
echo Benoetigte Pakete werden installiert ...
"%VENV_PY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto pip_failed

:run
"%VENV_PY%" -m videotagger --open
if errorlevel 1 pause
exit /b

:no_python
echo Python wurde nicht gefunden.
echo Bitte Python 3.11 oder neuer installieren, z. B. mit:  winget install Python.Python.3.12
echo oder von https://www.python.org/downloads/ (Option "Add python.exe to PATH" aktivieren).
pause
exit /b 1

:old_python
echo VideoTagger benoetigt Python 3.11 oder neuer. Installiert ist:
%BASE_PY% --version
echo Bitte eine neuere Version installieren, z. B. mit:  winget install Python.Python.3.12
pause
exit /b 1

:venv_failed
echo Die virtuelle Umgebung konnte nicht angelegt werden.
pause
exit /b 1

:pip_failed
echo Die Pakete konnten nicht installiert werden. Besteht eine Internetverbindung?
echo Zum Neuversuch start.bat erneut ausfuehren.
pause
exit /b 1
