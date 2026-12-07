"""Comprehensive tests for volunteer private document storage (Supabase Storage & encryption).

Covers:
1. Configuration validation (missing bucket ID fails closed, whitespace normalization, space/slug IDs).
2. Supabase HTTP failure classification through volunteer & member endpoints:
   - missing config -> 503 DOCUMENT_STORAGE_MISCONFIGURED
   - bucket not found (404) -> 503 DOCUMENT_STORAGE_BUCKET_NOT_FOUND + zero partial rows
   - auth failure (401) -> 503 DOCUMENT_STORAGE_AUTH_ERROR
   - permission denied (403) -> 503 DOCUMENT_STORAGE_PERMISSION_DENIED
   - MIME restriction (415) -> 415 DOCUMENT_STORAGE_VALIDATION_FAILED
   - upstream unavailable -> 503 DOCUMENT_STORAGE_UNAVAILABLE
3. Partial upload rollback (compensating DELETE cleans up earlier uploaded blobs on later failure).
4. Successful end-to-end encrypted Gov ID + supporting PDF upload into configured existing bucket,
   authorized retrieval/decryption, private headers, zero public URLs, and cross-org access rejection.
5. Idempotent retry via Idempotency-Key without duplicate applications or storage uploads.
6. Platform Admin storage health diagnostics (bucket privacy, MIME compatibility, admin guidance, no secrets).
"""

from __future__ import annotations

import base64
import io
import json
import urllib.error
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote, unquote
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.auth.models
import app.auth.otp.models
import app.governance.models
import app.identity.models
import app.lifecycle.models
import app.members.models
import app.onboarding.models
import app.organizations.models
import app.sessions.models
import app.volunteers.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity.enums import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.models import UserAccount
from app.identity.service import IdentityService
from app.main import create_app
from app.members.models import GovernmentIDDocument
from app.onboarding.supabase_storage import (
    StorageConfigurationError,
    SupabaseFileStorage,
)
from app.organizations.enums import OrganizationStatus, VerificationStatus
from app.organizations.models import Organization
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink
from app.volunteers.enums import VolunteerConsentType
from app.volunteers.models import (
    VolunteerApplication,
    VolunteerApplicationDocument,
)

JPEG_VALID = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01" + b"\x00" * 32
PNG_VALID = b"\x89PNG\r\n\x1a\n" + b"\x00" * 48
PDF_VALID = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


