"""Main application dashboard routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from app.models import Category, PaymentMethod, Tracker
from app.services.finance_service import get_dashboard_data
from app.utils.dates import get_date_range

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


@dashboard_bp.route("/")
@login_required
def index():
    preset = request.args.get("period", "this_month")
    custom_start = request.args.get("start_date")
    custom_end = request.args.get("end_date")

    try:
        start_d, end_d, range_label = get_date_range(preset, custom_start, custom_end)
    except ValueError:
        start_d, end_d, range_label = get_date_range("this_month")
        preset = "this_month"

    data = get_dashboard_data(current_user.id, start_d, end_d)
    categories = (
        Category.query.filter_by(user_id=current_user.id, is_archived=False)
        .order_by(Category.category_type.asc(), Category.name.asc())
        .all()
    )
    payment_methods = (
        PaymentMethod.query.filter_by(user_id=current_user.id, is_active=True)
        .order_by(PaymentMethod.id.asc())
        .all()
    )
    trackers = (
        Tracker.query.filter(
            Tracker.user_id == current_user.id, Tracker.status != "archived"
        )
        .order_by(Tracker.name.asc())
        .all()
    )

    return render_template(
        "dashboard/index.html",
        data=data,
        preset=preset,
        range_label=range_label,
        start_date=start_d,
        end_date=end_d,
        categories=categories,
        payment_methods=payment_methods,
        trackers=trackers,
    )


@dashboard_bp.route("/api/summary")
@login_required
def api_summary():
    preset = request.args.get("period", "this_month")
    start_d, end_d, range_label = get_date_range(
        preset, request.args.get("start_date"), request.args.get("end_date")
    )
    data = get_dashboard_data(current_user.id, start_d, end_d)
    return jsonify(
        {
            "range_label": range_label,
            "period": data["period"],
            "all_time": data["all_time"],
            "this_month": data["this_month"],
            "budget_utilization_pct": data["budget_utilization_pct"],
            "top_categories": data["top_categories"],
            "monthly_trends": data["monthly_trends"],
        }
    )
