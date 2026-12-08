"""Transaction CRUD, duplicate detection, invalid input, and PDF/Image receipt upload tests."""

from io import BytesIO
from PIL import Image

from app.extensions import db
from app.models import Attachment, Category, PaymentMethod, Transaction
from tests.conftest import extract_csrf


def _make_png_bytes() -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (40, 40), color=(99, 102, 241))
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    return b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def test_transaction_crud_and_receipt_uploads(app, auth_client, user_obj):
    page = auth_client.get("/transactions/")
    token = extract_csrf(page.data)

    salary_cat = Category.query.filter_by(user_id=user_obj.id, name="Salary", category_type="income").first()
    food_cat = Category.query.filter_by(user_id=user_obj.id, name="Food", category_type="expense").first()
    upi_pm = PaymentMethod.query.filter_by(user_id=user_obj.id, code="upi").first()

    # 1. Create Income
    res_inc = auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "income",
            "tx_date": "2026-12-01",
            "amount": "50000.00",
            "category_id": salary_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "December Salary",
            "merchant": "TechCorp",
        },
        follow_redirects=True,
    )
    assert b"Income of" in res_inc.data

    # 2. Create Expense with PDF + PNG receipts
    res_exp = auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-05",
            "amount": "1250.50",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Team Lunch",
            "merchant": "MTR Restaurant",
            "receipts": [
                (BytesIO(_make_pdf_bytes()), "invoice.pdf"),
                (BytesIO(_make_png_bytes()), "photo.png"),
            ],
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"2 receipt attached" in res_exp.data

    exp_tx = Transaction.query.filter_by(user_id=user_obj.id, description="Team Lunch").first()
    assert exp_tx is not None
    assert exp_tx.amount_paise == 125050
    assert len(exp_tx.attachments) == 2

    # View attachment endpoint works
    att_pdf = [a for a in exp_tx.attachments if a.file_ext == "pdf"][0]
    view_res = auth_client.get(f"/transactions/attachments/{att_pdf.id}/view")
    assert view_res.status_code == 200
    assert view_res.data.startswith(b"%PDF-")

    # 3. Duplicate detection
    dup_res = auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-05",
            "amount": "1250.50",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Team Lunch",
        },
        follow_redirects=True,
    )
    assert b"Potential duplicate detected" in dup_res.data
    assert Transaction.query.filter_by(user_id=user_obj.id, description="Team Lunch").count() == 1

    # 4. Invalid negative amount rejected
    bad_amt = auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-05",
            "amount": "-100",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Invalid",
        },
        follow_redirects=True,
    )
    assert b"greater than zero" in bad_amt.data

    # 5. Update transaction
    upd_res = auth_client.post(
        f"/transactions/{exp_tx.id}/edit",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-05",
            "amount": "1500.00",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Team Lunch Updated",
        },
        follow_redirects=True,
    )
    assert b"Transaction updated successfully" in upd_res.data
    assert db.session.get(Transaction, exp_tx.id).amount_paise == 150000

    # 6. Delete transaction removes attachments cleanly
    del_res = auth_client.post(
        f"/transactions/{exp_tx.id}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert b"Transaction deleted" in del_res.data
    assert Attachment.query.filter_by(transaction_id=exp_tx.id).count() == 0


def test_reject_malicious_or_spoofed_receipt_upload(auth_client, user_obj):
    page = auth_client.get("/transactions/")
    token = extract_csrf(page.data)
    food_cat = Category.query.filter_by(user_id=user_obj.id, name="Food", category_type="expense").first()
    upi_pm = PaymentMethod.query.filter_by(user_id=user_obj.id, code="upi").first()

    # Disallowed extension
    bad_ext = auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-05",
            "amount": "100",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Exe attempt",
            "receipts": (BytesIO(b"MZ90"), "payload.exe"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Unsupported receipt file type" in bad_ext.data

    # Spoofed PDF header
    spoof = auth_client.post(
        "/transactions/add",
        data={
            "csrf_token": token,
            "tx_type": "expense",
            "tx_date": "2026-12-05",
            "amount": "100",
            "category_id": food_cat.id,
            "payment_method_id": upi_pm.id,
            "description": "Spoof PDF",
            "receipts": (BytesIO(b"NOT_A_REAL_PDF"), "fake.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"does not match .PDF format" in spoof.data