class FakeSupabaseResponse:
    def __init__(
        self, status: int, body: bytes = b"{}", headers: dict[str, str] | None = None
    ):
        self.status = status
        self._body = body
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeSupabaseBackend:
    """In-memory mock of Supabase Storage HTTP REST API."""

    def __init__(
        self,
        *,
        bucket_id: str = "Unite Care Documents",
        bucket_public: bool = False,
        allowed_mime_types: list[str] | None = None,
        fail_on_upload_call: int | None = None,
        fail_status: int = 500,
        fail_body: dict[str, Any] | None = None,
    ) -> None:
        self.bucket_id = bucket_id
        self.bucket_public = bucket_public
        self.allowed_mime_types = allowed_mime_types
        self.fail_on_upload_call = fail_on_upload_call
        self.fail_status = fail_status
        self.fail_body = fail_body or {"error": "Internal Error", "message": "failed"}
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.upload_calls = 0
        self.delete_calls: list[tuple[str, str]] = []
        self.requests: list[tuple[str, str, dict[str, str]]] = []

    def handler(self, req: Any, timeout: float = 15.0):
        method = req.get_method()
        url = str(req.full_url)
        headers = {k.lower(): v for k, v in req.header_items()}
        self.requests.append((method, url, headers))

        # Bucket metadata inspection: GET /storage/v1/bucket/{id}
        bucket_prefix = "/storage/v1/bucket/"
        if bucket_prefix in url and method == "GET":
            encoded_id = url.split(bucket_prefix, 1)[1].split("?", 1)[0]
            requested_bucket = unquote(encoded_id)
            if requested_bucket != self.bucket_id:
                raise urllib.error.HTTPError(
                    url,
                    404,
                    "Not Found",
                    hdrs=None,  # type: ignore[arg-type]
                    fp=io.BytesIO(
                        json.dumps(
                            {
                                "statusCode": "404",
                                "error": "Bucket not found",
                                "message": "Bucket not found",
                            }
                        ).encode()
                    ),
                )
            payload: dict[str, Any] = {
                "id": self.bucket_id,
                "name": self.bucket_id,
                "public": self.bucket_public,
            }
            if self.allowed_mime_types is not None:
                payload["allowed_mime_types"] = self.allowed_mime_types
            return FakeSupabaseResponse(200, json.dumps(payload).encode())

        # Object list verification: POST /storage/v1/object/list/{bucket}
        list_prefix = "/storage/v1/object/list/"
        if list_prefix in url and method == "POST":
            encoded_id = url.split(list_prefix, 1)[1].split("?", 1)[0]
            requested_bucket = unquote(encoded_id)
            if requested_bucket != self.bucket_id:
                raise urllib.error.HTTPError(
                    url,
                    404,
                    "Not Found",
                    hdrs=None,  # type: ignore[arg-type]
                    fp=io.BytesIO(b'{"error":"Bucket not found"}'),
                )
            body = json.loads((req.data or b"{}").decode())
            prefix = body.get("prefix", "")
            search = body.get("search", "")
            matched = []
            for (b, path), (content, _) in self.objects.items():
                if b != requested_bucket:
                    continue
                if prefix and not path.startswith(prefix.rstrip("/") + "/"):
                    continue
                filename = path.rsplit("/", 1)[-1]
                if not search or filename == search:
                    matched.append(
                        {"name": filename, "metadata": {"size": len(content)}}
                    )
            return FakeSupabaseResponse(200, json.dumps(matched).encode())

        # Object metadata info / authenticated read / upload / delete
        info_prefix = "/storage/v1/object/info/authenticated/"
        auth_prefix = "/storage/v1/object/authenticated/"
        obj_prefix = "/storage/v1/object/"

        if info_prefix in url and method == "GET":
            remainder = url.split(info_prefix, 1)[1].split("?", 1)[0]
            bucket_part, obj_path = remainder.split("/", 1)
            requested_bucket = unquote(bucket_part)
            decoded_path = unquote(obj_path)
            entry = self.objects.get((requested_bucket, decoded_path))
            if not entry:
                raise urllib.error.HTTPError(
                    url,
                    404,
                    "Not Found",
                    hdrs=None,  # type: ignore[arg-type]
                    fp=io.BytesIO(b'{"error":"Object not found"}'),
                )
            data, ctype = entry
            return FakeSupabaseResponse(
                200,
                json.dumps(
                    {
                        "id": decoded_path,
                        "name": decoded_path.rsplit("/", 1)[-1],
                        "metadata": {"mimetype": ctype, "size": len(data)},
                    }
                ).encode(),
            )

        if auth_prefix in url and method in {"GET", "HEAD"}:
            remainder = url.split(auth_prefix, 1)[1].split("?", 1)[0]
            bucket_part, obj_path = remainder.split("/", 1)
            requested_bucket = unquote(bucket_part)
            decoded_path = unquote(obj_path)
            entry = self.objects.get((requested_bucket, decoded_path))
            if not entry:
                raise urllib.error.HTTPError(
                    url,
                    404,
                    "Not Found",
                    hdrs=None,  # type: ignore[arg-type]
                    fp=io.BytesIO(b'{"error":"Object not found"}'),
                )
            data, ctype = entry
            return FakeSupabaseResponse(200, data, {"content-type": ctype})

        if obj_prefix in url:
            remainder = url.split(obj_prefix, 1)[1].split("?", 1)[0]
            bucket_part, obj_path = remainder.split("/", 1)
            requested_bucket = unquote(bucket_part)
            decoded_path = unquote(obj_path)

            if method == "POST":
                self.upload_calls += 1
                if (
                    self.fail_on_upload_call is not None
                    and self.upload_calls >= self.fail_on_upload_call
                ):
                    raise urllib.error.HTTPError(
                        url,
                        self.fail_status,
                        "Storage Error",
                        hdrs=None,  # type: ignore[arg-type]
                        fp=io.BytesIO(json.dumps(self.fail_body).encode()),
                    )
                if requested_bucket != self.bucket_id:
                    raise urllib.error.HTTPError(
                        url,
                        404,
                        "Bucket not found",
                        hdrs=None,  # type: ignore[arg-type]
                        fp=io.BytesIO(
                            json.dumps(
                                {
                                    "statusCode": "404",
                                    "error": "Bucket not found",
                                    "message": "Bucket not found",
                                }
                            ).encode()
                        ),
                    )
                ctype = headers.get("content-type", "application/octet-stream")
                if (
                    self.allowed_mime_types is not None
                    and ctype not in self.allowed_mime_types
                ):
                    raise urllib.error.HTTPError(
                        url,
                        415,
                        "Unsupported Media Type",
                        hdrs=None,  # type: ignore[arg-type]
                        fp=io.BytesIO(
                            json.dumps(
                                {
                                    "statusCode": "415",
                                    "error": "invalid_mime_type",
                                    "message": f"mime type {ctype} is not supported",
                                }
                            ).encode()
                        ),
                    )
                data = req.data or b""
                self.objects[(requested_bucket, decoded_path)] = (data, ctype)
                return FakeSupabaseResponse(
                    200,
                    json.dumps({"Key": f"{requested_bucket}/{decoded_path}"}).encode(),
                )

            if method in {"GET", "HEAD"}:
                entry = self.objects.get((requested_bucket, decoded_path))
                if not entry:
                    raise urllib.error.HTTPError(
                        url,
                        404,
                        "Not Found",
                        hdrs=None,  # type: ignore[arg-type]
                        fp=io.BytesIO(b'{"error":"Object not found"}'),
                    )
                data, ctype = entry
                if method == "HEAD":
                    return FakeSupabaseResponse(
                        200,
                        b"",
                        {"content-type": ctype, "content-length": str(len(data))},
                    )
                return FakeSupabaseResponse(200, data, {"content-type": ctype})

            if method == "DELETE":
                self.delete_calls.append((requested_bucket, decoded_path))
                self.objects.pop((requested_bucket, decoded_path), None)
                return FakeSupabaseResponse(200, b"{}")

        raise AssertionError(f"Unexpected mocked URL call: {method} {url}")


