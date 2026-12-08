"""Pre-start script for Render / Gunicorn: applies Alembic migrations and seeds defaults."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from flask_migrate import upgrade

from app import create_app
from app.services.seed_service import bootstrap_default_user


def main() -> None:
    app = create_app()
    with app.app_context():
        upgrade()
        user = bootstrap_default_user(app)
        print(f"[prestart] Migrations applied. Active user: {user.username if user else 'none'}")


if __name__ == "__main__":
    main()
