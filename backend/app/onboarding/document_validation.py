"""Shared server-side document format, signature, MIME, and size validation.

Used consistently by private NGO compliance document uploads, volunteer
application supporting documents, and AES-256-GCM encrypted government IDs.
Never trusts client-supplied filenames or MIME headers alone; always inspects
actual plaintext file signatures before encryption or storage.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

MAX_DOCUMENT_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_DOCUMENT_FILE_SIZE_MB = MAX_DOCUMENT_FILE_SIZE_BYTES // (1024 * 1024)

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
ALLOWED_CANONICAL_MIMES = {"application/pdf", "image/png", "image/jpeg"}

EXTENSION_TO_CANONICAL_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

CANONICAL_MIME_TO_DEFAULT_EXTENSION: dict[str, str] = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
}

MIME_ALIAS_TO_CANONICAL: dict[str, str] = {
    "application/pdf": "application/pdf",
    "application/x-pdf": "application/pdf",
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
    "image/pjpeg": "image/jpeg",
    "image/png": "image/png",
    "image/x-png": "image/png",
}

GENERIC_BROWSER_MIMES = {
    "",
    "application/octet-stream",
    "binary/octet-stream",
    "application/x-unknown",
    "unknown/unknown",
}

_ACCEPTED_FORMATS_HINT = (
    f"Accepted formats: PDF (.pdf), PNG (.png), and JPEG (.jpg, .jpeg) "
    f"up to {MAX_DOCUMENT_FILE_SIZE_MB} MB."
)


class DocumentValidationError(ValueError):
    """Structured document validation error carrying internal diagnostic code and safe message."""

    error_code: str = "DOCUMENT_VALIDATION_ERROR"
    http_status: int = 400
    diagnostic_reason: str = "validation_failed"

    def __init__(
        self,
        user_message: str,
        *,
        error_code: str = "DOCUMENT_VALIDATION_ERROR",
        http_status: int = 400,
        diagnostic_reason: str = "validation_failed",
    ) -> None:
        self.user_message = user_message
        self.error_code = error_code
        self.http_status = http_status
        self.diagnostic_reason = diagnostic_reason
        super().__init__(user_message)


@dataclass(frozen=True, slots=True)
class ValidatedDocument:
    """Validated file metadata derived from plaintext content inspection."""

    safe_filename: str
    extension: str
    canonical_mime: str
    checksum_sha256: str
    size_bytes: int


def sanitize_document_filename(
    raw_filename: str | None, *, default_extension: str = ""
) -> str:
    """Strip directory traversal, control chars, and quotes from an uploaded filename."""
    cleaned = (raw_filename or "").replace("\\", "/").strip()
    leaf = Path(cleaned).name if cleaned else ""
    leaf = re.sub(r'[\x00-\x1f\x7f"<>|:*?]', "_", leaf).strip(" .")
    if not leaf:
        stem = "document"
        ext = default_extension
    else:
        parsed = Path(leaf)
        ext = parsed.suffix.lower()
        stem = parsed.stem.strip(" .") or "document"
        if not ext and default_extension:
            ext = default_extension
    stem = stem[:160]
    return f"{stem}{ext}"


def detect_document_format_from_bytes(content: bytes) -> tuple[str, str, str] | None:
    """Inspect magic-byte signatures and return (default_ext, canonical_mime, human_label)."""
    if content.startswith(b"%PDF-"):
        return ".pdf", "application/pdf", "PDF"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png", "PNG"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg", "JPEG"
    return None


def normalize_declared_mime(mime_type: str | None) -> str:
    """Strip MIME parameters and lowercase safely."""
    if not mime_type:
        return ""
    return mime_type.split(";", 1)[0].strip().lower()


def inspect_and_validate_document(
    *,
    filename: str | None,
    file_content: bytes,
    mime_type: str | None = None,
    max_size_bytes: int = MAX_DOCUMENT_FILE_SIZE_BYTES,
    error_cls: type[DocumentValidationError] = DocumentValidationError,
    subject_label: str = "Document",
) -> ValidatedDocument:
    """Validate size, extension, declared MIME, and actual magic-byte signature.

    Handles missing or generic browser MIME types (e.g., ``""`` or
    ``"application/octet-stream"``) safely by relying on server-side content
    inspection and extension consistency.
    """
    if not file_content:
        raise error_cls(
            f"{subject_label} content cannot be empty. {_ACCEPTED_FORMATS_HINT}",
            error_code="DOCUMENT_MISSING_FILE",
            http_status=400,
            diagnostic_reason="missing_or_empty_file",
        )

    if len(file_content) > max_size_bytes:
        limit_mb = max_size_bytes // (1024 * 1024)
        raise error_cls(
            f"{subject_label} file size ({len(file_content)} bytes) exceeds maximum permitted limit of {limit_mb} MB. {_ACCEPTED_FORMATS_HINT}",
            error_code="DOCUMENT_TOO_LARGE",
            http_status=413,
            diagnostic_reason="file_too_large",
        )

    raw_leaf = Path((filename or "").replace("\\", "/").strip()).name
    ext = Path(raw_leaf).suffix.lower() if raw_leaf else ""
    if ext and ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise error_cls(
            f"File extension '{ext}' is not permitted. {_ACCEPTED_FORMATS_HINT}",
            error_code="DOCUMENT_UNSUPPORTED_FORMAT",
            http_status=415,
            diagnostic_reason=f"unsupported_extension:{ext}",
        )

    normalized_mime = normalize_declared_mime(mime_type)
    canonical_declared_mime: str | None = None
    if normalized_mime not in GENERIC_BROWSER_MIMES:
        canonical_declared_mime = MIME_ALIAS_TO_CANONICAL.get(normalized_mime)
        if canonical_declared_mime is None:
            raise error_cls(
                f"MIME type '{normalized_mime}' is not permitted. {_ACCEPTED_FORMATS_HINT}",
                error_code="DOCUMENT_UNSUPPORTED_FORMAT",
                http_status=415,
                diagnostic_reason=f"unsupported_mime_type:{normalized_mime}",
            )

    detected = detect_document_format_from_bytes(file_content)
    if detected is None:
        if ext == ".pdf":
            raise error_cls(
                f"Invalid PDF document content: header signature missing. {_ACCEPTED_FORMATS_HINT}",
                error_code="DOCUMENT_INVALID_SIGNATURE",
                http_status=422,
                diagnostic_reason="invalid_pdf_signature",
            )
        if ext == ".png":
            raise error_cls(
                f"Invalid PNG image content: header signature missing. {_ACCEPTED_FORMATS_HINT}",
                error_code="DOCUMENT_INVALID_SIGNATURE",
                http_status=422,
                diagnostic_reason="invalid_png_signature",
            )
        if ext in {".jpg", ".jpeg"}:
            raise error_cls(
                f"Invalid JPEG image content: header signature missing. {_ACCEPTED_FORMATS_HINT}",
                error_code="DOCUMENT_INVALID_SIGNATURE",
                http_status=422,
                diagnostic_reason="invalid_jpeg_signature",
            )
        raise error_cls(
            f"Unsupported or corrupted document content. {_ACCEPTED_FORMATS_HINT}",
            error_code="DOCUMENT_UNSUPPORTED_FORMAT",
            http_status=415,
            diagnostic_reason="unrecognized_file_signature",
        )

    detected_ext, detected_mime, detected_label = detected

    if ext and EXTENSION_TO_CANONICAL_MIME[ext] != detected_mime:
        raise error_cls(
            f"File extension '{ext}' does not match the actual {detected_label} document content. {_ACCEPTED_FORMATS_HINT}",
            error_code="DOCUMENT_EXTENSION_CONTENT_MISMATCH",
            http_status=422,
            diagnostic_reason=f"extension_content_mismatch:{ext}->{detected_mime}",
        )

    if canonical_declared_mime is not None and canonical_declared_mime != detected_mime:
        raise error_cls(
            f"MIME type '{normalized_mime}' does not match file extension '{ext or detected_ext}' ({detected_label} content). {_ACCEPTED_FORMATS_HINT}",
            error_code="DOCUMENT_EXTENSION_CONTENT_MISMATCH",
            http_status=422,
            diagnostic_reason=f"mime_content_mismatch:{canonical_declared_mime}->{detected_mime}",
        )

    resolved_ext = ext or detected_ext
    safe_name = sanitize_document_filename(filename, default_extension=resolved_ext)
    checksum = hashlib.sha256(file_content).hexdigest()
    return ValidatedDocument(
        safe_filename=safe_name,
        extension=resolved_ext,
        canonical_mime=detected_mime,
        checksum_sha256=checksum,
        size_bytes=len(file_content),
    )
