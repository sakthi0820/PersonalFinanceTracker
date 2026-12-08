"""Budget Management and Category Management routes."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Budget, Category, Tracker
from app.services.budget_service import get_all_budget_statuses
from app.utils.dates import parse_date, today_ist
from app.utils.money import to_paise
from app.utils.validators import sanitize_hex_color

budgets_bp = Blueprint("budgets", __name__, url_prefix="/budgets")


@budgets_bp.route("/")
@login_required
def index():
    evals, alerts = get_all_budget_statuses(current_user.id, include_inactive=True)
    categories = (
        Category.query.filter_by(user_id=current_user.id, is_archived=False)
        .order_by(Category.category_type.asc(), Category.name.asc())
        .all()
    )
    trackers = (
        Tracker.query.filter(
            Tracker.user_id == current_user.id, Tracker.status != "archived"
        )
        .order_by(Tracker.name.asc())
        .all()
    )
    ref = today_ist()
    return render_template(
        "budgets/index.html",
        budget_evals=evals,
        alerts=alerts,
        categories=categories,
        trackers=trackers,
        current_year=ref.year,
        current_month=ref.month,
    )


@budgets_bp.route("/create", methods=["POST"])
@login_required
def create():
    try:
        name = (request.form.get("name") or "").strip()
        if not name:
            raise ValueError("Budget name is required.")

        scope = (request.form.get("scope") or "monthly").strip().lower()
        if scope not in ("monthly", "category", "tracker", "custom"):
            raise ValueError("Invalid budget scope.")

        amount_paise = to_paise(request.form.get("amount"))
        if amount_paise <= 0:
            raise ValueError("Budget limit must be greater than zero.")

        category_id = request.form.get("category_id", type=int) if scope == "category" else None
        tracker_id = request.form.get("tracker_id", type=int) if scope == "tracker" else None

        if scope == "category":
            cat = Category.query.filter_by(
                id=category_id, user_id=current_user.id, category_type="expense"
            ).first()
            if not cat:
                raise ValueError("Please select a valid expense category.")
        if scope == "tracker":
            trk = Tracker.query.filter_by(id=tracker_id, user_id=current_user.id).first()
            if not trk:
                raise ValueError("Please select a valid tracker.")

        ref = today_ist()
        period_year = request.form.get("period_year", type=int)
        period_month = request.form.get("period_month", type=int)
        if scope in ("monthly", "category"):
            period_year = period_year or ref.year
            period_month = period_month or ref.month
        else:
            period_year = None
            period_month = None

        start_d = parse_date(request.form.get("start_date")) if scope == "custom" else None
        end_d = parse_date(request.form.get("end_date")) if scope == "custom" else None
        if scope == "custom" and (not start_d or not end_d):
            raise ValueError("Custom period budgets require both start and end dates.")
        if start_d and end_d and end_d < start_d:
            raise ValueError("End date cannot precede start date.")

        budget = Budget(
            user_id=current_user.id,
            name=name[:120],
            scope=scope,
            amount_paise=amount_paise,
            category_id=category_id,
            tracker_id=tracker_id,
            period_year=period_year,
            period_month=period_month,
            start_date=start_d,
            end_date=end_d,
            is_active=True,
            is_demo=False,
        )
        db.session.add(budget)
        db.session.commit()
        flash(f"Budget '{budget.name}' created.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(url_for("budgets.index"))


@budgets_bp.route("/<int:budget_id>/toggle", methods=["POST"])
@login_required
def toggle(budget_id: int):
    budget = Budget.query.filter_by(id=budget_id, user_id=current_user.id).first_or_404()
    budget.is_active = not budget.is_active
    db.session.commit()
    flash(
        f"Budget '{budget.name}' {'activated' if budget.is_active else 'paused'}.",
        "info",
    )
    return redirect(url_for("budgets.index"))


@budgets_bp.route("/<int:budget_id>/delete", methods=["POST"])
@login_required
def delete(budget_id: int):
    budget = Budget.query.filter_by(id=budget_id, user_id=current_user.id).first_or_404()
    db.session.delete(budget)
    db.session.commit()
    flash("Budget deleted.", "info")
    return redirect(url_for("budgets.index"))


@budgets_bp.route("/categories/add", methods=["POST"])
@login_required
def add_category():
    redirect_to = request.form.get("next") or url_for("settings.index", tab="categories")
    try:
        name = (request.form.get("name") or "").strip()
        if not name:
            raise ValueError("Category name is required.")

        cat_type = (request.form.get("category_type") or "expense").strip().lower()
        if cat_type not in ("income", "expense"):
            raise ValueError("Category type must be income or expense.")

        parent_id = request.form.get("parent_id", type=int)
        if parent_id:
            parent = Category.query.filter_by(
                id=parent_id, user_id=current_user.id, category_type=cat_type
            ).first()
            if not parent:
                raise ValueError("Invalid parent category.")

        exists = Category.query.filter_by(
            user_id=current_user.id,
            name=name[:80],
            category_type=cat_type,
            parent_id=parent_id,
        ).first()
        if exists:
            raise ValueError(f"Category '{name}' already exists.")

        cat = Category(
            user_id=current_user.id,
            name=name[:80],
            category_type=cat_type,
            parent_id=parent_id,
            color=sanitize_hex_color(request.form.get("color"), "#6366f1"),
            icon=(request.form.get("icon") or "tag").strip()[:40],
            is_default=False,
            is_trip_category=bool(request.form.get("is_trip_category")),
        )
        db.session.add(cat)
        db.session.commit()
        flash(f"Category '{cat.name}' added.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(redirect_to)
