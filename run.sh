#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "Creating Python virtual environment..."
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi

if [ ! -f ".env" ]; then
  echo "Creating local .env from .env.example..."
  cp .env.example .env
fi

echo "Applying migrations and initializing defaults..."
.venv/bin/flask --app run.py db upgrade
.venv/bin/python scripts/init_db.py

echo "Starting Personal Finance Manager at http://127.0.0.1:5000 ..."
.venv/bin/python run.py
