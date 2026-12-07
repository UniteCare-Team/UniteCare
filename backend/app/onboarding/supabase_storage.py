"""Private Supabase Storage adapter for NGO compliance documents.

Uses the Supabase Storage HTTP API from the trusted backend only. The bucket must
remain private; service-role / secret credentials must never be exposed to browser clients.

Authentication compatibility:
- New Supabase Secret API keys (`sb_secret_...`) are opaque non-JWT keys and MUST be sent
  in the `apikey` header without `Authorization: Bearer ...` (Supabase API gateway rejects
  non-JWT strings in `Authorization: Bearer` with `Invalid Compact JWS`).
- Legacy JWT `service_role` keys (`eyJ...`) are sent in both `apikey` and
  `Authorization: Bearer <jwt>`.
- Public/client keys (`sb_publishable_...` or JWTs with `"role": "anon"`) are rejected
  immediately as misconfiguration because they cannot authenticate private backend storage.
"""

import base64
import json
import logging
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

from app.core.config import Settings, get_settings
from app.core.logging import redact_sensitive_data
from app.onboarding.document_validation import inspect_and_validate_document
from app.onboarding.storage import (
    MAX_FILE_SIZE_BYTES,
    BaseFileStorage,
    StorageValidationError,
)

logger = logging.getLogger("unitecare.onboarding.storage")

_USER_AGENT = "UniteCare-Backend/1.0"
_MAX_SIGNED_URL_TTL_SECONDS = 900
_MIN_SIGNED_URL_TTL_SECONDS = 30


class StorageProviderError(RuntimeError):
    """Base error raised when private document storage cannot complete an operation."""

    error_code: str = "DOCUMENT_STORAGE_UNAVAILABLE"
    http_status: int = 503
    user_message: str = (
        "Document storage service is temporarily unavailable. Please try again shortly."
    )

    def __init__(
        self,
        message: str,
        *,
        error_code: str | None = None,
        http_status: int | None = None,
        user_message: str | None = None,
        diagnostic_reason: str = "storage_unavailable",
        upstream_status: int | None = None,
    ) -> None:
        super().__init__(message)
        if error_code is not None:
            self.error_code = error_code
        if http_status is not None:
            self.http_status = http_status
        if user_message is not None:
            self.user_message = user_message
        self.diagnostic_reason = diagnostic_reason
        self.upstream_status = upstream_status


class StorageConfigurationError(StorageProviderError):
    """Raised when storage backend configuration or key type is missing/invalid."""

    error_code = "DOCUMENT_STORAGE_MISCONFIGURED"
    http_status = 503
    user_message = (
        "Document storage is not properly configured on the server. "
        "Please contact a UniteCare administrator."
    )


class StorageAuthenticationError(StorageProviderError):
    """Raised when Supabase Storage rejects the configured backend credentials."""

    error_code = "DOCUMENT_STORAGE_AUTH_ERROR"
    http_status = 503
    user_message = (
        "Document storage credentials could not be authenticated by the server. "
        "Please contact a UniteCare administrator."
    )


class StoragePermissionError(StorageProviderError):
    """Raised when Supabase Storage denies access due to bucket or RLS permissions."""

    error_code = "DOCUMENT_STORAGE_PERMISSION_DENIED"
    http_status = 503
    user_message = (
        "Document storage rejected access permissions for the private bucket. "
        "Please contact a UniteCare administrator."
    )


class StorageBucketNotFoundError(StorageProviderError):
    """Raised when the configured private storage bucket does not exist."""

    error_code = "DOCUMENT_STORAGE_BUCKET_NOT_FOUND"
    http_status = 503
    user_message = (
        "The configured private document storage bucket could not be found. "
        "Please contact a UniteCare administrator."
    )


class StorageObjectValidationError(StorageProviderError):
    """Raised when the remote storage bucket rejects a file's size or MIME type."""

    error_code = "DOCUMENT_STORAGE_VALIDATION_ERROR"
    http_status = 400
    user_message = "The uploaded file does not meet the storage bucket format or size requirements."


