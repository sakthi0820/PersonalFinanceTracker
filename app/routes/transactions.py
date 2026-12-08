"""Transaction management routes including PDF/image receipt upload & duplicate check."""

from __future__ import annotations

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import or_

from app.extensions import db
from app.models import Attachment, Category, PaymentMethod, Tracker, Transaction
from app.services.finance_service import (
    compute_totals,
    find_potential_duplicates,
    generate_transaction_code,
)
from app.services.upload_service import (
    UploadValidationError,
    delete_attachment_file,
    get_attachment_path,
    save_receipt_attachment,
)
from app.utils.dates import format_date, parse_date, today_ist
from app.utils.money import format_inr, to_paise

transactions_bp = Blueprint("transactions", __name__, url_prefix="/transactions")


def _load_form_lookups(user_id: int):
    categories = (
        Category.query.filter_by(user_id=user_id, is_archived=False)
        .order_by(Category.category_type.asc(), Category.name.asc())
        .all()
    )
    payment_methods = (
        PaymentMethod.query.filter_by(user_id=user_id, is_active=True)
        .order_by(PaymentMethod.id.asc())
        .all()
    )
    trackers = (
        Tracker.query.filter(Tracker.user_id == user_id, Tracker.status != "archived")
        .order_by(Tracker.name.asc())
        .all()
    )
    return categories, payment_methods, trackers


@transactions_bp.route("/")
@login_required
def index():
    q = Transaction.query.filter_by(user_id=current_user.id)

    search = (request.args.get("q") or "").strip()
    tx_type = (request.args.get("tx_type") or "").strip().lower()
    category_id = request.args.get("category_id", type=int)
    payment_method_id = request.args.get("payment_method_id", type=int)
    tracker_filter = (request.args.get("tracker_id") or "").strip()
    start_raw = request.args.get("start_date")
    end_raw = request.args.get("end_date")
    sort_by = request.args.get("sort", "date_desc")
    page = max(1, request.args.get("page", 1, type=int))

    if search:
        like_term = f"%{search}%"
        q = q.filter(
            or_(
                Transaction.description.ilike(like_term),
                Transaction.merchant.ilike(like_term),
                Transaction.notes.ilike(like_term),
                Transaction.subcategory.ilike(like_term),
                Transaction.transaction_code.ilike(like_term),
            )
        )

    if tx_type in ("income", "expense"):
        q = q.filter(Transaction.tx_type == tx_type)

    if category_id:
        q = q.filter(Transaction.category_id == category_id)

    if payment_method_id:
        q = q.filter(Transaction.payment_method_id == payment_method_id)

    if tracker_filter == "unassigned":
        q = q.filter(Transaction.tracker_id.is_(None))
    elif tracker_filter.isdigit():
        q = q.filter(Transaction.tracker_id == int(tracker_filter))

    try:
        start_d = parse_date(start_raw)
        end_d = parse_date(end_raw)
    except ValueError:
        start_d, end_d = None, None
        flash("Invalid filter date ignored. Use DD-MM-YYYY or YYYY-MM-DD.", "warning")

    if start_d:
        q = q.filter(Transaction.tx_date >= start_d)
    if end_d:
        q = q.filter(Transaction.tx_date <= end_d)

    sort_map = {
        "date_desc": (Transaction.tx_date.desc(), Transaction.id.desc()),
        "date_asc": (Transaction.tx_date.asc(), Transaction.id.asc()),
        "amount_desc": (Transaction.amount_paise.desc(), Transaction.tx_date.desc()),
        "amount_asc": (Transaction.amount_paise.asc(), Transaction.tx_date.desc()),
    }
    order_clauses = sort_map.get(sort_by, sort_map["date_desc"])
    q = q.order_by(*order_clauses)

    # Filtered totals before pagination
    filtered_all = q.all()
    filtered_income = sum(t.amount_paise for t in filtered_all if t.tx_type == "income")
    filtered_expense = sum(t.amount_paise for t in filtered_all if t.tx_type == "expense")

    per_page = current_app.config.get("TRANSACTIONS_PER_PAGE", 25)
    pagination = q.paginate(page=page, per_page=per_page, error_out=False)

    categories, payment_methods, trackers = _load_form_lookups(current_user.id)

    return render_template(
        "transactions/index.html",
        pagination=pagination,
        transactions=pagination.items,
        filtered_income_paise=filtered_income,
        filtered_expense_paise=filtered_expense,
        filtered_net_paise=filtered_income - filtered_expense,
        filtered_count=len(filtered_all),
        categories=categories,
        payment_methods=payment_methods,
        trackers=trackers,
        filters={
            "q": search,
            "tx_type": tx_type,
            "category_id": category_id,
            "payment_method_id": payment_method_id,
            "tracker_id": tracker_filter,
            "start_date": start_d.isoformat() if start_d else "",
            "end_date": end_d.isoformat() if end_d else "",
            "sort": sort_by,
        },
    )


