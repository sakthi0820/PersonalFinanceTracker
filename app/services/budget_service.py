"""Budget evaluation and threshold alert service (75%, 90%, 100%, exceeded)."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func

from app.extensions import db
from app.models import Budget, Transaction
from app.utils.dates import format_date, today_ist
from app.utils.money import format_inr


def _budget_period_bounds(budget: Budget, ref: date) -> tuple[date | None, date | None, str]:
    if budget.scope in ("monthly", "category") and (budget.period_year and budget.period_month):
        start = date(budget.period_year, budget.period_month, 1)
        if budget.period_month == 12:
            end = date(budget.period_year, 12, 31)
        else:
            end = date(budget.period_year, budget.period_month + 1, 1) - timedelta(days=1)
        return start, end, start.strftime("%B %Y")

    if budget.scope in ("monthly", "category"):
        start = ref.replace(day=1)
        if ref.month == 12:
            end = ref.replace(day=31)
        else:
            end = ref.replace(month=ref.month + 1, day=1) - timedelta(days=1)
        return start, end, ref.strftime("%B %Y")

    if budget.scope == "custom":
        label = "Custom Period"
        if budget.start_date and budget.end_date:
            label = f"{format_date(budget.start_date)} to {format_date(budget.end_date)}"
        return budget.start_date, budget.end_date, label

    if budget.scope == "tracker" and budget.tracker:
        return None, None, f"Tracker: {budget.tracker.name}"

    return None, None, "Overall"


def evaluate_budget(user_id: int, budget: Budget, ref_date: date | None = None) -> dict:
    """Calculate exact spent, remaining, utilization %, and threshold alert level."""
    ref = ref_date or today_ist()
    start_d, end_d, period_label = _budget_period_bounds(budget, ref)

    q = db.session.query(func.coalesce(func.sum(Transaction.amount_paise), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.tx_type == "expense",
    )
    if start_d is not None:
        q = q.filter(Transaction.tx_date >= start_d)
    if end_d is not None:
        q = q.filter(Transaction.tx_date <= end_d)
    if budget.scope == "category" and budget.category_id is not None:
        q = q.filter(Transaction.category_id == budget.category_id)
    if budget.scope == "tracker" and budget.tracker_id is not None:
        q = q.filter(Transaction.tracker_id == budget.tracker_id)

    spent_paise = int(q.scalar() or 0)
    limit_paise = int(budget.amount_paise)
    remaining_paise = limit_paise - spent_paise
    pct = round((spent_paise / limit_paise) * 100.0, 1) if limit_paise > 0 else 0.0

    if pct > 100.0:
        alert_level = "exceeded"
        alert_text = f"Exceeded by {format_inr(abs(remaining_paise))}"
    elif pct >= 100.0:
        alert_level = "reached_100"
        alert_text = "100% of budget reached"
    elif pct >= 90.0:
        alert_level = "warning_90"
        alert_text = f"90%+ utilized ({pct}%)"
    elif pct >= 75.0:
        alert_level = "warning_75"
        alert_text = f"75%+ utilized ({pct}%)"
    else:
        alert_level = "ok"
        alert_text = "On track"

    return {
        "budget": budget,
        "period_label": period_label,
        "spent_paise": spent_paise,
        "spent_inr": format_inr(spent_paise),
        "limit_paise": limit_paise,
        "limit_inr": format_inr(limit_paise),
        "remaining_paise": remaining_paise,
        "remaining_inr": format_inr(remaining_paise),
        "utilization_pct": pct,
        "alert_level": alert_level,
        "alert_text": alert_text,
    }


def get_all_budget_statuses(
    user_id: int, include_inactive: bool = False, ref_date: date | None = None
) -> tuple[list[dict], list[dict]]:
    """Return (all_budget_evaluations, active_alert_notifications)."""
    q = Budget.query.filter_by(user_id=user_id)
    if not include_inactive:
        q = q.filter(Budget.is_active.is_(True))
    budgets = q.order_by(Budget.is_active.desc(), Budget.created_at.desc()).all()

    evals = [evaluate_budget(user_id, b, ref_date=ref_date) for b in budgets]
    alerts = [
        e
        for e in evals
        if e["budget"].is_active
        and e["alert_level"] in ("warning_75", "warning_90", "reached_100", "exceeded")
    ]
    return evals, alerts