@pytest.fixture
def db_and_settings(tmp_path):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    settings = Settings(
        environment="test",
        database_url="sqlite://",
        otp_hmac_secret="test-otp-hmac-secret-32-bytes-minimum-value",
        csrf_secret_key="test-csrf-secret-32-bytes-minimum-value-xyz",
        csrf_trusted_origins=["http://localhost:3000"],
        document_storage_backend="supabase",
        supabase_url="https://example-project.supabase.co",
        supabase_service_role_key="sb_secret_test_value_not_real_1234567890",
        supabase_storage_bucket="Unite Care Documents",
        gov_id_encryption_secret="high-entropy-gov-id-secret-key-for-testing-32bytes",
        gov_id_local_storage_dir=str(tmp_path / "local_fallback"),
    )

    with SessionLocal() as db:
        identity = IdentityService(db)
        org = Organization(
            name="Calcutta Seva Kendra",
            display_name="Seva Kendra",
            slug="calcutta-seva-kendra",
            status=OrganizationStatus.ACTIVE.value,
            verification_status=VerificationStatus.VERIFIED.value,
            verified_at=datetime.now(UTC) - timedelta(days=2),
            city="Kolkata",
            state_province="West Bengal",
        )
        db.add(org)
        db.flush()

        def _make_headers(
            email: str,
            role: RoleCode,
            scope_type: ScopeType,
            scope_id=None,
            assurance: AuthAssuranceLevel = AuthAssuranceLevel.AAL1,
            mfa: bool = False,
        ) -> dict[str, str]:
            user = UserAccount(status=AccountStatus.ACTIVE.value, full_name=email)
            db.add(user)
            db.flush()
            ident = identity.register_identifier(
                user.id,
                IdentifierType.EMAIL,
                email,
                is_verified=True,
                make_primary=True,
            )
            identity.grant_role(user.id, role, scope_type, scope_id=scope_id)
            principal = identity.build_authenticated_principal(
                user_id=user.id,
                auth_method=AuthMethod.PASSWORD,
                assurance_level=assurance,
                mfa_verified=mfa,
                verified_identifier=ident,
                original_auth_method=AuthMethod.PASSWORD,
            )
            sink = MobileMemoryTokenSink()
            sessions.issue_session(
                principal, client_type=ClientType.ANDROID, transport_sink=sink
            )
            db.commit()
            sink.publish_after_commit()
            return {"Authorization": f"Bearer {sink.extract_token_for_response()}"}

        sessions = SessionService(db, settings)
        ngo_admin_headers = _make_headers(
            "admin@sevakendra.org",
            RoleCode.NGO_HQ_ADMIN,
            ScopeType.ORGANIZATION,
            scope_id=org.id,
        )
        platform_admin_headers = _make_headers(
            "platform@unitecare.org",
            RoleCode.PLATFORM_ADMIN,
            ScopeType.PLATFORM,
            assurance=AuthAssuranceLevel.AAL2,
            mfa=True,
        )

        other_org = Organization(
            name="Other NGO Trust",
            display_name="Other NGO",
            slug="other-ngo-trust",
            status=OrganizationStatus.ACTIVE.value,
            verification_status=VerificationStatus.VERIFIED.value,
            verified_at=datetime.now(UTC) - timedelta(days=2),
            city="Howrah",
            state_province="West Bengal",
        )
        db.add(other_org)
        db.flush()
        other_admin_headers = _make_headers(
            "other@otherngo.org",
            RoleCode.NGO_HQ_ADMIN,
            ScopeType.ORGANIZATION,
            scope_id=other_org.id,
        )

    def build_client(active_settings: Settings) -> TestClient:
        app = create_app(active_settings)

        def override_get_db():
            db: Session = SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_settings] = lambda: active_settings
        return TestClient(app)

    return {
        "SessionLocal": SessionLocal,
        "settings": settings,
        "org_id": str(org.id),
        "ngo_admin_headers": ngo_admin_headers,
        "platform_admin_headers": platform_admin_headers,
        "other_admin_headers": other_admin_headers,
        "build_client": build_client,
    }