@transactions_bp.route("/add", methods=["POST"])
@login_required
def add():
    redirect_to = request.form.get("next") or url_for("transactions.index")
    try:
        tx_date = parse_date(request.form.get("tx_date")) or today_ist()
        tx_type = (request.form.get("tx_type") or "expense").strip().lower()
        if tx_type not in ("income", "expense"):
            raise ValueError("Transaction type must be income or expense.")

        amount_paise = to_paise(request.form.get("amount"))
        if amount_paise <= 0:
            raise ValueError("Amount must be greater than zero.")

        category_id = request.form.get("category_id", type=int)
        category = Category.query.filter_by(id=category_id, user_id=current_user.id).first()
        if not category:
            raise ValueError("Please select a valid category.")

        pm_id = request.form.get("payment_method_id", type=int)
        pm = PaymentMethod.query.filter_by(id=pm_id, user_id=current_user.id).first()
        if not pm:
            raise ValueError("Please select a valid payment method.")

        description = (request.form.get("description") or "").strip()
        if not description:
            raise ValueError("Description is required.")

        tracker_raw = (request.form.get("tracker_id") or "").strip()
        tracker_id = None
        if tracker_raw and tracker_raw.isdigit():
            trk = Tracker.query.filter_by(
                id=int(tracker_raw), user_id=current_user.id
            ).first()
            if not trk:
                raise ValueError("Selected tracker was not found.")
            tracker_id = trk.id

        allow_duplicate = request.form.get("confirm_duplicate") == "1"
        dups = find_potential_duplicates(
            current_user.id, tx_date, tx_type, amount_paise, category.id, description
        )
        if dups and not allow_duplicate:
            flash(
                f"Potential duplicate detected ({format_inr(amount_paise)} on {format_date(tx_date)}). "
                "Check 'Allow duplicate' if you intentionally want to record it again.",
                "warning",
            )
            return redirect(redirect_to)

        tx = Transaction(
            transaction_code=generate_transaction_code(tx_date),
            user_id=current_user.id,
            tx_date=tx_date,
            tx_type=tx_type,
            amount_paise=amount_paise,
            category_id=category.id,
            subcategory=(request.form.get("subcategory") or "").strip()[:80],
            description=description[:255],
            payment_method_id=pm.id,
            merchant=(request.form.get("merchant") or "").strip()[:120],
            notes=(request.form.get("notes") or "").strip(),
            tracker_id=tracker_id,
            is_demo=False,
        )
        db.session.add(tx)
        db.session.flush()

        # Handle multiple or single receipt uploads (PDF or image)
        files = request.files.getlist("receipts") or []
        if not files and "receipt" in request.files:
            files = [request.files["receipt"]]

        uploaded_count = 0
        for f in files:
            if f and f.filename:
                att = save_receipt_attachment(current_user.id, tx.id, f)
                if att:
                    uploaded_count += 1

        db.session.commit()
        msg = f"{tx_type.title()} of {format_inr(amount_paise)} recorded."
        if uploaded_count:
            msg += f" ({uploaded_count} receipt attached)"
        flash(msg, "success")
    except (ValueError, UploadValidationError) as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(redirect_to)


@transactions_bp.route("/<int:tx_id>")
@login_required
def detail(tx_id: int):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id).first_or_404()
    categories, payment_methods, trackers = _load_form_lookups(current_user.id)
    return render_template(
        "transactions/detail.html",
        tx=tx,
        categories=categories,
        payment_methods=payment_methods,
        trackers=trackers,
    )


