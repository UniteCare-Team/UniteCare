"""Private Supabase Storage adapter for NGO compliance documents.

Uses the Supabase Storage HTTP API from the trusted backend only. The bucket must
remain private; service-role credentials must never be exposed to browser clients.
"""

import hashlib
import json
import logging
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

from app.core.config import Settings, get_settings
from app.onboarding.storage import (
    EXTENSION_TO_CANONICAL_MIME,
    BaseFileStorage,
    StorageValidationError,
)

logger = logging.getLogger("unitecare.onboarding.storage")

_USER_AGENT = "UniteCare-Backend/1.0"
_MAX_SIGNED_URL_TTL_SECONDS = 900
_MIN_SIGNED_URL_TTL_SECONDS = 30


class StorageProviderError(RuntimeError):
    """Raised when the remote storage provider cannot complete an operation."""


class SupabaseFileStorage(BaseFileStorage):
    """Supabase-backed private object storage implementing FileStorageService."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        if (
            not self._settings.supabase_url
            or not self._settings.supabase_service_role_key
        ):
            raise ValueError("Supabase Storage credentials are not configured.")
        self._base_url = self._settings.supabase_url.rstrip("/")
        self._service_key = self._settings.supabase_service_role_key
        self._bucket = self._settings.supabase_storage_bucket.strip()
        if not self._bucket:
            raise ValueError("Supabase Storage bucket name is not configured.")

    @property
    def provider_name(self) -> str:
        return "supabase"

    @property
    def bucket_name(self) -> str:
        return self._bucket

    def _sanitize_storage_path(self, storage_path: str) -> str:
        if not storage_path or not storage_path.strip():
            raise StorageValidationError("Storage path cannot be empty.")
        normalized = storage_path.replace("\\", "/").strip()
        if normalized.startswith("/"):
            raise StorageValidationError(
                "Absolute paths are not permitted in storage path."
            )
        parts = [p for p in normalized.split("/") if p]
        if not parts or any(p in ("..", ".") for p in parts) or ".." in normalized:
            raise StorageValidationError("Path traversal detected in storage path.")
        return "/".join(parts)

    def _object_url(self, storage_path: str) -> str:
        sanitized = self._sanitize_storage_path(storage_path)
        safe_path = quote(sanitized, safe="/")
        bucket = quote(self._bucket, safe="")
        return f"{self._base_url}/storage/v1/object/{bucket}/{safe_path}"

    def _sign_url(self, storage_path: str) -> str:
        sanitized = self._sanitize_storage_path(storage_path)
        safe_path = quote(sanitized, safe="/")
        bucket = quote(self._bucket, safe="")
        return f"{self._base_url}/storage/v1/object/sign/{bucket}/{safe_path}"

    @staticmethod
    def _extract_safe_error_code(exc: HTTPError) -> str:
        """Extract a short, non-sensitive error code from a Supabase HTTP error."""
        try:
            raw = exc.read(1024)
            if raw:
                parsed = json.loads(raw.decode("utf-8", errors="ignore"))
                if isinstance(parsed, dict):
                    for key in ("error", "code", "statusCode"):
                        val = parsed.get(key)
                        if isinstance(val, (str, int)):
                            code_str = str(val).strip()
                            if code_str and len(code_str) <= 80:
                                return code_str
                    msg = parsed.get("message")
                    if isinstance(msg, str):
                        lower = msg.lower()
                        if "not found" in lower:
                            return "not_found"
                        if "already exists" in lower or "duplicate" in lower:
                            return "duplicate"
                        if "bucket" in lower:
                            return "bucket_error"
                        if "unauthorized" in lower or "jwt" in lower:
                            return "unauthorized"
        except OSError, ValueError, UnicodeDecodeError:
            logger.debug(
                "supabase_storage_error_body_unparseable status=%s",
                exc.code,
            )
        return f"http_{exc.code}"

    @staticmethod
    def _is_not_found_error(status_code: int, safe_error_code: str) -> bool:
        if status_code == 404:
            return True
        lower_code = safe_error_code.lower()
        return status_code == 400 and (
            "not_found" in lower_code or "not found" in lower_code
        )

    def _request(
        self,
        method: str,
        url: str,
        content: bytes | None = None,
        content_type: str | None = None,
        extra_headers: dict[str, str] | None = None,
        allow_404: bool = False,
        path_label: str = "",
    ) -> bytes:
        headers = {
            "apikey": self._service_key,
            "Authorization": f"Bearer {self._service_key}",
            "User-Agent": _USER_AGENT,
            "Accept": "application/json",
        }
        if content is not None:
            headers["Content-Type"] = content_type or "application/octet-stream"
        if extra_headers:
            headers.update(extra_headers)

        request = Request(url, data=content, headers=headers, method=method)
        try:
            with urlopen(request, timeout=20) as response:
                return response.read()
        except HTTPError as exc:
            safe_error_code = self._extract_safe_error_code(exc)
            if self._is_not_found_error(exc.code, safe_error_code):
                if method == "DELETE":
                    return b""
                if allow_404:
                    raise FileNotFoundError(
                        f"Stored document '{path_label}' not found in private storage."
                    ) from None

            logger.error(
                "supabase_storage_request_failed method=%s bucket=%s path=%s status=%s error_code=%s",
                method,
                self._bucket,
                path_label or "<redacted>",
                exc.code,
                safe_error_code,
            )
            raise StorageProviderError(
                f"Supabase Storage request failed with HTTP {exc.code}."
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            logger.error(
                "supabase_storage_unavailable method=%s bucket=%s path=%s error_type=%s",
                method,
                self._bucket,
                path_label or "<redacted>",
                type(exc).__name__,
            )
            raise StorageProviderError(
                "Supabase Storage is temporarily unavailable."
            ) from exc

    def object_exists(self, storage_path: str) -> bool:
        """Verify object presence in private Supabase Storage via HEAD request."""
        sanitized = self._sanitize_storage_path(storage_path)
        try:
            self._request(
                "HEAD",
                self._object_url(sanitized),
                allow_404=True,
                path_label=sanitized,
            )
            return True
        except FileNotFoundError:
            return False

    def save_file(
        self,
        file_content: bytes,
        filename: str,
        application_id: UUID,
        mime_type: str | None = None,
    ) -> tuple[str, str, int]:
        self.validate_file(filename, file_content, mime_type=mime_type)
        checksum = hashlib.sha256(file_content).hexdigest()
        extension = Path(filename).suffix.lower()
        storage_path = f"applications/{application_id}/{uuid4()}{extension}"
        content_type = EXTENSION_TO_CANONICAL_MIME[extension]

        self._request(
            "POST",
            self._object_url(storage_path),
            file_content,
            content_type,
            extra_headers={
                "x-upsert": "false",
                "Cache-Control": "private, max-age=3600",
            },
            path_label=storage_path,
        )

        # Post-upload existence verification before reporting success
        verified = False
        try:
            verified = self.object_exists(storage_path)
        except StorageProviderError:
            verified = False

        if not verified:
            try:
                self.delete_file(storage_path)
            except StorageProviderError:
                pass
            logger.error(
                "supabase_storage_post_upload_verification_failed bucket=%s path=%s",
                self._bucket,
                storage_path,
            )
            raise StorageProviderError(
                "Uploaded document could not be verified in private storage."
            )

        logger.info(
            "supabase_storage_upload_verified bucket=%s path=%s size_bytes=%d sha256_prefix=%s",
            self._bucket,
            storage_path,
            len(file_content),
            checksum[:12],
        )
        return storage_path, checksum, len(file_content)

    def read_file(self, storage_path: str) -> bytes:
        sanitized = self._sanitize_storage_path(storage_path)
        return self._request(
            "GET",
            self._object_url(sanitized),
            allow_404=True,
            path_label=sanitized,
        )

    def delete_file(self, storage_path: str) -> bool:
        sanitized = self._sanitize_storage_path(storage_path)
        self._request(
            "DELETE",
            self._object_url(sanitized),
            path_label=sanitized,
        )
        return True

    def generate_presigned_download_url(
        self,
        storage_path: str,
        filename: str | None = None,
        expires_in: int = 300,
    ) -> str | None:
        """Generate a short-lived signed download URL for an authorized recipient."""
        sanitized = self._sanitize_storage_path(storage_path)
        ttl = max(
            _MIN_SIGNED_URL_TTL_SECONDS,
            min(int(expires_in), _MAX_SIGNED_URL_TTL_SECONDS),
        )
        body = json.dumps({"expiresIn": ttl}).encode("utf-8")
        raw = self._request(
            "POST",
            self._sign_url(sanitized),
            content=body,
            content_type="application/json",
            path_label=sanitized,
        )
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise StorageProviderError(
                "Invalid signed URL response from Supabase Storage."
            ) from exc

        signed_path = payload.get("signedURL") or payload.get("signedUrl")
        if not isinstance(signed_path, str) or not signed_path.strip():
            raise StorageProviderError(
                "Supabase Storage did not return a signed download URL."
            )

        signed_path = signed_path.strip()
        if signed_path.startswith(("http://", "https://")):
            full_url = signed_path
        elif signed_path.startswith("/storage/v1/"):
            full_url = f"{self._base_url}{signed_path}"
        elif signed_path.startswith("/"):
            full_url = f"{self._base_url}/storage/v1{signed_path}"
        else:
            full_url = f"{self._base_url}/storage/v1/{signed_path}"

        if filename:
            separator = "&" if "?" in full_url else "?"
            full_url = f"{full_url}{separator}download={quote(filename, safe='')}"
        return full_url

    def generate_presigned_upload_url(
        self,
        storage_path: str,
        mime_type: str,
        expires_in: int = 900,
    ) -> dict[str, Any] | None:
        """Uploads are strictly server-mediated to enforce magic-byte & auth validation."""
        return None
