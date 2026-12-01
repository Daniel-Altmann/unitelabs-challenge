@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "preview=%~dp0Workcell-Vorschau.html"
set "interpreter="
set "version="
py -3.12 -c "import sys" >nul 2>nul
if not errorlevel 1 (
    set "interpreter=py"
    set "version=-3.12"
    goto ready
)
python -c "import sys; sys.exit(sys.version_info < (3,12))" >nul 2>nul
if not errorlevel 1 set "interpreter=python"
:ready
if /i "%~1"=="--offline" goto offline
if not defined interpreter (
    echo Fuer die vollstaendige WebApp wird Python 3.12 oder neuer benoetigt.
    goto fallback
)
echo Workcell Studio wird im Standardbrowser geoeffnet. Die Adresse folgt unten.
echo Dieses Fenster waehrend der Verwendung geoeffnet lassen.
"%interpreter%" %version% webapp\server.py 8743 --open
if not errorlevel 1 exit /b 0
echo Der lokale Server konnte nicht gestartet werden.
:fallback
choice /c JN /m "Stattdessen die Offline-Simulation oeffnen"
if errorlevel 2 exit /b 1
:offline
if not defined interpreter goto open
"%interpreter%" %version% webapp\export_preview.py "%preview%"
if not errorlevel 1 goto open
echo Die Vorschau konnte nicht aktualisiert werden.
:open
if exist "%preview%" (
    start "" "%preview%"
    if errorlevel 1 (
        echo Die HTML-Datei liegt unter "%preview%".
        pause
        exit /b 1
    )
    exit /b 0
)
echo Die Datei "%preview%" fehlt. Bitte die vollstaendige Projektmappe entpacken.
pause
exit /b 1
