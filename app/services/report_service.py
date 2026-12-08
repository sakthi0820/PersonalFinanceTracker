"""Comprehensive reporting & export service (12 report types + PDF, Excel XLSX, CSV)."""

from __future__ import annotations

from collections import defaultdict
from io import BytesIO, StringIO
from datetime import date

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import Category, PaymentMethod, Tracker, Transaction
from app.services.budget_service import get_all_budget_statuses
from app.services.finance_service import compute_totals
from app.utils.dates import format_date, format_datetime, now_ist
from app.utils.money import format_inr, paise_to_decimal, paise_to_float_display


REPORT_DEFINITIONS = [
    ("daily_expense", "Daily Expense Report"),
    ("weekly_expense", "Weekly Expense Report"),
    ("monthly_financial", "Monthly Financial Report"),
    ("annual_financial", "Annual Financial Report"),
    ("income", "Income Report"),
    ("expense", "Expense Report"),
    ("category", "Category-wise Report"),
    ("payment_method", "Payment Method Report"),
    ("tracker", "Tracker-wise Report"),
    ("trip", "Trip-specific Report"),
    ("budget_performance", "Budget Performance Report"),
    ("savings", "Savings Analysis Report"),
]


def _query_filtered_transactions(
    user_id: int,
    start_date: date | None = None,
    end_date: date | None = None,
    category_id: int | None = None,
    tx_type: str | None = None,
    payment_method_id: int | None = None,
    tracker_id: int | None = None,
    only_trips: bool = False,
) -> list[Transaction]:
    q = Transaction.query.filter(Transaction.user_id == user_id)
    if start_date is not None:
        q = q.filter(Transaction.tx_date >= start_date)
    if end_date is not None:
        q = q.filter(Transaction.tx_date <= end_date)
    if category_id is not None:
        q = q.filter(Transaction.category_id == category_id)
    if tx_type in ("income", "expense"):
        q = q.filter(Transaction.tx_type == tx_type)
    if payment_method_id is not None:
        q = q.filter(Transaction.payment_method_id == payment_method_id)
    if tracker_id is not None:
        q = q.filter(Transaction.tracker_id == tracker_id)
    if only_trips:
        q = q.join(Tracker, Transaction.tracker_id == Tracker.id).filter(
            Tracker.tracker_type == "trip"
        )
    return q.order_by(Transaction.tx_date.desc(), Transaction.id.desc()).all()


