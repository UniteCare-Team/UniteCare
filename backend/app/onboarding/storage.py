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
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


class StorageValidationError(ValueError):
    """Raised when file validation fails."""


class BaseFileStorage(ABC):
    """Abstract base class for private compliance document storage."""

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

        if mime_type and mime_type.lower() not in ALLOWED_MIME_TYPES:
            raise StorageValidationError(
                f"MIME type '{mime_type}' is not permitted. Allowed: {', '.join(sorted(ALLOWED_MIME_TYPES))}."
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
    ) -> tuple[str, str, int]:
        """Save file bytes privately; returns (storage_path, checksum_sha256, file_size_bytes)."""

    @abstractmethod
    def read_file(self, storage_path: str) -> bytes:
        """Read private file bytes preventing directory traversal."""

    @abstractmethod
    def delete_file(self, storage_path: str) -> bool:
        """Delete private file."""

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

    def save_file(
        self,
        file_content: bytes,
        filename: str,
        application_id: UUID,
    ) -> tuple[str, str, int]:
        """Save file bytes privately; returns (storage_path, checksum_sha256, file_size_bytes)."""
        self.validate_file(filename, file_content)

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

    def read_file(self, storage_path: str) -> bytes:
        """Read private file bytes preventing directory traversal."""
        clean_path = Path(storage_path)
        if ".." in clean_path.parts:
            raise StorageValidationError("Path traversal detected.")

        target = (self._base_dir / clean_path).resolve()
        if not str(target).startswith(str(self._base_dir)):
            raise StorageValidationError(
                "Access outside base storage directory is forbidden."
            )

        if not target.is_file():
            raise FileNotFoundError(f"Stored document at '{storage_path}' not found.")

        with open(target, "rb") as f:
            return f.read()

    def delete_file(self, storage_path: str) -> bool:
        """Delete private file."""
        clean_path = Path(storage_path)
        if ".." in clean_path.parts:
            return False

        target = (self._base_dir / clean_path).resolve()
        if not str(target).startswith(str(self._base_dir)):
            return False

        if target.is_file():
            target.unlink(missing_ok=True)
            return True
        return False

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
    def bucket_name(self) -> str:
        return self._bucket_name

    def _sanitize_key(self, storage_path: str) -> str:
        """Ensure storage key is sanitized and free of path traversal."""
        clean_path = Path(storage_path)
        if ".." in clean_path.parts or storage_path.startswith("/"):
            raise StorageValidationError("Path traversal detected in storage path.")
        return str(clean_path).replace("\\", "/")

    def save_file(
        self,
        file_content: bytes,
        filename: str,
        application_id: UUID,
    ) -> tuple[str, str, int]:
        """Save file bytes privately in Cloudflare R2 bucket."""
        self.validate_file(filename, file_content)

        hasher = hashlib.sha256()
        hasher.update(file_content)
        checksum = hasher.hexdigest()

        ext = Path(filename).suffix.lower()
        file_id = uuid4()
        key = f"applications/{application_id}/{file_id}{ext}"

        # Detect MIME type
        mime_map = {
            ".pdf": "application/pdf",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
        }
        content_type = mime_map.get(ext, "application/octet-stream")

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
        key = self._sanitize_key(storage_path)
        try:
            response = self._client.get_object(
                Bucket=self._bucket_name,
                Key=key,
            )
            return response["Body"].read()
        except Exception as exc:
            raise FileNotFoundError(
                f"Stored document at '{key}' not found in R2: {exc}"
            ) from exc

    def delete_file(self, storage_path: str) -> bool:
        """Delete private object from Cloudflare R2."""
        key = self._sanitize_key(storage_path)
        try:
            self._client.delete_object(
                Bucket=self._bucket_name,
                Key=key,
            )
            return True
        except (OSError, RuntimeError):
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
        """Generate short-lived presigned POST URL with restricted size and MIME type."""
        key = self._sanitize_key(storage_path)
        return self._client.generate_presigned_post(
            Bucket=self._bucket_name,
            Key=key,
            Fields={"Content-Type": mime_type},
            Conditions=[
                ["content-length-range", 1, MAX_FILE_SIZE_BYTES],
                {"Content-Type": mime_type},
            ],
            ExpiresIn=min(expires_in, 3600),
        )
