"""Independent Tracker and Trip Expense analytics & lifecycle service."""

from __future__ import annotations

from collections import defaultdict
from sqlalchemy import func

from app.extensions import db
from app.models import Budget, Category, PaymentMethod, Tracker, Transaction
from app.services.finance_service import compute_totals, get_top_categories
from app.utils.dates import format_date
from app.utils.money import format_inr, paise_to_float_display


def get_tracker_analytics(user_id: int, tracker: Tracker) -> dict:
    """Compute complete independent analytics for a single tracker without double-counting."""
    totals = compute_totals(user_id, tracker_id=tracker.id)
    spent_paise = int(totals["expense_paise"])
    income_paise = int(totals["income_paise"])
    budget_paise = int(tracker.planned_budget_paise or 0)
    remaining_paise = budget_paise - spent_paise if budget_paise > 0 else 0
    utilization_pct = (
        round((spent_paise / budget_paise) * 100.0, 1) if budget_paise > 0 else 0.0
    )

    # Category breakdown
    category_breakdown = get_top_categories(
        user_id, tx_type="expense", tracker_id=tracker.id, limit=20
    )

    # Payment method breakdown
    pm_rows = (
        db.session.query(
            PaymentMethod.id,
            PaymentMethod.name,
            func.coalesce(func.sum(Transaction.amount_paise), 0).label("total_paise"),
            func.count(Transaction.id).label("tx_count"),
        )
        .join(Transaction, Transaction.payment_method_id == PaymentMethod.id)
        .filter(
            Transaction.user_id == user_id,
            Transaction.tracker_id == tracker.id,
            Transaction.tx_type == "expense",
        )
        .group_by(PaymentMethod.id, PaymentMethod.name)
        .order_by(func.sum(Transaction.amount_paise).desc())
        .all()
    )
    payment_breakdown = [
        {
            "id": r.id,
            "name": r.name,
            "total_paise": int(r.total_paise),
            "total_inr": format_inr(int(r.total_paise)),
            "total_float": paise_to_float_display(int(r.total_paise)),
            "tx_count": int(r.tx_count),
            "share_pct": round((int(r.total_paise) / spent_paise) * 100.0, 1)
            if spent_paise > 0
            else 0.0,
        }
        for r in pm_rows
    ]

    # Daily expense breakdown & timeline
    txs = (
        Transaction.query.filter_by(user_id=user_id, tracker_id=tracker.id)
        .order_by(Transaction.tx_date.asc(), Transaction.id.asc())
        .all()
    )
    daily_map: dict = defaultdict(int)
    for tx in txs:
        if tx.tx_type == "expense":
            daily_map[tx.tx_date] += int(tx.amount_paise)

    daily_breakdown = [
        {
            "date": d,
            "date_str": format_date(d),
            "total_paise": amt,
            "total_inr": format_inr(amt),
            "total_float": paise_to_float_display(amt),
        }
        for d, amt in sorted(daily_map.items())
    ]

    # Trip duration & spending per day
    if tracker.start_date and tracker.end_date and tracker.end_date >= tracker.start_date:
        planned_days = (tracker.end_date - tracker.start_date).days + 1
    else:
        planned_days = max(1, len(daily_breakdown))

    active_spend_days = max(1, len(daily_breakdown))
    avg_per_planned_day_paise = spent_paise // max(1, planned_days)
    avg_per_active_day_paise = spent_paise // active_spend_days if spent_paise > 0 else 0

    return {
        "tracker": tracker,
        "spent_paise": spent_paise,
        "spent_inr": format_inr(spent_paise),
        "income_paise": income_paise,
        "income_inr": format_inr(income_paise),
        "budget_paise": budget_paise,
        "budget_inr": format_inr(budget_paise),
        "remaining_paise": remaining_paise,
        "remaining_inr": format_inr(remaining_paise) if budget_paise > 0 else "—",
        "is_over_budget": budget_paise > 0 and spent_paise > budget_paise,
        "utilization_pct": utilization_pct,
        "planned_days": planned_days,
        "avg_per_day_paise": avg_per_planned_day_paise,
        "avg_per_day_inr": format_inr(avg_per_planned_day_paise),
        "avg_per_active_day_inr": format_inr(avg_per_active_day_paise),
        "tx_count": len(txs),
        "transactions": list(reversed(txs)),  # newest first for UI display
        "category_breakdown": category_breakdown,
        "payment_breakdown": payment_breakdown,
        "daily_breakdown": daily_breakdown,
    }


def list_trackers_with_metrics(
    user_id: int,
    tracker_type: str | None = None,
    status: str | None = None,
) -> list[dict]:
    """List trackers enriched with real spent, remaining, and transaction counts."""
    q = Tracker.query.filter_by(user_id=user_id)
    if tracker_type:
        q = q.filter(Tracker.tracker_type == tracker_type)
    if status:
        q = q.filter(Tracker.status == status)

    trackers = q.order_by(Tracker.status.asc(), Tracker.created_at.desc()).all()
    items = []
    for trk in trackers:
        totals = compute_totals(user_id, tracker_id=trk.id)
        spent = int(totals["expense_paise"])
        budget = int(trk.planned_budget_paise or 0)
        rem = budget - spent if budget > 0 else 0
        util = round((spent / budget) * 100.0, 1) if budget > 0 else 0.0
        items.append(
            {
                "tracker": trk,
                "spent_paise": spent,
                "spent_inr": format_inr(spent),
                "income_paise": int(totals["income_paise"]),
                "budget_paise": budget,
                "budget_inr": format_inr(budget),
                "remaining_paise": rem,
                "remaining_inr": format_inr(rem) if budget > 0 else "—",
                "utilization_pct": util,
                "is_over_budget": budget > 0 and spent > budget,
                "tx_count": totals["total_count"],
            }
        )
    return items


def delete_tracker_safely(
    user_id: int,
    tracker: Tracker,
    action: str = "unassign",
    reassign_tracker_id: int | None = None,
) -> int:
    """Safely remove or archive a tracker WITHOUT ever deleting financial transactions.

    action:
      - 'archive': marks tracker status='archived', keeps transaction links intact.
      - 'unassign': sets tracker_id=None on assigned transactions, then deletes tracker.
      - 'reassign': moves assigned transactions to another owned tracker, then deletes tracker.
    Returns count of affected transactions.
    """
    txs = Transaction.query.filter_by(user_id=user_id, tracker_id=tracker.id).all()
    count = len(txs)

    if action == "archive":
        tracker.status = "archived"
        db.session.commit()
        return count

    if action == "reassign" and reassign_tracker_id:
        target = Tracker.query.filter_by(id=reassign_tracker_id, user_id=user_id).first()
        if not target or target.id == tracker.id:
            raise ValueError("Invalid target tracker for reassignment.")
        for tx in txs:
            tx.tracker_id = target.id
    else:
        for tx in txs:
            tx.tracker_id = None

    # Detach budgets pointing to this tracker cleanly
    Budget.query.filter_by(user_id=user_id, tracker_id=tracker.id).update(
        {"tracker_id": None, "is_active": False}
    )
    db.session.delete(tracker)
    db.session.commit()
    return count
