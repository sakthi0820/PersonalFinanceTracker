"""Local development entrypoint for Personal Finance Manager."""

import os

from app import create_app
from app.services.seed_service import bootstrap_default_user

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        from app.extensions import db

        db.create_all()
        bootstrap_default_user(app)
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    app.run(host=host, port=port, debug=True)
