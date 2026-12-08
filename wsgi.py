"""Production WSGI entrypoint (Gunicorn / Render)."""

import os

from app import create_app

app = create_app(os.getenv("FLASK_ENV", "production"))
