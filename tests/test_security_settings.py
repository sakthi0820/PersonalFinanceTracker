"""Security (CSRF), Settings, Backup/Restore, and Demo Data Separation tests."""

from io import BytesIO

from app.models import Category, PaymentMethod, Transaction
from app.utils.dates import today_ist
from tests.conftest import extract_csrf


def test_csrf_protection_enforced(auth_client):
    # POST without CSRF token must return 400
    res = auth_client.post(
        "/trackers/create",
        data={"name": "No CSRF", "tracker_type": "custom"},
    )
    assert res.status_code == 400


def test_demo_data_clear_preserves_real_transactions(auth_client, user_obj):
    page = auth_client.get("/settings/")
    token = extract_csrf(page.data)

    # Add 1 REAL transaction
    food_cat = Category.query.filter_by(user_id=user_obj.id, name="Food", category_type="expense").first()
    upi_pm = PaymentMethod.query.filter_by(user_id=user_obj.id, code="upi").first()
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": today_ist().isoformat(),
            "amount": "250.00",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Real Coffee Purchase",
        },
    )
    assert Transaction.query.filter_by(user_id=user_obj.id, is_demo=False).count() == 1

    # Load demo data
    auth_client.post("/settings/demo/seed", data={"csrf_token": token}, follow_redirects=True)
    assert Transaction.query.filter_by(user_id=user_obj.id, is_demo=True).count() > 0

    # Clear demo data -> Real transaction MUST survive!
    auth_client.post("/settings/demo/clear", data={"csrf_token": token}, follow_redirects=True)
    assert Transaction.query.filter_by(user_id=user_obj.id, is_demo=True).count() == 0
    real_tx = Transaction.query.filter_by(user_id=user_obj.id, is_demo=False).first()
    assert real_tx is not None
    assert real_tx.description == "Real Coffee Purchase"


def test_backup_zip_and_restore(auth_client, user_obj):
    page = auth_client.get("/settings/")
    token = extract_csrf(page.data)

    food_cat = Category.query.filter_by(user_id=user_obj.id, name="Food", category_type="expense").first()
    upi_pm = PaymentMethod.query.filter_by(user_id=user_obj.id, code="upi").first()
    auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": today_ist().isoformat(),
            "amount": "777.00",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Backup Test Tx",
        },
    )

    # Download ZIP backup
    bak = auth_client.get("/settings/backup/download")
    assert bak.status_code == 200
    assert bak.data[:2] == b"PK"

    # Delete transaction, then restore from backup ZIP
    tx = Transaction.query.filter_by(user_id=user_obj.id, description="Backup Test Tx").first()
    auth_client.post(f"/transactions/{tx.id}/delete", data={"csrf_token": token})
    assert Transaction.query.filter_by(user_id=user_obj.id, description="Backup Test Tx").count() == 0

    rst = auth_client.post(
        "/settings/backup/restore",
        data={
            "csrf_token": token,
            "backup_file": (BytesIO(bak.data), "backup.zip"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Backup restored" in rst.data
    restored = Transaction.query.filter_by(user_id=user_obj.id, description="Backup Test Tx").first()
    assert restored is not None
    assert restored.amount_paise == 77700
