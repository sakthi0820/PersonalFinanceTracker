"""Production WSGI entrypoint (Gunicorn / Render)."""

import os

from app import create_app
from app.extensions import db
from app.services.seed_service import bootstrap_default_user

app = create_app(os.getenv("FLASK_ENV", "production"))

with app.app_context():
    db.create_all()
    bootstrap_default_user(app)
