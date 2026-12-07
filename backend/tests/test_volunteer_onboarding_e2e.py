"""End-to-end tests for Complete Volunteer Onboarding, Direct Registration, Invitations, OTP & Membership Policy."""

from __future__ import annotations

import base64
from datetime import date, timedelta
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
import app.members.models
import app.organizations.models
import app.sessions.models
import app.volunteers.models  # noqa: F401
from app.auth.otp.delivery import set_delivery_provider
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
from app.identity.models import UserAccount, UserIdentifier
from app.identity.service import IdentityService
from app.main import create_app
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink


class FakeSMSProvider:
    """In-memory mocked SMS provider — never sends real SMS during automated tests."""

    def __init__(self) -> None:
        self.otps: list[tuple[str, str, str]] = []
        self.texts: list[tuple[str, str, str]] = []

    def send_otp(
        self, phone: str, otp_code: str, purpose: str, locale: str = "en"
    ) -> None:
        self.otps.append((phone, otp_code, purpose))

    def send_text(self, phone: str, message: str, purpose: str = "general") -> None:
        self.texts.append((phone, message, purpose))

    def latest_otp(self, phone: str) -> str:
        for p, code, _ in reversed(self.otps):
            if p == phone:
                return code
        raise AssertionError(f"No OTP captured for {phone}")


@pytest.fixture
def env(tmp_path):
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
        gov_id_encryption_key="test-gov-id-encryption-secret-key-for-unit-tests",
        gov_id_local_storage_dir=str(tmp_path / "private_docs"),
        otp_resend_cooldown_seconds=10,
    )

    sms = FakeSMSProvider()
    set_delivery_provider(sms)

    app = create_app(settings)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings

    client = TestClient(app)
    db = SessionLocal()

    # Seed two verified active NGOs (NGO A with 2 branches, NGO B) + 1 unverified NGO
    org_a = Organization(
        name="Bengal Relief Network",
        display_name="Bengal Relief Network",
        slug="bengal-relief-network",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        city="Kolkata",
        state_province="West Bengal",
    )
    org_b = Organization(
        name="Howrah Care Foundation",
        display_name="Howrah Care Foundation",
        slug="howrah-care-foundation",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        city="Howrah",
        state_province="West Bengal",
    )
    org_unverified = Organization(
        name="Unverified Org",
        slug="unverified-org",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.UNVERIFIED.value,
        city="Kolkata",
    )
    db.add_all([org_a, org_b, org_unverified])
    db.flush()

    branch_a1 = OrganizationBranch(
        organization_id=org_a.id,
        name="Kolkata HQ Hub",
        branch_code="KOL-HQ",
        is_headquarters=True,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        city="Kolkata",
    )
    branch_a2 = OrganizationBranch(
        organization_id=org_a.id,
        name="Siliguri North Hub",
        branch_code="SLG-01",
        is_headquarters=False,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        city="Siliguri",
    )
    db.add_all([branch_a1, branch_a2])
    db.flush()

    def _make_admin_headers(
        email: str, role: RoleCode, scope_type: ScopeType, scope_id: UUID
    ) -> tuple[UserAccount, dict[str, str]]:
        id_svc = IdentityService(db)
        user = UserAccount(status=AccountStatus.ACTIVE.value, full_name=email)
        db.add(user)
        db.flush()
        ident = id_svc.register_identifier(
            user.id, IdentifierType.EMAIL, email, is_verified=True, make_primary=True
        )
        id_svc.grant_role(user.id, role, scope_type, scope_id=scope_id)
        principal = id_svc.build_authenticated_principal(
            user_id=user.id,
            auth_method=AuthMethod.PASSWORD,
            assurance_level=AuthAssuranceLevel.AAL1,
            mfa_verified=False,
            verified_identifier=ident,
            original_auth_method=AuthMethod.PASSWORD,
        )
        sink = MobileMemoryTokenSink()
        sess_svc = SessionService(db, settings)
        sess_svc.issue_session(
            principal, client_type=ClientType.ANDROID, transport_sink=sink
        )
        db.commit()
        sink.publish_after_commit()
        return user, {"Authorization": f"Bearer {sink.extract_token_for_response()}"}

    _, hq_a_headers = _make_admin_headers(
        "hq_a@ngo.org", RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_a.id
    )
    _, branch_a1_headers = _make_admin_headers(
        "branch_a1@ngo.org", RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, branch_a1.id
    )
    _, hq_b_headers = _make_admin_headers(
        "hq_b@ngo.org", RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_b.id
    )

    yield {
        "client": client,
        "db": db,
        "SessionLocal": SessionLocal,
        "sms": sms,
        "org_a": org_a,
        "org_b": org_b,
        "org_unverified": org_unverified,
        "branch_a1": branch_a1,
        "branch_a2": branch_a2,
        "hq_a_headers": hq_a_headers,
        "branch_a1_headers": branch_a1_headers,
        "hq_b_headers": hq_b_headers,
    }

    set_delivery_provider(None)
    db.close()
    engine.dispose()


