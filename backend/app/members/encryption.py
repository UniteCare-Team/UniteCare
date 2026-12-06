"""AES-256-GCM encryption, ID number masking/hashing, and private storage for Government ID documents.

Supports both:
- Supabase private bucket storage (`UNITECARE_DOCUMENT_STORAGE_BACKEND=supabase`) for Render/cloud deployments
- Local disk storage (`UNITECARE_DOCUMENT_STORAGE_BACKEND=local`) for local dev & automated tests

In production/staging, requires a dedicated `GOV_ID_ENCRYPTION_SECRET` (>= 32 chars) and fails closed
rather than falling back to shared/weak secrets.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import quote

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings, get_settings

ALLOWED_GOV_ID_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
ALLOWED_GOV_ID_MIMES = {"application/pdf", "image/png", "image/jpeg"}
MAX_GOV_ID_FILE_SIZE = 5 * 1024 * 1024  # 5 MB per side
NONCE_LENGTH = 12


class GovernmentIDStorageError(ValueError):
    """Raised when a government ID file fails validation, encryption, or storage."""


def derive_gov_id_key(settings: Settings | None = None) -> tuple[str, bytes]:
    """Derive a 32-byte AES-256 key from configured secrets.

    Fails closed in production/staging if a dedicated >=32-char GOV_ID_ENCRYPTION_SECRET
    is not configured.
    """
    cfg = settings or get_settings()
    dedicated = (cfg.gov_id_encryption_secret or "").strip()
    if cfg.is_production or cfg.is_staging:
        if len(dedicated) < 32:
            raise GovernmentIDStorageError(
                "GOV_ID_ENCRYPTION_SECRET (>= 32 characters) must be configured in staging/production."
            )
        key_id = "v1-env"
        secret = dedicated
    elif dedicated:
        key_id = "v1-env"
        secret = dedicated
    else:
        key_id = "v1-dev-derived"
        secret = cfg.otp_hmac_secret

    key_bytes = hashlib.sha256(f"unitecare-gov-id-aes256:{secret}".encode()).digest()
    return key_id, key_bytes


def mask_document_number(raw_number: str | None) -> str | None:
    """Return a privacy-preserving masked document number (only last 4 alphanumeric chars visible)."""
    if not raw_number:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9]", "", raw_number.strip().upper())
    if not cleaned:
        return None
    if len(cleaned) <= 4:
        return "X" * len(cleaned)
    return f"{'X' * (len(cleaned) - 4)}{cleaned[-4:]}"


def hash_document_number(
    raw_number: str | None, settings: Settings | None = None
) -> str | None:
    """Compute a non-reversible HMAC-SHA256 digest of a normalized document number."""
    if not raw_number:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9]", "", raw_number.strip().upper())
    if not cleaned:
        return None
    _, key_bytes = derive_gov_id_key(settings)
    return hmac.new(key_bytes, cleaned.encode("utf-8"), hashlib.sha256).hexdigest()


def validate_gov_id_file(
    file_content: bytes, filename: str, mime_type: str
) -> tuple[str, str]:
    """Validate size, extension, MIME, and magic bytes before encryption.

    Returns:
        Tuple of (normalized_extension, sha256_hex_of_plaintext).
    """
    if not file_content:
        raise GovernmentIDStorageError("Government ID document file cannot be empty.")
    if len(file_content) > MAX_GOV_ID_FILE_SIZE:
        raise GovernmentIDStorageError(
            f"Government ID document exceeds maximum allowed size of {MAX_GOV_ID_FILE_SIZE // (1024 * 1024)} MB."
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_GOV_ID_EXTENSIONS:
        raise GovernmentIDStorageError(
            f"Unsupported document format '{ext}'. Allowed formats: PDF, PNG, JPG, JPEG."
        )
    if mime_type not in ALLOWED_GOV_ID_MIMES:
        raise GovernmentIDStorageError(
            f"Unsupported MIME type '{mime_type}'. Allowed types: PDF, PNG, JPEG."
        )

    # Magic-byte header verification before encryption
    if ext == ".pdf" and not file_content.startswith(b"%PDF"):
        raise GovernmentIDStorageError(
            "Invalid PDF document content: header signature missing."
        )
    if ext == ".png" and not file_content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise GovernmentIDStorageError(
            "Invalid PNG image content: header signature missing."
        )
    if ext in {".jpg", ".jpeg"} and not file_content.startswith(b"\xff\xd8\xff"):
        raise GovernmentIDStorageError(
            "Invalid JPEG image content: header signature missing."
        )

    checksum = hashlib.sha256(file_content).hexdigest()
    return ext, checksum


def encrypt_gov_id_bytes(
    plaintext: bytes,
    *,
    aad: bytes,
    settings: Settings | None = None,
) -> tuple[str, bytes]:
    """Encrypt document bytes using AES-256-GCM with associated data binding."""
    key_id, key = derive_gov_id_key(settings)
    nonce = os.urandom(NONCE_LENGTH)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return key_id, nonce + ciphertext


def decrypt_gov_id_bytes(
    blob: bytes,
    *,
    aad: bytes,
    settings: Settings | None = None,
) -> bytes:
    """Decrypt AES-256-GCM encrypted government ID bytes."""
    if len(blob) <= NONCE_LENGTH:
        raise GovernmentIDStorageError("Encrypted document payload is corrupted.")
    _, key = derive_gov_id_key(settings)
    nonce = blob[:NONCE_LENGTH]
    ciphertext = blob[NONCE_LENGTH:]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except Exception as exc:
        raise GovernmentIDStorageError(
            "Failed to decrypt government ID document."
        ) from exc


class PrivateGovernmentIDStore:
    """Private encrypted storage for government ID documents.

    Automatically uses Supabase private object storage when
    `UNITECARE_DOCUMENT_STORAGE_BACKEND=supabase` (Render production/staging),
    or local encrypted disk storage in `local` mode. Never exposes public URLs.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._backend = (
            (self._settings.document_storage_backend or "local").strip().lower()
        )
        self._root = (
            Path(self._settings.document_storage_dir).resolve() / "identity-kyc"
        )
        if self._backend != "supabase":
            self._root.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        full_path = (self._root / storage_key).resolve()
        if not full_path.is_relative_to(self._root):
            raise GovernmentIDStorageError("Invalid storage key path.")
        return full_path

    def _supabase_headers(self) -> tuple[str, str, dict[str, str]]:
        from app.onboarding.supabase_storage import (
            _normalize_supabase_key,
            classify_supabase_key,
        )

        if (
            not self._settings.supabase_url
            or not self._settings.supabase_service_role_key
        ):
            raise GovernmentIDStorageError(
                "Supabase private storage credentials are not configured."
            )
        base_url = self._settings.supabase_url.rstrip("/")
        bucket = self._settings.supabase_storage_bucket.strip()
        service_key = _normalize_supabase_key(self._settings.supabase_service_role_key)
        key_format, send_bearer = classify_supabase_key(service_key)
        if key_format in {"invalid_publishable", "invalid_anon_jwt"}:
            raise GovernmentIDStorageError(
                "Supabase storage requires a backend service-role or sb_secret key."
            )
        headers: dict[str, str] = {"apikey": service_key}
        if send_bearer:
            headers["Authorization"] = f"Bearer {service_key}"
        return base_url, bucket, headers

    def save_encrypted(
        self,
        *,
        user_id: uuid.UUID,
        file_content: bytes,
        filename: str,
        mime_type: str,
    ) -> dict[str, object]:
        """Validate, encrypt with AES-256-GCM, and store privately."""
        _ext, checksum = validate_gov_id_file(file_content, filename, mime_type)
        aad = f"gov-id:{user_id}".encode()
        key_id, encrypted_blob = encrypt_gov_id_bytes(
            file_content, aad=aad, settings=self._settings
        )

        storage_key = f"{user_id}/{uuid.uuid4().hex}.enc"
        if self._backend == "supabase":
            base_url, bucket, headers = self._supabase_headers()
            object_path = quote(f"identity-kyc/{storage_key}", safe="/")
            url = f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/{object_path}"
            req = urllib.request.Request(
                url,
                data=encrypted_blob,
                headers={
                    **headers,
                    "Content-Type": "application/octet-stream",
                    "x-upsert": "false",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=15.0) as resp:
                    if resp.status >= 400:
                        raise GovernmentIDStorageError(
                            "Failed to store encrypted government ID in private bucket."
                        )
            except urllib.error.URLError as exc:
                raise GovernmentIDStorageError(
                    "Private document storage is temporarily unavailable."
                ) from exc
        else:
            target_path = self._resolve_safe_path(storage_key)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(encrypted_blob)

        return {
            "storage_key": storage_key,
            "mime_type": mime_type,
            "file_size": len(file_content),
            "checksum_sha256": checksum,
            "encryption_key_id": key_id,
        }

    def read_decrypted(self, *, user_id: uuid.UUID, storage_key: str) -> bytes:
        """Read and decrypt a stored government ID document."""
        if self._backend == "supabase":
            base_url, bucket, headers = self._supabase_headers()
            object_path = quote(f"identity-kyc/{storage_key}", safe="/")
            url = f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/{object_path}"
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=15.0) as resp:
                    encrypted_blob = resp.read()
            except urllib.error.URLError as exc:
                raise GovernmentIDStorageError(
                    "Government ID document could not be retrieved from private storage."
                ) from exc
        else:
            target_path = self._resolve_safe_path(storage_key)
            if not target_path.exists():
                raise GovernmentIDStorageError("Government ID document file not found.")
            encrypted_blob = target_path.read_bytes()

        aad = f"gov-id:{user_id}".encode()
        return decrypt_gov_id_bytes(encrypted_blob, aad=aad, settings=self._settings)

    def delete(self, storage_key: str) -> None:
        """Permanently delete a stored encrypted government ID document."""
        if self._backend == "supabase":
            base_url, bucket, headers = self._supabase_headers()
            object_path = quote(f"identity-kyc/{storage_key}", safe="/")
            url = f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/{object_path}"
            req = urllib.request.Request(url, headers=headers, method="DELETE")
            try:
                with urllib.request.urlopen(req, timeout=15.0):
                    pass
            except urllib.error.URLError:
                pass
        else:
            target_path = self._resolve_safe_path(storage_key)
            if target_path.exists():
                target_path.unlink()
