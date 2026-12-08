"""Local development entrypoint for Personal Finance Manager."""

from app import create_app
from app.services.seed_service import bootstrap_default_user

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        from app.extensions import db

        db.create_all()
        bootstrap_default_user(app)
    app.run(host="127.0.0.1", port=5000, debug=True)
