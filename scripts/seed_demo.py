"""CLI script to load or clear realistic INR demo data without touching real records."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app
from app.extensions import db
from app.services.seed_service import bootstrap_default_user, clear_demo_data, seed_demo_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage demo records for Personal Finance Manager")
    parser.add_argument("--clear", action="store_true", help="Clear only demo records")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        db.create_all()
        user = bootstrap_default_user(app)
        if not user:
            print("No user available.")
            sys.exit(1)
        if args.clear:
            res = clear_demo_data(user)
            print(f"[seed_demo] Cleared demo records: {res}")
        else:
            res = seed_demo_data(user)
            print(f"[seed_demo] Demo records ready: {res}")


if __name__ == "__main__":
    main()
