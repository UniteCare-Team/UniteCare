"""Private file storage adapter for application compliance documents.

Supports:
1. Local disk storage (for development, CI, and test environments).
2. Cloudflare R2 / S3-compatible private object storage (for staging and production).
"""

import hashlib
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from app.core.config import Settings, get_settings

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
}
EXTENSION_TO_ALLOWED_MIMES: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
}
EXTENSION_TO_CANONICAL_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


class StorageValidationError(ValueError):
    """Raised when file validation fails."""


class BaseFileStorage(ABC):
    """Abstract base class for private compliance document storage."""

    @property
    def provider_name(self) -> str:
        """Logical storage provider identifier."""
        return "local"

    @property
    def bucket_name(self) -> str | None:
        """Private bucket name when using object storage, else None."""
        return None

    def validate_file(
        self, filename: str, content: bytes, mime_type: str | None = None
    ) -> None:
        """Validate file size, extension, MIME type, and magic bytes."""
        if not content:
            raise StorageValidationError("File content cannot be empty.")

        if len(content) > MAX_FILE_SIZE_BYTES:
            raise StorageValidationError(
                f"File size ({len(content)} bytes) exceeds maximum permitted limit "
                f"of {MAX_FILE_SIZE_BYTES} bytes (10MB)."
            )

        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise StorageValidationError(
                f"File extension '{ext}' is not permitted. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
            )

        if mime_type:
            normalized_mime = mime_type.split(";")[0].strip().lower()
            if normalized_mime not in ALLOWED_MIME_TYPES:
                raise StorageValidationError(
                    f"MIME type '{mime_type}' is not permitted. Allowed: {', '.join(sorted(ALLOWED_MIME_TYPES))}."
                )
            if normalized_mime not in EXTENSION_TO_ALLOWED_MIMES[ext]:
                raise StorageValidationError(
                    f"MIME type '{normalized_mime}' does not match file extension '{ext}'."
                )

        # Magic bytes validation
        if ext == ".pdf" and not content.startswith(b"%PDF-"):
            raise StorageValidationError(
                "Invalid PDF document content: header signature missing."
            )
        if ext == ".png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise StorageValidationError(
                "Invalid PNG image content: header signature missing."
            )
        if ext in (".jpg", ".jpeg") and not (
            content.startswith(b"\xff\xd8\xff")
            or b"JFIF" in content[:32]
            or b"Exif" in content[:32]
        ):
            raise StorageValidationError(
                "Invalid JPEG image content: header signature missing."
            )

    @abstractmethod
    def save_file(
        self,
        file_content: bytes,
        filename: str,
        application_id: UUID,
        mime_type: str | None = None,
    ) -> tuple[str, str, int]:
        """Save file bytes privately; returns (storage_path, checksum_sha256, file_size_bytes)."""

    @abstractmethod
    def read_file(self, storage_path: str) -> bytes:
        """Read private file bytes preventing directory traversal."""

    @abstractmethod
    def delete_file(self, storage_path: str) -> bool:
        """Delete private file."""

    @abstractmethod
    def object_exists(self, storage_path: str) -> bool:
        """Return True if the private stored object exists."""

    @abstractmethod
    def generate_presigned_download_url(
        self,
        storage_path: str,
        filename: str | None = None,
        expires_in: int = 900,
    ) -> str | None:
        """Generate short-lived restricted presigned URL for downloading a file."""

    @abstractmethod
    def generate_presigned_upload_url(
        self,
        storage_path: str,
        mime_type: str,
        expires_in: int = 900,
    ) -> dict[str, Any] | None:
        """Generate short-lived restricted presigned URL/post for uploading a file."""