def _volunteer_payload(org_id: str, phone_suffix: str = "1122") -> dict[str, Any]:
    return {
        "organization_id": org_id,
        "full_name": "Sourav Chatterjee",
        "date_of_birth": "1996-05-14",
        "gender": "male",
        "primary_phone": f"+91983001{phone_suffix}",
        "whatsapp_same_as_primary": True,
        "email": f"sourav.{phone_suffix}@example.com",
        "address_line": "44 Rashbehari Avenue",
        "city_locality": "Kalighat",
        "district": "Kolkata",
        "state": "West Bengal",
        "pin_code": "700026",
        "country": "India",
        "emergency_contact_name": "Mita Chatterjee",
        "emergency_contact_relationship": "Mother",
        "emergency_contact_phone": "+919830099988",
        "availability_days": ["saturday", "sunday"],
        "availability_time_slots": ["morning"],
        "preferred_hours_per_week": 8,
        "areas_of_interest": ["food_nutrition_relief"],
        "skills": ["First Aid"],
        "qualifications": [],
        "occupation": "student",
        "has_prior_experience": False,
        "experience_entries": [],
        "government_id": {
            "document_type": "masked_aadhaar",
            "document_number": "123456789012",
            "front_file_name": "aadhaar_front.png",
            "front_mime_type": "image/png",
            "front_content_base64": _b64(PNG_VALID),
            "back_file_name": "aadhaar_back.png",
            "back_mime_type": "image/png",
            "back_content_base64": _b64(PNG_VALID),
        },
        "supporting_documents": [
            {
                "category": "qualification",
                "title": "First Aid Certificate",
                "file_name": "first_aid_cert.pdf",
                "mime_type": "application/pdf",
                "content_base64": _b64(PDF_VALID),
            }
        ],
        "consents": [
            {
                "consent_type": VolunteerConsentType.VOLUNTEER_DECLARATION.value,
                "agreement_version": "1.0",
                "accepted": True,
            },
            {
                "consent_type": VolunteerConsentType.ACCURACY_DECLARATION.value,
                "agreement_version": "1.0",
                "accepted": True,
            },
            {
                "consent_type": VolunteerConsentType.PRIVACY_DATA_CONSENT.value,
                "agreement_version": "1.0",
                "accepted": True,
            },
            {
                "consent_type": VolunteerConsentType.DOCUMENT_PROCESSING_CONSENT.value,
                "agreement_version": "1.0",
                "accepted": True,
            },
            {
                "consent_type": VolunteerConsentType.NGO_VOLUNTEER_TERMS.value,
                "agreement_version": "1.0",
                "accepted": True,
            },
        ],
        "save_as_draft": False,
    }


def test_bucket_config_requires_explicit_bucket_id_and_supports_spaces_in_bucket_name():
    # No silent default bucket fallback when Supabase is enabled in production
    with pytest.raises((ValidationError, ValueError), match="SUPABASE_STORAGE_BUCKET"):
        Settings(
            environment="production",
            document_storage_backend="supabase",
            supabase_url="https://proj.supabase.co",
            supabase_service_role_key="sb_secret_testing_key_0001",
        )

    # Blank whitespace bucket is rejected by config validator and fails closed in adapter
    with pytest.raises((ValidationError, ValueError), match="SUPABASE_STORAGE_BUCKET"):
        Settings(
            environment="test",
            document_storage_backend="supabase",
            supabase_url="https://proj.supabase.co",
            supabase_service_role_key="sb_secret_testing_key_0001",
            supabase_storage_bucket="   ",
        )
    blank_bucket = Settings(
        environment="test",
        document_storage_backend="supabase",
        supabase_url="https://proj.supabase.co",
        supabase_service_role_key="sb_secret_testing_key_0001",
        supabase_storage_bucket="placeholder",
    ).model_copy(update={"supabase_storage_bucket": None})
    with pytest.raises(StorageConfigurationError):
        SupabaseFileStorage(blank_bucket)

    # Bucket ID with spaces URL-encodes cleanly
    spaced = Settings(
        environment="test",
        document_storage_backend="supabase",
        supabase_url="https://proj.supabase.co",
        supabase_service_role_key="sb_secret_testing_key_0001",
        supabase_storage_bucket="Unite Care Documents",
    )
    adapter = SupabaseFileStorage(spaced)
    assert adapter.bucket_name == "Unite Care Documents"
    assert quote("Unite Care Documents", safe="") == "Unite%20Care%20Documents"


@pytest.mark.parametrize(
    (
        "scenario",
        "settings_patch",
        "fail_status",
        "fail_body",
        "expected_status",
        "expected_code",
    ),
    [
        (
            "missing_bucket_config",
            {"supabase_storage_bucket": None},
            None,
            None,
            503,
            "DOCUMENT_STORAGE_MISCONFIGURED",
        ),
        (
            "missing_service_key",
            {"supabase_service_role_key": None},
            None,
            None,
            503,
            "DOCUMENT_STORAGE_MISCONFIGURED",
        ),
        (
            "bucket_not_found",
            {"supabase_storage_bucket": "wrong-bucket-id"},
            None,
            None,
            503,
            "DOCUMENT_STORAGE_BUCKET_NOT_FOUND",
        ),
        (
            "auth_error",
            {},
            401,
            {"statusCode": "401", "error": "Unauthorized", "message": "Invalid JWT"},
            503,
            "DOCUMENT_STORAGE_AUTH_ERROR",
        ),
        (
            "permission_denied",
            {},
            403,
            {
                "statusCode": "403",
                "error": "Unauthorized",
                "message": "new row violates row-level security policy",
            },
            503,
            "DOCUMENT_STORAGE_PERMISSION_DENIED",
        ),
        (
            "mime_rejected",
            {},
            415,
            {
                "statusCode": "415",
                "error": "invalid_mime_type",
                "message": "mime type application/octet-stream is not supported",
            },
            415,
            "DOCUMENT_STORAGE_VALIDATION_ERROR",
        ),
        (
            "upstream_error",
            {},
            500,
            {
                "statusCode": "500",
                "error": "ServerError",
                "message": "upstream failure",
            },
            503,
            "DOCUMENT_STORAGE_UNAVAILABLE",
        ),
    ],
)
def test_volunteer_application_storage_failures_return_specific_codes_and_leave_no_partial_rows(
    monkeypatch,
    db_and_settings,
    scenario: str,
    settings_patch: dict[str, Any],
    fail_status: int | None,
    fail_body: dict[str, Any] | None,
    expected_status: int,
    expected_code: str,
):
    fake_supabase = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        allowed_mime_types=[
            "application/pdf",
            "image/png",
            "image/jpeg",
            "application/octet-stream",
        ],
        fail_on_upload_call=1 if fail_status is not None else None,
        fail_status=fail_status or 500,
        fail_body=fail_body,
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        fake_supabase.handler,
    )

    test_settings = db_and_settings["settings"].model_copy(update=settings_patch)
    client: TestClient = db_and_settings["build_client"](test_settings)

    res = client.post(
        "/api/v1/volunteers/applications",
        json=_volunteer_payload(db_and_settings["org_id"], phone_suffix="2001"),
    )
    assert res.status_code == expected_status, f"{scenario}: {res.text}"
    assert res.headers.get("X-UniteCare-Error-Code") == expected_code
    body = res.json()
    assert body["error_code"] == expected_code
    assert "sb_secret" not in res.text
    assert "Invalid JWT" not in res.text

    # Zero partial database records may remain
    with db_and_settings["SessionLocal"]() as db:
        assert db.scalars(select(VolunteerApplication)).all() == []
        assert db.scalars(select(GovernmentIDDocument)).all() == []
        assert db.scalars(select(VolunteerApplicationDocument)).all() == []


