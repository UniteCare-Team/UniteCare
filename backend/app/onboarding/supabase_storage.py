"""Private Supabase Storage adapter for NGO compliance documents.

Uses the Supabase Storage HTTP API from the trusted backend only. The bucket must
remain private; service-role credentials must never be exposed to browser clients.
"""

import hashlib
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

from app.core.config import Settings, get_settings
from app.onboarding.storage import LocalDiskFileStorage, StorageValidationError


class StorageProviderError(RuntimeError):
    """Raised when the remote storage provider cannot complete an operation."""


class SupabaseFileStorage(LocalDiskFileStorage):
    """Supabase-backed private object storage implementing FileStorageService."""

    def __init__(self, settings: Settings | None = None) -> None:
        # Reuse the exact same file validation rules without creating local folders.
        self._settings = settings or get_settings()
        if (
            not self._settings.supabase_url
            or not self._settings.supabase_service_role_key
        ):
            raise ValueError("Supabase Storage credentials are not configured.")
        self._base_url = self._settings.supabase_url.rstrip("/")
        self._service_key = self._settings.supabase_service_role_key
        self._bucket = self._settings.supabase_storage_bucket

    def _object_url(self, storage_path: str) -> str:
        clean_path = Path(storage_path)
        if clean_path.is_absolute() or not clean_path.parts or ".." in clean_path.parts:
            raise StorageValidationError("Invalid storage path.")
        safe_path = quote("/".join(clean_path.parts), safe="/")
        bucket = quote(self._bucket, safe="")
        return f"{self._base_url}/storage/v1/object/{bucket}/{safe_path}"

    def _request(
        self,
        method: str,
        url: str,
        content: bytes | None = None,
        content_type: str | None = None,
    ) -> bytes:
        headers = {
            "apikey": self._service_key,
            "Authorization": f"Bearer {self._service_key}",
        }
        if content is not None:
            headers["Content-Type"] = content_type or "application/octet-stream"
        request = Request(url, data=content, headers=headers, method=method)
        try:
            with urlopen(request, timeout=20) as response:
                return response.read()
        except HTTPError as exc:
            # Do not return provider response bodies; they may contain internal details.
            if method == "DELETE" and exc.code == 404:
                return b""
            raise StorageProviderError(
                f"Supabase Storage request failed with HTTP {exc.code}."
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise StorageProviderError(
                "Supabase Storage is temporarily unavailable."
            ) from exc

    def save_file(
        self, file_content: bytes, filename: str, application_id: UUID
    ) -> tuple[str, str, int]:
        self.validate_file(filename, file_content)
        checksum = hashlib.sha256(file_content).hexdigest()
        extension = Path(filename).suffix.lower()
        storage_path = f"{application_id}/{uuid4()}{extension}"
        content_type = {
            ".pdf": "application/pdf",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
        }[extension]
        self._request(
            "POST",
            self._object_url(storage_path),
            file_content,
            content_type,
        )
        return storage_path, checksum, len(file_content)

    def read_file(self, storage_path: str) -> bytes:
        return self._request("GET", self._object_url(storage_path))

    def delete_file(self, storage_path: str) -> bool:
        self._request("DELETE", self._object_url(storage_path))
        return True
