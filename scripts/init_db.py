"""Automated database initialization and default user/category bootstrap."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app
from app.extensions import db
from app.services.seed_service import bootstrap_default_user


def main() -> None:
    app = create_app()
    with app.app_context():
        db.create_all()
        user = bootstrap_default_user(app)
        print(f"[init_db] Ready. Primary account: {user.username if user else 'none'}")


if __name__ == "__main__":
    main()