def test_partial_upload_failure_rolls_back_earlier_uploaded_objects(
    monkeypatch, db_and_settings
):
    # Gov ID front uploads (call 1), Gov ID back fails on call 2 -> front must be deleted
    fake_supabase = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        allowed_mime_types=[
            "application/pdf",
            "image/png",
            "image/jpeg",
            "application/octet-stream",
        ],
        fail_on_upload_call=2,
        fail_status=503,
        fail_body={
            "statusCode": "503",
            "error": "ServiceUnavailable",
            "message": "temporary outage",
        },
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        fake_supabase.handler,
    )

    client: TestClient = db_and_settings["build_client"](db_and_settings["settings"])
    res = client.post(
        "/api/v1/volunteers/applications",
        json=_volunteer_payload(db_and_settings["org_id"], phone_suffix="3001"),
    )
    assert res.status_code == 503
    assert res.json()["error_code"] == "DOCUMENT_STORAGE_UNAVAILABLE"
    # Compensating delete removed the first uploaded blob
    assert len(fake_supabase.delete_calls) >= 1
    assert fake_supabase.objects == {}


def test_encrypted_volunteer_document_upload_download_isolation_and_idempotent_retry(
    monkeypatch, db_and_settings
):
    # Real-world "Unite Care Documents" restricts allowed_mime_types strictly to PDF/PNG/JPEG
    fake_supabase = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=[
            "application/pdf",
            "image/png",
            "image/jpeg",
        ],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        fake_supabase.handler,
    )

    client: TestClient = db_and_settings["build_client"](db_and_settings["settings"])
    payload = _volunteer_payload(db_and_settings["org_id"], phone_suffix="4001")
    payload["government_id"]["back_file_name"] = "aadhaar_back.jpg"
    payload["government_id"]["back_mime_type"] = "image/jpeg"
    payload["government_id"]["back_content_base64"] = _b64(JPEG_VALID)
    idem_key = f"vol-submit-{uuid4()}"

    # First submission succeeds and encrypts Gov ID & PDF blobs using canonical MIME in existing bucket
    first = client.post(
        "/api/v1/volunteers/applications",
        json=payload,
        headers={"Idempotency-Key": idem_key},
    )
    assert first.status_code == 201, first.text
    created = first.json()["application"]
    app_id = created["id"]
    application_code = created["application_code"]

    # Confirm 3 encrypted objects stored inside "Unite Care Documents": front PNG, back JPG, + supporting PDF
    assert len(fake_supabase.objects) == 3
    uploaded_content_types = []
    for b, p in fake_supabase.objects:
        assert b == "Unite Care Documents"
        assert p.startswith("identity-kyc/")
        ciphertext, content_type = fake_supabase.objects[(b, p)]
        uploaded_content_types.append(content_type)
        assert content_type in {"image/png", "image/jpeg", "application/pdf"}
        # Plaintext PNG / JPEG / PDF headers must NOT appear unencrypted in Supabase bucket!
        assert not ciphertext.startswith(PNG_VALID[:8])
        assert PNG_VALID not in ciphertext
        assert not ciphertext.startswith(JPEG_VALID[:3])
        assert JPEG_VALID not in ciphertext
        assert not ciphertext.startswith(PDF_VALID[:5])
        assert PDF_VALID not in ciphertext
    assert set(uploaded_content_types) == {"image/png", "image/jpeg", "application/pdf"}

    # Ensure no public URL was ever exposed in response payload
    assert "/object/public/" not in first.text

    # Same Idempotency-Key retry returns identical result without re-uploading or duplicating
    upload_count_before = fake_supabase.upload_calls
    retry = client.post(
        "/api/v1/volunteers/applications",
        json=payload,
        headers={"Idempotency-Key": idem_key},
    )
    assert retry.status_code == 201, retry.text
    assert retry.json()["application"]["application_code"] == application_code
    assert fake_supabase.upload_calls == upload_count_before
    with db_and_settings["SessionLocal"]() as db:
        assert len(db.scalars(select(VolunteerApplication)).all()) == 1

    # NGO Admin can inspect detail and download decrypted documents via authorized endpoint
    org_id = db_and_settings["org_id"]
    detail = client.get(
        f"/api/v1/organizations/{org_id}/volunteers/applications/{app_id}",
        headers=db_and_settings["ngo_admin_headers"],
    )
    assert detail.status_code == 200, detail.text
    doc_id = detail.json()["documents"][0]["id"]

    supp_dl = client.get(
        f"/api/v1/volunteers/applications/{app_id}/documents/{doc_id}/file",
        headers=db_and_settings["ngo_admin_headers"],
    )
    assert supp_dl.status_code == 200, supp_dl.text
    assert supp_dl.content == PDF_VALID
    assert "no-store" in supp_dl.headers.get("cache-control", "")

    # Unauthenticated & cross-NGO admins are blocked from reading private documents
    unauth_dl = client.get(
        f"/api/v1/volunteers/applications/{app_id}/documents/{doc_id}/file"
    )
    assert unauth_dl.status_code in (401, 403)

    cross_ngo_dl = client.get(
        f"/api/v1/volunteers/applications/{app_id}/documents/{doc_id}/file",
        headers=db_and_settings["other_admin_headers"],
    )
    assert cross_ngo_dl.status_code in (403, 404)


