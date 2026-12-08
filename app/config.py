"""Application configuration for Personal Finance Manager."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _normalize_database_url(url: str | None) -> str:
    """Normalize PostgreSQL URLs (Render uses postgres://) and default to local SQLite."""
    if not url:
        instance_dir = BASE_DIR / "instance"
        instance_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(instance_dir / 'finance.db').as_posix()}"
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


class BaseConfig:
    """Shared base configuration."""

    APP_NAME = "Personal Finance Manager"
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-insecure-key-change-in-production")

    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.getenv("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }

    # Regional & financial defaults
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
    APP_CURRENCY = os.getenv("APP_CURRENCY", "INR")
    APP_CURRENCY_SYMBOL = os.getenv("APP_CURRENCY_SYMBOL", "₹")
    APP_DATE_FORMAT = os.getenv("APP_DATE_FORMAT", "%d-%m-%Y")

    # Session & CSRF security
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600 * 8
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)

    # File uploads (Receipts: PDF & Images)
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    UPLOAD_FOLDER = str(BASE_DIR / "instance" / "uploads")
    BACKUP_FOLDER = str(BASE_DIR / "instance" / "backups")
    LOG_FOLDER = str(BASE_DIR / "logs")
    ALLOWED_RECEIPT_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "webp"}

    # Pagination
    TRANSACTIONS_PER_PAGE = 25

    # Bootstrap defaults (used only when DB has 0 users)
    DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "sakthi")
    DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "ChangeMeNow123!")
    DEFAULT_ADMIN_FULLNAME = os.getenv("DEFAULT_ADMIN_FULLNAME", "Personal Account")


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""

    DEBUG = True


class TestingConfig(BaseConfig):
    """Isolated test configuration."""

    TESTING = True
    WTF_CSRF_ENABLED = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    UPLOAD_FOLDER = str(BASE_DIR / "instance" / "test_uploads")
    BACKUP_FOLDER = str(BASE_DIR / "instance" / "test_backups")
    SESSION_COOKIE_SECURE = False


class ProductionConfig(BaseConfig):
    """Production configuration (Render / Gunicorn / PostgreSQL)."""

    DEBUG = False
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "true").lower() == "true"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
