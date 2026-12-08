@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

if not exist ".env" (
    echo Creating local .env from .env.example...
    copy ".env.example" ".env" >nul
)

echo Initializing database and applying migrations...
".venv\Scripts\flask.exe" --app run.py db upgrade
".venv\Scripts\python.exe" scripts/init_db.py

echo Starting Personal Finance Manager at http://127.0.0.1:5000 ...
start "" http://127.0.0.1:5000
".venv\Scripts\python.exe" run.py
