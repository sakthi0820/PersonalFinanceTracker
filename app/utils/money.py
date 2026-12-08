"""Exact integer-paise financial arithmetic and INR formatting utilities.

All monetary values are stored in integer paise (1 INR = 100 paise) and converted
using Decimal to eliminate floating-point rounding drift.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def to_paise(amount: str | int | float | Decimal) -> int:
    """Convert an amount in rupees to integer paise using Decimal arithmetic.

    Raises ValueError on invalid, NaN, or non-finite values.
    """
    if amount is None:
        raise ValueError("Amount is required.")

    raw = str(amount).strip().replace(",", "").replace("₹", "")
    if not raw:
        raise ValueError("Amount is required.")

    try:
        dec = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError("Invalid monetary amount.") from exc

    if not dec.is_finite():
        raise ValueError("Amount must be a finite number.")

    paise_dec = (dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(paise_dec)


def paise_to_decimal(paise: int | None) -> Decimal:
    """Convert integer paise to a quantized 2-decimal-place Decimal."""
    if not paise:
        return Decimal("0.00")
    return (Decimal(int(paise)) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def paise_to_float_display(paise: int | None) -> float:
    """Convert paise to float strictly for Chart.js serialization (never for math)."""
    return float(paise_to_decimal(paise))


def format_indian_number(value: Decimal) -> str:
    """Format a positive or negative Decimal using the Indian numbering system (12,34,567.89)."""
    sign = "-" if value < 0 else ""
    abs_val = abs(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    int_part, dec_part = f"{abs_val:.2f}".split(".")

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last_three = int_part[-3:]
        rest = int_part[:-3]
        pairs = []
        while len(rest) > 2:
            pairs.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            pairs.append(rest)
        grouped = ",".join(reversed(pairs)) + "," + last_three

    return f"{sign}{grouped}.{dec_part}"


def format_inr(paise: int | None, include_symbol: bool = True, symbol: str = "₹") -> str:
    """Format integer paise as Indian Rupees (e.g. ₹1,23,456.78 or -₹500.00)."""
    dec = paise_to_decimal(paise)
    formatted = format_indian_number(dec)
    if not include_symbol:
        return formatted
    if formatted.startswith("-"):
        return f"-{symbol}{formatted[1:]}"
    return f"{symbol}{formatted}"