class LocalDiskFileStorage(BaseFileStorage):
    """Secure private filesystem storage adapter for document management."""

    def __init__(
        self, base_directory: Path | str | None = None, settings: Settings | None = None
    ) -> None:
        self._settings = settings or get_settings()
        if base_directory is not None:
            self._base_dir = Path(base_directory).resolve()
        else:
            self._base_dir = Path(
                getattr(self._settings, "document_storage_dir", "storage/documents")
            ).resolve()

        self._base_dir.mkdir(parents=True, exist_ok=True)

    @property
    def base_directory(self) -> Path:
        return self._base_dir

    @property
    def provider_name(self) -> str:
        return "local"

    @property
    def bucket_name(self) -> str | None:
        return None

    def save_file(
        self,
        file_content: bytes,
        filename: str,
        application_id: UUID,
        mime_type: str | None = None,
    ) -> tuple[str, str, int]:
        """Save file bytes privately; returns (storage_path, checksum_sha256, file_size_bytes)."""
        self.validate_file(filename, file_content, mime_type=mime_type)

        # Compute SHA-256
        hasher = hashlib.sha256()
        hasher.update(file_content)
        checksum = hasher.hexdigest()

        # Sanitize extension and create unguessable path
        ext = Path(filename).suffix.lower()
        file_id = uuid4()
        app_dir = self._base_dir / str(application_id)
        app_dir.mkdir(parents=True, exist_ok=True)

        target_path = app_dir / f"{file_id}{ext}"

        # Write atomically
        temp_path = app_dir / f".tmp_{file_id}{ext}"
        with open(temp_path, "wb") as f:
            f.write(file_content)

        os.replace(temp_path, target_path)

        relative_storage_path = f"{application_id}/{file_id}{ext}"
        return relative_storage_path, checksum, len(file_content)

    def _sanitize_local_path(self, storage_path: str) -> Path:
        """Sanitize storage path against directory traversal and absolute path attacks."""
        if not storage_path or not storage_path.strip():
            raise StorageValidationError("Storage path cannot be empty.")
        normalized = storage_path.replace("\\", "/").strip()
        if normalized.startswith("/"):
            raise StorageValidationError(
                "Absolute paths not permitted in storage path."
            )
        parts = [p for p in normalized.split("/") if p]
        if any(p in ("..", ".") for p in parts) or ".." in normalized:
            raise StorageValidationError("Path traversal detected in storage path.")
        target = (self._base_dir / "/".join(parts)).resolve()
        if not str(target).startswith(str(self._base_dir)):
            raise StorageValidationError(
                "Access outside base storage directory is forbidden."
            )
        return target

    def read_file(self, storage_path: str) -> bytes:
        """Read private file bytes preventing directory traversal."""
        target = self._sanitize_local_path(storage_path)

        if not target.is_file():
            raise FileNotFoundError(f"Stored document at '{storage_path}' not found.")

        with open(target, "rb") as f:
            return f.read()

    def delete_file(self, storage_path: str) -> bool:
        """Delete private file."""
        try:
            target = self._sanitize_local_path(storage_path)
        except StorageValidationError:
            return False

        if target.is_file():
            target.unlink(missing_ok=True)
            return True
        return False

    def object_exists(self, storage_path: str) -> bool:
        """Return True if stored private file exists on disk."""
        try:
            target = self._sanitize_local_path(storage_path)
        except StorageValidationError:
            return False
        return target.is_file()

    def generate_presigned_download_url(
        self,
        storage_path: str,
        filename: str | None = None,
        expires_in: int = 900,
    ) -> str | None:
        """Local disk storage does not generate cloud presigned URLs."""
        return None

    def generate_presigned_upload_url(
        self,
        storage_path: str,
        mime_type: str,
        expires_in: int = 900,
    ) -> dict[str, Any] | None:
        """Local disk storage does not generate cloud presigned URLs."""
        return None


