"""Reports, Analytics, and Download Center routes (PDF, Excel XLSX, CSV)."""

from __future__ import annotations

from io import BytesIO

from flask import Blueprint, flash, render_template, request, send_file
from flask_login import current_user, login_required

from app.models import Category, PaymentMethod, Tracker
from app.services.report_service import (
    REPORT_DEFINITIONS,
    export_report_csv,
    export_report_excel,
    export_report_pdf,
    generate_report_payload,
)
from app.utils.dates import parse_date, today_ist

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _extract_report_filters():
    report_type = request.args.get("report_type", "monthly_financial")
    valid_types = {r[0] for r in REPORT_DEFINITIONS}
    if report_type not in valid_types:
        report_type = "monthly_financial"

    start_d = None
    end_d = None
    try:
        start_d = parse_date(request.args.get("start_date"))
        end_d = parse_date(request.args.get("end_date"))
    except ValueError:
        flash("Invalid date filter ignored. Please use DD-MM-YYYY or YYYY-MM-DD.", "warning")

    if start_d and end_d and start_d > end_d:
        start_d, end_d = end_d, start_d

    category_id = request.args.get("category_id", type=int)
    tx_type = (request.args.get("tx_type") or "").strip().lower() or None
    payment_method_id = request.args.get("payment_method_id", type=int)
    tracker_id = request.args.get("tracker_id", type=int)

    return {
        "report_type": report_type,
        "start_date": start_d,
        "end_date": end_d,
        "category_id": category_id,
        "tx_type": tx_type,
        "payment_method_id": payment_method_id,
        "tracker_id": tracker_id,
    }


@reports_bp.route("/")
@login_required
def index():
    f = _extract_report_filters()
    payload = generate_report_payload(user_id=current_user.id, **f)

    categories = (
        Category.query.filter_by(user_id=current_user.id, is_archived=False)
        .order_by(Category.category_type.asc(), Category.name.asc())
        .all()
    )
    payment_methods = (
        PaymentMethod.query.filter_by(user_id=current_user.id, is_active=True)
        .order_by(PaymentMethod.id.asc())
        .all()
    )
    trackers = (
        Tracker.query.filter_by(user_id=current_user.id)
        .order_by(Tracker.name.asc())
        .all()
    )

    return render_template(
        "reports/index.html",
        report_definitions=REPORT_DEFINITIONS,
        payload=payload,
        filters=f,
        categories=categories,
        payment_methods=payment_methods,
        trackers=trackers,
    )


@reports_bp.route("/export/<string:fmt>")
@login_required
def export(fmt: str):
    f = _extract_report_filters()
    payload = generate_report_payload(user_id=current_user.id, **f)
    stamp = today_ist().strftime("%Y%m%d")
    slug = f["report_type"]
    if f["tracker_id"]:
        slug = f"tracker_{f['tracker_id']}"

    fmt_clean = fmt.lower()
    if fmt_clean == "pdf":
        data = export_report_pdf(payload)
        return send_file(
            BytesIO(data),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"pfm_{slug}_{stamp}.pdf",
        )
    if fmt_clean in ("xlsx", "excel"):
        data = export_report_excel(payload)
        return send_file(
            BytesIO(data),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"pfm_{slug}_{stamp}.xlsx",
        )
    if fmt_clean == "csv":
        data = export_report_csv(payload)
        return send_file(
            BytesIO(data),
            mimetype="text/csv; charset=utf-8",
            as_attachment=True,
            download_name=f"pfm_{slug}_{stamp}.csv",
        )

    flash("Unsupported export format. Choose PDF, XLSX, or CSV.", "danger")
    return render_template("errors/404.html"), 404