def _valid_png_b64() -> str:
    # Minimal valid PNG header + bytes
    return base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64).decode("ascii")


def _sample_application_payload(
    org_id: UUID,
    branch_id: UUID | None = None,
    phone: str = "+919830011223",
    email: str = "ananya.sen@example.org",
    dob: str = "1998-05-14",
) -> dict:
    return {
        "organization_id": str(org_id),
        "branch_id": str(branch_id) if branch_id else None,
        "full_name": "Ananya Sen",
        "date_of_birth": dob,
        "gender": "female",
        "primary_phone": phone,
        "whatsapp_same_as_primary": True,
        "email": email,
        "address_line": "14 Park Street",
        "city_locality": "Salt Lake",
        "district": "Kolkata",
        "state": "West Bengal",
        "pin_code": "700091",
        "country": "India",
        "emergency_contact_name": "Subrata Sen",
        "emergency_contact_relationship": "Father",
        "emergency_contact_phone": "+919830099887",
        "availability_days": ["Saturday", "Sunday"],
        "availability_time_slots": ["Morning (6 AM - 12 PM)"],
        "preferred_hours_per_week": 8,
        "areas_of_interest": ["Disaster relief", "Healthcare"],
        "skills": ["First aid", "Communication"],
        "qualifications": [
            {"title": "Red Cross First Aid", "institution": "IRCS", "year": "2024"}
        ],
        "occupation": "student",
        "has_prior_experience": True,
        "experience_entries": [
            {
                "organization_name": "Local Flood Relief",
                "duration": "6 months",
                "role": "Coordinator",
            }
        ],
        "government_id": {
            "document_type": "masked_aadhaar",
            "document_number": "123456789012",
            "front_file_name": "aadhaar_front.png",
            "front_mime_type": "image/png",
            "front_content_base64": _valid_png_b64(),
        },
        "supporting_documents": [
            {
                "category": "qualification",
                "title": "First Aid Cert",
                "file_name": "first_aid.png",
                "mime_type": "image/png",
                "content_base64": _valid_png_b64(),
            }
        ],
        "consents": [
            {
                "consent_type": "volunteer_declaration",
                "agreement_version": "1.0",
                "accepted": True,
            },
            {
                "consent_type": "accuracy_declaration",
                "agreement_version": "1.0",
                "accepted": True,
            },
            {
                "consent_type": "privacy_data_consent",
                "agreement_version": "1.0",
                "accepted": True,
            },
            {
                "consent_type": "document_processing_consent",
                "agreement_version": "1.0",
                "accepted": True,
            },
            {
                "consent_type": "ngo_volunteer_terms",
                "agreement_version": "1.0",
                "accepted": True,
            },
        ],
    }


