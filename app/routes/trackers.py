"""Independent Tracker Management and Dedicated Trip Expense Tracker routes."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Category, PaymentMethod, Tracker, Transaction
from app.services.tracker_service import (
    delete_tracker_safely,
    get_tracker_analytics,
    list_trackers_with_metrics,
)
from app.utils.dates import parse_date
from app.utils.money import to_paise
from app.utils.validators import sanitize_hex_color

trackers_bp = Blueprint("trackers", __name__, url_prefix="/trackers")

VALID_TYPES = {"trip", "event", "shopping", "project", "monthly", "custom"}
VALID_STATUSES = {"active", "completed", "archived"}


@trackers_bp.route("/")
@login_required
def index():
    status_filter = request.args.get("status", "all")
    type_filter = request.args.get("type", "all")

    items = list_trackers_with_metrics(
        current_user.id,
        tracker_type=None if type_filter == "all" else type_filter,
        status=None if status_filter == "all" else status_filter,
    )
    return render_template(
        "trackers/index.html",
        items=items,
        status_filter=status_filter,
        type_filter=type_filter,
    )


@trackers_bp.route("/trips")
@login_required
def trips():
    """Dedicated Trip Expense Tracker hub."""
    trip_items = list_trackers_with_metrics(current_user.id, tracker_type="trip")
    return render_template("trackers/trips.html", trips=trip_items)


@trackers_bp.route("/create", methods=["POST"])
@login_required
def create():
    redirect_to = request.form.get("next") or url_for("trackers.index")
    try:
        name = (request.form.get("name") or "").strip()
        if not name:
            raise ValueError("Tracker name is required.")

        tracker_type = (request.form.get("tracker_type") or "custom").strip().lower()
        if tracker_type not in VALID_TYPES:
            tracker_type = "custom"

        budget_raw = (request.form.get("planned_budget") or "0").strip()
        budget_paise = to_paise(budget_raw) if budget_raw else 0
        if budget_paise < 0:
            raise ValueError("Planned budget cannot be negative.")

        start_d = parse_date(request.form.get("start_date"))
        end_d = parse_date(request.form.get("end_date"))
        if start_d and end_d and end_d < start_d:
            raise ValueError("End date cannot be earlier than start date.")

        status = (request.form.get("status") or "active").strip().lower()
        if status not in VALID_STATUSES:
            status = "active"

        tracker = Tracker(
            user_id=current_user.id,
            name=name[:120],
            tracker_type=tracker_type,
            description=(request.form.get("description") or "").strip(),
            destination=(request.form.get("destination") or "").strip()[:160] or None,
            start_date=start_d,
            end_date=end_d,
            planned_budget_paise=budget_paise,
            status=status,
            color=sanitize_hex_color(request.form.get("color"), "#6366f1"),
            icon=(request.form.get("icon") or ("plane" if tracker_type == "trip" else "layers")).strip()[:40],
            notes=(request.form.get("notes") or "").strip(),
            is_demo=False,
        )
        db.session.add(tracker)
        db.session.commit()
        flash(f"Tracker '{tracker.name}' created.", "success")
        return redirect(url_for("trackers.detail", tracker_id=tracker.id))
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(redirect_to)


@trackers_bp.route("/<int:tracker_id>")
@login_required
def detail(tracker_id: int):
    tracker = Tracker.query.filter_by(
        id=tracker_id, user_id=current_user.id
    ).first_or_404()
    analytics = get_tracker_analytics(current_user.id, tracker)

    # Categories (prioritize trip categories first when tracker is a trip)
    cat_q = Category.query.filter_by(user_id=current_user.id, is_archived=False)
    if tracker.tracker_type == "trip":
        categories = cat_q.order_by(
            Category.category_type.asc(),
            Category.is_trip_category.desc(),
            Category.name.asc(),
        ).all()
    else:
        categories = cat_q.order_by(
            Category.category_type.asc(), Category.name.asc()
        ).all()

    payment_methods = (
        PaymentMethod.query.filter_by(user_id=current_user.id, is_active=True)
        .order_by(PaymentMethod.id.asc())
        .all()
    )
    other_trackers = (
        Tracker.query.filter(
            Tracker.user_id == current_user.id,
            Tracker.id != tracker.id,
            Tracker.status != "archived",
        )
        .order_by(Tracker.name.asc())
        .all()
    )
    unassigned_txs = (
        Transaction.query.filter_by(user_id=current_user.id, tracker_id=None)
        .order_by(Transaction.tx_date.desc(), Transaction.id.desc())
        .limit(20)
        .all()
    )

    return render_template(
        "trackers/detail.html",
        tracker=tracker,
        analytics=analytics,
        categories=categories,
        payment_methods=payment_methods,
        other_trackers=other_trackers,
        unassigned_txs=unassigned_txs,
    )


@trackers_bp.route("/<int:tracker_id>/edit", methods=["POST"])
@login_required
def edit(tracker_id: int):
    tracker = Tracker.query.filter_by(
        id=tracker_id, user_id=current_user.id
    ).first_or_404()
    try:
        name = (request.form.get("name") or "").strip()
        if not name:
            raise ValueError("Tracker name is required.")

        tracker_type = (request.form.get("tracker_type") or tracker.tracker_type).lower()
        if tracker_type in VALID_TYPES:
            tracker.tracker_type = tracker_type

        budget_raw = (request.form.get("planned_budget") or "0").strip()
        budget_paise = to_paise(budget_raw) if budget_raw else 0
        if budget_paise < 0:
            raise ValueError("Planned budget cannot be negative.")

        start_d = parse_date(request.form.get("start_date"))
        end_d = parse_date(request.form.get("end_date"))
        if start_d and end_d and end_d < start_d:
            raise ValueError("End date cannot be earlier than start date.")

        status = (request.form.get("status") or tracker.status).lower()
        if status in VALID_STATUSES:
            tracker.status = status

        tracker.name = name[:120]
        tracker.description = (request.form.get("description") or "").strip()
        tracker.destination = (request.form.get("destination") or "").strip()[:160] or None
        tracker.start_date = start_d
        tracker.end_date = end_d
        tracker.planned_budget_paise = budget_paise
        tracker.color = sanitize_hex_color(request.form.get("color"), tracker.color)
        tracker.icon = (request.form.get("icon") or tracker.icon).strip()[:40]
        tracker.notes = (request.form.get("notes") or "").strip()

        db.session.commit()
        flash("Tracker updated.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(url_for("trackers.detail", tracker_id=tracker.id))


@trackers_bp.route("/<int:tracker_id>/assign-existing", methods=["POST"])
@login_required
def assign_existing(tracker_id: int):
    tracker = Tracker.query.filter_by(
        id=tracker_id, user_id=current_user.id
    ).first_or_404()
    tx_id = request.form.get("transaction_id", type=int)
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id).first()
    if tx:
        tx.tracker_id = tracker.id
        db.session.commit()
        flash(f"Assigned '{tx.description}' to {tracker.name}.", "success")
    else:
        flash("Transaction not found.", "warning")
    return redirect(url_for("trackers.detail", tracker_id=tracker.id))


@trackers_bp.route("/<int:tracker_id>/unassign/<int:tx_id>", methods=["POST"])
@login_required
def unassign_tx(tracker_id: int, tx_id: int):
    tracker = Tracker.query.filter_by(
        id=tracker_id, user_id=current_user.id
    ).first_or_404()
    tx = Transaction.query.filter_by(
        id=tx_id, user_id=current_user.id, tracker_id=tracker.id
    ).first_or_404()
    tx.tracker_id = None
    db.session.commit()
    flash(
        f"Removed '{tx.description}' from {tracker.name}. Transaction remains in your main ledger.",
        "info",
    )
    return redirect(url_for("trackers.detail", tracker_id=tracker.id))


@trackers_bp.route("/<int:tracker_id>/delete", methods=["POST"])
@login_required
def delete(tracker_id: int):
    tracker = Tracker.query.filter_by(
        id=tracker_id, user_id=current_user.id
    ).first_or_404()
    action = (request.form.get("action") or "archive").strip().lower()
    reassign_id = request.form.get("reassign_tracker_id", type=int)
    name = tracker.name
    try:
        affected = delete_tracker_safely(
            current_user.id, tracker, action=action, reassign_tracker_id=reassign_id
        )
        if action == "archive":
            flash(f"Archived '{name}' ({affected} transaction(s) preserved).", "info")
            return redirect(url_for("trackers.detail", tracker_id=tracker.id))
        if action == "reassign":
            flash(
                f"Deleted '{name}' and safely reassigned {affected} transaction(s).",
                "info",
            )
        else:
            flash(
                f"Deleted '{name}'. All {affected} transaction(s) were preserved as unassigned.",
                "info",
            )
        return redirect(url_for("trackers.index"))
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("trackers.detail", tracker_id=tracker.id))