def generate_report_payload(
    user_id: int,
    report_type: str = "monthly_financial",
    start_date: date | None = None,
    end_date: date | None = None,
    category_id: int | None = None,
    tx_type: str | None = None,
    payment_method_id: int | None = None,
    tracker_id: int | None = None,
) -> dict:
    """Build structured report data & breakdown rows directly from DB records."""
    effective_tx_type = tx_type
    only_trips = False

    if report_type in ("daily_expense", "weekly_expense", "expense"):
        effective_tx_type = effective_tx_type or "expense"
    elif report_type == "income":
        effective_tx_type = effective_tx_type or "income"
    elif report_type == "trip":
        only_trips = tracker_id is None

    txs = _query_filtered_transactions(
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        category_id=category_id,
        tx_type=effective_tx_type,
        payment_method_id=payment_method_id,
        tracker_id=tracker_id,
        only_trips=only_trips,
    )

    total_income_paise = sum(t.amount_paise for t in txs if t.tx_type == "income")
    total_expense_paise = sum(t.amount_paise for t in txs if t.tx_type == "expense")
    net_paise = total_income_paise - total_expense_paise
    savings_pct = (
        round((net_paise / total_income_paise) * 100.0, 1)
        if total_income_paise > 0
        else 0.0
    )

    # Breakdown rows tailored to the chosen report_type
    breakdown_headers: list[str] = ["Group", "Income (₹)", "Expense (₹)", "Net / Total (₹)", "Count"]
    breakdown_rows: list[dict] = []

    if report_type == "daily_expense":
        breakdown_headers = ["Date", "Expense (₹)", "Transactions", "Share %"]
        grouped: dict[date, list[Transaction]] = defaultdict(list)
        for t in txs:
            grouped[t.tx_date].append(t)
        for d in sorted(grouped.keys(), reverse=True):
            amt = sum(x.amount_paise for x in grouped[d] if x.tx_type == "expense")
            pct = round((amt / total_expense_paise) * 100.0, 1) if total_expense_paise else 0.0
            breakdown_rows.append(
                {
                    "label": format_date(d),
                    "col2": format_inr(amt),
                    "col3": str(len(grouped[d])),
                    "col4": f"{pct}%",
                    "raw_paise": amt,
                }
            )

    elif report_type == "weekly_expense":
        breakdown_headers = ["Week Starting", "Expense (₹)", "Transactions", "Share %"]
        grouped_w: dict[date, list[Transaction]] = defaultdict(list)
        for t in txs:
            week_start = t.tx_date.fromordinal(t.tx_date.toordinal() - t.tx_date.weekday())
            grouped_w[week_start].append(t)
        for ws in sorted(grouped_w.keys(), reverse=True):
            amt = sum(x.amount_paise for x in grouped_w[ws] if x.tx_type == "expense")
            pct = round((amt / total_expense_paise) * 100.0, 1) if total_expense_paise else 0.0
            breakdown_rows.append(
                {
                    "label": f"Week of {format_date(ws)}",
                    "col2": format_inr(amt),
                    "col3": str(len(grouped_w[ws])),
                    "col4": f"{pct}%",
                    "raw_paise": amt,
                }
            )

    elif report_type in ("monthly_financial", "savings"):
        breakdown_headers = ["Month", "Income (₹)", "Expense (₹)", "Net Savings (₹)"]
        grouped_m: dict[tuple[int, int], list[Transaction]] = defaultdict(list)
        for t in txs:
            grouped_m[(t.tx_date.year, t.tx_date.month)].append(t)
        for (yy, mm_num) in sorted(grouped_m.keys(), reverse=True):
            inc = sum(x.amount_paise for x in grouped_m[(yy, mm_num)] if x.tx_type == "income")
            exp = sum(x.amount_paise for x in grouped_m[(yy, mm_num)] if x.tx_type == "expense")
            sav = inc - exp
            label = date(yy, mm_num, 1).strftime("%b %Y")
            breakdown_rows.append(
                {
                    "label": label,
                    "col2": format_inr(inc),
                    "col3": format_inr(exp),
                    "col4": format_inr(sav),
                    "raw_paise": exp if report_type == "monthly_financial" else sav,
                }
            )

    elif report_type == "annual_financial":
        breakdown_headers = ["Year", "Income (₹)", "Expense (₹)", "Net Savings (₹)"]
        grouped_y: dict[int, list[Transaction]] = defaultdict(list)
        for t in txs:
            grouped_y[t.tx_date.year].append(t)
        for yy in sorted(grouped_y.keys(), reverse=True):
            inc = sum(x.amount_paise for x in grouped_y[yy] if x.tx_type == "income")
            exp = sum(x.amount_paise for x in grouped_y[yy] if x.tx_type == "expense")
            breakdown_rows.append(
                {
                    "label": str(yy),
                    "col2": format_inr(inc),
                    "col3": format_inr(exp),
                    "col4": format_inr(inc - exp),
                    "raw_paise": exp,
                }
            )

    elif report_type == "payment_method":
        breakdown_headers = ["Payment Method", "Income (₹)", "Expense (₹)", "Count"]
        grouped_pm: dict[str, list[Transaction]] = defaultdict(list)
        for t in txs:
            grouped_pm[t.payment_method.name if t.payment_method else "Other"].append(t)
        for name, items in sorted(
            grouped_pm.items(),
            key=lambda kv: sum(x.amount_paise for x in kv[1]),
            reverse=True,
        ):
            inc = sum(x.amount_paise for x in items if x.tx_type == "income")
            exp = sum(x.amount_paise for x in items if x.tx_type == "expense")
            breakdown_rows.append(
                {
                    "label": name,
                    "col2": format_inr(inc),
                    "col3": format_inr(exp),
                    "col4": str(len(items)),
                    "raw_paise": exp or inc,
                }
            )

    elif report_type in ("tracker", "trip"):
        breakdown_headers = ["Tracker / Trip", "Budget (₹)", "Spent (₹)", "Remaining (₹)"]
        grouped_tr: dict[str, tuple[int, list[Transaction]]] = {}
        for t in txs:
            tname = t.tracker.name if t.tracker else "Unassigned"
            tbud = int(t.tracker.planned_budget_paise) if t.tracker else 0
            if tname not in grouped_tr:
                grouped_tr[tname] = (tbud, [])
            grouped_tr[tname][1].append(t)
        for name, (bud, items) in sorted(
            grouped_tr.items(),
            key=lambda kv: sum(x.amount_paise for x in kv[1][1]),
            reverse=True,
        ):
            spent = sum(x.amount_paise for x in items if x.tx_type == "expense")
            rem = format_inr(bud - spent) if bud > 0 else "—"
            breakdown_rows.append(
                {
                    "label": name,
                    "col2": format_inr(bud) if bud > 0 else "—",
                    "col3": format_inr(spent),
                    "col4": rem,
                    "raw_paise": spent,
                }
            )

    elif report_type == "budget_performance":
        breakdown_headers = ["Budget Name", "Limit (₹)", "Spent (₹)", "Utilization"]
        evals, _ = get_all_budget_statuses(user_id, include_inactive=False)
        for ev in evals:
            breakdown_rows.append(
                {
                    "label": f"{ev['budget'].name} ({ev['period_label']})",
                    "col2": ev["limit_inr"],
                    "col3": ev["spent_inr"],
                    "col4": f"{ev['utilization_pct']}% ({ev['alert_text']})",
                    "raw_paise": ev["spent_paise"],
                }
            )

    else:  # category, income, expense
        breakdown_headers = ["Category", "Total Amount (₹)", "Transactions", "Share %"]
        grouped_c: dict[str, list[Transaction]] = defaultdict(list)
        for t in txs:
            grouped_c[t.category.name if t.category else "Other"].append(t)
        denom = total_income_paise if report_type == "income" else (total_expense_paise or total_income_paise)
        for cname, items in sorted(
            grouped_c.items(),
            key=lambda kv: sum(x.amount_paise for x in kv[1]),
            reverse=True,
        ):
            tot = sum(x.amount_paise for x in items)
            pct = round((tot / denom) * 100.0, 1) if denom > 0 else 0.0
            breakdown_rows.append(
                {
                    "label": cname,
                    "col2": format_inr(tot),
                    "col3": str(len(items)),
                    "col4": f"{pct}%",
                    "raw_paise": tot,
                }
            )

    title_map = dict(REPORT_DEFINITIONS)
    report_title = title_map.get(report_type, "Financial Report")

    range_label = "All Time"
    if start_date and end_date:
        range_label = f"{format_date(start_date)} to {format_date(end_date)}"
    elif start_date:
        range_label = f"From {format_date(start_date)}"
    elif end_date:
        range_label = f"Until {format_date(end_date)}"

    if tracker_id:
        trk = Tracker.query.filter_by(id=tracker_id, user_id=user_id).first()
        if trk:
            report_title = f"{trk.name} — {'Trip' if trk.tracker_type == 'trip' else 'Tracker'} Report"

    return {
        "report_type": report_type,
        "title": report_title,
        "range_label": range_label,
        "generated_at": format_datetime(now_ist()),
        "summary": {
            "total_income_paise": total_income_paise,
            "total_income_inr": format_inr(total_income_paise),
            "total_expense_paise": total_expense_paise,
            "total_expense_inr": format_inr(total_expense_paise),
            "net_paise": net_paise,
            "net_inr": format_inr(net_paise),
            "savings_pct": savings_pct,
            "tx_count": len(txs),
        },
        "breakdown_headers": breakdown_headers,
        "breakdown_rows": breakdown_rows,
        "transactions": txs,
    }