def test_workflow_a_public_application_review_resubmit_approve_and_otp_login(env):
    client: TestClient = env["client"]
    sms: FakeSMSProvider = env["sms"]
    org_a = env["org_a"]
    org_unverified = env["org_unverified"]
    branch_a1 = env["branch_a1"]
    hq_a_headers = env["hq_a_headers"]
    hq_b_headers = env["hq_b_headers"]

    # 1. Public eligible NGOs lists only verified active NGOs (not unverified)
    eligible = client.get("/api/v1/volunteers/eligible-ngos")
    assert eligible.status_code == 200
    eligible_ids = {item["id"] for item in eligible.json()}
    assert str(org_a.id) in eligible_ids
    assert str(org_unverified.id) not in eligible_ids

    # Submitting to unverified NGO is rejected
    bad_org_res = client.post(
        "/api/v1/volunteers/applications",
        json=_sample_application_payload(org_unverified.id),
    )
    assert bad_org_res.status_code == 400

    # 2. Submit complete public volunteer application (no email+password required)
    create_res = client.post(
        "/api/v1/volunteers/applications",
        json=_sample_application_payload(org_a.id, branch_a1.id),
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    app_data = created["application"]
    app_id = app_data["id"]
    app_code = app_data["application_code"]
    assert app_data["status"] == "submitted"
    assert app_data["calculated_age"] >= 20
    assert app_data["is_minor"] is False

    # 3. NGO B admin cannot view NGO A's application or dashboard (403)
    assert (
        client.get(
            f"/api/v1/organizations/{org_a.id}/volunteers/applications/{app_id}",
            headers=hq_b_headers,
        ).status_code
        == 403
    )

    # 4. NGO A admin views application, previews encrypted document, updates background check
    detail_res = client.get(
        f"/api/v1/organizations/{org_a.id}/volunteers/applications/{app_id}",
        headers=hq_a_headers,
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert len(detail["documents"]) == 1
    assert len(detail["consents"]) == 5
    doc_id = detail["documents"][0]["id"]

    # Authorized NGO admin can download decrypted document
    doc_dl = client.get(
        f"/api/v1/volunteers/applications/{app_id}/documents/{doc_id}/file",
        headers=hq_a_headers,
    )
    assert doc_dl.status_code == 200
    assert doc_dl.headers["cache-control"].startswith("no-store")

    # Unauthenticated caller cannot download private document (403)
    assert (
        client.get(
            f"/api/v1/volunteers/applications/{app_id}/documents/{doc_id}/file"
        ).status_code
        == 403
    )

    # 5. NGO A admin requests additional information
    info_res = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteers/applications/{app_id}/review",
        headers=hq_a_headers,
        json={
            "decision": "additional_info_requested",
            "reason": "Please confirm weekend availability hours.",
        },
    )
    assert info_res.status_code == 200
    assert info_res.json()["status"] == "additional_info_requested"

    # 6. Applicant tracks status (sanitized) & resubmits using tracking token
    track_res = client.post(
        "/api/v1/volunteers/applications/track",
        json={"application_code": app_code, "primary_phone": "+919830011223"},
    )
    assert track_res.status_code == 200
    tracked = track_res.json()
    assert tracked["can_edit_and_resubmit"] is True
    assert "emergency_contact_phone" not in tracked
    assert "medical_safety_notes" not in tracked
    fresh_token = tracked["tracking_token"]

    resubmit_res = client.patch(
        f"/api/v1/volunteers/applications/{app_id}",
        headers={"X-Tracking-Token": fresh_token},
        json={
            "availability_notes": "Available 8 AM to 2 PM both Saturday and Sunday",
            "resubmit": True,
            "resubmission_note": "Added exact weekend hours.",
        },
    )
    assert resubmit_res.status_code == 200
    assert resubmit_res.json()["status"] == "resubmitted"

    # 7. NGO A updates background check to verified & approves application
    bg_res = client.patch(
        f"/api/v1/organizations/{org_a.id}/volunteers/applications/{app_id}/background-check",
        headers=hq_a_headers,
        json={"status": "verified", "notes": "Police clearance verified"},
    )
    assert bg_res.status_code == 200
    assert bg_res.json()["background_check_status"] == "verified"

    approve_res = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteers/applications/{app_id}/review",
        headers=hq_a_headers,
        json={"decision": "approved", "branch_id": str(branch_a1.id)},
    )
    assert approve_res.status_code == 200
    approved = approve_res.json()
    assert approved["status"] == "approved"
    assert approved["member_code"].startswith("UC-MEM-")
    # Phone not yet OTP-verified -> stays registration_pending until verified!
    assert approved["membership_status"] == "registration_pending"

    # 8. Volunteer signs in on Android via existing OTP login -> verifies phone & activates membership!
    otp_req = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919830011223", "purpose": "login"},
    )
    assert otp_req.status_code == 200
    challenge_id = otp_req.json()["challenge_id"]
    otp_code = sms.latest_otp("+919830011223")

    otp_login = client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": challenge_id,
            "otp_code": otp_code,
            "client_type": "android",
        },
    )
    assert otp_login.status_code == 200, otp_login.text
    login_data = otp_login.json()
    assert login_data["access_token"]
    assert login_data["membership_status"] == "active"

    # 9. Verify /api/v1/me/profile returns the real NGO Member ID and active membership
    vol_headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    prof_res = client.get("/api/v1/me/profile", headers=vol_headers)
    assert prof_res.status_code == 200
    prof = prof_res.json()
    assert prof["full_name"] == "Ananya Sen"
    assert len(prof["memberships"]) == 1
    assert prof["memberships"][0]["member_code"] == approved["member_code"]
    assert prof["memberships"][0]["status"] == "active"
    assert prof["memberships"][0]["organization_name"] == "Bengal Relief Network"


