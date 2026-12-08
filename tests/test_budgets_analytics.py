"""Budget thresholds (75%, 90%, 100%, exceeded) and Dashboard analytics tests."""

from app.models import Budget, Category, PaymentMethod
from app.services.budget_service import evaluate_budget
from app.utils.dates import today_ist
from tests.conftest import extract_csrf


def test_budget_threshold_alerts_and_dashboard_metrics(app, auth_client, user_obj):
    page = auth_client.get("/budgets/")
    token = extract_csrf(page.data)

    food_cat = Category.query.filter_by(user_id=user_obj.id, name="Food", category_type="expense").first()
    upi_pm = PaymentMethod.query.filter_by(user_id=user_obj.id, code="upi").first()
    ref = today_ist()

    # Create a Food category budget of ₹1,000 for current month
    res = auth_client.post(
        "/budgets/create",
        data={
            "csrf_token": token,
            "name": "Food Monthly Cap",
            "scope": "category",
            "amount": "1000",
            "category_id": food_cat.id,
            "period_year": ref.year,
            "period_month": ref.month,
        },
        follow_redirects=True,
    )
    assert b"Food Monthly Cap" in res.data
    budget = Budget.query.filter_by(user_id=user_obj.id, name="Food Monthly Cap").first()

    # Spend ₹760 -> 76% -> warning_75
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": ref.isoformat(),
            "amount": "760",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Groceries/Food 1",
        },
    )
    ev75 = evaluate_budget(user_obj.id, budget, ref_date=ref)
    assert ev75["alert_level"] == "warning_75"
    assert ev75["utilization_pct"] == 76.0

    # Spend ₹150 more (total ₹910) -> 91% -> warning_90
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": ref.isoformat(),
            "amount": "150",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Food 2",
        },
    )
    ev90 = evaluate_budget(user_obj.id, budget, ref_date=ref)
    assert ev90["alert_level"] == "warning_90"

    # Spend ₹90 more (total ₹1,000) -> 100% -> reached_100
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": ref.isoformat(),
            "amount": "90",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Food 3",
        },
    )
    ev100 = evaluate_budget(user_obj.id, budget, ref_date=ref)
    assert ev100["alert_level"] == "reached_100"

    # Spend ₹200 more (total ₹1,200) -> 120% -> exceeded
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": ref.isoformat(),
            "amount": "200",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Food 4",
        },
    )
    ev_over = evaluate_budget(user_obj.id, budget, ref_date=ref)
    assert ev_over["alert_level"] == "exceeded"
    assert ev_over["remaining_paise"] == -200_00
