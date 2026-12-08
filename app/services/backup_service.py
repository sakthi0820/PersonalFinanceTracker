"""Backup & Restore service (JSON/ZIP export and safe isolated restore)."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
import zipfile

from flask import current_app

from app.extensions import db
from app.models import (
    Attachment,
    Budget,
    Category,
    PaymentMethod,
    Tracker,
    Transaction,
    User,
    UserSettings,
)
from app.services.seed_service import ensure_user_defaults
from app.utils.dates import parse_date


def create_user_backup_zip(user: User) -> bytes:
    """Create a downloadable ZIP containing user financial JSON + receipt attachments."""
    payload = {
        "schema_version": 1,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "username": user.username,
        "full_name": user.full_name,
        "settings": {
            "currency_code": user.settings.currency_code if user.settings else "INR",
            "currency_symbol": user.settings.currency_symbol if user.settings else "₹",
            "date_format": user.settings.date_format if user.settings else "%d-%m-%Y",
            "timezone": user.settings.timezone if user.settings else "Asia/Kolkata",
            "theme": user.settings.theme if user.settings else "dark",
            "monthly_savings_goal_paise": user.settings.monthly_savings_goal_paise
            if user.settings
            else 0,
        },
        "categories": [
            {
                "id": c.id,
                "name": c.name,
                "category_type": c.category_type,
                "color": c.color,
                "icon": c.icon,
                "is_default": c.is_default,
                "is_trip_category": c.is_trip_category,
            }
            for c in Category.query.filter_by(user_id=user.id).all()
        ],
        "payment_methods": [
            {
                "id": pm.id,
                "name": pm.name,
                "code": pm.code,
                "icon": pm.icon,
            }
            for pm in PaymentMethod.query.filter_by(user_id=user.id).all()
        ],
        "trackers": [
            {
                "id": t.id,
                "name": t.name,
                "tracker_type": t.tracker_type,
                "description": t.description,
                "destination": t.destination,
                "start_date": t.start_date.isoformat() if t.start_date else None,
                "end_date": t.end_date.isoformat() if t.end_date else None,
                "planned_budget_paise": t.planned_budget_paise,
                "status": t.status,
                "color": t.color,
                "icon": t.icon,
                "notes": t.notes,
                "is_demo": t.is_demo,
            }
            for t in Tracker.query.filter_by(user_id=user.id).all()
        ],
        "transactions": [
            {
                "transaction_code": tx.transaction_code,
                "tx_date": tx.tx_date.isoformat(),
                "tx_type": tx.tx_type,
                "amount_paise": tx.amount_paise,
                "category_name": tx.category.name if tx.category else "Other",
                "subcategory": tx.subcategory,
                "description": tx.description,
                "payment_method_code": tx.payment_method.code if tx.payment_method else "other",
                "merchant": tx.merchant,
                "notes": tx.notes,
                "tracker_old_id": tx.tracker_id,
                "is_demo": tx.is_demo,
            }
            for tx in Transaction.query.filter_by(user_id=user.id).order_by(Transaction.id.asc()).all()
        ],
        "budgets": [
            {
                "name": b.name,
                "scope": b.scope,
                "amount_paise": b.amount_paise,
                "category_name": b.category.name if b.category else None,
                "category_type": b.category.category_type if b.category else None,
                "tracker_old_id": b.tracker_id,
                "period_year": b.period_year,
                "period_month": b.period_month,
                "start_date": b.start_date.isoformat() if b.start_date else None,
                "end_date": b.end_date.isoformat() if b.end_date else None,
                "is_active": b.is_active,
                "is_demo": b.is_demo,
            }
            for b in Budget.query.filter_by(user_id=user.id).all()
        ],
    }

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("finance_backup.json", json.dumps(payload, indent=2))
        upload_root = Path(current_app.config["UPLOAD_FOLDER"]) / f"user_{user.id}"
        for att in Attachment.query.filter_by(user_id=user.id).all():
            fpath = upload_root / att.stored_filename
            if fpath.exists():
                zf.write(fpath, arcname=f"receipts/{att.stored_filename}")

    return buf.getvalue()


def restore_user_backup_bytes(user: User, raw_bytes: bytes) -> dict[str, int]:
    """Safely import records from a backup JSON or ZIP into the user's account.

    Avoids duplicate transaction_code imports so existing records are preserved.
    """
    ensure_user_defaults(user)

    if raw_bytes[:2] == b"PK":
        with zipfile.ZipFile(BytesIO(raw_bytes), "r") as zf:
            if "finance_backup.json" not in zf.namelist():
                raise ValueError("Invalid backup ZIP: finance_backup.json missing.")
            data = json.loads(zf.read("finance_backup.json").decode("utf-8"))
    else:
        data = json.loads(raw_bytes.decode("utf-8"))

    if not isinstance(data, dict) or "transactions" not in data:
        raise ValueError("Invalid backup format.")

    # Ensure custom categories exist
    cat_map = {
        (c.name.lower(), c.category_type): c
        for c in Category.query.filter_by(user_id=user.id).all()
    }
    cats_added = 0
    for c_data in data.get("categories", []):
        key = (c_data["name"].strip().lower(), c_data["category_type"])
        if key not in cat_map:
            c = Category(
                user_id=user.id,
                name=c_data["name"].strip(),
                category_type=c_data["category_type"],
                color=c_data.get("color", "#6366f1"),
                icon=c_data.get("icon", "tag"),
                is_default=False,
                is_trip_category=bool(c_data.get("is_trip_category", False)),
            )
            db.session.add(c)
            db.session.flush()
            cat_map[key] = c
            cats_added += 1

    pm_map = {pm.code: pm for pm in PaymentMethod.query.filter_by(user_id=user.id).all()}

    # Restore trackers and map old IDs -> new IDs
    tracker_id_map: dict[int, int] = {}
    existing_trackers = {
        (t.name.lower(), t.tracker_type): t
        for t in Tracker.query.filter_by(user_id=user.id).all()
    }
    trackers_added = 0
    for t_data in data.get("trackers", []):
        key = (t_data["name"].strip().lower(), t_data["tracker_type"])
        if key in existing_trackers:
            tracker_id_map[t_data["id"]] = existing_trackers[key].id
        else:
            trk = Tracker(
                user_id=user.id,
                name=t_data["name"].strip(),
                tracker_type=t_data.get("tracker_type", "custom"),
                description=t_data.get("description", ""),
                destination=t_data.get("destination"),
                start_date=parse_date(t_data.get("start_date")),
                end_date=parse_date(t_data.get("end_date")),
                planned_budget_paise=int(t_data.get("planned_budget_paise", 0)),
                status=t_data.get("status", "active"),
                color=t_data.get("color", "#6366f1"),
                icon=t_data.get("icon", "layers"),
                notes=t_data.get("notes", ""),
                is_demo=bool(t_data.get("is_demo", False)),
            )
            db.session.add(trk)
            db.session.flush()
            tracker_id_map[t_data["id"]] = trk.id
            trackers_added += 1

    existing_codes = {
        r[0]
        for r in db.session.query(Transaction.transaction_code).all()
    }
    tx_added = 0
    for tx_data in data.get("transactions", []):
        code = tx_data.get("transaction_code") or f"TXN-RESTORE-{uuid.uuid4().hex[:8].upper()}"
        if code in existing_codes:
            continue
        tx_t = tx_data.get("tx_type", "expense")
        cat_name = tx_data.get("category_name", "Other")
        cat = cat_map.get((cat_name.lower(), tx_t)) or cat_map[("other", tx_t)]
        pm_code = tx_data.get("payment_method_code", "other")
        pm = pm_map.get(pm_code) or pm_map["other"]
        old_tid = tx_data.get("tracker_old_id")
        new_tid = tracker_id_map.get(old_tid) if old_tid else None

        tx = Transaction(
            transaction_code=code,
            user_id=user.id,
            tx_date=parse_date(tx_data["tx_date"]) or date.today(),
            tx_type=tx_t,
            amount_paise=int(tx_data["amount_paise"]),
            category_id=cat.id,
            subcategory=tx_data.get("subcategory", ""),
            description=tx_data.get("description", "Restored transaction"),
            payment_method_id=pm.id,
            merchant=tx_data.get("merchant", ""),
            notes=tx_data.get("notes", ""),
            tracker_id=new_tid,
            is_demo=bool(tx_data.get("is_demo", False)),
        )
        db.session.add(tx)
        existing_codes.add(code)
        tx_added += 1

    db.session.commit()
    return {
        "categories_added": cats_added,
        "trackers_added": trackers_added,
        "transactions_added": tx_added,
    }
