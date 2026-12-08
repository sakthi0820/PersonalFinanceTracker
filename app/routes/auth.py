"""Authentication routes: Login, Logout, Registration, and Password Management."""

from __future__ import annotations

from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.models import User
from app.services.seed_service import bootstrap_default_user, ensure_user_defaults
from app.utils.validators import validate_password_strength

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _is_safe_next_url(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    # Ensure initial personal account exists if DB is brand new
    from flask import current_app

    bootstrap_default_user(current_app)

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        remember = bool(request.form.get("remember"))

        user = User.query.filter_by(username=username).first()
        if user and user.is_active and user.check_password(password):
            ensure_user_defaults(user)
            login_user(user, remember=remember)
            next_url = request.args.get("next") or request.form.get("next")
            if _is_safe_next_url(next_url):
                return redirect(next_url)
            return redirect(url_for("dashboard.index"))

        flash("Invalid username or password.", "danger")

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Allow creating an isolated personal workspace account (multi-user ready)."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip().lower()
        full_name = (request.form.get("full_name") or "").strip() or username
        email = (request.form.get("email") or "").strip() or None
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if not username or len(username) < 3 or not username.replace("_", "").isalnum():
            flash("Username must be at least 3 alphanumeric characters.", "danger")
            return render_template("auth/register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/register.html")

        ok, msg = validate_password_strength(password)
        if not ok:
            flash(msg, "danger")
            return render_template("auth/register.html")

        if User.query.filter_by(username=username).first():
            flash("Username already exists.", "danger")
            return render_template("auth/register.html")

        if email and User.query.filter_by(email=email).first():
            flash("Email is already registered.", "danger")
            return render_template("auth/register.html")

        user = User(username=username, full_name=full_name, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        ensure_user_defaults(user)
        login_user(user)
        flash("Account created successfully! Welcome to Personal Finance Manager.", "success")
        return redirect(url_for("dashboard.index"))

    return render_template("auth/register.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/change-password", methods=["POST"])
@login_required
def change_password():
    current_pw = request.form.get("current_password") or ""
    new_pw = request.form.get("new_password") or ""
    confirm_pw = request.form.get("confirm_password") or ""

    if not current_user.check_password(current_pw):
        flash("Current password is incorrect.", "danger")
        return redirect(url_for("settings.index", tab="security"))

    if new_pw != confirm_pw:
        flash("New password and confirmation do not match.", "danger")
        return redirect(url_for("settings.index", tab="security"))

    ok, msg = validate_password_strength(new_pw)
    if not ok:
        flash(msg, "danger")
        return redirect(url_for("settings.index", tab="security"))

    current_user.set_password(new_pw)
    db.session.commit()
    flash("Password updated successfully.", "success")
    return redirect(url_for("settings.index", tab="security"))
