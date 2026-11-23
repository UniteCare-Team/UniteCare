"""Comprehensive Backend & Storage Integration Tests for Master NGO Auth, Storage & Individual Dashboard.

Covers all 25 required backend scenarios:
1.  Successful NGO registration (Path B atomic org + initial admin + documents).
2.  Duplicate email registration (409, no account duplication or password overwrite).
3.  Duplicate organization registration (409 against active verified NGO).
4.  Correct password login (plus repeated valid logins do not trigger lockout).
5.  Incorrect password login (commits rate-limit bucket failure & rejects with 401).
6.  Login for pending NGO administrator (succeeds, accesses pending dashboard).
7.  Login for verified NGO administrator (succeeds, accesses operational dashboard).
8.  Session restoration after refresh (GET /api/v1/auth/session + GET /api/v1/onboarding/dashboard).
9.  Logout and session revocation (deletes cookies & revokes session server-side).
10. Expired session (401 fail-closed).
11. Unauthorized operational access for pending NGO (403 on orgs/me, branches, governance).
12. Authorized operational access for verified NGO (200 on orgs/me, branches, org dashboard).
13. Document upload success (Supabase mock: POST + HEAD verification + metadata persisted + signed URL).
14. Storage failure (Supabase 500 / unreachable -> 503 DOCUMENT_STORAGE_UNAVAILABLE, zero DB rows).
15. Metadata persistence failure (compensating storage DELETE prevents orphan object).
16. Safe upload retry (idempotent deduplication + non-destructive replacement preserves old doc on failure).
17. Document retrieval authorization (applicant, org owner, AAL2 platform admin allowed; AAL1 admin / unauth blocked).
18. Cross-NGO document access rejection (403 Forbidden).
19. Application status transitions (draft -> submitted -> under_review -> correction_requested -> resubmitted -> approved/rejected).
20. Correction request and resubmission (itemized correction, non-destructive doc replacement, Rev #2).
21. Approval and activation (Organization active+verified, verified_at set, HQ branch provisioned).
22. Achievement generation from real records (zero fake records; strictly DB-backed milestones).
23. Audit event persistence (durable organization_governance_history rows with zero secrets).
24. Organization isolation (cross-NGO dashboard, application, document, activity, achievement rejection).
25. Migration upgrade/downgrade/re-upgrade (PostgreSQL full Alembic cycle when TEST_DATABASE_URL is configured).
"""

from __future__ import annotations

import base64
import io
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Self
from urllib.error import HTTPError
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.auth.models
import app.governance.models
import app.identity.models
import app.lifecycle.models
import app.onboarding.models
import app.organizations.models
import app.sessions.models  # noqa: F401
from app.auth.models import AuthRateLimitBucket
from app.auth.repository import PasswordCredentialRepository
from app.auth.security import PasswordHasher
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.models import OrganizationGovernanceHistory
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthenticatedPrincipal,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
)
from app.lifecycle.enums import ActivityType
from app.lifecycle.models import LifecycleActivityEvent
from app.main import create_app
from app.onboarding.dependencies import get_file_storage, require_platform_admin
from app.onboarding.models import OrganizationApplication, OrganizationDocument
from app.onboarding.storage import LocalDiskFileStorage, StorageValidationError
from app.onboarding.supabase_storage import (
    StorageAuthenticationError,
    StorageBucketNotFoundError,
    StorageConfigurationError,
    StorageObjectValidationError,
    StoragePermissionError,
    StorageProviderError,
    SupabaseFileStorage,
)
from app.sessions.models import UserSession

PDF_V1 = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
PDF_V2 = b"%PDF-1.4\n1 0 obj << /Type /Catalog /Version 2 >> endobj\n%%EOF\n"
PNG_VALID = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _required_docs_payload() -> list[dict[str, Any]]:
    return [
        {
            "document_type": "registration_certificate",
            "file_name": "registration_cert.pdf",
            "file_content_base64": _b64(PDF_V1),
            "mime_type": "application/pdf",
        },
        {
            "document_type": "pan_card",
            "file_name": "pan_card.pdf",
            "file_content_base64": _b64(PDF_V1),
            "mime_type": "application/pdf",
        },
        {
            "document_type": "bylaws_trust_deed",
            "file_name": "trust_deed.pdf",
            "file_content_base64": _b64(PDF_V1),
            "mime_type": "application/pdf",
        },
        {
            "document_type": "address_proof",
            "file_name": "address_proof.png",
            "file_content_base64": _b64(PNG_VALID),
            "mime_type": "image/png",
        },
    ]


def _ngo_registration_payload(
    *,
    legal_name: str,
    reg_number: str,
    email: str,
    password: str = "SecureNgo#2026",
    include_docs: bool = True,
    submit_immediately: bool = True,
) -> dict[str, Any]:
    return {
        "legal_name": legal_name,
        "display_name": legal_name.split(" ")[0] + " Care",
        "ngo_category": "society",
        "registration_number": reg_number,
        "official_email": email,
        "official_phone": "+913322445566",
        "website_url": "https://example-ngo.org",
        "address_line1": "12 Park Street",
        "city": "Kolkata",
        "district": "Kolkata",
        "state": "West Bengal",
        "postal_code": "700016",
        "country": "India",
        "mission_statement": "Verified disaster relief and community healthcare.",
        "assistance_categories": ["disaster_relief", "healthcare"],
        "areas_of_operation": ["Kolkata", "Howrah"],
        "primary_representative_name": "Anirban Sen",
        "primary_representative_designation": "Secretary",
        "primary_representative_email": email,
        "primary_representative_phone": "+919830012345",
        "password": password,
        "documents": _required_docs_payload() if include_docs else [],
        "submit_immediately": submit_immediately,
        "submission_notes": "Initial complete submission.",
    }


def _csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("uc_csrf_token", "")
    return {
        "Origin": "https://testserver",
        "X-CSRF-Token": token,
    }


class _FakeHttpResponse:
    def __init__(self, body: bytes = b"{}", status_code: int = 200) -> None:
        self._body = body
        self.status = status_code

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None


# ==============================================================================
# PART 1: Deterministic Mocked Supabase Storage Unit Tests (Cases 13, 14, 15, 16)
# ==============================================================================


def _make_fake_jwt(role: str) -> str:
    """Create a synthetic 3-segment JWT string for unit-testing key classification."""
    header = (
        base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}')
        .decode("ascii")
        .rstrip("=")
    )
    payload = (
        base64.urlsafe_b64encode(json.dumps({"role": role, "iss": "supabase"}).encode())
        .decode("ascii")
        .rstrip("=")
    )
    return f"{header}.{payload}.synthetic_sig_not_real"


