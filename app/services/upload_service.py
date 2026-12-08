"""Secure receipt attachment upload service (PDF and Image files)."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from flask import current_app
from PIL import Image, UnidentifiedImageError
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models import Attachment
from app.utils.validators import is_allowed_receipt_filename

MAGIC_SIGNATURES = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "webp": (b"RIFF",),
}

MIME_MAP = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


class UploadValidationError(ValueError):
    """Raised when an uploaded receipt fails security or format validation."""


def _validate_file_content(raw_bytes: bytes, ext: str) -> None:
    if not raw_bytes:
        raise UploadValidationError("Uploaded file is empty.")

    sigs = MAGIC_SIGNATURES.get(ext, ())
    if not any(raw_bytes.startswith(sig) for sig in sigs):
        raise UploadValidationError(
            f"File content does not match .{ext.upper()} format."
        )

    if ext == "webp" and raw_bytes[8:12] != b"WEBP":
        raise UploadValidationError("Invalid WEBP file header.")

    if ext in {"png", "jpg", "jpeg", "webp"}:
        from io import BytesIO

        try:
            with Image.open(BytesIO(raw_bytes)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise UploadValidationError("Corrupted or invalid image receipt.") from exc


def save_receipt_attachment(
    user_id: int,
    transaction_id: int,
    file_storage: FileStorage | None,
) -> Attachment | None:
    """Validate and store a PDF or image receipt attachment for a transaction."""
    if file_storage is None or not file_storage.filename:
        return None

    original_name = secure_filename(file_storage.filename)
    allowed = current_app.config["ALLOWED_RECEIPT_EXTENSIONS"]
    if not is_allowed_receipt_filename(original_name, allowed):
        raise UploadValidationError(
            "Unsupported receipt file type. Allowed: PDF, PNG, JPG, JPEG, WEBP."
        )

    ext = Path(original_name).suffix.lstrip(".").lower()
    raw_bytes = file_storage.read()
    max_bytes = int(current_app.config.get("MAX_CONTENT_LENGTH", 10 * 1024 * 1024))
    if len(raw_bytes) > max_bytes:
        raise UploadValidationError(
            f"Receipt file exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
        )

    _validate_file_content(raw_bytes, ext)

    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    stored_name = f"{uuid.uuid4().hex}.{ext}"

    user_dir = Path(current_app.config["UPLOAD_FOLDER"]) / f"user_{user_id}"
    user_dir.mkdir(parents=True, exist_ok=True)
    target_path = user_dir / stored_name
    target_path.write_bytes(raw_bytes)

    attachment = Attachment(
        user_id=user_id,
        transaction_id=transaction_id,
        original_filename=original_name or f"receipt.{ext}",
        stored_filename=stored_name,
        mime_type=MIME_MAP.get(ext, "application/octet-stream"),
        file_size_bytes=len(raw_bytes),
        file_ext=ext,
        sha256_hash=sha256_hash,
    )
    db.session.add(attachment)
    return attachment


def get_attachment_path(attachment: Attachment) -> Path:
    """Resolve the absolute safe filesystem path for a stored attachment."""
    upload_root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    candidate = (upload_root / f"user_{attachment.user_id}" / attachment.stored_filename).resolve()
    if upload_root not in candidate.parents:
        raise UploadValidationError("Invalid attachment path.")
    return candidate


def delete_attachment_file(attachment: Attachment) -> None:
    """Safely remove the stored file on disk if it exists."""
    try:
        path = get_attachment_path(attachment)
        if path.exists():
            path.unlink()
    except OSError:
        pass