def test_platform_admin_storage_health_diagnostics_reports_privacy_and_mime_compatibility(
    monkeypatch, db_and_settings
):
    client: TestClient = db_and_settings["build_client"](db_and_settings["settings"])

    # Case 1: Healthy private bucket restricting strictly to PDF/PNG/JPEG (no application/octet-stream)
    healthy_backend = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=[
            "application/pdf",
            "image/png",
            "image/jpeg",
        ],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        healthy_backend.handler,
    )
    ok_res = client.get(
        "/api/v1/onboarding/admin/storage/health",
        headers=db_and_settings["platform_admin_headers"],
    )
    assert ok_res.status_code == 200, ok_res.text
    ok_data = ok_res.json()
    assert ok_data["status"] == "healthy"
    assert ok_data["bucket"] == "Unite Care Documents"
    assert ok_data["bucket_exists"] is True
    assert ok_data["bucket_is_private"] is True
    assert ok_data["access_verified"] is True
    assert ok_data["encrypted_upload_compatible"] is True
    assert ok_data["recommended_action"] is None
    assert "sb_secret_test_value" not in ok_res.text

    # Case 2: Bucket omits image/png from allowed_mime_types -> warns administrator
    restricted_backend = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=["application/pdf", "image/jpeg"],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        restricted_backend.handler,
    )
    mime_res = client.get(
        "/api/v1/onboarding/admin/storage/health",
        headers=db_and_settings["platform_admin_headers"],
    )
    assert mime_res.status_code == 200
    mime_data = mime_res.json()
    assert mime_data["bucket_exists"] is True
    assert mime_data["bucket_is_private"] is True
    assert mime_data["encrypted_upload_compatible"] is False
    assert mime_data["diagnostic_code"] == "STORAGE_HEALTHY"
    assert "image/png" in (mime_data["recommended_action"] or "")
    assert "Unite Care Documents" in (mime_data["recommended_action"] or "")

    # Case 3: Public bucket warns administrator immediately
    public_backend = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=True,
        allowed_mime_types=None,
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        public_backend.handler,
    )
    pub_res = client.get(
        "/api/v1/onboarding/admin/storage/health",
        headers=db_and_settings["platform_admin_headers"],
    )
    assert pub_res.status_code == 200
    pub_data = pub_res.json()
    assert pub_data["bucket_is_private"] is False
    assert "public" in (pub_data["recommended_action"] or "").lower()


@pytest.mark.parametrize(
    ("label", "filename", "mime_type", "content", "expected_canonical_mime"),
    [
        ("pdf_canonical", "id.pdf", "application/pdf", PDF_VALID, "application/pdf"),
        ("jpeg_jpg_alias", "photo.JPG", "image/jpg", JPEG_VALID, "image/jpeg"),
        ("jpeg_pjpeg_alias", "photo.jpeg", "image/pjpeg", JPEG_VALID, "image/jpeg"),
        ("png_xpng_alias", "../../scan.png", "image/x-png", PNG_VALID, "image/png"),
        ("missing_mime_pdf", "doc.pdf", "", PDF_VALID, "application/pdf"),
        ("null_mime_png", "doc.png", None, PNG_VALID, "image/png"),
        (
            "generic_octet_stream_jpeg",
            "camera.jpg",
            "application/octet-stream",
            JPEG_VALID,
            "image/jpeg",
        ),
        (
            "six_mb_pdf_within_10mb_limit",
            "large_valid.pdf",
            "application/pdf",
            PDF_VALID + (b"0" * (6 * 1024 * 1024)),
            "application/pdf",
        ),
    ],
)
def test_volunteer_document_accepts_valid_formats_aliases_missing_and_generic_mimes_up_to_10mb(
    monkeypatch,
    db_and_settings,
    label: str,
    filename: str,
    mime_type: str | None,
    content: bytes,
    expected_canonical_mime: str,
):
    fake_supabase = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=["application/pdf", "image/png", "image/jpeg"],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        fake_supabase.handler,
    )

    client: TestClient = db_and_settings["build_client"](db_and_settings["settings"])
    suffix = str(4100 + abs(hash(label)) % 5000)
    payload = _volunteer_payload(db_and_settings["org_id"], phone_suffix=suffix)
    payload["government_id"]["back_file_name"] = None
    payload["government_id"]["back_mime_type"] = None
    payload["government_id"]["back_content_base64"] = None
    payload["government_id"]["front_file_name"] = filename
    payload["government_id"]["front_mime_type"] = mime_type
    payload["government_id"]["front_content_base64"] = _b64(content)

    res = client.post("/api/v1/volunteers/applications", json=payload)
    assert res.status_code == 201, f"{label}: {res.text}"

    app_id = res.json()["application"]["id"]
    detail = client.get(
        f"/api/v1/organizations/{db_and_settings['org_id']}/volunteers/applications/{app_id}",
        headers=db_and_settings["ngo_admin_headers"],
    )
    assert detail.status_code == 200
    assert (
        detail.json()["government_id_metadata"]["front_mime_type"]
        == expected_canonical_mime
    )
    # Uploaded encrypted objects used canonical PDF/PNG/JPEG MIME
    for _cipher, ctype in fake_supabase.objects.values():
        assert ctype in {"application/pdf", "image/png", "image/jpeg"}