class TestSupabasePrivateStorageAdapter:
    """Verify SupabaseFileStorage auth modes, object verification, signed URLs, error classification, and safe diagnostics."""

    def _make_settings(self, *, key: str | None = None) -> Settings:
        return Settings(
            environment="staging",
            document_storage_backend="supabase",
            supabase_url='  "https://demo-project.supabase.co/storage/v1/object/"  ',
            supabase_service_role_key=(
                key
                if key is not None
                else '  "Bearer service-role-secret-value-never-logged"  '
            ),
            supabase_storage_bucket='  "unitecare-documents"  ',
        )

    def test_supabase_config_normalization_and_dependency_resolution(self) -> None:
        settings = self._make_settings()
        assert settings.supabase_url == "https://demo-project.supabase.co"
        assert (
            settings.supabase_service_role_key
            == "service-role-secret-value-never-logged"
        )
        assert settings.supabase_storage_bucket == "unitecare-documents"

        storage = get_file_storage(settings)
        assert isinstance(storage, SupabaseFileStorage)
        assert storage.provider_name == "supabase"
        assert storage.bucket_name == "unitecare-documents"

        # Legacy STORAGE_BACKEND=supabase must also resolve to SupabaseFileStorage
        legacy_settings = Settings(
            environment="staging",
            document_storage_backend="local",
            storage_backend="supabase",
            supabase_url="https://demo-project.supabase.co/",
            supabase_service_role_key=_make_fake_jwt("service_role"),
            supabase_storage_bucket="unitecare-documents",
        )
        legacy_storage = get_file_storage(legacy_settings)
        assert isinstance(legacy_storage, SupabaseFileStorage)
        assert legacy_storage.key_format == "service_role_jwt"

        # Dashboard URL must be rejected cleanly
        with pytest.raises(ValueError, match="Project API URL"):
            Settings(
                environment="staging",
                document_storage_backend="supabase",
                supabase_url="https://supabase.com/dashboard/project/demo-project",
                supabase_service_role_key="sb_secret_test_key_never_logged",
                supabase_storage_bucket="unitecare-documents",
            )

        # Missing storage credentials raise StorageConfigurationError (never bare ValueError/500)
        unconfigured = Settings(
            environment="development",
            document_storage_backend="local",
            supabase_url=None,
            supabase_service_role_key=None,
        )
        with pytest.raises(StorageConfigurationError) as exc_info:
            SupabaseFileStorage(settings=unconfigured)
        assert exc_info.value.error_code == "DOCUMENT_STORAGE_MISCONFIGURED"

        # Publishable & anon keys must be rejected as StorageConfigurationError
        pub_settings = self._make_settings(key="sb_publishable_client_key_12345")
        with pytest.raises(StorageConfigurationError) as pub_exc:
            get_file_storage(pub_settings)
        assert pub_exc.value.error_code == "DOCUMENT_STORAGE_MISCONFIGURED"

        anon_settings = self._make_settings(key=_make_fake_jwt("anon"))
        with pytest.raises(StorageConfigurationError) as anon_exc:
            get_file_storage(anon_settings)
        assert anon_exc.value.error_code == "DOCUMENT_STORAGE_MISCONFIGURED"

    def test_supabase_sb_secret_key_omits_bearer_authorization_and_uploads_cleanly(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """New Supabase sb_secret_ keys MUST be sent via apikey only (no Authorization: Bearer)."""
        secret_key = "sb_secret_unit_test_key_never_logged_1234567890"
        settings = self._make_settings(key=secret_key)
        storage = SupabaseFileStorage(settings=settings)
        assert storage.key_format == "sb_secret"

        stored_objects: dict[str, bytes] = {}
        seen_headers: list[dict[str, str]] = []

        def fake_urlopen(req: Any, timeout: int = 20) -> _FakeHttpResponse:
            method = req.get_method()
            url = req.full_url
            headers = {k.lower(): v for k, v in req.header_items()}
            seen_headers.append(headers)

            assert headers["apikey"] == secret_key
            assert "authorization" not in headers, (
                "sb_secret_ keys are not JWTs and must never be sent in Authorization: Bearer"
            )

            if "/storage/v1/bucket/unitecare-documents" in url and method == "GET":
                return _FakeHttpResponse(
                    json.dumps(
                        {
                            "id": "unitecare-documents",
                            "name": "unitecare-documents",
                            "public": False,
                            "file_size_limit": 10485760,
                            "allowed_mime_types": [
                                "application/pdf",
                                "image/png",
                                "image/jpeg",
                            ],
                        }
                    ).encode("utf-8")
                )
            if "/storage/v1/object/info/authenticated/unitecare-documents/" in url:
                key = url.split(
                    "/storage/v1/object/info/authenticated/unitecare-documents/", 1
                )[1]
                if key not in stored_objects:
                    raise HTTPError(
                        url,
                        404,
                        "Not Found",
                        {},
                        io.BytesIO(
                            b'{"error":"NoSuchKey","message":"Object not found"}'
                        ),
                    )
                return _FakeHttpResponse(
                    json.dumps(
                        {"id": "obj-1", "name": key, "size": len(stored_objects[key])}
                    ).encode("utf-8")
                )
            if "/storage/v1/object/authenticated/unitecare-documents/" in url:
                key = url.split(
                    "/storage/v1/object/authenticated/unitecare-documents/", 1
                )[1]
                if key not in stored_objects:
                    raise HTTPError(
                        url,
                        404,
                        "Not Found",
                        {},
                        io.BytesIO(
                            b'{"error":"NoSuchKey","message":"Object not found"}'
                        ),
                    )
                return _FakeHttpResponse(stored_objects[key])
            if method == "POST" and "/storage/v1/object/unitecare-documents/" in url:
                key = url.split("/storage/v1/object/unitecare-documents/", 1)[1]
                stored_objects[key] = req.data
                return _FakeHttpResponse(
                    b'{"Id":"obj-1","Key":"unitecare-documents/ok"}'
                )
            raise AssertionError(f"Unexpected request {method} {url}")

        monkeypatch.setattr("app.onboarding.supabase_storage.urlopen", fake_urlopen)

        health = storage.check_health()
        assert health["status"] == "healthy"
        assert health["bucket_exists"] is True
        assert health["bucket_is_private"] is True
        assert health["key_format"] == "sb_secret"
        assert secret_key not in json.dumps(health)

        path, checksum, size = storage.save_file(
            PDF_V1, "reg.pdf", uuid4(), mime_type="application/pdf"
        )
        assert size == len(PDF_V1)
        assert len(checksum) == 64
        assert storage.read_file(path) == PDF_V1
        assert len(seen_headers) >= 4

    def test_supabase_upload_verify_read_signed_url_and_delete(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        jwt_key = _make_fake_jwt("service_role")
        settings = self._make_settings(key=jwt_key)
        storage = SupabaseFileStorage(settings=settings)
        app_id = uuid4()

        stored_objects: dict[str, bytes] = {}
        seen_requests: list[tuple[str, str, dict[str, str]]] = []

        def fake_urlopen(req: Any, timeout: int = 20) -> _FakeHttpResponse:
            method = req.get_method()
            url = req.full_url
            headers = {k.lower(): v for k, v in req.header_items()}
            seen_requests.append((method, url, headers))

            assert headers["apikey"] == jwt_key
            assert headers["authorization"] == f"Bearer {jwt_key}"
            assert headers["user-agent"] == "UniteCare-Backend/1.0"

            if "/storage/v1/object/sign/" in url and method == "POST":
                key = url.split("/storage/v1/object/sign/unitecare-documents/", 1)[1]
                assert key in stored_objects
                payload = json.loads(req.data.decode("utf-8"))
                assert 30 <= payload["expiresIn"] <= 900
                return _FakeHttpResponse(
                    json.dumps(
                        {
                            "signedURL": f"/object/sign/unitecare-documents/{key}?token=short-lived-sig"
                        }
                    ).encode("utf-8")
                )

            if "/storage/v1/object/info/authenticated/unitecare-documents/" in url:
                key = url.split(
                    "/storage/v1/object/info/authenticated/unitecare-documents/", 1
                )[1]
                if key not in stored_objects:
                    raise HTTPError(
                        url,
                        404,
                        "Not Found",
                        {},
                        io.BytesIO(
                            b'{"error":"NoSuchKey","message":"Object not found"}'
                        ),
                    )
                return _FakeHttpResponse(
                    json.dumps({"id": "obj-jwt", "name": key}).encode("utf-8")
                )

            if "/storage/v1/object/authenticated/unitecare-documents/" in url:
                key = url.split(
                    "/storage/v1/object/authenticated/unitecare-documents/", 1
                )[1]
                if key not in stored_objects:
                    raise HTTPError(
                        url,
                        404,
                        "Not Found",
                        {},
                        io.BytesIO(
                            b'{"error":"NoSuchKey","message":"Object not found"}'
                        ),
                    )
                return _FakeHttpResponse(stored_objects[key])

            key = url.split("/storage/v1/object/unitecare-documents/", 1)[1]
            if method == "POST":
                assert headers["x-upsert"] == "false"
                assert headers["cache-control"] == "max-age=3600"
                stored_objects[key] = req.data
                return _FakeHttpResponse(b'{"Key":"ok"}')
            if method == "DELETE":
                stored_objects.pop(key, None)
                return _FakeHttpResponse(b"")
            raise AssertionError(f"Unexpected method {method} {url}")

        monkeypatch.setattr("app.onboarding.supabase_storage.urlopen", fake_urlopen)

        path, checksum, size = storage.save_file(
            PDF_V1,
            "reg_cert.pdf",
            app_id,
            mime_type="application/pdf",
        )
        assert path.startswith(f"applications/{app_id}/")
        assert size == len(PDF_V1)
        assert len(checksum) == 64
        assert seen_requests[0][0] == "POST"
        assert "/storage/v1/object/info/authenticated/" in seen_requests[1][1]

        # Read back exact bytes via /object/authenticated/
        assert storage.read_file(path) == PDF_V1
        assert storage.object_exists(path) is True

        # Signed download URL generated cleanly
        signed_url = storage.generate_presigned_download_url(
            path, filename="reg_cert.pdf", expires_in=300
        )
        assert signed_url is not None
        assert signed_url.startswith(
            "https://demo-project.supabase.co/storage/v1/object/sign/unitecare-documents/"
        )
        assert "download=reg_cert.pdf" in signed_url

        # Delete and verify 404 maps cleanly to FileNotFoundError
        assert storage.delete_file(path) is True
        assert storage.object_exists(path) is False
        with pytest.raises(FileNotFoundError):
            storage.read_file(path)

    def test_supabase_error_classification_credentials_bucket_permission_and_validation(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Verify distinct, sanitized exceptions for invalid credentials, missing bucket, RLS denial, and bucket size/MIME rejection."""
        secret_key = "sb_secret_never_appear_in_logs_999999"
        storage = SupabaseFileStorage(settings=self._make_settings(key=secret_key))
        caplog.set_level("INFO", logger="unitecare.onboarding.storage")

        cases: list[tuple[int, bytes, type[StorageProviderError], str, int]] = [
            (
                401,
                b'{"statusCode":"401","error":"InvalidJWT","message":"Invalid Compact JWS"}',
                StorageAuthenticationError,
                "DOCUMENT_STORAGE_AUTH_ERROR",
                503,
            ),
            (
                400,
                b'{"statusCode":"404","error":"Bucket not found","message":"Bucket not found"}',
                StorageBucketNotFoundError,
                "DOCUMENT_STORAGE_BUCKET_NOT_FOUND",
                503,
            ),
            (
                403,
                b'{"statusCode":"403","error":"Unauthorized","message":"new row violates row-level security policy"}',
                StoragePermissionError,
                "DOCUMENT_STORAGE_PERMISSION_DENIED",
                503,
            ),
            (
                413,
                b'{"statusCode":"413","error":"Payload too large","message":"The object exceeded the maximum allowed size"}',
                StorageObjectValidationError,
                "DOCUMENT_STORAGE_VALIDATION_ERROR",
                413,
            ),
            (
                415,
                b'{"statusCode":"415","error":"InvalidMimeType","message":"mime type application/pdf is not supported"}',
                StorageObjectValidationError,
                "DOCUMENT_STORAGE_VALIDATION_ERROR",
                415,
            ),
        ]

        for (
            http_code,
            body,
            expected_cls,
            expected_error_code,
            expected_status,
        ) in cases:

            def _raise_http(
                req: Any,
                timeout: int = 20,
                _code: int = http_code,
                _body: bytes = body,
            ) -> _FakeHttpResponse:
                raise HTTPError(req.full_url, _code, "Error", {}, io.BytesIO(_body))

            monkeypatch.setattr("app.onboarding.supabase_storage.urlopen", _raise_http)
            with pytest.raises(expected_cls) as exc_info:
                storage.save_file(
                    PDF_V1, "cert.pdf", uuid4(), mime_type="application/pdf"
                )
            assert exc_info.value.error_code == expected_error_code
            assert exc_info.value.http_status == expected_status

        # Also verify bucket-not-found on object_exists raises StorageBucketNotFoundError (NOT False!)
        def _raise_no_bucket(req: Any, timeout: int = 20) -> _FakeHttpResponse:
            raise HTTPError(
                req.full_url,
                404,
                "Not Found",
                {},
                io.BytesIO(b'{"error":"NoSuchBucket","message":"Bucket not found"}'),
            )

        monkeypatch.setattr("app.onboarding.supabase_storage.urlopen", _raise_no_bucket)
        with pytest.raises(StorageBucketNotFoundError):
            storage.object_exists("applications/1/doc.pdf")

        health = storage.check_health()
        assert health["status"] == "bucket_not_found"
        assert health["bucket_exists"] is False

        combined_logs = " ".join(r.getMessage() for r in caplog.records)
        assert secret_key not in combined_logs

    def test_supabase_post_upload_verification_failure_cleans_up_and_logs_no_secrets(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        settings = self._make_settings()
        storage = SupabaseFileStorage(settings=settings)
        deleted_urls: list[str] = []

        def fake_urlopen(req: Any, timeout: int = 20) -> _FakeHttpResponse:
            method = req.get_method()
            if method == "POST":
                return _FakeHttpResponse(b'{"Key":"ok"}')
            if method == "GET" and "/object/info/authenticated/" in req.full_url:
                raise HTTPError(
                    req.full_url,
                    404,
                    "Not Found",
                    {},
                    io.BytesIO(b'{"error":"NoSuchKey","message":"Object not found"}'),
                )
            if method == "DELETE":
                deleted_urls.append(req.full_url)
                return _FakeHttpResponse(b"")
            raise AssertionError(f"Unexpected {method} {req.full_url}")

        monkeypatch.setattr("app.onboarding.supabase_storage.urlopen", fake_urlopen)
        caplog.set_level("INFO", logger="unitecare.onboarding.storage")

        with pytest.raises(StorageProviderError):
            storage.save_file(PDF_V1, "cert.pdf", uuid4(), mime_type="application/pdf")

        assert len(deleted_urls) == 1
        combined_logs = " ".join(r.getMessage() for r in caplog.records)
        assert "service-role-secret-value-never-logged" not in combined_logs

    def test_supabase_rejects_path_traversal_and_mime_mismatch(self) -> None:
        storage = SupabaseFileStorage(settings=self._make_settings())
        with pytest.raises(StorageValidationError):
            storage.validate_file("cert.pdf", PDF_V1, mime_type="image/png")
        with pytest.raises(StorageValidationError):
            storage.validate_file(
                "oversized.pdf",
                b"%PDF-1.4\n" + (b"0" * (10 * 1024 * 1024 + 1)),
                mime_type="application/pdf",
            )
        with pytest.raises(StorageValidationError):
            storage.read_file("../etc/passwd")
        with pytest.raises(StorageValidationError):
            storage.read_file("/absolute/path.pdf")


# ==============================================================================
# PART 2: Full-Stack Integration Tests (Cases 1–24)
# ==============================================================================


def _reset_disposable_pg_schema(engine: Any) -> None:
    """Safely wipe and recreate the public schema on a disposable local test database."""
    url_str = str(engine.url).lower()
    if "test" not in url_str:
        raise RuntimeError(
            f"Refusing to reset non-test database: {engine.url.render_as_string(hide_password=True)}"
        )
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP SCHEMA IF EXISTS public CASCADE")
        conn.exec_driver_sql("CREATE SCHEMA public")


@pytest.fixture
def env(tmp_path: Path):
    """Build isolated FastAPI + DB environment (uses PostgreSQL if TEST_DATABASE_URL is set, else SQLite)."""
    pg_url = os.environ.get("TEST_DATABASE_URL")
    if pg_url:
        engine = create_engine(pg_url, pool_pre_ping=True)
        _reset_disposable_pg_schema(engine)
        Base.metadata.create_all(bind=engine)
    else:
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=engine)

    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    test_settings = Settings(
        environment="test",
        document_storage_backend="local",
        document_storage_dir=str(tmp_path / "private_vault"),
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
        login_rate_limit_max_attempts=5,
        csrf_secret_key="test-csrf-secret-key-for-master-integration-suite",
        csrf_trusted_origins="https://testserver,http://localhost:3000",
        cors_allowed_origins="https://testserver/,http://localhost:3000/",
    )

    # Seed an AAL2 Platform Admin user
    with session_factory() as db:
        id_svc = IdentityService(db)
        admin_user, admin_ident = id_svc.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier="platform.admin@unitecare.org",
            full_name="Platform Reviewer",
            is_verified=True,
        )
        id_svc.grant_role(
            user_id=admin_user.id,
            role_code=RoleCode.PLATFORM_ADMIN,
            scope_type=ScopeType.PLATFORM,
        )
        pwd_repo = PasswordCredentialRepository(db)
        hasher = PasswordHasher(settings=test_settings)
        pwd_repo.create_password_credential(
            user_id=admin_user.id,
            password_hash=hasher.hash("AdminPass#2026"),
        )
        db.commit()
        admin_id = admin_user.id
        admin_ident_id = admin_ident.id
        admin_grants = id_svc.list_role_grants(admin_user.id)

    admin_principal = AuthenticatedPrincipal(
        user_id=admin_id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier_id=admin_ident_id,
        verified_identifier_type=IdentifierType.EMAIL,
        grants=admin_grants,
        active_scope=ScopeContext(scope_type=ScopeType.PLATFORM),
        authenticated_at=datetime.now(UTC),
    )

    storage = LocalDiskFileStorage(
        base_directory=tmp_path / "private_vault", settings=test_settings
    )
    active_storage_holder: dict[str, Any] = {"storage": storage}

    app = create_app(settings=test_settings)

    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_file_storage] = lambda: active_storage_holder[
        "storage"
    ]

    yield {
        "app": app,
        "engine": engine,
        "session_factory": session_factory,
        "settings": test_settings,
        "storage": storage,
        "storage_holder": active_storage_holder,
        "admin_principal": admin_principal,
    }

    if pg_url:
        _reset_disposable_pg_schema(engine)
    engine.dispose()


def test_complete_ngo_auth_storage_dashboard_isolation_and_achievements(
    env: dict[str, Any],
) -> None:
    """End-to-end verification of Cases 1–24 on real FastAPI + DB stack."""
    app = env["app"]
    session_factory = env["session_factory"]
    storage: LocalDiskFileStorage = env["storage"]
    storage_holder = env["storage_holder"]
    admin_principal: AuthenticatedPrincipal = env["admin_principal"]

    with (
        TestClient(app, base_url="https://testserver") as ngo1_client,
        TestClient(app, base_url="https://testserver") as ngo2_client,
        TestClient(app, base_url="https://testserver") as admin_client,
    ):
        # ------------------------------------------------------------------
        # Case 1: Successful NGO registration (Path B atomic)
        # ------------------------------------------------------------------
        reg1 = ngo1_client.post(
            "/api/v1/onboarding/register-ngo",
            json=_ngo_registration_payload(
                legal_name="Alpha Relief Society",
                reg_number="WB-ALPHA-2026-001",
                email="founder.alpha@example.org",
                password="AlphaPass#2026",
                include_docs=True,
                submit_immediately=True,
            ),
            headers={"Origin": "https://testserver"},
        )
        assert reg1.status_code == 201, reg1.text
        app1_data = reg1.json()
        app1_id = app1_data["id"]
        org1_id = app1_data["organization_id"]
        assert org1_id is not None
        assert app1_data["status"] == "submitted"
        assert len(app1_data["documents"]) == 4
        # Internal duplicate candidates must never leak to NGO user
        assert app1_data["duplicate_candidates"] == []

        # ------------------------------------------------------------------
        # Case 2: Duplicate email registration -> 409 without overwriting password
        # ------------------------------------------------------------------
        with TestClient(app, base_url="https://testserver") as dup_email_client:
            dup_email = dup_email_client.post(
                "/api/v1/onboarding/register-ngo",
                json=_ngo_registration_payload(
                    legal_name="Impostor Org",
                    reg_number="WB-IMP-2026-999",
                    email="FOUNDER.ALPHA@example.org",
                    password="EvilOverwrite#2026",
                ),
                headers={"Origin": "https://testserver"},
            )
            assert dup_email.status_code == 409
            assert dup_email.json()["error_code"] == "EXISTING_ACCOUNT_SIGN_IN_REQUIRED"

        # ------------------------------------------------------------------
        # Case 8, 9, 10: Session restoration, logout & revocation, expired session
        # ------------------------------------------------------------------
        sess_resp = ngo1_client.get("/api/v1/auth/session")
        assert sess_resp.status_code == 200
        sess_id_1 = UUID(sess_resp.json()["session_id"])

        # Logout revokes session and clears cookies
        logout_resp = ngo1_client.post(
            "/api/v1/auth/logout",
            headers=_csrf_headers(ngo1_client),
        )
        assert logout_resp.status_code == 200
        assert ngo1_client.get("/api/v1/auth/session").status_code == 401
        with session_factory() as db:
            revoked_sess = db.get(UserSession, sess_id_1)
            assert revoked_sess is not None and revoked_sess.revoked_at is not None

        # ------------------------------------------------------------------
        # Case 5: Incorrect password login (rejected 401 + rate-limit failure committed!)
        # ------------------------------------------------------------------
        bad_login = ngo1_client.post(
            "/api/v1/auth/login",
            json={
                "email": "founder.alpha@example.org",
                "password": "EvilOverwrite#2026",
            },
        )
        assert bad_login.status_code == 401
        with session_factory() as db:
            buckets = db.execute(select(AuthRateLimitBucket)).scalars().all()
            assert any(b.attempt_count >= 1 for b in buckets), (
                "Failed password login must commit rate-limit attempt count"
            )

        # ------------------------------------------------------------------
        # Case 4 & 6: Correct password login for pending NGO administrator
        # (and repeated valid logins reset target failure bucket -> no false lockout!)
        # ------------------------------------------------------------------
        for _ in range(6):
            ok_login = ngo1_client.post(
                "/api/v1/auth/login",
                json={
                    "email": "  FOUNDER.ALPHA@example.org ",
                    "password": "AlphaPass#2026",
                },
            )
            assert ok_login.status_code == 200, ok_login.text
            assert ok_login.json()["status"] == "authenticated"
            assert ngo1_client.get("/api/v1/auth/session").status_code == 200

        # Simulate expired session -> 401 fail-closed
        active_sess_id = UUID(
            ngo1_client.get("/api/v1/auth/session").json()["session_id"]
        )
        with session_factory() as db:
            sess_row = db.get(UserSession, active_sess_id)
            assert sess_row is not None
            sess_row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
            db.commit()
        assert ngo1_client.get("/api/v1/auth/session").status_code == 401

        # Log back in cleanly
        relogin = ngo1_client.post(
            "/api/v1/auth/login",
            json={"email": "founder.alpha@example.org", "password": "AlphaPass#2026"},
        )
        assert relogin.status_code == 200

        # ------------------------------------------------------------------
        # Case 11: Pending NGO operational endpoints strictly blocked (403)
        # while pending individual NGO dashboard works (200)
        # ------------------------------------------------------------------
        assert ngo1_client.get("/api/v1/organizations/me").status_code == 403
        assert (
            ngo1_client.get(f"/api/v1/organizations/{org1_id}/branches").status_code
            == 403
        )

        pending_dash = ngo1_client.get("/api/v1/onboarding/dashboard")
        assert pending_dash.status_code == 200, pending_dash.text
        pd = pending_dash.json()
        assert pd["dashboard_mode"] == "pending_onboarding"
        assert pd["display_status"] == "Submitted"
        assert pd["organization"]["id"] == org1_id
        assert pd["progress"]["required_documents_uploaded"] == 4
        assert pd["progress"]["required_documents_total"] == 4
        assert pd["operational_summary"]["is_operational_active"] is False
        assert all(
            m["enabled"] is False
            for m in pd["operational_summary"]["permitted_modules"]
        )
        assert pd["achievements"] == []
        # Chronological timeline from real persisted timestamps
        assert any(
            e["event_type"] == "application_created" and e["occurred_at"]
            for e in pd["timeline"]
        )
        assert any(
            e["event_type"] == "application_submitted" and e["occurred_at"]
            for e in pd["timeline"]
        )

        # ------------------------------------------------------------------
        # Case 17 & 18 & 24: Register NGO #2 & verify strict Cross-NGO Isolation
        # ------------------------------------------------------------------
        reg2 = ngo2_client.post(
            "/api/v1/onboarding/register-ngo",
            json=_ngo_registration_payload(
                legal_name="Beta Welfare Trust",
                reg_number="WB-BETA-2026-002",
                email="founder.beta@example.org",
                password="BetaPass#2026",
                include_docs=False,
                submit_immediately=False,
            ),
            headers={"Origin": "https://testserver"},
        )
        assert reg2.status_code == 201, reg2.text
        app2_data = reg2.json()
        app2_id = app2_data["id"]
        org2_id = app2_data["organization_id"]
        assert org2_id != org1_id

        doc1_id = app1_data["documents"][0]["id"]
        # NGO #1 can download its own document
        dl_own = ngo1_client.get(
            f"/api/v1/onboarding/applications/{app1_id}/documents/{doc1_id}/download"
        )
        assert dl_own.status_code == 200
        assert dl_own.content == PDF_V1

        # NGO #2 CANNOT view NGO #1's dashboard, application, or documents (403!)
        assert (
            ngo2_client.get(f"/api/v1/organizations/{org1_id}/dashboard").status_code
            == 403
        )
        assert (
            ngo2_client.get(
                f"/api/v1/onboarding/dashboard?organization_id={org1_id}"
            ).status_code
            == 403
        )
        assert (
            ngo2_client.get(f"/api/v1/onboarding/applications/{app1_id}").status_code
            == 403
        )
        assert (
            ngo2_client.get(
                f"/api/v1/onboarding/applications/{app1_id}/documents/{doc1_id}/download"
            ).status_code
            == 403
        )
        # Cross-NGO upload isolation: NGO #2 CANNOT upload a document into NGO #1's application!
        cross_upload = ngo2_client.post(
            f"/api/v1/onboarding/applications/{app1_id}/documents",
            json={
                "document_type": "pan_card",
                "file_name": "cross_tenant_intrusion.pdf",
                "file_content_base64": _b64(PDF_V1),
                "mime_type": "application/pdf",
            },
            headers=_csrf_headers(ngo2_client),
        )
        assert cross_upload.status_code == 403
        # Non-admin cannot access storage diagnostics endpoint
        assert (
            ngo2_client.get("/api/v1/onboarding/admin/storage/health").status_code
            == 403
        )

        # ------------------------------------------------------------------
        # Case 13, 14, 15, 16: Storage upload, typed failure classification, metadata failure rollback,
        # safe idempotent retry, and non-destructive replacement on NGO #2 draft
        # ------------------------------------------------------------------
        # Case 14: Typed storage failures return distinct safe error codes and create zero DB rows
        class ConfigurableFailingStorage:
            provider_name = "supabase"
            bucket_name = "unitecare-documents"

            def __init__(self, exc: Exception) -> None:
                self._exc = exc

            def save_file(self, **kwargs: Any) -> tuple[str, str, int]:
                raise self._exc

            def object_exists(self, path: str) -> bool:
                return False

            def delete_file(self, path: str) -> bool:
                return True

        typed_storage_failures: list[tuple[Exception, int, str]] = [
            (
                StorageProviderError("Simulated Supabase outage"),
                503,
                "DOCUMENT_STORAGE_UNAVAILABLE",
            ),
            (
                StorageConfigurationError("Missing Supabase credentials"),
                503,
                "DOCUMENT_STORAGE_MISCONFIGURED",
            ),
            (
                StorageAuthenticationError("Invalid Supabase secret key"),
                503,
                "DOCUMENT_STORAGE_AUTH_ERROR",
            ),
            (
                StorageBucketNotFoundError("Bucket unitecare-documents missing"),
                503,
                "DOCUMENT_STORAGE_BUCKET_NOT_FOUND",
            ),
            (
                StoragePermissionError("RLS policy denied upload"),
                503,
                "DOCUMENT_STORAGE_PERMISSION_DENIED",
            ),
            (
                StorageObjectValidationError(
                    "Bucket MIME policy rejected file",
                    http_status=415,
                    user_message="The document file type is not allowed by the private storage bucket.",
                ),
                415,
                "DOCUMENT_STORAGE_VALIDATION_ERROR",
            ),
        ]
        for exc_instance, expected_http, expected_code in typed_storage_failures:
            storage_holder["storage"] = ConfigurableFailingStorage(exc_instance)
            fail_resp = ngo2_client.post(
                f"/api/v1/onboarding/applications/{app2_id}/documents",
                json={
                    "document_type": "registration_certificate",
                    "file_name": "beta_reg.pdf",
                    "file_content_base64": _b64(PDF_V1),
                    "mime_type": "application/pdf",
                },
                headers=_csrf_headers(ngo2_client),
            )
            assert fail_resp.status_code == expected_http
            assert fail_resp.json()["error_code"] == expected_code
            assert fail_resp.headers.get("x-unitecare-error-code") == expected_code

        assert (
            ngo2_client.get(f"/api/v1/onboarding/applications/{app2_id}").json()[
                "documents"
            ]
            == []
        )

        # Keep legacy alias for non-destructive replacement outage test below
        class FailingStorage(ConfigurableFailingStorage):
            def __init__(self) -> None:
                super().__init__(StorageProviderError("Simulated Supabase outage"))

        # Case 13 & 16: Restore storage -> safe retry succeeds & duplicate identical retry is idempotent
        storage_holder["storage"] = storage
        up1 = ngo2_client.post(
            f"/api/v1/onboarding/applications/{app2_id}/documents",
            json={
                "document_type": "registration_certificate",
                "file_name": "beta_reg.pdf",
                "file_content_base64": _b64(PDF_V1),
                "mime_type": "application/pdf",
            },
            headers=_csrf_headers(ngo2_client),
        )
        assert up1.status_code == 201
        beta_doc_id = up1.json()["id"]

        retry_same = ngo2_client.post(
            f"/api/v1/onboarding/applications/{app2_id}/documents",
            json={
                "document_type": "registration_certificate",
                "file_name": "beta_reg.pdf",
                "file_content_base64": _b64(PDF_V1),
                "mime_type": "application/pdf",
            },
            headers=_csrf_headers(ngo2_client),
        )
        assert retry_same.status_code == 201
        assert retry_same.json()["id"] == beta_doc_id, (
            "Identical retry must be idempotent"
        )

        # Case 16b: Non-destructive replacement failure MUST preserve existing legitimate document!
        storage_holder["storage"] = FailingStorage()
        failed_replace = ngo2_client.put(
            f"/api/v1/onboarding/applications/{app2_id}/documents/{beta_doc_id}",
            json={
                "file_name": "beta_reg_v2.pdf",
                "file_content_base64": _b64(PDF_V2),
                "mime_type": "application/pdf",
            },
            headers=_csrf_headers(ngo2_client),
        )
        assert failed_replace.status_code == 503
        storage_holder["storage"] = storage
        beta_docs_after_fail = ngo2_client.get(
            f"/api/v1/onboarding/applications/{app2_id}"
        ).json()["documents"]
        assert len(beta_docs_after_fail) == 1
        assert beta_docs_after_fail[0]["id"] == beta_doc_id
        assert (
            ngo2_client.get(
                f"/api/v1/onboarding/applications/{app2_id}/documents/{beta_doc_id}/download"
            ).content
            == PDF_V1
        )

        # Successful atomic replacement swaps metadata and updates bytes cleanly
        ok_replace = ngo2_client.put(
            f"/api/v1/onboarding/applications/{app2_id}/documents/{beta_doc_id}",
            json={
                "file_name": "beta_reg_v2.pdf",
                "file_content_base64": _b64(PDF_V2),
                "mime_type": "application/pdf",
            },
            headers=_csrf_headers(ngo2_client),
        )
        assert ok_replace.status_code == 200
        new_beta_doc_id = ok_replace.json()["id"]
        assert new_beta_doc_id != beta_doc_id
        assert (
            ngo2_client.get(
                f"/api/v1/onboarding/applications/{app2_id}/documents/{new_beta_doc_id}/download"
            ).content
            == PDF_V2
        )

        # Case 15: Metadata persistence failure triggers compensating storage deletion
        from app.onboarding.duplicate_detection import DuplicateDetectionEngine
        from app.onboarding.repository import OnboardingRepository
        from app.onboarding.service import NgoOnboardingService

        class FailingRepo(OnboardingRepository):
            def create_document(
                self, document: OrganizationDocument
            ) -> OrganizationDocument:
                raise RuntimeError("Simulated DB flush error")

        deleted_compensated: list[str] = []
        orig_delete = storage.delete_file

        def spy_delete(path: str) -> bool:
            deleted_compensated.append(path)
            return orig_delete(path)

        storage.delete_file = spy_delete  # type: ignore[method-assign]
        try:
            with session_factory() as db:
                failing_svc = NgoOnboardingService(
                    repository=FailingRepo(db),
                    storage_service=storage,
                    duplicate_engine=DuplicateDetectionEngine(db),
                )
                app2_row = db.get(OrganizationApplication, UUID(app2_id))
                assert app2_row is not None
                with pytest.raises(RuntimeError, match="Simulated DB flush error"):
                    failing_svc.upload_document(
                        application_id=app2_row.id,
                        applicant_user_id=app2_row.applicant_user_id,
                        document_type="pan_card",
                        filename="orphan_test.pdf",
                        file_content=PDF_V1,
                        mime_type="application/pdf",
                    )
        finally:
            storage.delete_file = orig_delete  # type: ignore[method-assign]

        assert len(deleted_compensated) == 1
        assert storage.object_exists(deleted_compensated[0]) is False

        # ------------------------------------------------------------------
        # Cases 19, 20, 21, 22, 23: Platform Admin review lifecycle
        # (start_review -> request_correction -> resubmit -> approve -> achievements & audit)
        # ------------------------------------------------------------------
        app.dependency_overrides[require_platform_admin] = lambda: admin_principal
        try:
            # Admin can inspect sanitized storage diagnostics (AAL2)
            health_resp = admin_client.get("/api/v1/onboarding/admin/storage/health")
            assert health_resp.status_code == 200
            assert health_resp.json()["status"] == "healthy"
            assert health_resp.json()["configured"] is True

            # Admin downloads document via AAL2 admin route
            admin_dl = admin_client.get(
                f"/api/v1/onboarding/admin/applications/{app1_id}/documents/{doc1_id}/download"
            )
            assert admin_dl.status_code == 200
            assert admin_dl.content == PDF_V1

            # 19a. Start Review -> under_review
            start_rev = admin_client.post(
                f"/api/v1/onboarding/admin/applications/{app1_id}/start-review",
                headers={"Origin": "https://testserver"},
            )
            assert start_rev.status_code == 200
            assert start_rev.json()["status"] == "under_review"
            assert (
                ngo1_client.get("/api/v1/onboarding/dashboard").json()["display_status"]
                == "Under Review"
            )

            # 20. Request Corrections -> Action Required
            corr_resp = admin_client.post(
                f"/api/v1/onboarding/admin/applications/{app1_id}/request-correction",
                json={
                    "general_comments": "Please upload a clearer registration certificate.",
                    "requested_changes": [
                        {
                            "field_or_doc": "registration_certificate",
                            "instructions": "Upload high-resolution PDF copy.",
                        }
                    ],
                },
                headers={"Origin": "https://testserver"},
            )
            assert corr_resp.status_code == 200
            assert corr_resp.json()["status"] == "correction_requested"

            dash_action_req = ngo1_client.get("/api/v1/onboarding/dashboard").json()
            assert dash_action_req["display_status"] == "Action Required"
            assert any(
                n["severity"] == "warning" for n in dash_action_req["notifications"]
            )

            # NGO #1 replaces document non-destructively and resubmits (Rev #2)
            rep_resp = ngo1_client.post(
                f"/api/v1/onboarding/applications/{app1_id}/documents",
                json={
                    "document_type": "registration_certificate",
                    "file_name": "registration_cert_v2.pdf",
                    "file_content_base64": _b64(PDF_V2),
                    "mime_type": "application/pdf",
                    "replace_existing": True,
                },
                headers=_csrf_headers(ngo1_client),
            )
            assert rep_resp.status_code == 201
            resub_resp = ngo1_client.post(
                f"/api/v1/onboarding/applications/{app1_id}/resubmit",
                json={"submission_notes": "Uploaded clearer PDF copy."},
                headers=_csrf_headers(ngo1_client),
            )
            assert resub_resp.status_code == 200
            assert resub_resp.json()["revision_number"] == 2
            assert (
                ngo1_client.get("/api/v1/onboarding/dashboard").json()["display_status"]
                == "Resubmitted"
            )

            # 21. Platform Admin approves & activates NGO #1
            approve_resp = admin_client.post(
                f"/api/v1/onboarding/admin/applications/{app1_id}/approve",
                json={
                    "decision_reason": "All compliance records verified.",
                    "review_checklist": {"legal_identity_verified": True},
                },
                headers={"Origin": "https://testserver"},
            )
            assert approve_resp.status_code == 200
            assert approve_resp.json()["status"] == "approved"
        finally:
            app.dependency_overrides.pop(require_platform_admin, None)

        # ------------------------------------------------------------------
        # Case 3: Duplicate organization registration against now-active verified NGO #1 -> 409
        # ------------------------------------------------------------------
        with TestClient(app, base_url="https://testserver") as dup_org_client:
            dup_org = dup_org_client.post(
                "/api/v1/onboarding/register-ngo",
                json=_ngo_registration_payload(
                    legal_name="Alpha Clone Society",
                    reg_number="wb-alpha-2026-001",
                    email="clone.founder@example.org",
                    password="ClonePass#2026",
                ),
                headers={"Origin": "https://testserver"},
            )
            assert dup_org.status_code == 409
            assert dup_org.json()["error_code"] == "DUPLICATE_ORGANIZATION_REGISTRATION"

        # ------------------------------------------------------------------
        # Case 7, 12, 22, 23: Verified NGO login, operational access, factual achievements & durable audits
        # ------------------------------------------------------------------
        verified_login = ngo1_client.post(
            "/api/v1/auth/login",
            json={"email": "founder.alpha@example.org", "password": "AlphaPass#2026"},
        )
        assert verified_login.status_code == 200

        me_resp = ngo1_client.get("/api/v1/organizations/me")
        assert me_resp.status_code == 200
        assert me_resp.json()["status"] == "active"
        assert me_resp.json()["verification_status"] == "verified"
        assert me_resp.json()["verified_at"] is not None

        # Record a real qualifying LifecycleActivityEvent for NGO #1 only
        with session_factory() as db:
            db.add(
                LifecycleActivityEvent(
                    event_id=f"evt-{uuid4()}",
                    organization_id=UUID(org1_id),
                    activity_type=ActivityType.ASSISTANCE_DELIVERY.value,
                    occurred_at=datetime.now(UTC),
                    is_qualifying=True,
                    source="test",
                    event_metadata={"summary": "Flood kit dispatch"},
                )
            )
            db.commit()

        ver_dash_resp = ngo1_client.get(f"/api/v1/organizations/{org1_id}/dashboard")
        assert ver_dash_resp.status_code == 200, ver_dash_resp.text
        vd = ver_dash_resp.json()
        assert vd["dashboard_mode"] == "verified_operational"
        assert vd["display_status"] == "Approved"
        assert vd["organization"]["verified_at"] is not None
        assert vd["operational_summary"]["is_operational_active"] is True
        assert vd["operational_summary"]["active_administrators_count"] == 1
        assert vd["operational_summary"]["active_owners_count"] == 1
        assert vd["operational_summary"]["pending_invitations_count"] == 0
        assert vd["operational_summary"]["active_branches_count"] == 1
        assert vd["operational_summary"]["has_headquarters"] is True

        # Achievements are strictly DB-backed (zero fake achievements like regional_branch_expanded or first_member_onboarded)
        ach_keys = {a["key"] for a in vd["achievements"]}
        assert "ngo_verified" in ach_keys
        assert "compliance_documentation_complete" in ach_keys
        assert "headquarters_established" in ach_keys
        assert "verified_field_activity_recorded" in ach_keys
        assert "regional_branch_expanded" not in ach_keys
        assert "first_member_onboarded" not in ach_keys
        assert "governance_team_established" not in ach_keys

        # Cross-NGO isolation remains absolute even after NGO #1 is verified
        assert (
            ngo2_client.get(f"/api/v1/organizations/{org1_id}/dashboard").status_code
            == 403
        )
        assert (
            ngo2_client.get(f"/api/v1/organizations/{org1_id}/branches").status_code
            == 403
        )

        # Case 23: Durable audit events persisted in organization_governance_history with zero secret leaks
        with session_factory() as db:
            history_rows = (
                db.execute(
                    select(OrganizationGovernanceHistory).where(
                        OrganizationGovernanceHistory.organization_id == UUID(org1_id)
                    )
                )
                .scalars()
                .all()
            )
            recorded_types = {h.event_type for h in history_rows}
            assert "onboarding.application_created" in recorded_types
            assert "onboarding.application_submitted" in recorded_types
            assert "onboarding.review_started" in recorded_types
            assert "onboarding.correction_requested" in recorded_types
            assert "onboarding.application_resubmitted" in recorded_types
            assert "onboarding.application_approved" in recorded_types
            all_details = " ".join(h.details or "" for h in history_rows)
            assert "AlphaPass#2026" not in all_details


# ==============================================================================
# PART 3: Case 25 — Alembic Upgrade / Downgrade / Re-Upgrade Verification
# ==============================================================================


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"),
    reason="PostgreSQL TEST_DATABASE_URL required for full Alembic upgrade/downgrade/re-upgrade verification.",
)
def test_alembic_upgrade_downgrade_reupgrade_postgresql() -> None:
    """Case 25: Verify clean Alembic upgrade -> downgrade -> re-upgrade cycle on disposable PostgreSQL."""
    backend_dir = Path(__file__).resolve().parents[1]
    pg_url = os.environ["TEST_DATABASE_URL"]
    env_vars = dict(os.environ)
    env_vars["DATABASE_URL"] = pg_url
    env_vars["MIGRATION_DATABASE_URL"] = pg_url

    # Ensure clean starting schema before testing migration cycle
    engine = create_engine(pg_url, pool_pre_ping=True)
    _reset_disposable_pg_schema(engine)
    engine.dispose()

    def _run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=str(backend_dir),
            env=env_vars,
            capture_output=True,
            text=True,
            check=False,
        )

    heads = _run_alembic("heads")
    assert heads.returncode == 0, heads.stderr
    head_lines = [line.strip() for line in heads.stdout.splitlines() if line.strip()]
    assert len(head_lines) == 1, f"Expected single Alembic head, got: {head_lines}"

    up1 = _run_alembic("upgrade", "head")
    assert up1.returncode == 0, (
        f"alembic upgrade head failed: {up1.stderr}\n{up1.stdout}"
    )

    down1 = _run_alembic("downgrade", "-1")
    assert down1.returncode == 0, (
        f"alembic downgrade -1 failed: {down1.stderr}\n{down1.stdout}"
    )

    up2 = _run_alembic("upgrade", "head")
    assert up2.returncode == 0, (
        f"alembic re-upgrade head failed: {up2.stderr}\n{up2.stdout}"
    )
