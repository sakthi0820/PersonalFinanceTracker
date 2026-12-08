"""Flask application factory for Personal Finance Manager."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path

from flask import Flask, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from sqlalchemy import text

from app.config import CONFIG_MAP
from app.extensions import csrf, db, login_manager, migrate
from app.utils.dates import format_date, format_datetime, today_ist
from app.utils.money import format_inr, paise_to_decimal, paise_to_float_display


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    env = config_name or os.getenv("FLASK_ENV", "development")
    cfg_cls = CONFIG_MAP.get(env, CONFIG_MAP["development"])

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(cfg_cls)

    # Ensure runtime directories exist
    for folder_key in ("UPLOAD_FOLDER", "BACKUP_FOLDER", "LOG_FOLDER"):
        Path(app.config[folder_key]).mkdir(parents=True, exist_ok=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Import models so Alembic sees all tables
    from app import models  # noqa: F401

    _configure_logging(app)
    _register_template_helpers(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_cli_commands(app)

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.path.startswith("/api/mobile") or request.path == "/health":
            response.headers.setdefault("Access-Control-Allow-Origin", "*")
            response.headers.setdefault("Access-Control-Allow-Headers", "Authorization, Content-Type")
            response.headers.setdefault("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        return response

    @app.route("/favicon.ico")
    def favicon():
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            '<rect width="64" height="64" rx="14" fill="#6366f1"/>'
            '<text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
            'fill="#ffffff" font-family="Arial,sans-serif" font-size="36" font-weight="bold">₹</text>'
            "</svg>"
        )
        return svg, 200, {"Content-Type": "image/svg+xml"}

    @app.route("/sw.js")
    def service_worker():
        return app.send_static_file("sw.js"), 200, {
            "Content-Type": "application/javascript",
            "Service-Worker-Allowed": "/",
        }

    @app.route("/health")
    def health_check():
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "ok", "database": "connected"}), 200
        except Exception as exc:  # pragma: no cover
            app.logger.exception("Healthcheck DB failure: %s", exc)
            return jsonify({"status": "error", "database": "disconnected"}), 500

    @app.route("/")
    def root_index():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard.index"))
        return redirect(url_for("auth.login"))

    return app


def _configure_logging(app: Flask) -> None:
    if app.testing or app.logger.handlers:
        return
    log_path = Path(app.config["LOG_FOLDER"]) / "app.log"
    handler = RotatingFileHandler(log_path, maxBytes=5 * 1024 * 1024, backupCount=5)
    handler.setLevel(logging.INFO)
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)


def _register_template_helpers(app: Flask) -> None:
    @app.template_filter("inr")
    def inr_filter(paise: int | None, symbol: bool = True) -> str:
        return format_inr(paise, include_symbol=symbol)

    @app.template_filter("rupees")
    def rupees_filter(paise: int | None) -> str:
        return str(paise_to_decimal(paise))

    @app.template_filter("chart_val")
    def chart_val_filter(paise: int | None) -> float:
        return paise_to_float_display(paise)

    @app.template_filter("ddmmyyyy")
    def ddmmyyyy_filter(value) -> str:
        return format_date(value)

    @app.template_filter("ist_dt")
    def ist_dt_filter(value) -> str:
        return format_datetime(value)

    @app.context_processor
    def inject_app_globals():
        theme = "dark"
        alerts = []
        nav_categories = []
        nav_payment_methods = []
        nav_trackers = []
        if current_user.is_authenticated:
            if current_user.settings:
                theme = current_user.settings.theme or "dark"
            try:
                from app.models import Category, PaymentMethod, Tracker
                from app.services.budget_service import get_all_budget_statuses

                _, alerts = get_all_budget_statuses(current_user.id)
                nav_categories = (
                    Category.query.filter_by(user_id=current_user.id, is_archived=False)
                    .order_by(Category.category_type.asc(), Category.name.asc())
                    .all()
                )
                nav_payment_methods = (
                    PaymentMethod.query.filter_by(user_id=current_user.id, is_active=True)
                    .order_by(PaymentMethod.id.asc())
                    .all()
                )
                nav_trackers = (
                    Tracker.query.filter(
                        Tracker.user_id == current_user.id, Tracker.status != "archived"
                    )
                    .order_by(Tracker.name.asc())
                    .all()
                )
            except Exception:
                alerts = []

        return {
            "app_name": app.config["APP_NAME"],
            "current_theme": theme,
            "budget_alerts": alerts,
            "budget_alerts_count": len(alerts),
            "nav_categories": nav_categories,
            "nav_payment_methods": nav_payment_methods,
            "nav_trackers": nav_trackers,
            "today_iso": today_ist().isoformat(),
            "today_ddmmyyyy": format_date(today_ist()),
        }


def _register_blueprints(app: Flask) -> None:
    from app.routes.auth import auth_bp
    from app.routes.budgets import budgets_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.mobile_api import mobile_api_bp
    from app.routes.reports import reports_bp
    from app.routes.settings import settings_bp
    from app.routes.trackers import trackers_bp
    from app.routes.transactions import transactions_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(trackers_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(mobile_api_bp)


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(404)
    def not_found(err):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(err):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    @app.errorhandler(CSRFError)
    def handle_csrf_error(err):
        return (
            render_template(
                "errors/400.html",
                message="Security token expired or missing. Please refresh the page and try again.",
            ),
            400,
        )


def _register_cli_commands(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db_cmd():
        """Create tables and bootstrap default user & categories if empty."""
        from app.services.seed_service import bootstrap_default_user

        db.create_all()
        user = bootstrap_default_user(app)
        print(f"Database initialized. Active account: {user.username if user else 'none'}")

    @app.cli.command("seed-demo")
    def seed_demo_cmd():
        """Seed realistic INR demo records for the primary user."""
        from app.services.seed_service import bootstrap_default_user, seed_demo_data

        user = bootstrap_default_user(app)
        stats = seed_demo_data(user)
        print(f"Demo data ready: {stats}")
