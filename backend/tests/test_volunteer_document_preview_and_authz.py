"""Regression tests for volunteer application document preview, decryption, and reviewer authorization.

Covers:
1. Authorized NGO admin (HQ & Branch Admin) can retrieve & decrypt volunteer Gov ID front and back.
2. Authorized NGO admin can retrieve & decrypt supporting documents.
3. Encrypted Gov ID is decrypted correctly on the backend (never returning .enc ciphertext).
4. Unauthorized NGO admin, cross-branch admin, and non-AAL2 Platform Admin receive 403.
5. Fresh web login session (uc_session cookie) retrieves Gov ID and supporting documents.
6. Expired/revoked session is rejected with 401 (never misclassified as 403 or allowed).
7. Missing/deleted storage objects return clear 404; corrupted payloads return 422.
8. Secure download (?download=true) sets attachment Content-Disposition and private no-store headers.
9. Cross-NGO document access is prevented even when the same person applies to two NGOs.
10. Document metadata and Supabase storage keys remain consistent after application updates.
11. Human Gov ID review decision updates metadata and records immutable audit & event logs.
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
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
from app.auth.models import UserPasswordCredential
from app.auth.security import PasswordHasher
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
from app.members.models import GovernmentIDAccessLog, GovernmentIDDocument
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType, SessionRevocationReason
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink
from app.volunteers.enums import VolunteerConsentType
from app.volunteers.models import (
    VolunteerApplication,
    VolunteerApplicationDocument,
    VolunteerApplicationEvent,
)
from tests.test_volunteer_document_storage import (
    JPEG_VALID,
    PDF_VALID,
    PNG_VALID,
    FakeSupabaseBackend,
)


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _sample_payload(
    org_id: str,
    *,
    branch_id: str | None = None,
    phone_suffix: str = "3301",
    front_bytes: bytes = PNG_VALID,
    back_bytes: bytes | None = JPEG_VALID,
) -> dict:
    gov: dict = {
        "document_type": "masked_aadhaar",
        "document_number": "123456789012",
        "front_file_name": "aadhaar_front.png",
        "front_mime_type": "image/png",
        "front_content_base64": _b64(front_bytes),
    }
    if back_bytes is not None:
        gov.update(
            {
                "back_file_name": "aadhaar_back.jpg",
                "back_mime_type": "image/jpeg",
                "back_content_base64": _b64(back_bytes),
            }
        )
    return {
        "organization_id": org_id,
        "branch_id": branch_id,
        "full_name": "Ananya Sengupta",
        "date_of_birth": "1997-08-21",
        "gender": "female",
        "primary_phone": f"+91983002{phone_suffix}",
        "whatsapp_same_as_primary": True,
        "email": f"ananya.{phone_suffix}@example.com",
        "address_line": "19 Gariahat Road",
        "city_locality": "Ballygunge",
        "district": "Kolkata",
        "state": "West Bengal",
        "pin_code": "700019",
        "country": "India",
        "emergency_contact_name": "Subrata Sengupta",
        "emergency_contact_relationship": "Father",
        "emergency_contact_phone": "+919830088877",
        "availability_days": ["saturday"],
        "availability_time_slots": ["morning"],
        "preferred_hours_per_week": 6,
        "areas_of_interest": ["education"],
        "skills": ["Teaching"],
        "qualifications": [],
        "occupation": "employed",
        "has_prior_experience": False,
        "experience_entries": [],
        "government_id": gov,
        "supporting_documents": [
            {
                "category": "qualification",
                "title": "Teaching Certificate",
                "file_name": "teaching_cert.pdf",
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


@pytest.fixture()
def preview_env(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    settings = Settings(
        environment="test",
        document_storage_backend="supabase",
        supabase_url="https://unitecare-test.supabase.co",
        supabase_service_role_key="sb_secret_test_value_for_preview_suite",
        supabase_storage_bucket="Unite Care Documents",
        gov_id_encryption_secret="high-entropy-gov-id-secret-key-for-testing-32bytes",
        gov_id_local_storage_dir=str(tmp_path / "local_fallback"),
        csrf_secret_key="test-csrf-secret-key-at-least-32-chars-long",
        csrf_trusted_origins=[
            "http://testserver",
            "https://testserver",
            "http://localhost:3000",
        ],
    )

    fake_supabase = FakeSupabaseBackend(
        bucket_id="Unite Care Documents",
        bucket_public=False,
        allowed_mime_types=["application/pdf", "image/png", "image/jpeg"],
    )
    monkeypatch.setattr(
        "app.onboarding.supabase_storage.urlopen", fake_supabase.handler
    )

    with SessionLocal() as db:
        identity = IdentityService(db)
        sessions = SessionService(db, settings)
        hasher = PasswordHasher(settings)

        org_a = Organization(
            name="Seva Foundation",
            display_name="Seva Foundation",
            slug="seva-foundation",
            status=OrganizationStatus.ACTIVE.value,
            verification_status=VerificationStatus.VERIFIED.value,
            verified_at=datetime.now(UTC) - timedelta(days=3),
            city="Kolkata",
            state_province="West Bengal",
        )
        org_b = Organization(
            name="Another Aid Org",
            display_name="Another Aid",
            slug="another-aid-org",
            status=OrganizationStatus.ACTIVE.value,
            verification_status=VerificationStatus.VERIFIED.value,
            verified_at=datetime.now(UTC) - timedelta(days=3),
            city="Howrah",
            state_province="West Bengal",
        )
        db.add_all([org_a, org_b])
        db.flush()

        branch_a1 = OrganizationBranch(
            organization_id=org_a.id,
            name="South Kolkata Branch",
            branch_code="SKB-01",
            operational_status=BranchOperationalStatus.ACTIVE.value,
            city="Kolkata",
            state_province="West Bengal",
        )
        branch_a2 = OrganizationBranch(
            organization_id=org_a.id,
            name="North Kolkata Branch",
            branch_code="NKB-02",
            operational_status=BranchOperationalStatus.ACTIVE.value,
            city="Kolkata",
            state_province="West Bengal",
        )
        db.add_all([branch_a1, branch_a2])
        db.flush()

        def _make_user_token(
            email: str,
            role: RoleCode,
            scope_type: ScopeType,
            scope_id=None,
            assurance: AuthAssuranceLevel = AuthAssuranceLevel.AAL1,
            mfa: bool = False,
            with_password: str | None = None,
        ) -> tuple[UUID, dict[str, str], str]:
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
            if with_password:
                db.add(
                    UserPasswordCredential(
                        user_id=user.id,
                        password_hash=hasher.hash(with_password),
                    )
                )
            principal = identity.build_authenticated_principal(
                user_id=user.id,
                auth_method=AuthMethod.PASSWORD,
                assurance_level=assurance,
                mfa_verified=mfa,
                verified_identifier=ident,
                original_auth_method=AuthMethod.PASSWORD,
            )
            sink = MobileMemoryTokenSink()
            handoff = sessions.issue_session(
                principal, client_type=ClientType.ANDROID, transport_sink=sink
            )
            db.commit()
            sink.publish_after_commit()
            token = sink.extract_token_for_response()
            return (
                user.id,
                {"Authorization": f"Bearer {token}"},
                str(handoff.session_id),
            )

        _, hq_a_headers, hq_a_session_id = _make_user_token(
            "hq@sevafoundation.org",
            RoleCode.NGO_HQ_ADMIN,
            ScopeType.ORGANIZATION,
            scope_id=org_a.id,
            with_password="StrongPassword123!",
        )
        _, branch_a1_headers, _ = _make_user_token(
            "branch1@sevafoundation.org",
            RoleCode.BRANCH_ADMIN,
            ScopeType.BRANCH,
            scope_id=branch_a1.id,
        )
        _, branch_a2_headers, _ = _make_user_token(
            "branch2@sevafoundation.org",
            RoleCode.BRANCH_ADMIN,
            ScopeType.BRANCH,
            scope_id=branch_a2.id,
        )
        _, hq_b_headers, _ = _make_user_token(
            "hq@anotheraid.org",
            RoleCode.NGO_HQ_ADMIN,
            ScopeType.ORGANIZATION,
            scope_id=org_b.id,
        )
        _, platform_aal2_headers, _ = _make_user_token(
            "platform@unitecare.org",
            RoleCode.PLATFORM_ADMIN,
            ScopeType.PLATFORM,
            assurance=AuthAssuranceLevel.AAL2,
            mfa=True,
        )
        _, platform_aal1_headers, _ = _make_user_token(
            "platform-aal1@unitecare.org",
            RoleCode.PLATFORM_ADMIN,
            ScopeType.PLATFORM,
            assurance=AuthAssuranceLevel.AAL1,
            mfa=False,
        )

    app = create_app(settings)

    def override_get_db():
        db: Session = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)

    return {
        "client": client,
        "SessionLocal": SessionLocal,
        "settings": settings,
        "supabase": fake_supabase,
        "org_a_id": str(org_a.id),
        "org_b_id": str(org_b.id),
        "branch_a1_id": str(branch_a1.id),
        "branch_a2_id": str(branch_a2.id),
        "hq_a_headers": hq_a_headers,
        "hq_a_session_id": hq_a_session_id,
        "branch_a1_headers": branch_a1_headers,
        "branch_a2_headers": branch_a2_headers,
        "hq_b_headers": hq_b_headers,
        "platform_aal2_headers": platform_aal2_headers,
        "platform_aal1_headers": platform_aal1_headers,
    }


def test_gov_id_front_back_and_supporting_doc_decryption_and_authz(preview_env):
    client: TestClient = preview_env["client"]
    org_a_id = preview_env["org_a_id"]
    branch_a1_id = preview_env["branch_a1_id"]
    hq_a_headers = preview_env["hq_a_headers"]
    branch_a1_headers = preview_env["branch_a1_headers"]
    branch_a2_headers = preview_env["branch_a2_headers"]
    hq_b_headers = preview_env["hq_b_headers"]
    platform_aal2_headers = preview_env["platform_aal2_headers"]
    platform_aal1_headers = preview_env["platform_aal1_headers"]

    # Submit volunteer application to Org A / Branch A1 with encrypted Gov ID (front + back) & PDF
    create_res = client.post(
        "/api/v1/volunteers/applications",
        json=_sample_payload(org_a_id, branch_id=branch_a1_id, phone_suffix="3301"),
    )
    assert create_res.status_code == 201, create_res.text
    app_id = create_res.json()["application"]["id"]

    # Fetch detail as NGO HQ admin
    detail_res = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}",
        headers=hq_a_headers,
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    user_id = detail["user_id"]
    gov_id_doc_id = detail["government_id_metadata"]["id"]
    supp_doc_id = detail["documents"][0]["id"]
    assert detail["government_id_metadata"]["has_back_side"] is True
    assert detail["date_of_birth"] == "1997-08-21"

    # 1 & 3. Authorized NGO HQ admin retrieves decrypted Gov ID front & back via org-scoped endpoint
    front_res = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front",
        headers=hq_a_headers,
    )
    assert front_res.status_code == 200, front_res.text
    assert front_res.content == PNG_VALID
    assert front_res.headers["content-type"].startswith("image/png")
    assert "no-store" in front_res.headers["cache-control"]
    assert front_res.headers["x-content-type-options"] == "nosniff"
    assert "inline;" in front_res.headers["content-disposition"]

    back_res = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/back",
        headers=hq_a_headers,
    )
    assert back_res.status_code == 200, back_res.text
    assert back_res.content == JPEG_VALID
    assert back_res.headers["content-type"].startswith("image/jpeg")

    # Existing /members/.../government-id/.../file/{side} endpoint ALSO works for pending VolunteerApplication!
    member_gov_front = client.get(
        f"/api/v1/organizations/{org_a_id}/members/{user_id}/government-id/{gov_id_doc_id}/file/front",
        headers=hq_a_headers,
    )
    assert member_gov_front.status_code == 200, member_gov_front.text
    assert member_gov_front.content == PNG_VALID

    # 2. Authorized NGO HQ admin & assigned Branch A1 admin retrieve supporting PDF
    supp_hq = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/documents/{supp_doc_id}/file",
        headers=hq_a_headers,
    )
    assert supp_hq.status_code == 200
    assert supp_hq.content == PDF_VALID
    assert supp_hq.headers["content-type"].startswith("application/pdf")

    supp_b1 = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/documents/{supp_doc_id}/file",
        headers=branch_a1_headers,
    )
    assert supp_b1.status_code == 200
    assert supp_b1.content == PDF_VALID

    # Assigned Branch A1 admin can preview Gov ID front & back
    gov_b1 = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front",
        headers=branch_a1_headers,
    )
    assert gov_b1.status_code == 200
    assert gov_b1.content == PNG_VALID

    # 8. Secure download (?download=true) sets attachment Content-Disposition
    dl_res = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/documents/{supp_doc_id}/file?download=true",
        headers=hq_a_headers,
    )
    assert dl_res.status_code == 200
    assert dl_res.headers["content-disposition"].startswith("attachment;")
    assert dl_res.content == PDF_VALID

    # 4. Unauthorized NGO B admin, unassigned Branch A2 admin, and non-AAL2 Platform Admin receive 403
    for bad_headers in (hq_b_headers, branch_a2_headers, platform_aal1_headers):
        assert (
            client.get(
                f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front",
                headers=bad_headers,
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/documents/{supp_doc_id}/file",
                headers=bad_headers,
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/organizations/{org_a_id}/members/{user_id}/government-id/{gov_id_doc_id}/file/front",
                headers=bad_headers,
            ).status_code
            == 403
        )

    # Platform Admin WITH AAL2+MFA follows Platform Admin permission model and succeeds
    assert (
        client.get(
            f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front",
            headers=platform_aal2_headers,
        ).status_code
        == 200
    )

    # 11. Human reviewer records Gov ID verification decision & immutable logs are created
    review_gov = client.post(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/review",
        headers=hq_a_headers,
        json={
            "decision": "approved",
            "notes": "Name and DOB match Aadhaar front/back.",
        },
    )
    assert review_gov.status_code == 200, review_gov.text
    assert review_gov.json()["verification_status"] == "approved"

    with preview_env["SessionLocal"]() as db:
        access_logs = db.scalars(
            select(GovernmentIDAccessLog).where(
                GovernmentIDAccessLog.document_id == UUID(gov_id_doc_id)
            )
        ).all()
        actions = {log.action for log in access_logs}
        assert {"upload", "download_front", "download_back", "approve"}.issubset(
            actions
        )
        events = db.scalars(
            select(VolunteerApplicationEvent).where(
                VolunteerApplicationEvent.application_id == UUID(app_id),
                VolunteerApplicationEvent.event_type == "government_id_reviewed",
            )
        ).all()
        assert len(events) == 1


def test_fresh_login_session_and_expired_session_handling(preview_env):
    app = preview_env["client"].app
    client = TestClient(app, base_url="https://testserver")
    org_a_id = preview_env["org_a_id"]

    # Submit application
    create_res = client.post(
        "/api/v1/volunteers/applications",
        json=_sample_payload(org_a_id, phone_suffix="3302"),
    )
    assert create_res.status_code == 201
    app_id = create_res.json()["application"]["id"]

    # 5. Fresh web login via /api/v1/auth/login sets uc_session cookie
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "hq@sevafoundation.org", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200, login_res.text
    assert "uc_session" in client.cookies

    detail_res = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}"
    )
    assert detail_res.status_code == 200
    doc_id = detail_res.json()["documents"][0]["id"]

    gov_res = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front"
    )
    assert gov_res.status_code == 200
    assert gov_res.content == PNG_VALID

    supp_res = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/documents/{doc_id}/file"
    )
    assert supp_res.status_code == 200
    assert supp_res.content == PDF_VALID

    # 6. Logout / revoke session -> subsequent retrieval returns 401 (not 403/200)
    with preview_env["SessionLocal"]() as db:
        session_svc = SessionService(db, preview_env["settings"])
        # Revoke all sessions for the logged-in user by revoking via logout endpoint or token
        session_svc.revoke_session(
            UUID(preview_env["hq_a_session_id"]),
            reason=SessionRevocationReason.USER_LOGOUT,
        )
        db.commit()

    # Revoked Bearer token returns 401 on both org-scoped and applicant document routes
    assert (
        client.get(
            f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front",
            headers=preview_env["hq_a_headers"],
            cookies={},
        ).status_code
        == 401
    )

    # Test with explicit cleared cookies + expired bearer token on /volunteers/.../file
    fresh_client = TestClient(client.app)
    expired_supp = fresh_client.get(
        f"/api/v1/volunteers/applications/{app_id}/documents/{doc_id}/file",
        headers=preview_env["hq_a_headers"],
    )
    assert expired_supp.status_code == 401


def test_cross_ngo_gov_id_isolation_for_same_applicant(preview_env):
    """When the same person applies to NGO A and NGO B with separate Gov IDs, NGO B cannot read NGO A's Gov ID."""
    client: TestClient = preview_env["client"]
    org_a_id = preview_env["org_a_id"]
    org_b_id = preview_env["org_b_id"]
    hq_a_headers = preview_env["hq_a_headers"]
    hq_b_headers = preview_env["hq_b_headers"]

    app_a = client.post(
        "/api/v1/volunteers/applications",
        json=_sample_payload(org_a_id, phone_suffix="3303", front_bytes=PNG_VALID),
    )
    assert app_a.status_code == 201
    app_a_id = app_a.json()["application"]["id"]

    # Same phone submits a separate application to NGO B with a PDF Gov ID
    b_payload = _sample_payload(org_b_id, phone_suffix="3303", front_bytes=PDF_VALID)
    b_payload["government_id"]["front_file_name"] = "aadhaar_front.pdf"
    b_payload["government_id"]["front_mime_type"] = "application/pdf"
    app_b = client.post(
        "/api/v1/volunteers/applications",
        json=b_payload,
    )
    assert app_b.status_code == 201
    app_b_id = app_b.json()["application"]["id"]

    detail_a = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_a_id}",
        headers=hq_a_headers,
    ).json()
    gov_doc_a = detail_a["government_id_metadata"]["id"]
    user_id = detail_a["user_id"]

    # NGO B CANNOT read NGO A's Gov ID even via /organizations/{org_b}/members/{user_id}/government-id/{gov_doc_a}/file/front
    cross_res = client.get(
        f"/api/v1/organizations/{org_b_id}/members/{user_id}/government-id/{gov_doc_a}/file/front",
        headers=hq_b_headers,
    )
    assert cross_res.status_code == 403

    # NGO B CAN read NGO B's own application Gov ID (PDF_VALID)
    own_b_res = client.get(
        f"/api/v1/organizations/{org_b_id}/volunteers/applications/{app_b_id}/government-id/file/front",
        headers=hq_b_headers,
    )
    assert own_b_res.status_code == 200
    assert own_b_res.content == PDF_VALID


