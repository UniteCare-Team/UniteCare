"""Private file storage adapter for application compliance documents."""

import hashlib
import os
from pathlib import Path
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


class LocalDiskFileStorage:
    """Secure private filesystem storage adapter for document management."""

    def __init__(
        self, base_directory: Path | str | None = None, settings: Settings | None = None
    ) -> None:
        self._settings = settings or get_settings()
        if base_directory is not None:
            self._base_dir = Path(base_directory).resolve()
        else:
            # Default to backend/storage/documents or configured storage
            self._base_dir = Path(
                getattr(self._settings, "document_storage_dir", "storage/documents")
            ).resolve()

        self._base_dir.mkdir(parents=True, exist_ok=True)

    @property
    def base_directory(self) -> Path:
        return self._base_dir

    def validate_file(
        self, filename: str, content: bytes, mime_type: str | None = None
    ) -> None:
        """Validate file size, extension, and content."""
        if not content:
            raise StorageValidationError("File content cannot be empty.")

        if len(content) > MAX_FILE_SIZE_BYTES:
            raise StorageValidationError(
                f"File size ({len(content)} bytes) exceeds maximum permitted limit of {MAX_FILE_SIZE_BYTES} bytes (10MB)."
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

        # Basic magic bytes validation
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
        # Sanitize against path traversal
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