@transactions_bp.route("/<int:tx_id>/edit", methods=["POST"])
@login_required
def edit(tx_id: int):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id).first_or_404()
    redirect_to = request.form.get("next") or url_for("transactions.detail", tx_id=tx.id)
    try:
        tx_date = parse_date(request.form.get("tx_date"))
        if not tx_date:
            raise ValueError("Valid transaction date is required.")

        tx_type = (request.form.get("tx_type") or tx.tx_type).strip().lower()
        if tx_type not in ("income", "expense"):
            raise ValueError("Invalid transaction type.")

        amount_paise = to_paise(request.form.get("amount"))
        if amount_paise <= 0:
            raise ValueError("Amount must be greater than zero.")

        category = Category.query.filter_by(
            id=request.form.get("category_id", type=int), user_id=current_user.id
        ).first()
        if not category:
            raise ValueError("Invalid category.")

        pm = PaymentMethod.query.filter_by(
            id=request.form.get("payment_method_id", type=int), user_id=current_user.id
        ).first()
        if not pm:
            raise ValueError("Invalid payment method.")

        description = (request.form.get("description") or "").strip()
        if not description:
            raise ValueError("Description is required.")

        tracker_raw = (request.form.get("tracker_id") or "").strip()
        tracker_id = None
        if tracker_raw and tracker_raw.isdigit():
            trk = Tracker.query.filter_by(
                id=int(tracker_raw), user_id=current_user.id
            ).first()
            if not trk:
                raise ValueError("Invalid tracker.")
            tracker_id = trk.id

        tx.tx_date = tx_date
        tx.tx_type = tx_type
        tx.amount_paise = amount_paise
        tx.category_id = category.id
        tx.subcategory = (request.form.get("subcategory") or "").strip()[:80]
        tx.description = description[:255]
        tx.payment_method_id = pm.id
        tx.merchant = (request.form.get("merchant") or "").strip()[:120]
        tx.notes = (request.form.get("notes") or "").strip()
        tx.tracker_id = tracker_id

        files = request.files.getlist("receipts") or []
        if not files and "receipt" in request.files:
            files = [request.files["receipt"]]
        for f in files:
            if f and f.filename:
                save_receipt_attachment(current_user.id, tx.id, f)

        db.session.commit()
        flash("Transaction updated successfully.", "success")
    except (ValueError, UploadValidationError) as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(redirect_to)


@transactions_bp.route("/<int:tx_id>/delete", methods=["POST"])
@login_required
def delete(tx_id: int):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id).first_or_404()
    for att in tx.attachments:
        delete_attachment_file(att)
    db.session.delete(tx)
    db.session.commit()
    flash("Transaction deleted.", "info")
    next_url = request.form.get("next")
    return redirect(next_url or url_for("transactions.index"))


@transactions_bp.route("/bulk-delete", methods=["POST"])
@login_required
def bulk_delete():
    raw_ids = request.form.getlist("tx_ids")
    ids = [int(x) for x in raw_ids if str(x).isdigit()]
    if not ids:
        flash("No transactions selected.", "warning")
        return redirect(url_for("transactions.index"))

    txs = Transaction.query.filter(
        Transaction.user_id == current_user.id, Transaction.id.in_(ids)
    ).all()
    count = 0
    for tx in txs:
        for att in tx.attachments:
            delete_attachment_file(att)
        db.session.delete(tx)
        count += 1
    db.session.commit()
    flash(f"Deleted {count} selected transaction(s).", "info")
    return redirect(url_for("transactions.index"))


@transactions_bp.route("/api/check-duplicate", methods=["POST"])
@login_required
def api_check_duplicate():
    data = request.get_json(silent=True) or {}
    try:
        tx_date = parse_date(data.get("tx_date")) or today_ist()
        tx_type = (data.get("tx_type") or "expense").lower()
        amount_paise = to_paise(data.get("amount"))
        category_id = int(data.get("category_id") or 0)
        description = data.get("description") or ""
        dups = find_potential_duplicates(
            current_user.id, tx_date, tx_type, amount_paise, category_id, description
        )
        return jsonify(
            {
                "is_duplicate": len(dups) > 0,
                "count": len(dups),
                "matches": [
                    {
                        "id": d.id,
                        "code": d.transaction_code,
                        "date": format_date(d.tx_date),
                        "description": d.description,
                        "amount": format_inr(d.amount_paise),
                    }
                    for d in dups[:3]
                ],
            }
        )
    except Exception:
        return jsonify({"is_duplicate": False, "count": 0, "matches": []})


@transactions_bp.route("/attachments/<int:att_id>/view")
@login_required
def view_attachment(att_id: int):
    att = Attachment.query.filter_by(id=att_id, user_id=current_user.id).first_or_404()
    path = get_attachment_path(att)
    if not path.exists():
        abort(404)
    as_download = request.args.get("download") == "1"
    return send_file(
        path,
        mimetype=att.mime_type,
        as_attachment=as_download,
        download_name=att.original_filename,
    )


@transactions_bp.route("/attachments/<int:att_id>/delete", methods=["POST"])
@login_required
def delete_attachment(att_id: int):
    att = Attachment.query.filter_by(id=att_id, user_id=current_user.id).first_or_404()
    tx_id = att.transaction_id
    delete_attachment_file(att)
    db.session.delete(att)
    db.session.commit()
    flash("Receipt attachment removed.", "info")
    return redirect(url_for("transactions.detail", tx_id=tx_id))
