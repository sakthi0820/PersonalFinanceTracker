"""Phase 1 tests for exact integer-paise math, Indian formatting, and IST date helpers."""

from datetime import date
from decimal import Decimal
import pytest

from app.utils.dates import format_date, get_date_range, parse_date
from app.utils.money import format_inr, paise_to_decimal, to_paise
from app.utils.validators import is_allowed_receipt_filename, sanitize_hex_color, validate_password_strength


def test_to_paise_exact_decimal():
    assert to_paise("100") == 10000
    assert to_paise("123.45") == 12345
    assert to_paise("₹1,23,456.78") == 12345678
    assert to_paise(Decimal("19.995")) == 2000
    assert to_paise("0.10") + to_paise("0.20") == 30  # No float 0.30000000000000004 drift


def test_to_paise_invalid():
    with pytest.raises(ValueError):
        to_paise("")
    with pytest.raises(ValueError):
        to_paise("abc")
    with pytest.raises(ValueError):
        to_paise("NaN")


def test_format_inr_indian_grouping():
    assert format_inr(0) == "₹0.00"
    assert format_inr(99900) == "₹999.00"
    assert format_inr(100000) == "₹1,000.00"
    assert format_inr(10000000) == "₹1,00,000.00"
    assert format_inr(123456789) == "₹12,34,567.89"
    assert format_inr(-250050) == "-₹2,500.50"
    assert paise_to_decimal(12345) == Decimal("123.45")


def test_dates_ddmmyyyy_and_ranges():
    d = date(2026, 12, 9)
    assert format_date(d) == "09-12-2026"
    assert parse_date("09-12-2026") == d
    assert parse_date("2026-12-09") == d

    s, e, _ = get_date_range("this_month", reference_date=d)
    assert s == date(2026, 12, 1)
    assert e == date(2026, 12, 31)

    ps, pe, _ = get_date_range("previous_month", reference_date=d)
    assert ps == date(2026, 11, 1)
    assert pe == date(2026, 11, 30)

    ys, ye, _ = get_date_range("this_year", reference_date=d)
    assert ys == date(2026, 1, 1)
    assert ye == date(2026, 12, 31)


def test_validators():
    assert sanitize_hex_color("#10b981") == "#10b981"
    assert sanitize_hex_color("invalid") == "#6366f1"
    assert is_allowed_receipt_filename("bill.PDF", {"pdf", "png", "jpg", "jpeg", "webp"})
    assert not is_allowed_receipt_filename("malware.exe", {"pdf", "png"})
    ok, _ = validate_password_strength("StrongPass1!")
    assert ok
    ok2, _ = validate_password_strength("short")
    assert not ok2
