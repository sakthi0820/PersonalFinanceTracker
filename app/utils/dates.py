"""Timezone-aware Asia/Kolkata date utilities and DD-MM-YYYY formatting."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    """Return the current aware datetime in Asia/Kolkata."""
    return datetime.now(IST)


def today_ist() -> date:
    """Return today's calendar date in Asia/Kolkata."""
    return now_ist().date()


def format_date(value: date | datetime | None, fmt: str = "%d-%m-%Y") -> str:
    """Format a date/datetime using DD-MM-YYYY by default."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(IST)
        return value.strftime(fmt)
    return value.strftime(fmt)


def format_datetime(value: datetime | None, fmt: str = "%d-%m-%Y %I:%M %p") -> str:
    """Format a datetime in IST."""
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo("UTC")).astimezone(IST)
    else:
        value = value.astimezone(IST)
    return value.strftime(fmt)


def parse_date(raw: str | date | None) -> date | None:
    """Parse DD-MM-YYYY or ISO YYYY-MM-DD date strings."""
    if raw is None:
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid date '{text}'. Expected DD-MM-YYYY or YYYY-MM-DD.")


def get_date_range(
    preset: str | None,
    custom_start: str | date | None = None,
    custom_end: str | date | None = None,
    reference_date: date | None = None,
) -> tuple[date | None, date | None, str]:
    """Resolve dashboard/report date filter presets to (start_date, end_date, label)."""
    ref = reference_date or today_ist()
    key = (preset or "this_month").strip().lower()

    if key == "today":
        return ref, ref, f"Today ({format_date(ref)})"

    if key == "this_week":
        start = ref - timedelta(days=ref.weekday())
        end = start + timedelta(days=6)
        return start, end, f"This Week ({format_date(start)} to {format_date(end)})"

    if key == "this_month":
        start = ref.replace(day=1)
        if ref.month == 12:
            end = ref.replace(day=31)
        else:
            end = ref.replace(month=ref.month + 1, day=1) - timedelta(days=1)
        return start, end, ref.strftime("%B %Y")

    if key == "previous_month":
        first_this_month = ref.replace(day=1)
        end = first_this_month - timedelta(days=1)
        start = end.replace(day=1)
        return start, end, start.strftime("%B %Y")

    if key == "this_year":
        start = ref.replace(month=1, day=1)
        end = ref.replace(month=12, day=31)
        return start, end, f"Year {ref.year}"

    if key == "all_time":
        return None, None, "All Time"

    if key == "custom":
        start_d = parse_date(custom_start)
        end_d = parse_date(custom_end)
        if start_d and end_d and start_d > end_d:
            start_d, end_d = end_d, start_d
        label = "Custom Range"
        if start_d and end_d:
            label = f"{format_date(start_d)} to {format_date(end_d)}"
        elif start_d:
            label = f"From {format_date(start_d)}"
        elif end_d:
            label = f"Until {format_date(end_d)}"
        return start_d, end_d, label

    # Fallback to this_month
    return get_date_range("this_month", reference_date=ref)