def test_workflow_b_direct_registration_account_reuse_and_branch_scope(env):
    client: TestClient = env["client"]
    sms: FakeSMSProvider = env["sms"]
    org_a = env["org_a"]
    branch_a1 = env["branch_a1"]
    branch_a2 = env["branch_a2"]
    hq_a_headers = env["hq_a_headers"]
    branch_a1_headers = env["branch_a1_headers"]

    # Branch A1 admin cannot register volunteer into Branch A2 (403)
    forbidden = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteers/direct-register",
        headers=branch_a1_headers,
        json={
            "full_name": "Rohan Das",
            "phone": "+919831000111",
            "branch_id": str(branch_a2.id),
        },
    )
    assert forbidden.status_code == 403

    # HQ admin directly registers volunteer (no password!)
    reg_res = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteers/direct-register",
        headers=hq_a_headers,
        json={
            "full_name": "Rohan Das",
            "phone": "+919831000111",
            "branch_id": str(branch_a1.id),
            "skills": ["Logistics", "Driving"],
            "location_city": "Kolkata",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    reg = reg_res.json()
    assert reg["member_code"].startswith("UC-MEM-")
    assert reg["status"] == "registration_pending"
    assert reg["phone_verified"] is False
    assert reg["existing_account_reused"] is False

    # Volunteer signs in via Android OTP -> activates membership
    otp_req = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919831000111", "purpose": "login"},
    )
    assert otp_req.status_code == 200
    otp_code = sms.latest_otp("+919831000111")
    login_res = client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": otp_req.json()["challenge_id"],
            "otp_code": otp_code,
            "client_type": "android",
        },
    )
    assert login_res.status_code == 200
    assert login_res.json()["membership_status"] == "active"

    # Re-registering the same phone in same NGO is rejected (409, no duplicate person!)
    dup_res = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteers/direct-register",
        headers=hq_a_headers,
        json={"full_name": "Rohan Das", "phone": "+919831000111"},
    )
    assert dup_res.status_code == 409


def test_workflow_c_invitation_lookup_otp_accept_and_rate_limit(env):
    client: TestClient = env["client"]
    sms: FakeSMSProvider = env["sms"]
    org_a = env["org_a"]
    branch_a1 = env["branch_a1"]
    hq_a_headers = env["hq_a_headers"]

    # 1. NGO admin invites volunteer with phone + optional email + name
    inv_res = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteer-invitations",
        headers=hq_a_headers,
        json={
            "phone": "+919832000222",
            "email": "priya.roy@example.org",
            "invitee_name": "Priya Roy",
            "branch_id": str(branch_a1.id),
            "message": "Welcome to Kolkata relief team!",
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    inv = inv_res.json()
    invite_code = inv["invite_code"]
    inv_id = inv["id"]
    assert inv["invitee_email"] == "priya.roy@example.org"

    # Resend works once, immediate second resend is rate-limited (409)
    resend1 = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteer-invitations/{inv_id}/resend",
        headers=hq_a_headers,
    )
    assert resend1.status_code == 200
    resend2 = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteer-invitations/{inv_id}/resend",
        headers=hq_a_headers,
    )
    assert resend2.status_code in (400, 409, 429)

    # 2. Public safe lookup masks phone number
    lookup = client.get(
        f"/api/v1/volunteers/invitations/lookup?invite_code={invite_code}"
    )
    assert lookup.status_code == 200
    assert lookup.json()["is_valid"] is True
    assert "****" in lookup.json()["invitee_phone_masked"]

    # 3. Volunteer requests OTP & accepts invitation
    otp_req = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919832000222", "purpose": "registration"},
    )
    assert otp_req.status_code == 200
    otp_code = sms.latest_otp("+919832000222")

    acc_res = client.post(
        "/api/v1/volunteers/invitations/accept",
        json={
            "invite_code": invite_code,
            "challenge_id": otp_req.json()["challenge_id"],
            "otp_code": otp_code,
            "full_name": "Priya Roy",
        },
    )
    assert acc_res.status_code == 200, acc_res.text
    acc = acc_res.json()
    # Invitation acceptance does NOT bypass NGO approval
    assert acc["status"] == "pending_approval"
    assert acc["member_code"].startswith("UC-MEM-")


