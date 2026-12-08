"""Settings, Theme, Categories, Backup/Restore, and Demo Data management routes."""

from __future__ import annotations

from io import BytesIO

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Category, Tracker, Transaction
from app.services.backup_service import create_user_backup_zip, restore_user_backup_bytes
from app.services.seed_service import clear_demo_data, ensure_user_defaults, seed_demo_data
from app.utils.dates import today_ist
from app.utils.money import to_paise

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


@settings_bp.route("/")
@login_required
def index():
    ensure_user_defaults(current_user)
    active_tab = request.args.get("tab", "profile")
    categories = (
        Category.query.filter_by(user_id=current_user.id, is_archived=False)
        .order_by(Category.category_type.asc(), Category.name.asc())
        .all()
    )
    demo_tx_count = Transaction.query.filter_by(
        user_id=current_user.id, is_demo=True
    ).count()
    real_tx_count = Transaction.query.filter_by(
        user_id=current_user.id, is_demo=False
    ).count()
    demo_tracker_count = Tracker.query.filter_by(
        user_id=current_user.id, is_demo=True
    ).count()

    return render_template(
        "settings/index.html",
        active_tab=active_tab,
        categories=categories,
        demo_tx_count=demo_tx_count,
        real_tx_count=real_tx_count,
        demo_tracker_count=demo_tracker_count,
    )


@settings_bp.route("/profile", methods=["POST"])
@login_required
def update_profile():
    full_name = (request.form.get("full_name") or "").strip()
    email = (request.form.get("email") or "").strip() or None
    if not full_name:
        flash("Full name cannot be empty.", "danger")
        return redirect(url_for("settings.index", tab="profile"))

    current_user.full_name = full_name[:120]
    current_user.email = email[:120] if email else None

    if current_user.settings:
        current_user.settings.currency_code = (
            request.form.get("currency_code") or "INR"
        ).strip()[:10]
        current_user.settings.currency_symbol = (
            request.form.get("currency_symbol") or "₹"
        ).strip()[:8]
        current_user.settings.date_format = (
            request.form.get("date_format") or "%d-%m-%Y"
        ).strip()[:20]
        current_user.settings.timezone = (
            request.form.get("timezone") or "Asia/Kolkata"
        ).strip()[:64]
        theme = (request.form.get("theme") or "dark").strip().lower()
        if theme in ("dark", "light"):
            current_user.settings.theme = theme
        goal_raw = (request.form.get("monthly_savings_goal") or "0").strip()
        try:
            current_user.settings.monthly_savings_goal_paise = max(
                0, to_paise(goal_raw) if goal_raw else 0
            )
        except ValueError:
            pass

    db.session.commit()
    flash("Profile and preferences updated.", "success")
    return redirect(url_for("settings.index", tab="profile"))


@settings_bp.route("/api/theme", methods=["POST"])
@login_required
def toggle_theme():
    data = request.get_json(silent=True) or {}
    theme = (data.get("theme") or "").strip().lower()
    if theme not in ("dark", "light"):
        current = current_user.settings.theme if current_user.settings else "dark"
        theme = "light" if current == "dark" else "dark"
    if current_user.settings:
        current_user.settings.theme = theme
        db.session.commit()
    return jsonify({"theme": theme})


@settings_bp.route("/backup/download")
@login_required
def download_backup():
    zip_bytes = create_user_backup_zip(current_user)
    stamp = today_ist().strftime("%Y%m%d")
    return send_file(
        BytesIO(zip_bytes),
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"pfm_backup_{current_user.username}_{stamp}.zip",
    )


@settings_bp.route("/backup/restore", methods=["POST"])
@login_required
def restore_backup():
    f = request.files.get("backup_file")
    if not f or not f.filename:
        flash("Please choose a backup .zip or .json file.", "warning")
        return redirect(url_for("settings.index", tab="backup"))
    try:
        stats = restore_user_backup_bytes(current_user, f.read())
        flash(
            f"Backup restored: {stats['transactions_added']} transaction(s), "
            f"{stats['trackers_added']} tracker(s), {stats['categories_added']} category(ies) added.",
            "success",
        )
    except Exception as exc:
        db.session.rollback()
        flash(f"Restore failed: {exc}", "danger")
    return redirect(url_for("settings.index", tab="backup"))


@settings_bp.route("/demo/seed", methods=["POST"])
@login_required
def load_demo():
    stats = seed_demo_data(current_user)
    if stats.get("already_present"):
        flash("Demo data is already loaded.", "info")
    else:
        flash(
            f"Loaded {stats['transactions']} demo transactions and {stats['trackers']} trackers.",
            "success",
        )
    return redirect(url_for("settings.index", tab="demo"))


@settings_bp.route("/demo/clear", methods=["POST"])
@login_required
def remove_demo():
    stats = clear_demo_data(current_user)
    flash(
        f"Cleared {stats['transactions_deleted']} demo transaction(s) and "
        f"{stats['trackers_deleted']} demo tracker(s). All real records preserved.",
        "info",
    )
    return redirect(url_for("settings.index", tab="demo"))
