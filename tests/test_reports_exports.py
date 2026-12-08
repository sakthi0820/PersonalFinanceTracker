"""Report generation (all 12 reports) and PDF, Excel XLSX, CSV export tests."""

from io import BytesIO
import openpyxl
import pandas as pd

from app.services.report_service import REPORT_DEFINITIONS
from app.services.seed_service import seed_demo_data


def test_all_12_reports_and_exports_with_data(auth_client, user_obj):
    seed_demo_data(user_obj)

    # All 12 report types render cleanly
    for rtype, _ in REPORT_DEFINITIONS:
        res = auth_client.get(f"/reports/?report_type={rtype}")
        assert res.status_code == 200

    # PDF Export
    pdf_res = auth_client.get("/reports/export/pdf?report_type=monthly_financial")
    assert pdf_res.status_code == 200
    assert pdf_res.mimetype == "application/pdf"
    assert pdf_res.data.startswith(b"%PDF-")
    assert len(pdf_res.data) > 1500

    # Excel XLSX Export
    xlsx_res = auth_client.get("/reports/export/xlsx?report_type=monthly_financial")
    assert xlsx_res.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(xlsx_res.data))
    assert "Summary" in wb.sheetnames
    assert "Transactions" in wb.sheetnames
    ws_tx = wb["Transactions"]
    assert ws_tx.max_row > 10  # Demo transactions populated

    # CSV Export
    csv_res = auth_client.get("/reports/export/csv?report_type=monthly_financial")
    assert csv_res.status_code == 200
    df = pd.read_csv(BytesIO(csv_res.data))
    assert len(df) > 10
    assert "Amount (INR)" in df.columns


def test_empty_reports_export_safely(auth_client):
    # No transactions exist yet
    for fmt in ("pdf", "xlsx", "csv"):
        res = auth_client.get(f"/reports/export/{fmt}?report_type=expense")
        assert res.status_code == 200
        assert len(res.data) > 100