def test_workflow_d_single_active_primary_ngo_policy_and_independent_roles(env):
    client: TestClient = env["client"]
    sms: FakeSMSProvider = env["sms"]
    db: Session = env["db"]
    org_a = env["org_a"]
    org_b = env["org_b"]
    hq_a_headers = env["hq_a_headers"]
    hq_b_headers = env["hq_b_headers"]

    # 1. User registers as an independent social worker first
    otp_req = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919833000333", "purpose": "registration"},
    )
    assert otp_req.status_code == 200
    reg_ind = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": otp_req.json()["challenge_id"],
            "otp_code": sms.latest_otp("+919833000333"),
            "role_code": "independent_social_worker",
            "scope_type": "platform",
            "full_name": "Suman Ghosh",
        },
    )
    assert reg_ind.status_code == 201
    vol_headers = {"Authorization": f"Bearer {reg_ind.json()['access_token']}"}
    user_id = UUID(reg_ind.json()["user_id"])

    # 2. NGO A directly registers this already-verified user -> immediately active, reuses account!
    reg_a = client.post(
        f"/api/v1/organizations/{org_a.id}/volunteers/direct-register",
        headers=hq_a_headers,
        json={"full_name": "Suman Ghosh", "phone": "+919833000333"},
    )
    assert reg_a.status_code == 201
    data_a = reg_a.json()
    assert data_a["existing_account_reused"] is True
    assert data_a["status"] == "active"
    membership_a_id = data_a["membership_id"]

    # 3. NGO B attempts to register/activate the same volunteer -> 409 Conflict!
    reg_b_conflict = client.post(
        f"/api/v1/organizations/{org_b.id}/volunteers/direct-register",
        headers=hq_b_headers,
        json={"full_name": "Suman Ghosh", "phone": "+919833000333"},
    )
    assert reg_b_conflict.status_code == 409

    # 4. Volunteer formally resigns from NGO A
    resign_res = client.post(
        f"/api/v1/me/memberships/{membership_a_id}/resign",
        headers=vol_headers,
        json={"reason": "Relocating to Howrah"},
    )
    assert resign_res.status_code == 200
    assert resign_res.json()["status"] == "deactivated"

    # 5. NGO B registration now succeeds!
    reg_b_ok = client.post(
        f"/api/v1/organizations/{org_b.id}/volunteers/direct-register",
        headers=hq_b_headers,
        json={"full_name": "Suman Ghosh", "phone": "+919833000333"},
    )
    assert reg_b_ok.status_code == 201
    assert reg_b_ok.json()["status"] == "active"

    # 6. Historical NGO A membership is preserved AND independent_social_worker role is intact!
    prof = client.get("/api/v1/me/profile", headers=vol_headers).json()
    assert "independent_social_worker" in prof["roles"]
    assert "volunteer" in prof["roles"]
    statuses_by_org = {m["organization_id"]: m["status"] for m in prof["memberships"]}
    assert statuses_by_org[str(org_a.id)] == "deactivated"
    assert statuses_by_org[str(org_b.id)] == "active"

    # Verify only ONE canonical UserAccount exists for this phone
    ident_count = len(
        db.execute(
            select(UserIdentifier).where(
                UserIdentifier.normalized_value == "+919833000333"
            )
        )
        .scalars()
        .all()
    )
    assert ident_count == 1
    assert db.get(UserAccount, user_id) is not None


def test_minor_safeguarding_and_medical_consent_validation(env):
    client: TestClient = env["client"]
    org_a = env["org_a"]

    # Minor (16 years old) without guardian info -> rejected (400)
    minor_dob = (date.today() - timedelta(days=16 * 365 + 10)).isoformat()
    minor_payload = _sample_application_payload(
        org_a.id, phone="+919834000444", email="minor@example.org", dob=minor_dob
    )
    res_no_guardian = client.post("/api/v1/volunteers/applications", json=minor_payload)
    assert res_no_guardian.status_code == 400

    # Minor with guardian info + guardian consent -> succeeds with is_minor=True
    minor_payload["guardian_name"] = "Meera Sen"
    minor_payload["guardian_relationship"] = "Mother"
    minor_payload["guardian_phone"] = "+919834000445"
    minor_payload["consents"].append(
        {
            "consent_type": "guardian_consent",
            "agreement_version": "1.0",
            "accepted": True,
        }
    )
    res_ok = client.post("/api/v1/volunteers/applications", json=minor_payload)
    assert res_ok.status_code == 201
    assert res_ok.json()["application"]["is_minor"] is True

    # Medical safety notes without explicit consent -> rejected (400)
    med_payload = _sample_application_payload(
        org_a.id, phone="+919834000555", email="med@example.org"
    )
    med_payload["medical_safety_notes"] = "Mild asthma"
    med_payload["medical_info_consent_given"] = False
    assert (
        client.post("/api/v1/volunteers/applications", json=med_payload).status_code
        == 400
    )
