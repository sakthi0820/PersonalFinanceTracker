"""Automated tests for Mobile Sync API (/api/mobile/login & /api/mobile/sync)."""

from app.models import Budget, Category, Tracker, Transaction


def test_mobile_login_and_two_way_sync(app, client, user_obj):
    ping = client.get("/api/mobile/ping")
    assert ping.status_code == 200
    assert ping.get_json()["status"] == "ok"

    # Invalid login rejected
    bad = client.post(
        "/api/mobile/login",
        json={"username": "testuser", "password": "WrongPassword1"},
    )
    assert bad.status_code == 401

    # Valid login issues token
    good = client.post(
        "/api/mobile/login",
        json={"username": "testuser", "password": "StrongPass123!"},
    )
    assert good.status_code == 200
    token = good.get_json()["token"]
    assert token

    # Sync without token rejected
    unauth = client.post("/api/mobile/sync", json={})
    assert unauth.status_code == 401

    # Push mobile offline records & verify idempotent sync
    sync_payload = {
        "trackers": [
            {
                "id": 10,
                "name": "Kerala Trip",
                "trackerType": "trip",
                "destination": "Munnar",
                "plannedBudgetPaise": 25000_00,
                "status": "active",
            }
        ],
        "transactions": [
            {
                "code": "TXN-20261209-MOB001",
                "txDate": "2026-12-09",
                "txType": "expense",
                "amountPaise": 4500_00,
                "categoryName": "Accommodation",
                "description": "Tea Estate Resort",
                "paymentMethodCode": "upi",
                "merchant": "Munnar Stay",
                "trackerId": 10,
            }
        ],
        "budgets": [
            {"name": "Monthly Mobile Cap", "scope": "monthly", "amountPaise": 50000_00}
        ],
    }

    res1 = client.post(
        "/api/mobile/sync",
        json=sync_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 200
    d1 = res1.get_json()
    assert d1["pushed_transactions"] == 1
    assert any(t["name"] == "Kerala Trip" for t in d1["trackers"])
    assert any(tx["code"] == "TXN-20261209-MOB001" for tx in d1["transactions"])

    # Second sync with same transaction code must NOT duplicate
    res2 = client.post(
        "/api/mobile/sync",
        json=sync_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 200
    assert res2.get_json()["pushed_transactions"] == 0
    assert Transaction.query.filter_by(user_id=user_obj.id, transaction_code="TXN-20261209-MOB001").count() == 1
    assert Tracker.query.filter_by(user_id=user_obj.id, name="Kerala Trip").count() == 1
    assert Budget.query.filter_by(user_id=user_obj.id, name="Monthly Mobile Cap").count() == 1
