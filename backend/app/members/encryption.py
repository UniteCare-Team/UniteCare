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
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings, get_settings
from app.onboarding.document_validation import (
    ALLOWED_CANONICAL_MIMES,
    ALLOWED_DOCUMENT_EXTENSIONS,
    MAX_DOCUMENT_FILE_SIZE_BYTES,
    DocumentValidationError,
    detect_document_format_from_bytes,
    inspect_and_validate_document,
)
from app.onboarding.supabase_storage import StorageProviderError, SupabaseFileStorage

ALLOWED_GOV_ID_EXTENSIONS = ALLOWED_DOCUMENT_EXTENSIONS
ALLOWED_GOV_ID_MIMES = ALLOWED_CANONICAL_MIMES
MAX_GOV_ID_FILE_SIZE = MAX_DOCUMENT_FILE_SIZE_BYTES  # 10 MB
NONCE_LENGTH = 12


class GovernmentIDStorageError(DocumentValidationError):
    """Raised when a government ID or supporting document fails validation, encryption, or storage."""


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
                "GOV_ID_ENCRYPTION_SECRET (>= 32 characters) must be configured in staging/production.",
                error_code="DOCUMENT_ENCRYPTION_MISCONFIGURED",
                http_status=503,
                diagnostic_reason="missing_encryption_secret",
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
    file_content: bytes, filename: str | None, mime_type: str | None
) -> tuple[str, str]:
    """Validate size, extension, MIME, and magic bytes before encryption.

    Returns:
        Tuple of (normalized_extension, sha256_hex_of_plaintext).
    """
    validated = inspect_and_validate_document(
        filename=filename,
        file_content=file_content,
        mime_type=mime_type,
        max_size_bytes=MAX_GOV_ID_FILE_SIZE,
        error_cls=GovernmentIDStorageError,
        subject_label="Document",
    )
    return validated.extension, validated.checksum_sha256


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
        raise GovernmentIDStorageError(
            "Encrypted document payload is corrupted.",
            error_code="DOCUMENT_DECRYPTION_FAILED",
            http_status=422,
            diagnostic_reason="corrupted_ciphertext_length",
        )
    _, key = derive_gov_id_key(settings)
    nonce = blob[:NONCE_LENGTH]
    ciphertext = blob[NONCE_LENGTH:]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except Exception as exc:
        raise GovernmentIDStorageError(
            "Failed to decrypt government ID document.",
            error_code="DOCUMENT_DECRYPTION_FAILED",
            http_status=500,
            diagnostic_reason="aes_gcm_decrypt_failed",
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

    def _get_supabase_storage(self) -> SupabaseFileStorage:
        return SupabaseFileStorage(settings=self._settings)

    def save_encrypted(
        self,
        *,
        user_id: uuid.UUID,
        file_content: bytes,
        filename: str | None,
        mime_type: str | None,
    ) -> dict[str, object]:
        """Validate plaintext bytes, encrypt with AES-256-GCM, and store privately.

        Uploads the encrypted `.enc` payload to Supabase Storage using the
        validated canonical document MIME type (`application/pdf`, `image/png`,
        or `image/jpeg`) so private buckets restricting MIME types strictly to
        PDF/PNG/JPEG accept the encrypted object without weakening encryption.
        """
        validated = inspect_and_validate_document(
            filename=filename,
            file_content=file_content,
            mime_type=mime_type,
            max_size_bytes=MAX_GOV_ID_FILE_SIZE,
            error_cls=GovernmentIDStorageError,
            subject_label="Document",
        )
        aad = f"gov-id:{user_id}".encode()
        key_id, encrypted_blob = encrypt_gov_id_bytes(
            file_content, aad=aad, settings=self._settings
        )

        storage_key = f"{user_id}/{uuid.uuid4().hex}.enc"
        if self._backend == "supabase":
            storage = self._get_supabase_storage()
            storage.save_raw_bytes(
                storage_path=f"identity-kyc/{storage_key}",
                file_content=encrypted_blob,
                content_type=validated.canonical_mime,
            )
        else:
            target_path = self._resolve_safe_path(storage_key)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(encrypted_blob)

        return {
            "storage_key": storage_key,
            "safe_filename": validated.safe_filename,
            "mime_type": validated.canonical_mime,
            "file_size": validated.size_bytes,
            "checksum_sha256": validated.checksum_sha256,
            "encryption_key_id": key_id,
        }

    def read_decrypted(self, *, user_id: uuid.UUID, storage_key: str) -> bytes:
        """Read, decrypt, and validate a stored private document."""
        if self._backend == "supabase":
            storage = self._get_supabase_storage()
            try:
                encrypted_blob = storage.read_file(f"identity-kyc/{storage_key}")
            except FileNotFoundError as exc:
                raise GovernmentIDStorageError(
                    "Document file not found in private storage.",
                    error_code="DOCUMENT_NOT_FOUND",
                    http_status=404,
                    diagnostic_reason="object_not_found",
                ) from exc
        else:
            target_path = self._resolve_safe_path(storage_key)
            if not target_path.exists():
                raise GovernmentIDStorageError(
                    "Document file not found in private storage.",
                    error_code="DOCUMENT_NOT_FOUND",
                    http_status=404,
                    diagnostic_reason="object_not_found",
                )
            encrypted_blob = target_path.read_bytes()

        aad = f"gov-id:{user_id}".encode()
        plaintext = decrypt_gov_id_bytes(
            encrypted_blob, aad=aad, settings=self._settings
        )
        if detect_document_format_from_bytes(plaintext) is None:
            raise GovernmentIDStorageError(
                "Decrypted document content is invalid or not a supported format.",
                error_code="DOCUMENT_CORRUPTED",
                http_status=422,
                diagnostic_reason="decrypted_invalid_format",
            )
        return plaintext

    def delete(self, storage_key: str) -> None:
        """Permanently delete a stored encrypted government ID document."""
        if self._backend == "supabase":
            try:
                storage = self._get_supabase_storage()
                storage.delete_file(f"identity-kyc/{storage_key}")
            except StorageProviderError:
                pass
        else:
            target_path = self._resolve_safe_path(storage_key)
            if target_path.exists():
                target_path.unlink()