@pytest.mark.parametrize(
    (
        "label",
        "filename",
        "mime_type",
        "b64_content",
        "expected_status",
        "expected_code",
    ),
    [
        (
            "unsupported_webp_format",
            "avatar.webp",
            "image/webp",
            _b64(b"RIFF\x00\x00\x00\x00WEBP"),
            415,
            "DOCUMENT_UNSUPPORTED_FORMAT",
        ),
        (
            "unsupported_svg_mime",
            "card.svg",
            "image/svg+xml",
            _b64(b"<svg></svg>"),
            415,
            "DOCUMENT_UNSUPPORTED_FORMAT",
        ),
        (
            "spoofed_extension_png_as_pdf",
            "spoofed.pdf",
            "application/pdf",
            _b64(PNG_VALID),
            422,
            "DOCUMENT_EXTENSION_CONTENT_MISMATCH",
        ),
        (
            "mime_mismatch_pdf_declared_as_png",
            "doc.pdf",
            "image/png",
            _b64(PDF_VALID),
            422,
            "DOCUMENT_EXTENSION_CONTENT_MISMATCH",
        ),
        (
            "invalid_signature_script_named_png",
            "xss.png",
            "image/png",
            _b64(b"<script>alert(1)</script>"),
            422,
            "DOCUMENT_INVALID_SIGNATURE",
        ),
        (
            "invalid_signature_text_named_pdf",
            "broken.pdf",
            "application/pdf",
            _b64(b"NOT A REAL PDF FILE"),
            422,
            "DOCUMENT_INVALID_SIGNATURE",
        ),
        (
            "empty_missing_file",
            "empty.pdf",
            "application/pdf",
            "",
            400,
            "DOCUMENT_MISSING_FILE",
        ),
        (
            "exceeds_10mb_size_limit",
            "oversized.pdf",
            "application/pdf",
            _b64(PDF_VALID + (b"0" * (10 * 1024 * 1024 + 1))),
            413,
            "DOCUMENT_TOO_LARGE",
        ),
    ],
)
def test_volunteer_document_validation_rejects_unsafe_inputs_with_clear_codes_and_no_partial_writes(
    monkeypatch,
    db_and_settings,
    label: str,
    filename: str,
    mime_type: str,
    b64_content: str,
    expected_status: int,
    expected_code: str,
):
    fake_supabase = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=["application/pdf", "image/png", "image/jpeg"],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        fake_supabase.handler,
    )

    client: TestClient = db_and_settings["build_client"](db_and_settings["settings"])
    payload = _volunteer_payload(db_and_settings["org_id"], phone_suffix="5099")
    payload["supporting_documents"] = []
    payload["government_id"]["back_file_name"] = None
    payload["government_id"]["back_mime_type"] = None
    payload["government_id"]["back_content_base64"] = None
    payload["government_id"]["front_file_name"] = filename
    payload["government_id"]["front_mime_type"] = mime_type
    payload["government_id"]["front_content_base64"] = b64_content

    res = client.post("/api/v1/volunteers/applications", json=payload)
    assert res.status_code == expected_status, f"{label}: {res.text}"
    assert res.headers.get("X-UniteCare-Error-Code") == expected_code
    body = res.json()
    assert body["error_code"] == expected_code
    assert "10 MB" in body["detail"]
    assert "PDF" in body["detail"]
    # Rejected before touching Supabase or persisting application rows
    assert fake_supabase.upload_calls == 0
    with db_and_settings["SessionLocal"]() as db:
        assert db.scalars(select(VolunteerApplication)).all() == []
        assert db.scalars(select(GovernmentIDDocument)).all() == []


