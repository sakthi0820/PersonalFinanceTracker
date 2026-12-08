"""Validation helpers for forms, amounts, passwords, and file uploads."""

from __future__ import annotations

import re
from pathlib import Path


HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def sanitize_hex_color(color: str | None, default: str = "#6366f1") -> str:
    """Return a valid #RRGGBB color or default."""
    if color and HEX_COLOR_RE.match(color.strip()):
        return color.strip()
    return default


def validate_password_strength(password: str) -> tuple[bool, str]:
    """Validate minimum password complexity rules."""
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if password.isdigit() or password.isalpha():
        return False, "Password must include both letters and numbers or symbols."
    return True, ""


def is_allowed_receipt_filename(filename: str, allowed_extensions: set[str]) -> bool:
    """Check whether filename has an allowed extension."""
    if not filename or "." not in filename:
        return False
    ext = Path(filename).suffix.lstrip(".").lower()
    return ext in allowed_extensions
