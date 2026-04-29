@echo off
setlocal

rem Email Engagement Analyzer — Windows startup script.
rem Creates a venv on first run, installs deps, seeds working.db, starts the server,
rem and opens the browser to the dashboard.

cd /d "%~dp0"

cls
echo.
echo ============================================================
echo            Email Engagement Analyzer
echo            by Couch ^& Associates
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python 3.11+ is required.
    echo Install from https://www.python.org/downloads/ and re-run this script.
    echo.
    echo Press any key to close this window.
    pause >nul
    exit /b 1
)

if not exist ".venv\Scripts\activate.bat" (
    echo Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: failed to create virtual environment.
        echo.
        echo Press any key to close this window.
        pause >nul
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

echo Installing dependencies...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt

if not exist "data\working.db" (
    echo Initializing working database from template...
    if not exist "data" mkdir data
    copy /y "app\db\template.db" "data\working.db" >nul
)

if not exist "logs" mkdir logs

echo.
echo ============================================================
echo  Server starting on http://127.0.0.1:5858
echo  Log file:  %~dp0logs\server.log
echo  Browser will open automatically in 3 seconds.
echo  Press Ctrl+C in this window to stop the server.
echo ============================================================
echo.

rem Open the browser after a short delay so the server has time to bind.
rem Runs in a minimized helper window that exits as soon as it launches the URL.
start "" /min cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:5858"

set FLASK_APP=app.server
python -m flask run --host=127.0.0.1 --port=5858

echo.
echo ============================================================
echo  Server stopped.
echo  Press any key to close this window.
echo ============================================================
pause >nul

endlocal
