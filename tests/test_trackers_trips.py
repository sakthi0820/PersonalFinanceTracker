"""Independent Trackers, Trip Expense Tracker, Anti-Double-Counting, and Cross-User Isolation tests."""

from datetime import date

from app.extensions import db
from app.models import Category, PaymentMethod, Tracker, Transaction, User
from app.services.finance_service import compute_totals
from app.services.seed_service import ensure_user_defaults
from app.services.tracker_service import get_tracker_analytics
from tests.conftest import extract_csrf


def test_independent_tracker_no_double_counting_and_safe_delete(app, auth_client, user_obj):
    page = auth_client.get("/trackers/")
    token = extract_csrf(page.data)

    # Create Trip Tracker
    res = auth_client.post(
        "/trackers/create",
        data={
            "csrf_token": token,
            "name": "Delhi Trip",
            "tracker_type": "trip",
            "destination": "New Delhi",
            "planned_budget": "20000",
            "start_date": "2026-12-01",
            "end_date": "2026-12-05",
            "description": "Winter trip",
        },
        follow_redirects=True,
    )
    assert b"Delhi Trip" in res.data
    trip = Tracker.query.filter_by(user_id=user_obj.id, name="Delhi Trip").first()
    assert trip is not None

    food_cat = Category.query.filter_by(user_id=user_obj.id, name="Food", category_type="expense").first()
    travel_cat = Category.query.filter_by(user_id=user_obj.id, name="Travel", category_type="expense").first()
    upi_pm = PaymentMethod.query.filter_by(user_id=user_obj.id, code="upi").first()

    # Log 1 unassigned expense (₹1,000) and 2 trip expenses (₹5,000 + ₹3,000 = ₹8,000)
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-02",
            "amount": "1000",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Home Dinner",
        },
    )
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-02",
            "amount": "5000",
            "category_id": travel_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Flight Ticket",
            "tracker_id": trip.id,
        },
    )
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-03",
            "amount": "3000",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Delhi Street Food",
            "tracker_id": trip.id,
        },
    )

    # Overall totals MUST count everything exactly once: 1000 + 5000 + 3000 = ₹9,000
    overall = compute_totals(user_obj.id)
    assert overall["expense_paise"] == 9000_00
    assert overall["total_count"] == 3

    # Trip analytics MUST include ONLY the trip's ₹8,000 (₹12,000 remaining of ₹20,000; 5 days -> ₹1,600/day)
    trip_stats = get_tracker_analytics(user_obj.id, trip)
    assert trip_stats["spent_paise"] == 8000_00
    assert trip_stats["remaining_paise"] == 12000_00
    assert trip_stats["planned_days"] == 5
    assert trip_stats["avg_per_day_paise"] == 1600_00

    # Safe deletion (unassign) deletes tracker but preserves all 3 transactions!
    del_res = auth_client.post(
        f"/trackers/{trip.id}/delete",
        data={"csrf_token": token, "action": "unassign"},
        follow_redirects=True,
    )
    assert b"preserved as unassigned" in del_res.data
    assert db.session.get(Tracker, trip.id) is None
    assert Transaction.query.filter_by(user_id=user_obj.id).count() == 3
    assert compute_totals(user_obj.id)["expense_paise"] == 9000_00


def test_cross_user_data_isolation(app, auth_client, user_obj):
    # Create a second user with private tracker & transaction
    other = User(username="otheruser", full_name="Other Person")
    other.set_password("OtherPass123!")
    db.session.add(other)
    db.session.commit()
    ensure_user_defaults(other)

    other_cat = Category.query.filter_by(user_id=other.id, name="Food", category_type="expense").first()
    other_pm = PaymentMethod.query.filter_by(user_id=other.id, code="cash").first()
    other_trk = Tracker(user_id=other.id, name="Secret Tracker", tracker_type="custom", planned_budget_paise=1000_00)
    db.session.add(other_trk)
    db.session.flush()
    other_tx = Transaction(
        transaction_code="TXN-SECRET-01",
        user_id=other.id,
        tx_date=date(2026, 12, 5),
        tx_type="expense",
        amount_paise=500_00,
        category_id=other_cat.id,
        description="Private Expense",
        payment_method_id=other_pm.id,
        tracker_id=other_trk.id,
    )
    db.session.add(other_tx)
    db.session.commit()

    # Logged-in testuser must receive 404 when trying to access otheruser's resources
    assert auth_client.get(f"/transactions/{other_tx.id}").status_code == 404
    assert auth_client.get(f"/trackers/{other_trk.id}").status_code == 404