def test_missing_and_corrupted_storage_objects_return_clear_errors(preview_env):
    client: TestClient = preview_env["client"]
    org_a_id = preview_env["org_a_id"]
    hq_a_headers = preview_env["hq_a_headers"]
    fake_supabase: FakeSupabaseBackend = preview_env["supabase"]

    create_res = client.post(
        "/api/v1/volunteers/applications",
        json=_sample_payload(org_a_id, phone_suffix="3304"),
    )
    assert create_res.status_code == 201
    app_id = create_res.json()["application"]["id"]
    detail = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}",
        headers=hq_a_headers,
    ).json()
    doc_id = detail["documents"][0]["id"]

    # Corrupt one stored ciphertext object -> returns 500/422 decryption error, never ciphertext
    for key in list(fake_supabase.objects.keys()):
        fake_supabase.objects[key] = (b"corrupted-not-aes-gcm", "image/png")

    corrupt_gov = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front",
        headers=hq_a_headers,
    )
    assert corrupt_gov.status_code in (422, 500)
    assert b"corrupted-not-aes-gcm" not in corrupt_gov.content

    # Delete all objects from Supabase -> clear 404 DOCUMENT_NOT_FOUND
    fake_supabase.objects.clear()

    missing_gov = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front",
        headers=hq_a_headers,
    )
    assert missing_gov.status_code == 404
    assert missing_gov.json()["error_code"] == "DOCUMENT_NOT_FOUND"

    missing_supp = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/documents/{doc_id}/file",
        headers=hq_a_headers,
    )
    assert missing_supp.status_code == 404
    assert missing_supp.json()["error_code"] == "DOCUMENT_NOT_FOUND"