class StorageUnavailableError(StorageProviderError):
    """Raised on transient network, DNS, timeout, or upstream 5xx provider failures."""

    error_code = "DOCUMENT_STORAGE_UNAVAILABLE"
    http_status = 503
    user_message = (
        "Document storage service is temporarily unavailable. Please try again shortly."
    )


def classify_supabase_key(raw_key: str) -> tuple[str, bool]:
    """Classify a Supabase API key without ever returning or logging its secret value.

    Returns ``(key_format, send_as_bearer)`` where:
    - ``sb_secret`` -> opaque secret key; MUST be sent in ``apikey`` header only.
    - ``service_role_jwt`` -> legacy JWT with ``role == "service_role"``; send in both
      ``apikey`` and ``Authorization: Bearer``.
    - ``invalid_publishable`` / ``invalid_anon_jwt`` -> public client key; invalid for
      private backend storage.
    - ``jwt_other`` / ``custom_token`` -> fallback compatibility sending both headers.
    """
    key = raw_key.strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in {'"', "'"}:
        key = key[1:-1].strip()
    if key.lower().startswith("bearer "):
        key = key[7:].strip()

    if key.startswith("sb_publishable_"):
        return "invalid_publishable", False
    if key.startswith("sb_secret_"):
        return "sb_secret", False

    parts = key.split(".")
    if len(parts) == 3 and all(parts):
        try:
            padded = parts[1] + "=" * (-len(parts[1]) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
            if isinstance(payload, dict):
                role = str(payload.get("role") or "").strip().lower()
                if role == "anon":
                    return "invalid_anon_jwt", True
                if role == "service_role":
                    return "service_role_jwt", True
                return "jwt_other", True
        except ValueError, UnicodeDecodeError:
            return "jwt_malformed", True

    return "custom_token", True


def _normalize_supabase_key(raw_key: str) -> str:
    key = raw_key.strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in {'"', "'"}:
        key = key[1:-1].strip()
    if key.lower().startswith("bearer "):
        key = key[7:].strip()
    return key


class SupabaseFileStorage(BaseFileStorage):
    """Supabase-backed private object storage implementing FileStorageService."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        if (
            not self._settings.supabase_url
            or not self._settings.supabase_service_role_key
        ):
            raise StorageConfigurationError(
                "Supabase Storage credentials are not configured.",
                diagnostic_reason="missing_supabase_credentials",
            )
        self._base_url = self._settings.supabase_url.rstrip("/")
        parsed = urlparse(self._base_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise StorageConfigurationError(
                "SUPABASE_URL must be a valid HTTPS project URL.",
                diagnostic_reason="invalid_supabase_url",
            )
        self._host = parsed.netloc
        self._service_key = _normalize_supabase_key(
            self._settings.supabase_service_role_key
        )
        self._bucket = (self._settings.supabase_storage_bucket or "").strip()
        if not self._bucket:
            raise StorageConfigurationError(
                "Supabase Storage bucket ID is not configured.",
                diagnostic_reason="missing_supabase_bucket",
            )

        self._key_format, self._send_bearer_header = classify_supabase_key(
            self._service_key
        )
        if self._key_format in {"invalid_publishable", "invalid_anon_jwt"}:
            logger.error(
                "supabase_storage_invalid_key_type host=%s bucket=%s key_format=%s",
                self._host,
                self._bucket,
                self._key_format,
            )
            raise StorageConfigurationError(
                "SUPABASE_SERVICE_ROLE_KEY is configured with a public/anon key instead of "
                "a backend service-role or sb_secret key.",
                diagnostic_reason=f"invalid_key_type:{self._key_format}",
            )

    @property
    def provider_name(self) -> str:
        return "supabase"

    @property
    def bucket_name(self) -> str:
        return self._bucket

    @property
    def key_format(self) -> str:
        return self._key_format

    @property
    def supabase_host(self) -> str:
        return self._host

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

    def _authenticated_object_url(self, storage_path: str) -> str:
        sanitized = self._sanitize_storage_path(storage_path)
        safe_path = quote(sanitized, safe="/")
        bucket = quote(self._bucket, safe="")
        return f"{self._base_url}/storage/v1/object/authenticated/{bucket}/{safe_path}"

    def _object_info_url(self, storage_path: str) -> str:
        sanitized = self._sanitize_storage_path(storage_path)
        safe_path = quote(sanitized, safe="/")
        bucket = quote(self._bucket, safe="")
        return f"{self._base_url}/storage/v1/object/info/authenticated/{bucket}/{safe_path}"

    def _bucket_url(self) -> str:
        bucket = quote(self._bucket, safe="")
        return f"{self._base_url}/storage/v1/bucket/{bucket}"

    def _sign_url(self, storage_path: str) -> str:
        sanitized = self._sanitize_storage_path(storage_path)
        safe_path = quote(sanitized, safe="/")
        bucket = quote(self._bucket, safe="")
        return f"{self._base_url}/storage/v1/object/sign/{bucket}/{safe_path}"

    def _build_auth_headers(self) -> dict[str, str]:
        headers = {
            "apikey": self._service_key,
            "User-Agent": _USER_AGENT,
            "Accept": "application/json",
        }
        # New Supabase opaque secret keys (`sb_secret_...`) MUST NOT be sent in
        # `Authorization: Bearer`, as Supabase Storage/Gateway attempts JWS verification.
        if self._send_bearer_header:
            headers["Authorization"] = f"Bearer {self._service_key}"
        return headers

    @staticmethod
    def _redact_path_for_log(path_label: str) -> str:
        """Keep prefix and file extension while redacting user/application UUIDs from logs."""
        if not path_label:
            return "<redacted>"
        if path_label.startswith("bucket:"):
            return path_label
        parts = [p for p in path_label.split("/") if p]
        if not parts:
            return "<redacted>"
        suffix = parts[-1][-8:] if len(parts[-1]) > 8 else parts[-1]
        if len(parts) >= 2:
            return f"{parts[0]}/<redacted>/*{suffix}"
        return f"<redacted>/*{suffix}"

    @staticmethod
    def _parse_error_payload(exc: HTTPError) -> tuple[str, str]:
        """Extract sanitized (error_code, lower_message) from a Supabase HTTP error body."""
        error_code = f"http_{exc.code}"
        lower_message = ""
        try:
            raw = exc.read(2048)
            if raw:
                parsed = json.loads(raw.decode("utf-8", errors="ignore"))
                if isinstance(parsed, dict):
                    msg = parsed.get("message")
                    if isinstance(msg, str):
                        lower_message = msg.strip().lower()[:200]
                    for key in ("error", "code", "statusCode"):
                        val = parsed.get(key)
                        if isinstance(val, (str, int)):
                            code_str = str(val).strip()
                            if code_str and len(code_str) <= 80:
                                error_code = code_str
                                break
        except OSError, ValueError, UnicodeDecodeError:
            logger.debug(
                "supabase_storage_error_body_unparseable status=%s",
                exc.code,
            )
        return error_code, lower_message

    @staticmethod
    def _is_bucket_not_found(status_code: int, error_code: str, lower_msg: str) -> bool:
        code_l = error_code.lower()
        return (
            "nosuchbucket" in code_l
            or "bucket not found" in lower_msg
            or "bucket not found" in code_l
            or (
                status_code in (400, 404)
                and "bucket" in lower_msg
                and "not found" in lower_msg
            )
        )

    @staticmethod
    def _is_object_not_found(status_code: int, error_code: str, lower_msg: str) -> bool:
        if SupabaseFileStorage._is_bucket_not_found(status_code, error_code, lower_msg):
            return False
        code_l = error_code.lower()
        if (
            "nosuchkey" in code_l
            or "object not found" in code_l
            or "object not found" in lower_msg
        ):
            return True
        if status_code == 404 and "not_found" in code_l:
            return True
        if status_code == 404 and code_l in {"http_404", "not found"}:
            return True
        return status_code == 400 and (
            "not_found" in code_l or "not found" in code_l or "not found" in lower_msg
        )

    def _classify_http_error(
        self,
        exc: HTTPError,
        *,
        error_code: str,
        lower_msg: str,
        method: str,
    ) -> StorageProviderError:
        """Map a Supabase HTTP error to a specific, sanitized StorageProviderError subclass."""
        code_l = error_code.lower()
        combined = f"{code_l} {lower_msg}"

        if self._is_bucket_not_found(exc.code, error_code, lower_msg):
            return StorageBucketNotFoundError(
                f"Supabase Storage bucket '{self._bucket}' not found (HTTP {exc.code}).",
                diagnostic_reason="bucket_not_found",
                upstream_status=exc.code,
            )

        if (
            "row-level security" in combined
            or "rls" in combined
            or "accessdenied" in combined
            or "permission" in combined
        ):
            return StoragePermissionError(
                f"Supabase Storage permission denied (HTTP {exc.code}, code={error_code}).",
                diagnostic_reason=f"permission_denied:{error_code}",
                upstream_status=exc.code,
            )

        if (
            exc.code == 401
            or "invalidjwt" in combined
            or "invalid compact jws" in combined
            or "invalid signature" in combined
            or "invalidsignature" in combined
            or "expiredtoken" in combined
            or "invalid api key" in combined
            or "jwt" in combined
            or "unauthorized" in combined
        ):
            return StorageAuthenticationError(
                f"Supabase Storage authentication failed (HTTP {exc.code}, code={error_code}).",
                diagnostic_reason=f"auth_failed:{error_code}",
                upstream_status=exc.code,
            )

        if exc.code == 403 or "forbidden" in combined:
            return StoragePermissionError(
                f"Supabase Storage permission denied (HTTP {exc.code}, code={error_code}).",
                diagnostic_reason=f"permission_denied:{error_code}",
                upstream_status=exc.code,
            )

        if (
            exc.code == 413
            or "entitytoolarge" in combined
            or "maximum allowed size" in combined
            or "payload too large" in combined
        ):
            return StorageObjectValidationError(
                f"Supabase Storage rejected file size limit (HTTP {exc.code}).",
                http_status=413,
                user_message=(
                    "The uploaded file exceeds the private storage bucket size limit. "
                    "Please upload a smaller PDF, PNG, or JPG file."
                ),
                diagnostic_reason="bucket_file_size_limit_exceeded",
                upstream_status=exc.code,
            )

        if (
            exc.code == 415
            or "invalid_mime_type" in combined
            or "invalidmimetype" in combined
            or "mime type" in combined
            or "mimetype" in combined
        ):
            return StorageObjectValidationError(
                f"Supabase Storage rejected MIME type (HTTP {exc.code}).",
                http_status=415,
                user_message=(
                    "The private storage bucket rejected the document format. "
                    "Please upload a valid PDF, PNG, or JPEG file (max 10 MB) or contact a UniteCare administrator."
                ),
                diagnostic_reason="bucket_mime_type_rejected",
                upstream_status=exc.code,
            )

        if (
            "invalidkey" in combined
            or "invalid key" in combined
            or "must be valid key" in combined
            or (exc.code == 400 and "key" in lower_msg and "invalid" in lower_msg)
        ):
            return StorageObjectValidationError(
                f"Supabase Storage rejected object path (HTTP {exc.code}).",
                http_status=400,
                user_message=(
                    "The document filename or storage path could not be processed. "
                    "Please rename the file and try again."
                ),
                diagnostic_reason="invalid_storage_path",
                upstream_status=exc.code,
            )

        if exc.code == 404 and method == "POST":
            return StorageBucketNotFoundError(
                f"Supabase Storage upload endpoint returned 404 for bucket '{self._bucket}'.",
                diagnostic_reason="upload_target_not_found",
                upstream_status=exc.code,
            )

        if exc.code >= 500 or exc.code == 429:
            return StorageUnavailableError(
                f"Supabase Storage transient failure (HTTP {exc.code}, code={error_code}).",
                diagnostic_reason=f"upstream_http_{exc.code}",
                upstream_status=exc.code,
            )

        return StorageUnavailableError(
            f"Supabase Storage request failed with HTTP {exc.code} (code={error_code}).",
            diagnostic_reason=f"http_{exc.code}:{error_code}",
            upstream_status=exc.code,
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
        headers = self._build_auth_headers()
        if content is not None:
            headers["Content-Type"] = content_type or "application/octet-stream"
        if extra_headers:
            headers.update(extra_headers)

        request = Request(url, data=content, headers=headers, method=method)
        try:
            with urlopen(request, timeout=20) as response:
                return response.read()
        except HTTPError as exc:
            error_code, lower_msg = self._parse_error_payload(exc)
            if self._is_object_not_found(exc.code, error_code, lower_msg):
                if method == "DELETE":
                    return b""
                if allow_404:
                    raise FileNotFoundError(
                        f"Stored document '{path_label}' not found in private storage."
                    ) from None

            classified = self._classify_http_error(
                exc,
                error_code=error_code,
                lower_msg=lower_msg,
                method=method,
            )
            safe_msg = (
                redact_sensitive_data(lower_msg[:120]).replace("\n", " ")
                if lower_msg
                else "-"
            )
            logger.error(
                "supabase_storage_request_failed method=%s host=%s bucket=%s key_format=%s path=%s content_type=%s status=%s error_code=%s diagnostic=%s upstream_msg=%s",
                method,
                self._host,
                self._bucket,
                self._key_format,
                self._redact_path_for_log(path_label),
                content_type or "-",
                exc.code,
                error_code,
                classified.diagnostic_reason,
                safe_msg,
            )
            raise classified from exc
        except (URLError, TimeoutError, OSError) as exc:
            logger.error(
                "supabase_storage_unavailable method=%s host=%s bucket=%s key_format=%s path=%s content_type=%s error_type=%s",
                method,
                self._host,
                self._bucket,
                self._key_format,
                self._redact_path_for_log(path_label),
                content_type or "-",
                type(exc).__name__,
            )
            raise StorageUnavailableError(
                "Supabase Storage is temporarily unavailable.",
                diagnostic_reason=f"network:{type(exc).__name__}",
            ) from exc

    def object_exists(self, storage_path: str) -> bool:
        """Verify object presence in private Supabase Storage via authenticated info endpoint.

        Uses `GET /storage/v1/object/info/authenticated/{bucket}/{path}` (matching official
        `@supabase/storage-js` `.exists()`), because `HEAD` returns no body and cannot
        reliably distinguish missing objects from missing buckets or invalid credentials.
        """
        sanitized = self._sanitize_storage_path(storage_path)
        try:
            self._request(
                "GET",
                self._object_info_url(sanitized),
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
        validated = inspect_and_validate_document(
            filename=filename,
            file_content=file_content,
            mime_type=mime_type,
            max_size_bytes=MAX_FILE_SIZE_BYTES,
            error_cls=StorageValidationError,
            subject_label="Document",
        )
        checksum = validated.checksum_sha256
        extension = validated.extension
        storage_path = f"applications/{application_id}/{uuid4()}{extension}"
        content_type = validated.canonical_mime

        self._request(
            "POST",
            self._object_url(storage_path),
            file_content,
            content_type,
            extra_headers={
                "x-upsert": "false",
                "Cache-Control": "max-age=3600",
            },
            path_label=storage_path,
        )

        # Post-upload existence verification before reporting success.
        # Preserve specific auth/permission/bucket failures instead of masking them.
        try:
            verified = self.object_exists(storage_path)
        except StorageProviderError:
            try:
                self.delete_file(storage_path)
            except StorageProviderError:
                pass
            raise

        if not verified:
            try:
                self.delete_file(storage_path)
            except StorageProviderError:
                pass
            logger.error(
                "supabase_storage_post_upload_verification_failed host=%s bucket=%s path=%s",
                self._host,
                self._bucket,
                storage_path,
            )
            raise StorageUnavailableError(
                "Uploaded document could not be verified in private storage.",
                diagnostic_reason="post_upload_verification_missing",
            )

        logger.info(
            "supabase_storage_upload_verified host=%s bucket=%s key_format=%s path=%s size_bytes=%d sha256_prefix=%s",
            self._host,
            self._bucket,
            self._key_format,
            storage_path,
            len(file_content),
            checksum[:12],
        )
        return storage_path, checksum, len(file_content)

    def save_raw_bytes(
        self,
        *,
        storage_path: str,
        file_content: bytes,
        content_type: str = "application/octet-stream",
        verify_exists: bool = True,
    ) -> str:
        """Store already-validated/encrypted bytes privately at the given object path."""
        sanitized = self._sanitize_storage_path(storage_path)
        self._request(
            "POST",
            self._object_url(sanitized),
            file_content,
            content_type,
            extra_headers={
                "x-upsert": "false",
                "Cache-Control": "max-age=3600",
            },
            path_label=sanitized,
        )
        if verify_exists:
            try:
                verified = self.object_exists(sanitized)
            except StorageProviderError:
                try:
                    self.delete_file(sanitized)
                except StorageProviderError:
                    pass
                raise
            if not verified:
                try:
                    self.delete_file(sanitized)
                except StorageProviderError:
                    pass
                logger.error(
                    "supabase_storage_post_upload_verification_failed host=%s bucket=%s path=%s",
                    self._host,
                    self._bucket,
                    sanitized,
                )
                raise StorageUnavailableError(
                    "Uploaded encrypted document could not be verified in private storage.",
                    diagnostic_reason="post_upload_verification_missing",
                )
        logger.info(
            "supabase_storage_encrypted_upload_verified host=%s bucket=%s key_format=%s path=%s size_bytes=%d",
            self._host,
            self._bucket,
            self._key_format,
            sanitized,
            len(file_content),
        )
        return sanitized

    def read_file(self, storage_path: str) -> bytes:
        sanitized = self._sanitize_storage_path(storage_path)
        return self._request(
            "GET",
            self._authenticated_object_url(sanitized),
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
            raise StorageUnavailableError(
                "Invalid signed URL response from Supabase Storage.",
                diagnostic_reason="invalid_signed_url_json",
            ) from exc

        signed_path = payload.get("signedURL") or payload.get("signedUrl")
        if not isinstance(signed_path, str) or not signed_path.strip():
            raise StorageUnavailableError(
                "Supabase Storage did not return a signed download URL.",
                diagnostic_reason="missing_signed_url",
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

    def check_health(self) -> dict[str, Any]:
        """Run a read-only bucket metadata probe against Supabase Storage (zero secrets)."""
        raw_commit = (
            os.getenv("RENDER_GIT_COMMIT") or os.getenv("GIT_COMMIT_SHA") or ""
        ).strip()
        service_revision = raw_commit[:12] if raw_commit else None
        base_info: dict[str, Any] = {
            "provider": "supabase",
            "bucket": self._bucket,
            "configured": True,
            "key_format": self._key_format,
            "supabase_host": self._host,
            "service_revision": service_revision,
            "reachable": False,
            "bucket_exists": False,
            "bucket_is_private": None,
            "access_verified": False,
            "encrypted_upload_compatible": None,
            "recommended_action": None,
            "file_size_limit": None,
            "allowed_mime_types": None,
        }
        try:
            raw = self._request(
                "GET",
                self._bucket_url(),
                path_label=f"bucket:{self._bucket}",
            )
            payload = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(payload, dict):
                payload = {}
            is_public = bool(payload.get("public", True))
            allowed_mimes = payload.get("allowed_mime_types")
            file_size_limit = payload.get("file_size_limit")
            if isinstance(allowed_mimes, list) and len(allowed_mimes) > 0:
                normalized_mimes = {
                    str(m).strip().lower() for m in allowed_mimes if isinstance(m, str)
                }
                has_pdf = (
                    "*/*" in normalized_mimes or "application/pdf" in normalized_mimes
                )
                has_png = (
                    "*/*" in normalized_mimes
                    or "image/*" in normalized_mimes
                    or "image/png" in normalized_mimes
                )
                has_jpeg = (
                    "*/*" in normalized_mimes
                    or "image/*" in normalized_mimes
                    or "image/jpeg" in normalized_mimes
                )
                encrypted_ok = has_pdf and has_png and has_jpeg
            else:
                encrypted_ok = True

            size_limit_too_small = (
                isinstance(file_size_limit, (int, float))
                and 0 < file_size_limit < MAX_FILE_SIZE_BYTES
            )

            if is_public:
                rec_action = f"Disable Public access on bucket '{self._bucket}' in Supabase Storage immediately."
            elif not encrypted_ok:
                rec_action = (
                    f"Bucket '{self._bucket}' restricts allowed MIME types without covering all required formats. "
                    "Ensure 'application/pdf', 'image/jpeg', and 'image/png' are permitted in Supabase Storage."
                )
            elif size_limit_too_small:
                rec_action = (
                    f"Bucket '{self._bucket}' enforces a file size limit below 10 MB. "
                    "Increase the bucket upload limit in Supabase Storage to at least 10 MB."
                )
            else:
                rec_action = None

            base_info.update(
                {
                    "reachable": True,
                    "bucket_exists": True,
                    "bucket_is_private": not is_public,
                    "access_verified": True,
                    "encrypted_upload_compatible": encrypted_ok,
                    "recommended_action": rec_action,
                    "file_size_limit": payload.get("file_size_limit"),
                    "allowed_mime_types": allowed_mimes,
                    "status": "bucket_public_warning" if is_public else "healthy",
                    "diagnostic_code": (
                        "BUCKET_MUST_BE_PRIVATE" if is_public else "STORAGE_HEALTHY"
                    ),
                    "diagnostic_message": (
                        f"Bucket '{self._bucket}' is reachable but marked public. "
                        "Disable public access in Supabase Storage immediately."
                        if is_public
                        else f"Private bucket '{self._bucket}' is reachable and ready."
                    ),
                }
            )
            return base_info
        except StorageBucketNotFoundError as exc:
            base_info.update(
                {
                    "reachable": True,
                    "bucket_exists": False,
                    "access_verified": False,
                    "status": "bucket_not_found",
                    "diagnostic_code": exc.error_code,
                    "diagnostic_message": exc.user_message,
                    "recommended_action": (
                        f"Configured bucket ID '{self._bucket}' was not found on '{self._host}'. "
                        "Confirm the exact internal Bucket ID for 'Unite Care Documents' in Supabase -> Storage -> Buckets, "
                        "set SUPABASE_STORAGE_BUCKET to that exact ID, and confirm SUPABASE_URL targets that same project."
                    ),
                }
            )
            return base_info
        except StorageAuthenticationError as exc:
            base_info.update(
                {
                    "reachable": True,
                    "access_verified": False,
                    "status": "auth_error",
                    "diagnostic_code": exc.error_code,
                    "diagnostic_message": exc.user_message,
                    "recommended_action": (
                        f"Confirm SUPABASE_SERVICE_ROLE_KEY belongs to '{self._host}' and is a backend "
                        "service_role JWT or sb_secret_ key (never anon or publishable)."
                    ),
                }
            )
            return base_info
        except StoragePermissionError as exc:
            base_info.update(
                {
                    "reachable": True,
                    "access_verified": False,
                    "status": "permission_denied",
                    "diagnostic_code": exc.error_code,
                    "diagnostic_message": exc.user_message,
                    "recommended_action": (
                        f"Check Supabase Storage permissions for bucket '{self._bucket}' so the backend service-role "
                        "key can inspect, upload, and read private objects."
                    ),
                }
            )
            return base_info
        except StorageProviderError as exc:
            base_info.update(
                {
                    "reachable": False,
                    "access_verified": False,
                    "status": "unavailable",
                    "diagnostic_code": exc.error_code,
                    "diagnostic_message": exc.user_message,
                    "recommended_action": (
                        f"Verify network connectivity to '{self._host}' and confirm Supabase project status."
                    ),
                }
            )
            return base_info
        except ValueError, UnicodeDecodeError:
            base_info.update(
                {
                    "reachable": True,
                    "access_verified": False,
                    "status": "unavailable",
                    "diagnostic_code": "DOCUMENT_STORAGE_UNAVAILABLE",
                    "diagnostic_message": "Received unexpected bucket metadata response from Supabase Storage.",
                    "recommended_action": "Inspect Supabase Storage API response and bucket settings.",
                }
            )
            return base_info