def export_report_csv(payload: dict) -> bytes:
    """Export report transactions using Pandas into UTF-8 CSV (BOM included for Excel)."""
    rows = []
    for t in payload["transactions"]:
        rows.append(
            {
                "Transaction ID": t.transaction_code,
                "Date": format_date(t.tx_date),
                "Type": t.tx_type.title(),
                "Category": t.category.name if t.category else "",
                "Subcategory": t.subcategory or "",
                "Description": t.description,
                "Amount (INR)": str(paise_to_decimal(t.amount_paise)),
                "Payment Method": t.payment_method.name if t.payment_method else "",
                "Merchant/Recipient": t.merchant or "",
                "Tracker": t.tracker.name if t.tracker else "Unassigned",
                "Notes": t.notes or "",
            }
        )

    columns = [
        "Transaction ID",
        "Date",
        "Type",
        "Category",
        "Subcategory",
        "Description",
        "Amount (INR)",
        "Payment Method",
        "Merchant/Recipient",
        "Tracker",
        "Notes",
    ]
    df = pd.DataFrame(rows, columns=columns)
    buf = StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8-sig")


def export_report_excel(payload: dict) -> bytes:
    """Export multi-worksheet formatted Excel XLSX workbook with summary, currency & totals."""
    wb = openpyxl.Workbook()

    header_fill = PatternFill("solid", fgColor="1E293B")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    title_font = Font(bold=True, size=15, color="0F172A")
    bold_font = Font(bold=True, size=11)
    inr_format = '₹#,##0.00'

    # Sheet 1: Summary
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum["A1"] = payload["title"]
    ws_sum["A1"].font = title_font
    ws_sum["A2"] = f"Period: {payload['range_label']}"
    ws_sum["A3"] = f"Generated (IST): {payload['generated_at']}"

    summary_rows = [
        ("Metric", "Value"),
        ("Total Income", float(paise_to_decimal(payload["summary"]["total_income_paise"]))),
        ("Total Expenses", float(paise_to_decimal(payload["summary"]["total_expense_paise"]))),
        ("Net Balance / Savings", float(paise_to_decimal(payload["summary"]["net_paise"]))),
        ("Savings Rate (%)", f"{payload['summary']['savings_pct']}%"),
        ("Total Transactions", payload["summary"]["tx_count"]),
    ]
    start_row = 5
    for idx, (k, v) in enumerate(summary_rows, start=start_row):
        ws_sum.cell(row=idx, column=1, value=k)
        c2 = ws_sum.cell(row=idx, column=2, value=v)
        if idx == start_row:
            ws_sum.cell(row=idx, column=1).fill = header_fill
            ws_sum.cell(row=idx, column=1).font = header_font
            c2.fill = header_fill
            c2.font = header_font
        elif isinstance(v, float):
            c2.number_format = inr_format
            c2.font = bold_font

    # Breakdown table on Summary sheet
    bd_start = 13
    for col_i, h in enumerate(payload["breakdown_headers"], start=1):
        cell = ws_sum.cell(row=bd_start, column=col_i, value=h)
        cell.fill = header_fill
        cell.font = header_font
    for r_i, brow in enumerate(payload["breakdown_rows"], start=bd_start + 1):
        ws_sum.cell(row=r_i, column=1, value=brow["label"])
        ws_sum.cell(row=r_i, column=2, value=brow["col2"])
        ws_sum.cell(row=r_i, column=3, value=brow["col3"])
        ws_sum.cell(row=r_i, column=4, value=brow["col4"])

    ws_sum.column_dimensions["A"].width = 34
    ws_sum.column_dimensions["B"].width = 22
    ws_sum.column_dimensions["C"].width = 22
    ws_sum.column_dimensions["D"].width = 24

    # Sheet 2: Transactions
    ws_tx = wb.create_sheet("Transactions")
    headers = [
        "Transaction ID",
        "Date (DD-MM-YYYY)",
        "Type",
        "Category",
        "Subcategory",
        "Description",
        "Amount (INR)",
        "Payment Method",
        "Merchant / Recipient",
        "Tracker",
        "Notes",
    ]
    for col_i, h in enumerate(headers, start=1):
        cell = ws_tx.cell(row=1, column=col_i, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    txs = payload["transactions"]
    for row_i, t in enumerate(txs, start=2):
        ws_tx.cell(row=row_i, column=1, value=t.transaction_code)
        d_cell = ws_tx.cell(row=row_i, column=2, value=t.tx_date)
        d_cell.number_format = "DD-MM-YYYY"
        ws_tx.cell(row=row_i, column=3, value=t.tx_type.title())
        ws_tx.cell(row=row_i, column=4, value=t.category.name if t.category else "")
        ws_tx.cell(row=row_i, column=5, value=t.subcategory or "")
        ws_tx.cell(row=row_i, column=6, value=t.description)
        amt_cell = ws_tx.cell(
            row=row_i, column=7, value=float(paise_to_decimal(t.amount_paise))
        )
        amt_cell.number_format = inr_format
        ws_tx.cell(row=row_i, column=8, value=t.payment_method.name if t.payment_method else "")
        ws_tx.cell(row=row_i, column=9, value=t.merchant or "")
        ws_tx.cell(row=row_i, column=10, value=t.tracker.name if t.tracker else "Unassigned")
        ws_tx.cell(row=row_i, column=11, value=t.notes or "")

    last_data_row = max(2, len(txs) + 1)
    total_row = last_data_row + 1
    ws_tx.cell(row=total_row, column=6, value="TOTAL").font = bold_font
    tot_cell = ws_tx.cell(
        row=total_row,
        column=7,
        value=f"=SUM(G2:G{last_data_row})" if txs else 0,
    )
    tot_cell.font = bold_font
    tot_cell.number_format = inr_format

    ws_tx.auto_filter.ref = f"A1:K{last_data_row}"
    widths = [22, 18, 12, 18, 16, 34, 16, 18, 22, 24, 28]
    for col_i, w in enumerate(widths, start=1):
        ws_tx.column_dimensions[get_column_letter(col_i)].width = w

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _draw_page_footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawString(
        18 * mm,
        12 * mm,
        f"Personal Finance Manager • Generated {format_datetime(now_ist())} IST",
    )
    canvas.drawRightString(A4[0] - 18 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _pdf_currency(text: str) -> str:
    """Replace ₹ with 'INR ' in ReportLab default Helvetica where glyph isn't embedded."""
    return str(text).replace("₹", "Rs. ")


def export_report_pdf(payload: dict) -> bytes:
    """Generate a polished PDF financial report with summary, chart, tables & page numbers."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title=payload["title"],
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PFMTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "PFMSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12,
    )
    h2_style = ParagraphStyle(
        "PFMH2",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#1E293B"),
        spaceBefore=10,
        spaceAfter=6,
    )

    story = [
        Paragraph(payload["title"], title_style),
        Paragraph(
            f"Period: <b>{payload['range_label']}</b> &nbsp;|&nbsp; "
            f"Generated: {payload['generated_at']} IST",
            sub_style,
        ),
    ]

    # Summary KPI table
    s = payload["summary"]
    kpi_data = [
        ["Total Income", "Total Expenses", "Net Balance", "Savings Rate", "Transactions"],
        [
            _pdf_currency(s["total_income_inr"]),
            _pdf_currency(s["total_expense_inr"]),
            _pdf_currency(s["net_inr"]),
            f"{s['savings_pct']}%",
            str(s["tx_count"]),
        ],
    ]
    kpi_table = Table(kpi_data, colWidths=[35 * mm, 35 * mm, 35 * mm, 30 * mm, 28 * mm])
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8FAFC")),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 10),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(kpi_table)
    story.append(Spacer(1, 8))

    # Breakdown chart + table if rows exist
    if payload["breakdown_rows"]:
        story.append(Paragraph("Breakdown Analysis", h2_style))
        top_rows = payload["breakdown_rows"][:6]
        chart_vals = [paise_to_float_display(r.get("raw_paise", 0)) for r in top_rows]
        if any(v > 0 for v in chart_vals):
            drawing = Drawing(460, 130)
            bc = VerticalBarChart()
            bc.x = 45
            bc.y = 25
            bc.height = 90
            bc.width = 390
            bc.data = [chart_vals]
            bc.categoryAxis.categoryNames = [r["label"][:14] for r in top_rows]
            bc.categoryAxis.labels.fontSize = 7
            bc.valueAxis.valueMin = 0
            bc.valueAxis.labels.fontSize = 7
            bc.bars[0].fillColor = colors.HexColor("#4F46E5")
            drawing.add(bc)
            story.append(drawing)
            story.append(Spacer(1, 6))

        bd_data = [payload["breakdown_headers"]]
        for r in payload["breakdown_rows"]:
            bd_data.append(
                [
                    r["label"][:35],
                    _pdf_currency(r["col2"]),
                    _pdf_currency(r["col3"]),
                    _pdf_currency(r["col4"]),
                ]
            )
        bd_table = Table(bd_data, colWidths=[68 * mm, 35 * mm, 35 * mm, 36 * mm])
        bd_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(bd_table)
        story.append(Spacer(1, 10))

    # Transactions table
    story.append(Paragraph("Transaction Ledger", h2_style))
    txs = payload["transactions"]
    if not txs:
        story.append(
            Paragraph("No transactions found for the selected filters.", styles["Normal"])
        )
    else:
        tx_data = [["Date", "Type", "Category", "Description", "Method", "Amount"]]
        for t in txs[:250]:
            tx_data.append(
                [
                    format_date(t.tx_date),
                    t.tx_type.title(),
                    (t.category.name if t.category else "")[:16],
                    t.description[:32],
                    (t.payment_method.name if t.payment_method else "")[:14],
                    _pdf_currency(format_inr(t.amount_paise)),
                ]
            )
        tx_table = Table(
            tx_data,
            colWidths=[22 * mm, 16 * mm, 28 * mm, 52 * mm, 26 * mm, 30 * mm],
            repeatRows=1,
        )
        tx_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ALIGN", (5, 1), (5, -1), "RIGHT"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(tx_table)

    doc.build(story, onFirstPage=_draw_page_footer, onLaterPages=_draw_page_footer)
    return buf.getvalue()
