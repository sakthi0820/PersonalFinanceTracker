"""Core financial calculation service using exact integer-paise aggregation."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
import uuid

from sqlalchemy import func

from app.extensions import db
from app.models import Budget, Category, PaymentMethod, Tracker, Transaction
from app.utils.dates import format_date, today_ist
from app.utils.money import format_inr, paise_to_float_display


def generate_transaction_code(tx_date: date) -> str:
    """Generate a unique human-readable transaction ID (e.g., TXN-20261209-A1B2C3)."""
    return f"TXN-{tx_date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def find_potential_duplicates(
    user_id: int,
    tx_date: date,
    tx_type: str,
    amount_paise: int,
    category_id: int,
    description: str = "",
    exclude_tx_id: int | None = None,
) -> list[Transaction]:
    """Detect existing transactions on the same day with identical type, amount, and category or description."""
    q = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.tx_date == tx_date,
        Transaction.tx_type == tx_type,
        Transaction.amount_paise == amount_paise,
    )
    if exclude_tx_id is not None:
        q = q.filter(Transaction.id != exclude_tx_id)

    candidates = q.all()
    norm_desc = description.strip().lower()
    matches = []
    for tx in candidates:
        if tx.category_id == category_id or (
            norm_desc and tx.description.strip().lower() == norm_desc
        ):
            matches.append(tx)
    return matches


def compute_totals(
    user_id: int,
    start_date: date | None = None,
    end_date: date | None = None,
    tracker_id: int | None = None,
) -> dict[str, int | float]:
    """Compute exact total income, total expenses, net balance, and savings rate in paise.

    Every transaction is counted at most once because tracker assignment is a
    single nullable foreign key on `transactions`.
    """
    q = db.session.query(
        Transaction.tx_type,
        func.coalesce(func.sum(Transaction.amount_paise), 0),
        func.count(Transaction.id),
    ).filter(Transaction.user_id == user_id)

    if start_date is not None:
        q = q.filter(Transaction.tx_date >= start_date)
    if end_date is not None:
        q = q.filter(Transaction.tx_date <= end_date)
    if tracker_id is not None:
        q = q.filter(Transaction.tracker_id == tracker_id)

    rows = q.group_by(Transaction.tx_type).all()
    income_paise = 0
    expense_paise = 0
    income_count = 0
    expense_count = 0

    for tx_type, total, cnt in rows:
        if tx_type == "income":
            income_paise = int(total or 0)
            income_count = int(cnt or 0)
        elif tx_type == "expense":
            expense_paise = int(total or 0)
            expense_count = int(cnt or 0)

    net_paise = income_paise - expense_paise
    savings_pct = (
        round((net_paise / income_paise) * 100.0, 1) if income_paise > 0 else 0.0
    )

    return {
        "income_paise": income_paise,
        "expense_paise": expense_paise,
        "net_paise": net_paise,
        "savings_pct": savings_pct,
        "income_count": income_count,
        "expense_count": expense_count,
        "total_count": income_count + expense_count,
    }


def get_top_categories(
    user_id: int,
    tx_type: str = "expense",
    start_date: date | None = None,
    end_date: date | None = None,
    tracker_id: int | None = None,
    limit: int = 8,
) -> list[dict]:
    """Aggregate spending or income by category from real DB records."""
    q = (
        db.session.query(
            Category.id,
            Category.name,
            Category.color,
            Category.icon,
            func.coalesce(func.sum(Transaction.amount_paise), 0).label("total_paise"),
            func.count(Transaction.id).label("tx_count"),
        )
        .join(Transaction, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == user_id, Transaction.tx_type == tx_type)
    )
    if start_date is not None:
        q = q.filter(Transaction.tx_date >= start_date)
    if end_date is not None:
        q = q.filter(Transaction.tx_date <= end_date)
    if tracker_id is not None:
        q = q.filter(Transaction.tracker_id == tracker_id)

    rows = (
        q.group_by(Category.id, Category.name, Category.color, Category.icon)
        .order_by(func.sum(Transaction.amount_paise).desc())
        .limit(limit)
        .all()
    )

    grand_total = sum(int(r.total_paise) for r in rows) or 0
    return [
        {
            "id": r.id,
            "name": r.name,
            "color": r.color,
            "icon": r.icon,
            "total_paise": int(r.total_paise),
            "total_inr": format_inr(int(r.total_paise)),
            "total_float": paise_to_float_display(int(r.total_paise)),
            "tx_count": int(r.tx_count),
            "share_pct": round((int(r.total_paise) / grand_total) * 100.0, 1)
            if grand_total > 0
            else 0.0,
        }
        for r in rows
    ]


def get_monthly_trends(user_id: int, months: int = 6, ref_date: date | None = None) -> list[dict]:
    """Compute monthly income vs expense totals for the last N months in Asia/Kolkata."""
    ref = ref_date or today_ist()
    # Build ordered list of (year, month)
    periods: list[tuple[int, int]] = []
    y, m = ref.year, ref.month
    for _ in range(months):
        periods.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    periods.reverse()

    first_y, first_m = periods[0]
    start_bound = date(first_y, first_m, 1)

    txs = (
        Transaction.query.filter(
            Transaction.user_id == user_id,
            Transaction.tx_date >= start_bound,
        )
        .with_entities(Transaction.tx_date, Transaction.tx_type, Transaction.amount_paise)
        .all()
    )

    agg: dict[tuple[int, int, str], int] = defaultdict(int)
    for tx_d, tx_t, amt in txs:
        agg[(tx_d.year, tx_d.month, tx_t)] += int(amt)

    results = []
    for py, pm in periods:
        inc = agg[(py, pm, "income")]
        exp = agg[(py, pm, "expense")]
        label = date(py, pm, 1).strftime("%b %Y")
        results.append(
            {
                "year": py,
                "month": pm,
                "label": label,
                "income_paise": inc,
                "expense_paise": exp,
                "savings_paise": inc - exp,
                "income_float": paise_to_float_display(inc),
                "expense_float": paise_to_float_display(exp),
            }
        )
    return results


def get_dashboard_data(
    user_id: int,
    start_date: date | None,
    end_date: date | None,
) -> dict:
    """Assemble all real DB metrics for the main application dashboard."""
    ref = today_ist()
    month_start = ref.replace(day=1)
    if ref.month == 12:
        month_end = ref.replace(day=31)
    else:
        month_end = ref.replace(month=ref.month + 1, day=1) - timedelta(days=1)

    period_totals = compute_totals(user_id, start_date, end_date)
    all_time_totals = compute_totals(user_id)
    this_month_totals = compute_totals(user_id, month_start, month_end)

    # Monthly overall budget utilization
    monthly_budgets = Budget.query.filter_by(
        user_id=user_id, scope="monthly", is_active=True
    ).all()
    # Prefer matching current year/month, else any active monthly budget
    active_monthly = [
        b
        for b in monthly_budgets
        if (b.period_year is None or b.period_year == ref.year)
        and (b.period_month is None or b.period_month == ref.month)
    ]
    monthly_budget_paise = sum(b.amount_paise for b in active_monthly)
    monthly_spent_paise = int(this_month_totals["expense_paise"])
    budget_utilization_pct = (
        round((monthly_spent_paise / monthly_budget_paise) * 100.0, 1)
        if monthly_budget_paise > 0
        else 0.0
    )

    # Top categories for the selected filter
    top_categories = get_top_categories(
        user_id, tx_type="expense", start_date=start_date, end_date=end_date, limit=6
    )

    # Recent transactions (within selected filter if any, else latest)
    recent_q = Transaction.query.filter_by(user_id=user_id)
    if start_date is not None:
        recent_q = recent_q.filter(Transaction.tx_date >= start_date)
    if end_date is not None:
        recent_q = recent_q.filter(Transaction.tx_date <= end_date)
    recent_transactions = (
        recent_q.order_by(Transaction.tx_date.desc(), Transaction.id.desc())
        .limit(8)
        .all()
    )

    # Active tracker summaries (always reflect real assigned transactions)
    trackers = (
        Tracker.query.filter(
            Tracker.user_id == user_id, Tracker.status != "archived"
        )
        .order_by(Tracker.created_at.desc())
        .limit(6)
        .all()
    )
    tracker_summaries = []
    for trk in trackers:
        trk_totals = compute_totals(user_id, tracker_id=trk.id)
        spent = int(trk_totals["expense_paise"])
        budget = int(trk.planned_budget_paise)
        util = round((spent / budget) * 100.0, 1) if budget > 0 else 0.0
        tracker_summaries.append(
            {
                "id": trk.id,
                "name": trk.name,
                "tracker_type": trk.tracker_type,
                "status": trk.status,
                "color": trk.color,
                "icon": trk.icon,
                "destination": trk.destination,
                "start_date_str": format_date(trk.start_date),
                "end_date_str": format_date(trk.end_date),
                "spent_paise": spent,
                "spent_inr": format_inr(spent),
                "budget_paise": budget,
                "budget_inr": format_inr(budget),
                "remaining_paise": max(0, budget - spent) if budget > 0 else 0,
                "remaining_inr": format_inr(budget - spent) if budget > 0 else "—",
                "utilization_pct": util,
                "tx_count": trk_totals["total_count"],
            }
        )

    monthly_trends = get_monthly_trends(user_id, months=6, ref_date=ref)

    return {
        "period": period_totals,
        "all_time": all_time_totals,
        "this_month": this_month_totals,
        "monthly_budget_paise": monthly_budget_paise,
        "monthly_budget_inr": format_inr(monthly_budget_paise),
        "monthly_spent_paise": monthly_spent_paise,
        "budget_utilization_pct": budget_utilization_pct,
        "top_categories": top_categories,
        "recent_transactions": recent_transactions,
        "tracker_summaries": tracker_summaries,
        "monthly_trends": monthly_trends,
    }
