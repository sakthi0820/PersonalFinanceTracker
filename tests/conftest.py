"""Pytest fixtures for Personal Finance Manager."""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from app import create_app
from app.extensions import db
from app.models import User
from app.services.seed_service import ensure_user_defaults


CSRF_RE = re.compile(r'name="csrf_token"\s+value="([^"]+)"')
META_CSRF_RE = re.compile(r'name="csrf-token"\s+content="([^"]+)"')


def extract_csrf(html_bytes: bytes) -> str:
    text = html_bytes.decode("utf-8", errors="ignore")
    m = CSRF_RE.search(text) or META_CSRF_RE.search(text)
    assert m, "CSRF token not found in response HTML"
    return m.group(1)


@pytest.fixture()
def app():
    tmp_dir = tempfile.TemporaryDirectory()
    flask_app = create_app("testing")
    flask_app.config["UPLOAD_FOLDER"] = str(Path(tmp_dir.name) / "uploads")
    flask_app.config["BACKUP_FOLDER"] = str(Path(tmp_dir.name) / "backups")

    with flask_app.app_context():
        db.create_all()
        user = User(username="testuser", full_name="Test Owner")
        user.set_password("StrongPass123!")
        db.session.add(user)
        db.session.commit()
        ensure_user_defaults(user)

        yield flask_app

        db.session.remove()
        db.drop_all()
    tmp_dir.cleanup()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def auth_client(app, client):
    resp = client.get("/auth/login")
    token = extract_csrf(resp.data)
    login_resp = client.post(
        "/auth/login",
        data={"username": "testuser", "password": "StrongPass123!", "csrf_token": token},
        follow_redirects=True,
    )
    assert login_resp.status_code == 200
    return client


@pytest.fixture()
def user_obj(app):
    return User.query.filter_by(username="testuser").first()
