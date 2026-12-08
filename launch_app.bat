@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

if not exist ".env" (
    copy ".env.example" ".env" >nul
)

".venv\Scripts\flask.exe" --app run.py db upgrade
".venv\Scripts\python.exe" scripts/init_db.py

REM Start Flask server minimized in background and launch standalone desktop app window
start "Personal Finance Manager Server" /MIN ".venv\Scripts\python.exe" run.py
timeout /t 2 /nobreak >nul

where msedge >nul 2>&1
if %errorlevel%==0 (
    start "" msedge --app=http://127.0.0.1:5000
    exit /b 0
)

where chrome >nul 2>&1
if %errorlevel%==0 (
    start "" chrome --app=http://127.0.0.1:5000
    exit /b 0
)

start "" http://127.0.0.1:5000