def test_document_metadata_and_object_keys_consistent_after_application_updates(
    preview_env,
):
    client: TestClient = preview_env["client"]
    org_a_id = preview_env["org_a_id"]
    hq_a_headers = preview_env["hq_a_headers"]

    create_res = client.post(
        "/api/v1/volunteers/applications",
        json=_sample_payload(org_a_id, phone_suffix="3305"),
    )
    assert create_res.status_code == 201
    created = create_res.json()
    app_id = created["application"]["id"]
    app_code = created["application"]["application_code"]

    # NGO requests additional info
    req_res = client.post(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/review",
        headers=hq_a_headers,
        json={
            "decision": "additional_info_requested",
            "reason": "Please upload updated ID.",
        },
    )
    assert req_res.status_code == 200

    # Applicant tracks and gets fresh tracking token
    track_res = client.post(
        "/api/v1/volunteers/applications/track",
        json={"application_code": app_code, "primary_phone": "+919830023305"},
    )
    assert track_res.status_code == 200
    token = track_res.json()["tracking_token"]

    # Upload an additional supporting document
    extra_doc_res = client.post(
        f"/api/v1/volunteers/applications/{app_id}/documents",
        headers={"X-Tracking-Token": token},
        json={
            "category": "background_check",
            "title": "Police Clearance",
            "file_name": "pcc.png",
            "mime_type": "image/png",
            "content_base64": _b64(PNG_VALID),
        },
    )
    assert extra_doc_res.status_code == 201
    extra_doc_id = extra_doc_res.json()["id"]

    # Update application profile and replace Gov ID front/back
    patch_res = client.patch(
        f"/api/v1/volunteers/applications/{app_id}",
        headers={"X-Tracking-Token": token},
        json={
            "full_name": "Ananya Sengupta Updated",
            "government_id": {
                "document_type": "pan_card",
                "document_number": "ABCDE1234F",
                "front_file_name": "pan_front.jpg",
                "front_mime_type": "image/jpeg",
                "front_content_base64": _b64(JPEG_VALID),
                "back_file_name": "pan_back.pdf",
                "back_mime_type": "application/pdf",
                "back_content_base64": _b64(PDF_VALID),
            },
            "resubmit": True,
            "resubmission_note": "Updated PAN card and PCC.",
        },
    )
    assert patch_res.status_code == 200, patch_res.text

    # NGO admin retrieves updated dossier and verifies all metadata + decrypted documents match
    detail_res = client.get(
        f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}",
        headers=hq_a_headers,
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["full_name"] == "Ananya Sengupta Updated"
    assert detail["government_id_metadata"]["document_type"] == "pan_card"
    assert detail["government_id_metadata"]["front_mime_type"] == "image/jpeg"
    assert detail["government_id_metadata"]["back_mime_type"] == "application/pdf"
    assert len(detail["documents"]) == 2

    # Check DB consistency
    with preview_env["SessionLocal"]() as db:
        app_row = db.get(VolunteerApplication, UUID(app_id))
        assert app_row is not None
        gov_row = db.get(GovernmentIDDocument, app_row.government_id_document_id)
        assert gov_row is not None
        assert gov_row.user_id == app_row.user_id
        assert gov_row.front_storage_key.endswith(".enc")
        assert gov_row.back_storage_key and gov_row.back_storage_key.endswith(".enc")
        supp_rows = db.scalars(
            select(VolunteerApplicationDocument).where(
                VolunteerApplicationDocument.application_id == app_row.id
            )
        ).all()
        assert len(supp_rows) == 2
        assert all(s.storage_key.endswith(".enc") for s in supp_rows)

    # NGO admin can preview updated Gov ID front (JPEG), back (PDF), and both supporting docs
    assert (
        client.get(
            f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/front",
            headers=hq_a_headers,
        ).content
        == JPEG_VALID
    )
    assert (
        client.get(
            f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/government-id/file/back",
            headers=hq_a_headers,
        ).content
        == PDF_VALID
    )
    assert (
        client.get(
            f"/api/v1/organizations/{org_a_id}/volunteers/applications/{app_id}/documents/{extra_doc_id}/file",
            headers=hq_a_headers,
        ).content
        == PNG_VALID
    )