class S3CloudflareR2FileStorage(BaseFileStorage):
    """Cloudflare R2 private S3-compatible object storage adapter.

    Enforces:
    - Private bucket isolation (never publicly readable).
    - Short-lived restricted presigned URLs for upload and download.
    - Path traversal and collision prevention via deterministic UUID prefixes.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        s3_client: Any | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._bucket_name = self._settings.r2_bucket_name or "unitecare-documents"

        if s3_client is not None:
            self._client = s3_client
        else:
            import boto3
            from botocore.config import Config

            endpoint_url = self._settings.r2_endpoint_url
            if not endpoint_url and self._settings.r2_account_id:
                endpoint_url = (
                    f"https://{self._settings.r2_account_id}.r2.cloudflarestorage.com"
                )

            s3_config = Config(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
            )

            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=self._settings.r2_access_key_id,
                aws_secret_access_key=self._settings.r2_secret_access_key,
                region_name=self._settings.r2_region or "auto",
                config=s3_config,
            )

    @property
    def provider_name(self) -> str:
        return "r2"

    @property
    def bucket_name(self) -> str:
        return self._bucket_name

    def _sanitize_key(self, storage_path: str) -> str:
        """Ensure storage key is sanitized and free of path traversal."""
        if not storage_path or not storage_path.strip():
            raise StorageValidationError("Storage key cannot be empty.")
        normalized = storage_path.replace("\\", "/").strip()
        if normalized.startswith("/"):
            raise StorageValidationError("Absolute paths not permitted in storage key.")
        parts = [p for p in normalized.split("/") if p]
        if any(p in ("..", ".") for p in parts) or ".." in normalized:
            raise StorageValidationError("Path traversal detected in storage key.")
        return "/".join(parts)

    def save_file(
        self,
        file_content: bytes,
        filename: str,
        application_id: UUID,
        mime_type: str | None = None,
    ) -> tuple[str, str, int]:
        """Save file bytes privately in Cloudflare R2 bucket."""
        self.validate_file(filename, file_content, mime_type=mime_type)

        hasher = hashlib.sha256()
        hasher.update(file_content)
        checksum = hasher.hexdigest()

        ext = Path(filename).suffix.lower()
        file_id = uuid4()
        key = f"applications/{application_id}/{file_id}{ext}"

        content_type = EXTENSION_TO_CANONICAL_MIME.get(ext, "application/octet-stream")

        self._client.put_object(
            Bucket=self._bucket_name,
            Key=key,
            Body=file_content,
            ContentType=content_type,
            Metadata={
                "application_id": str(application_id),
                "checksum_sha256": checksum,
                "original_filename": filename,
            },
        )

        return key, checksum, len(file_content)

    def read_file(self, storage_path: str) -> bytes:
        """Read private file bytes from Cloudflare R2."""
        from botocore.exceptions import BotoCoreError, ClientError

        key = self._sanitize_key(storage_path)
        try:
            response = self._client.get_object(
                Bucket=self._bucket_name,
                Key=key,
            )
            return response["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            exc_str = str(exc)
            if "NoSuchKey" in exc_str or "404" in exc_str or "NotFound" in exc_str:
                raise FileNotFoundError(
                    f"Stored document at '{key}' not found in R2."
                ) from None
            raise StorageValidationError(
                f"Failed to retrieve document at '{key}' from storage."
            ) from None

    def delete_file(self, storage_path: str) -> bool:
        """Delete private object from Cloudflare R2."""
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            key = self._sanitize_key(storage_path)
        except StorageValidationError:
            return False
        try:
            self._client.delete_object(
                Bucket=self._bucket_name,
                Key=key,
            )
            return True
        except BotoCoreError, ClientError, OSError:
            return False

    def object_exists(self, storage_path: str) -> bool:
        """Return True if object exists in private R2 bucket."""
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            key = self._sanitize_key(storage_path)
        except StorageValidationError:
            return False
        try:
            self._client.head_object(Bucket=self._bucket_name, Key=key)
            return True
        except BotoCoreError, ClientError, OSError:
            return False

    def generate_presigned_download_url(
        self,
        storage_path: str,
        filename: str | None = None,
        expires_in: int = 900,
    ) -> str | None:
        """Generate short-lived (default 15-minute) presigned download URL."""
        key = self._sanitize_key(storage_path)
        params: dict[str, str] = {
            "Bucket": self._bucket_name,
            "Key": key,
        }
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'

        return self._client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=min(expires_in, 3600),
        )

    def generate_presigned_upload_url(
        self,
        storage_path: str,
        mime_type: str,
        expires_in: int = 900,
    ) -> dict[str, Any] | None:
        """Generate short-lived restricted presigned PUT URL for uploading a file to Cloudflare R2.

        NOTE: Reserved for future direct-upload work packages. The current authoritative
        production workflow is server-mediated via save_file(), which enforces synchronous
        magic-byte validation, MIME verification, 10MB size limits, and org authorization.
        """
        key = self._sanitize_key(storage_path)
        url = self._client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self._bucket_name,
                "Key": key,
                "ContentType": mime_type,
            },
            ExpiresIn=min(expires_in, 3600),
        )
        return {
            "url": url,
            "method": "PUT",
            "headers": {"Content-Type": mime_type},
            "storage_key": key,
        }
