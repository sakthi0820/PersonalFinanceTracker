"""Deployment readiness verification checks (no public deployment performed)."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

REQUIRED_FILES = [
    "requirements.txt",
    "wsgi.py",
    "Procfile",
    "render.yaml",
    "Dockerfile",
    ".dockerignore",
    ".env.example",
    ".gitignore",
    "migrations/env.py",
]


def main() -> None:
    missing = [f for f in REQUIRED_FILES if not (ROOT / f).exists()]
    if missing:
        print(f"[verify_deploy] Missing required files: {missing}")
        sys.exit(1)

    # Verify production app factory loads cleanly with ProductionConfig
    from app import create_app

    app = create_app("production")
    assert app.config["DEBUG"] is False
    print("[verify_deploy] Production config & all deployment artifacts verified.")


if __name__ == "__main__":
    main()
