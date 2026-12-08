"""Authenticated JSON API for Mobile App login and two-way Render PostgreSQL sync."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from flask import Blueprint, current_app, jsonify, make_response, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.extensions import csrf, db
from app.models import Budget, Category, PaymentMethod, Tracker, Transaction, User
from app.services.seed_service import ensure_user_defaults
from app.utils.dates import parse_date

mobile_api_bp = Blueprint("mobile_api", __name__, url_prefix="/api/mobile")
csrf.exempt(mobile_api_bp)


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="pfm-mobile-sync")


def _issue_token(user: User) -> str:
    return _serializer().dumps({"uid": user.id, "uname": user.username})


def _authenticate_bearer() -> User | None:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth[7:].strip()
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=60 * 60 * 24 * 30)
        uid = int(data.get("uid", 0))
    except (BadSignature, SignatureExpired, TypeError, ValueError):
        return None
    user = db.session.get(User, uid)
    if user and user.is_active:
        return user
    return None


@mobile_api_bp.after_request
def add_mobile_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


@mobile_api_bp.route("/ping", methods=["GET", "OPTIONS"])
def mobile_ping():
    if request.method == "OPTIONS":
        return make_response("", 204)
    return jsonify({"status": "ok"})


@mobile_api_bp.route("/login", methods=["POST", "OPTIONS"])
def mobile_login():
    if request.method == "OPTIONS":
        return make_response("", 204)

    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    user = User.query.filter_by(username=username).first()
    if not user or not user.is_active or not user.check_password(password):
        return jsonify({"error": "Invalid username or password."}), 401

    ensure_user_defaults(user)
    return jsonify(
        {
            "token": _issue_token(user),
            "user": {
                "username": user.username,
                "full_name": user.full_name,
            },
        }
    )


@mobile_api_bp.route("/sync", methods=["POST", "OPTIONS"])
def mobile_sync():
    if request.method == "OPTIONS":
        return make_response("", 204)

    user = _authenticate_bearer()
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    ensure_user_defaults(user)
    payload = request.get_json(silent=True) or {}

    # 1. Merge custom categories
    cat_by_key = {
        (c.name.strip().lower(), c.category_type): c
        for c in Category.query.filter_by(user_id=user.id).all()
    }
    mobile_cat_map: dict[int, int] = {}
    for mc in payload.get("categories") or []:
        name = (mc.get("name") or "").strip()
        ctype = (mc.get("categoryType") or "expense").lower()
        if not name or ctype not in ("income", "expense"):
            continue
        key = (name.lower(), ctype)
        cat = cat_by_key.get(key)
        if not cat:
            cat = Category(
                user_id=user.id,
                name=name[:80],
                category_type=ctype,
                color=(mc.get("color") or "#10b981")[:7],
                is_default=False,
                is_trip_category=bool(mc.get("isTrip", False)),
            )
            db.session.add(cat)
            db.session.flush()
            cat_by_key[key] = cat
        if mc.get("id") is not None:
            mobile_cat_map[int(mc["id"])] = cat.id

    # Payment methods lookup
    pms = PaymentMethod.query.filter_by(user_id=user.id).all()
    pm_by_code = {p.code: p for p in pms}
    pm_by_name = {p.name.strip().lower(): p for p in pms}
    default_pm = pm_by_code.get("other") or pms[0]

    # 2. Merge trackers
    trk_by_key = {
        (t.name.strip().lower(), t.tracker_type): t
        for t in Tracker.query.filter_by(user_id=user.id).all()
    }
    mobile_trk_map: dict[int, int] = {}
    for mt in payload.get("trackers") or []:
        tname = (mt.get("name") or "").strip()
        ttype = (mt.get("trackerType") or "custom").lower()
        if ttype not in ("trip", "event", "shopping", "project", "monthly", "custom"):
            ttype = "custom"
        if not tname:
            continue
        key = (tname.lower(), ttype)
        trk = trk_by_key.get(key)
        if not trk:
            trk = Tracker(
                user_id=user.id,
                name=tname[:120],
                tracker_type=ttype,
                destination=(mt.get("destination") or "").strip()[:160] or None,
                start_date=parse_date(mt.get("startDate")),
                end_date=parse_date(mt.get("endDate")),
                planned_budget_paise=max(0, int(mt.get("plannedBudgetPaise") or 0)),
                status=(mt.get("status") or "active")[:20],
                color=(mt.get("color") or "#059669")[:7],
                description=(mt.get("description") or "").strip(),
                is_demo=False,
            )
            db.session.add(trk)
            db.session.flush()
            trk_by_key[key] = trk
        if mt.get("id") is not None:
            mobile_trk_map[int(mt["id"])] = trk.id

    # 3. Merge transactions by unique transaction_code (no duplicates!)
    existing_tx_by_code = {
        tx.transaction_code: tx
        for tx in Transaction.query.filter_by(user_id=user.id).all()
    }
    pushed_count = 0
    for mtx in payload.get("transactions") or []:
        if mtx.get("isDemo"):
            continue
        code = (mtx.get("code") or "").strip() or f"TXN-MOB-{uuid.uuid4().hex[:10].upper()}"
        if code in existing_tx_by_code:
            continue

        tx_type = (mtx.get("txType") or "expense").lower()
        if tx_type not in ("income", "expense"):
            tx_type = "expense"
        amt = int(mtx.get("amountPaise") or 0)
        if amt <= 0:
            continue
        tx_d = parse_date(mtx.get("txDate"))
        if not tx_d:
            continue

        # Resolve category
        cat_name = (mtx.get("categoryName") or "").strip().lower()
        server_cat_id = mobile_cat_map.get(int(mtx["categoryId"])) if mtx.get("categoryId") is not None else None
        if not server_cat_id and cat_name:
            found_cat = cat_by_key.get((cat_name, tx_type))
            if found_cat:
                server_cat_id = found_cat.id
        if not server_cat_id:
            fallback_cat = cat_by_key.get(("other", tx_type)) or next(iter(cat_by_key.values()))
            server_cat_id = fallback_cat.id

        # Resolve payment method
        pm_code = (mtx.get("paymentMethodCode") or "").strip().lower()
        pm_name = (mtx.get("paymentMethodName") or "").strip().lower()
        pm = pm_by_code.get(pm_code) or pm_by_name.get(pm_name) or default_pm

        # Resolve tracker
        server_trk_id = None
        if mtx.get("trackerId") is not None:
            server_trk_id = mobile_trk_map.get(int(mtx["trackerId"]))

        tx = Transaction(
            transaction_code=code[:32],
            user_id=user.id,
            tx_date=tx_d,
            tx_type=tx_type,
            amount_paise=amt,
            category_id=server_cat_id,
            subcategory=(mtx.get("subcategory") or "")[:80],
            description=(mtx.get("description") or "Mobile transaction")[:255],
            payment_method_id=pm.id,
            merchant=(mtx.get("merchant") or "")[:120],
            notes=mtx.get("notes") or "",
            tracker_id=server_trk_id,
            is_demo=False,
        )
        db.session.add(tx)
        existing_tx_by_code[code] = tx
        pushed_count += 1

    # 4. Merge budgets
    existing_budgets = {
        (b.name.strip().lower(), b.scope): b
        for b in Budget.query.filter_by(user_id=user.id).all()
    }
    for mb in payload.get("budgets") or []:
        if mb.get("isDemo"):
            continue
        bname = (mb.get("name") or "").strip()
        scope = (mb.get("scope") or "monthly").lower()
        amt = int(mb.get("amountPaise") or 0)
        if not bname or amt <= 0 or scope not in ("monthly", "category", "tracker", "custom"):
            continue
        if (bname.lower(), scope) in existing_budgets:
            continue
        cat_id = mobile_cat_map.get(int(mb["categoryId"])) if mb.get("categoryId") is not None else None
        trk_id = mobile_trk_map.get(int(mb["trackerId"])) if mb.get("trackerId") is not None else None
        db.session.add(
            Budget(
                user_id=user.id,
                name=bname[:120],
                scope=scope,
                amount_paise=amt,
                category_id=cat_id,
                tracker_id=trk_id,
                is_active=True,
                is_demo=False,
            )
        )

    db.session.commit()

    # Return authoritative Render database snapshot
    all_cats = Category.query.filter_by(user_id=user.id, is_archived=False).all()
    all_pms = PaymentMethod.query.filter_by(user_id=user.id, is_active=True).all()
    all_trks = Tracker.query.filter_by(user_id=user.id).all()
    all_txs = (
        Transaction.query.filter_by(user_id=user.id)
        .order_by(Transaction.tx_date.desc(), Transaction.id.desc())
        .all()
    )
    all_buds = Budget.query.filter_by(user_id=user.id, is_active=True).all()

    return jsonify(
        {
            "synced_at": datetime.now(timezone.utc).isoformat(),
            "pushed_transactions": pushed_count,
            "categories": [
                {
                    "serverId": c.id,
                    "name": c.name,
                    "categoryType": c.category_type,
                    "color": c.color,
                    "isTrip": c.is_trip_category,
                }
                for c in all_cats
            ],
            "payment_methods": [
                {"serverId": p.id, "name": p.name, "code": p.code}
                for p in all_pms
            ],
            "trackers": [
                {
                    "serverId": t.id,
                    "name": t.name,
                    "trackerType": t.tracker_type,
                    "destination": t.destination or "",
                    "startDate": t.start_date.isoformat() if t.start_date else None,
                    "endDate": t.end_date.isoformat() if t.end_date else None,
                    "plannedBudgetPaise": int(t.planned_budget_paise or 0),
                    "status": t.status,
                    "color": t.color,
                    "description": t.description,
                }
                for t in all_trks
            ],
            "transactions": [
                {
                    "code": tx.transaction_code,
                    "txDate": tx.tx_date.isoformat(),
                    "txType": tx.tx_type,
                    "amountPaise": int(tx.amount_paise),
                    "categoryName": tx.category.name if tx.category else "Other",
                    "subcategory": tx.subcategory,
                    "description": tx.description,
                    "paymentMethodCode": tx.payment_method.code if tx.payment_method else "other",
                    "merchant": tx.merchant,
                    "notes": tx.notes,
                    "trackerServerId": tx.tracker_id,
                    "isDemo": tx.is_demo,
                }
                for tx in all_txs
            ],
            "budgets": [
                {
                    "name": b.name,
                    "scope": b.scope,
                    "amountPaise": int(b.amount_paise),
                    "categoryName": b.category.name if b.category else None,
                    "trackerServerId": b.tracker_id,
                    "isDemo": b.is_demo,
                }
                for b in all_buds
            ],
        }
    )