def test_working_ngo_upload_and_volunteer_encrypted_kyc_both_succeed_against_strict_bucket(
    monkeypatch, db_and_settings
):
    """Both working NGO compliance save_file() and volunteer encrypted save_encrypted()
    must succeed against a bucket restricted strictly to PDF/PNG/JPEG, including
    extensionless valid uploads, while keeping volunteer KYC encrypted at rest.
    """
    from app.members.encryption import PrivateGovernmentIDStore

    strict_bucket = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=["application/pdf", "image/png", "image/jpeg"],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        strict_bucket.handler,
    )

    settings = db_and_settings["settings"]
    storage = SupabaseFileStorage(settings)
    ngo_path, _sha, size = storage.save_file(
        PDF_VALID,
        "compliance_no_ext",  # extensionless valid PDF must not raise KeyError
        uuid4(),
        mime_type="application/pdf",
    )
    assert ngo_path.startswith("applications/")
    assert ngo_path.endswith(".pdf")
    assert size == len(PDF_VALID)

    user_id = uuid4()
    kyc_store = PrivateGovernmentIDStore(settings)
    saved_kyc = kyc_store.save_encrypted(
        user_id=user_id,
        file_content=PNG_VALID,
        filename="aadhaar_front.png",
        mime_type="",  # missing browser MIME resolved from magic bytes
    )
    assert saved_kyc["mime_type"] == "image/png"
    key = str(saved_kyc["storage_key"])
    cipher_bytes, uploaded_ctype = strict_bucket.objects[
        ("Unite Care Documents", f"identity-kyc/{key}")
    ]
    assert uploaded_ctype == "image/png"
    assert PNG_VALID not in cipher_bytes
    assert kyc_store.read_decrypted(user_id=user_id, storage_key=key) == PNG_VALID


def test_supabase_error_diagnostics_and_log_redaction(
    monkeypatch, caplog, db_and_settings
):
    """Supabase HTTP rejections log HTTP status, content_type, error_code, and redacted path."""
    import logging

    from app.onboarding.supabase_storage import StorageObjectValidationError

    bad_path_backend = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        fail_on_upload_call=1,
        fail_status=400,
        fail_body={
            "statusCode": "400",
            "error": "InvalidKey",
            "message": "Invalid key format",
        },
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        bad_path_backend.handler,
    )

    storage = SupabaseFileStorage(db_and_settings["settings"])
    secret_user_id = str(uuid4())
    with (
        caplog.at_level(logging.ERROR, logger="unitecare.onboarding.storage"),
        pytest.raises(StorageObjectValidationError) as exc_info,
    ):
        storage.save_raw_bytes(
            storage_path=f"identity-kyc/{secret_user_id}/secretgovid.enc",
            file_content=b"ciphertext",
            content_type="image/png",
        )
    assert exc_info.value.diagnostic_reason == "invalid_storage_path"
    assert exc_info.value.http_status == 400

    log_text = " ".join(r.getMessage() for r in caplog.records)
    assert "content_type=image/png" in log_text
    assert "status=400" in log_text
    assert "diagnostic=invalid_storage_path" in log_text
    assert secret_user_id not in log_text
    assert "sb_secret_test_value" not in log_text


def test_replacement_gov_id_failure_preserves_existing_document_and_rolls_back_only_new_blob(
    monkeypatch, db_and_settings
):
    """Failed Gov ID replacement must never delete an existing document or another user's blob."""
    backend = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=["application/pdf", "image/png", "image/jpeg"],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        backend.handler,
    )

    client: TestClient = db_and_settings["build_client"](db_and_settings["settings"])
    payload = _volunteer_payload(db_and_settings["org_id"], phone_suffix="6777")
    payload["save_as_draft"] = True
    payload["supporting_documents"] = []
    payload["government_id"]["back_file_name"] = None
    payload["government_id"]["back_mime_type"] = None
    payload["government_id"]["back_content_base64"] = None

    create_res = client.post("/api/v1/volunteers/applications", json=payload)
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    app_id = created["application"]["id"]
    tracking_token = created["tracking_token"]
    initial_keys = set(backend.objects.keys())
    assert len(initial_keys) == 1

    # Next upload call (replacement front) succeeds, 3rd call (replacement back) fails 503
    backend.fail_on_upload_call = 3
    backend.fail_status = 503
    backend.fail_body = {
        "statusCode": "503",
        "error": "ServiceUnavailable",
        "message": "outage",
    }

    patch_res = client.patch(
        f"/api/v1/volunteers/applications/{app_id}",
        headers={"X-Tracking-Token": tracking_token},
        json={
            "government_id": {
                "document_type": "masked_aadhaar",
                "front_file_name": "new_front.png",
                "front_mime_type": "image/png",
                "front_content_base64": _b64(PNG_VALID),
                "back_file_name": "new_back.png",
                "back_mime_type": "image/png",
                "back_content_base64": _b64(PNG_VALID),
            }
        },
    )
    assert patch_res.status_code == 503
    # Original object preserved untouched; failed new front object rolled back
    assert set(backend.objects.keys()) == initial_keys


def test_storage_health_surfaces_render_git_commit_revision(
    monkeypatch, db_and_settings
):
    backend = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=["application/pdf", "image/png", "image/jpeg"],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen",
        backend.handler,
    )
    monkeypatch.setenv("RENDER_GIT_COMMIT", "df486c00356215a0e996bc042c94d8e99f8dd45e")

    client: TestClient = db_and_settings["build_client"](db_and_settings["settings"])
    res = client.get(
        "/api/v1/onboarding/admin/storage/health",
        headers=db_and_settings["platform_admin_headers"],
    )
    assert res.status_code == 200
    assert res.json()["service_revision"] == "df486c003562"
