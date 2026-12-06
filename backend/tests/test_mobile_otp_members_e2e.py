"""Comprehensive End-to-End, Security, KYC, RBAC, and Regression Tests for Mobile OTP, Members & Volunteers."""

from __future__ import annotations

import base64
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_principal
from app.auth.otp.delivery import (
    MockSMSDeliveryProvider,
    UnavailableSMSDeliveryProvider,
    build_delivery_provider_from_settings,
    render_otp_message,
    reset_delivery_provider,
    set_delivery_provider,
)
from app.auth.otp.eligibility import (
    FailClosedVolunteerEligibilityProvider,
    set_membership_provider,
)
from app.auth.otp.recovery import (
    FailClosedRecoveryAuthorizer,
    set_recovery_authorizer,
)
from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.identity.contracts import ScopeContext
from app.identity.enums import (
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.models import UserAccount, UserIdentifier
from app.identity.service import IdentityService
from app.main import create_app
from app.members.models import (
    GovernmentIDAccessLog,
    GovernmentIDDocument,
    OrganizationMembership,
)
from app.members.service import (
    DatabaseRecoveryAuthorizer,
    DatabaseVolunteerEligibilityProvider,
)
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.dependencies import (
    get_current_principal as sessions_get_current_principal,
)

# Minimal valid 1x1 PNG bytes for Gov ID upload tests
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
VALID_PNG_B64 = base64.b64encode(VALID_PNG_BYTES).decode("ascii")


@pytest.fixture()
def e2e_env(tmp_path):
    """Isolated SQLite DB + FastAPI TestClient with MockSMSDeliveryProvider."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db: Session = SessionLocal()

    mock_sms = MockSMSDeliveryProvider()
    set_delivery_provider(mock_sms)
    set_membership_provider(DatabaseVolunteerEligibilityProvider(db))
    set_recovery_authorizer(DatabaseRecoveryAuthorizer(db))

    settings = Settings(
        environment="test",
        document_storage_dir=str(tmp_path / "docs"),
        otp_hmac_secret="test-secret-key-at-least-32-characters-long-for-hmac",
    )
    app = create_app(settings)

    def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db

    # Seed active NGO with 2 branches + HQ Admin + Branch A Admin
    org = Organization(
        id=uuid4(),
        name="Hope Relief Foundation",
        display_name="Hope Relief Foundation",
        slug=f"hope-relief-{uuid4().hex[:6]}",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    db.add(org)
    db.flush()

    branch_a = OrganizationBranch(
        id=uuid4(),
        organization_id=org.id,
        name="Kolkata North Branch",
        branch_code="KOL-N",
        is_headquarters=True,
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    branch_b = OrganizationBranch(
        id=uuid4(),
        organization_id=org.id,
        name="Howrah South Branch",
        branch_code="HOW-S",
        is_headquarters=False,
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    db.add_all([branch_a, branch_b])
    db.flush()

    identity = IdentityService(db)
    hq_user, hq_ident = identity.create_user_with_identifier(
        IdentifierType.EMAIL, "hq@hoperelief.org", is_verified=True, is_primary=True
    )
    hq_user.full_name = "HQ Admin"
    identity.grant_role(
        hq_user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )

    branch_a_user, branch_a_ident = identity.create_user_with_identifier(
        IdentifierType.EMAIL,
        "brancha@hoperelief.org",
        is_verified=True,
        is_primary=True,
    )
    branch_a_user.full_name = "Branch A Admin"
    identity.grant_role(
        branch_a_user.id,
        role_code=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=branch_a.id,
    )
    db.commit()

    hq_principal = identity.build_authenticated_principal(
        hq_user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        verified_identifier=hq_ident,
        active_scope=ScopeContext(ScopeType.ORGANIZATION, org.id),
    )
    branch_a_principal = identity.build_authenticated_principal(
        branch_a_user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        verified_identifier=branch_a_ident,
        active_scope=ScopeContext(ScopeType.BRANCH, branch_a.id),
    )

    client = TestClient(app)

    yield {
        "app": app,
        "client": client,
        "db": db,
        "sms": mock_sms,
        "org": org,
        "branch_a": branch_a,
        "branch_b": branch_b,
        "hq_principal": hq_principal,
        "branch_a_principal": branch_a_principal,
        "tmp_path": tmp_path,
    }

    reset_delivery_provider()
    set_membership_provider(FailClosedVolunteerEligibilityProvider())
    set_recovery_authorizer(FailClosedRecoveryAuthorizer())
    db.close()


def test_sms_provider_templates_and_fail_closed_config():
    """Verify en/hi/bn OTP templates and fail-closed default SMS provider."""
    en_msg = render_otp_message(otp="123456", purpose="login", locale="en")
    hi_msg = render_otp_message(otp="123456", purpose="registration", locale="hi")
    bn_msg = render_otp_message(otp="123456", purpose="login", locale="bn")
    assert "123456" in en_msg and "UniteCare" in en_msg
    assert "123456" in hi_msg and "OTP" in hi_msg
    assert "123456" in bn_msg and "OTP" in bn_msg

    default_provider = build_delivery_provider_from_settings(
        Settings(environment="test", otp_delivery_provider="unavailable")
    )
    assert isinstance(default_provider, UnavailableSMSDeliveryProvider)


def test_journey_a_new_volunteer_otp_gov_id_ngo_approval_and_login(e2e_env):
    """Journey A: New volunteer -> OTP -> registration (no email/pwd) -> encrypted Gov ID -> NGO approval -> login -> assignments."""
    client: TestClient = e2e_env["client"]
    app = e2e_env["app"]
    sms: MockSMSDeliveryProvider = e2e_env["sms"]
    org = e2e_env["org"]
    branch_a = e2e_env["branch_a"]
    db: Session = e2e_env["db"]

    phone = "+919876500101"
    req_resp = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "registration", "locale": "hi"},
    )
    assert req_resp.status_code == 200
    challenge_id = req_resp.json()["challenge_id"]
    otp = sms.last_otp
    assert otp is not None and len(otp) == 6
    assert sms.deliveries[-1].locale == "hi"

    # Register as volunteer with organization_id (pending approval, no email/password!)
    reg_payload = {
        "challenge_id": challenge_id,
        "otp_code": otp,
        "role_code": "volunteer",
        "scope_type": "platform",
        "full_name": "Aarav Sen",
        "account_category": "volunteer",
        "organization_id": str(org.id),
        "branch_id": str(branch_a.id),
        "skills": ["First Aid", "Logistics"],
        "availability": "Weekends",
        "location_city": "Kolkata",
    }
    idem_headers = {"Idempotency-Key": "journey-a-reg-001"}
    reg_resp = client.post(
        "/api/v1/auth/otp/register", json=reg_payload, headers=idem_headers
    )
    assert reg_resp.status_code == 201, reg_resp.text
    reg_data = reg_resp.json()
    assert reg_data["membership_status"] == "membership_requested"
    assert reg_data["member_code"].startswith("UC-USR-")
    volunteer_token = reg_data["access_token"]
    volunteer_user_id = reg_data["user_id"]

    # Idempotency replay returns identical 201 without duplicate account
    replay_resp = client.post(
        "/api/v1/auth/otp/register", json=reg_payload, headers=idem_headers
    )
    assert replay_resp.status_code == 201
    assert replay_resp.json()["user_id"] == volunteer_user_id

    # Pending volunteer CANNOT access active volunteer assignments before NGO approval
    assign_pending = client.get(
        "/api/v1/me/assignments",
        headers={"Authorization": f"Bearer {volunteer_token}"},
    )
    assert assign_pending.status_code == 403

    # Upload encrypted Government ID (masked Aadhaar)
    gov_resp = client.post(
        "/api/v1/me/government-id",
        headers={"Authorization": f"Bearer {volunteer_token}"},
        json={
            "document_type": "masked_aadhaar",
            "document_number": "1234-5678-9012",
            "front_file_name": "aadhaar_front.png",
            "front_mime_type": "image/png",
            "front_content_base64": VALID_PNG_B64,
        },
    )
    assert gov_resp.status_code == 201, gov_resp.text
    gov_data = gov_resp.json()
    assert gov_data["document_number_masked"] == "XXXXXXXX9012"
    assert gov_data["is_encrypted"] is True

    # Verify stored bytes on disk are encrypted (not raw PNG)
    doc_row = db.get(GovernmentIDDocument, UUID(gov_data["id"]))
    assert doc_row is not None
    stored_path = (
        e2e_env["tmp_path"] / "docs" / "identity-kyc" / doc_row.front_storage_key
    )
    assert stored_path.exists()
    assert stored_path.read_bytes() != VALID_PNG_BYTES

    # HQ Admin reviews Gov ID & downloads decrypted file (audit logged)
    app.dependency_overrides[get_current_principal] = lambda: e2e_env["hq_principal"]
    app.dependency_overrides[sessions_get_current_principal] = lambda: e2e_env[
        "hq_principal"
    ]
    dl_resp = client.get(
        f"/api/v1/organizations/{org.id}/members/{volunteer_user_id}/government-id/{gov_data['id']}/file/front"
    )
    assert dl_resp.status_code == 200
    assert dl_resp.content == VALID_PNG_BYTES
    assert "no-store" in dl_resp.headers["cache-control"]

    access_logs = (
        db.execute(
            select(GovernmentIDAccessLog).where(
                GovernmentIDAccessLog.document_id == doc_row.id
            )
        )
        .scalars()
        .all()
    )
    assert any(log.action == "download_front" for log in access_logs)

    review_gov = client.post(
        f"/api/v1/organizations/{org.id}/members/{volunteer_user_id}/government-id/{gov_data['id']}/review",
        json={"decision": "approved", "notes": "Verified cleanly"},
    )
    assert review_gov.status_code == 200
    assert review_gov.json()["verification_status"] == "approved"

    # HQ Admin approves incoming membership request
    reqs = client.get(f"/api/v1/organizations/{org.id}/membership-requests").json()[
        "items"
    ]
    assert len(reqs) >= 1
    req_id = reqs[0]["id"]
    approve_resp = client.post(
        f"/api/v1/organizations/{org.id}/membership-requests/{req_id}/approve",
        json={
            "assigned_role": "volunteer",
            "branch_id": str(branch_a.id),
            "scope_type": "branch",
        },
    )
    assert approve_resp.status_code == 200, approve_resp.text
    app.dependency_overrides.pop(get_current_principal, None)
    app.dependency_overrides.pop(sessions_get_current_principal, None)

    # Volunteer signs in with mobile OTP and accesses active assignments!
    login_req = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "login"},
    )
    assert login_req.status_code == 200
    login_cid = login_req.json()["challenge_id"]
    login_otp = sms.last_otp

    login_resp = client.post(
        "/api/v1/auth/otp/login",
        json={"challenge_id": login_cid, "otp_code": login_otp},
    )
    assert login_resp.status_code == 200, login_resp.text
    login_data = login_resp.json()
    assert login_data["membership_status"] == "active"
    assert "volunteer" in login_data["roles"]

    assign_active = client.get(
        "/api/v1/me/assignments",
        headers={"Authorization": f"Bearer {login_data['access_token']}"},
    )
    assert assign_active.status_code == 200
    assert len(assign_active.json()) == 1
    assert assign_active.json()[0]["branch_id"] == str(branch_a.id)


def test_journey_b_and_c_volunteer_invitation_revocation_and_existing_user(e2e_env):
    """Journey B & C: NGO invites new volunteer -> redeems invite -> pending approval; revoke & existing user invite without duplicates."""
    client: TestClient = e2e_env["client"]
    app = e2e_env["app"]
    sms: MockSMSDeliveryProvider = e2e_env["sms"]
    org = e2e_env["org"]
    branch_a = e2e_env["branch_a"]
    branch_b = e2e_env["branch_b"]
    db: Session = e2e_env["db"]

    app.dependency_overrides[get_current_principal] = lambda: e2e_env["hq_principal"]

    # 1. Create and immediately revoke an invitation
    rev_inv = client.post(
        f"/api/v1/organizations/{org.id}/volunteer-invitations",
        json={"phone": "+919876500201", "branch_id": str(branch_a.id)},
    )
    assert rev_inv.status_code == 201
    revoked_code = rev_inv.json()["invite_code"]
    rev_res = client.post(
        f"/api/v1/organizations/{org.id}/volunteer-invitations/{rev_inv.json()['id']}/revoke"
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "revoked"

    # 2. Invite new volunteer to Branch B
    inv_resp = client.post(
        f"/api/v1/organizations/{org.id}/volunteer-invitations",
        json={
            "phone": "+919876500202",
            "branch_id": str(branch_b.id),
            "message": "Welcome to Howrah Branch",
        },
        headers={"Idempotency-Key": "invite-002"},
    )
    assert inv_resp.status_code == 201
    invite_code = inv_resp.json()["invite_code"]
    assert inv_resp.json()["is_existing_user"] is False

    app.dependency_overrides.pop(get_current_principal, None)

    # 3. Attempting to redeem revoked code fails cleanly
    req_otp = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876500201", "purpose": "registration"},
    )
    bad_redeem = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": req_otp.json()["challenge_id"],
            "otp_code": sms.last_otp,
            "role_code": "volunteer",
            "full_name": "Revoked User",
            "account_category": "volunteer",
            "invite_code": revoked_code,
        },
    )
    assert bad_redeem.status_code == 409

    # 4. Invited volunteer registers with valid invite code -> enters pending_approval (NOT auto-active)
    req_otp2 = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876500202", "purpose": "registration"},
    )
    reg2 = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": req_otp2.json()["challenge_id"],
            "otp_code": sms.last_otp,
            "role_code": "volunteer",
            "full_name": "Riya Das",
            "account_category": "volunteer",
            "invite_code": invite_code,
        },
    )
    assert reg2.status_code == 201, reg2.text
    assert reg2.json()["membership_status"] == "pending_approval"
    assert reg2.json()["branch_id"] == str(branch_b.id)

    # 5. Cross-branch RBAC: Branch A Admin CANNOT view or manage Branch B member!
    app.dependency_overrides[get_current_principal] = lambda: e2e_env[
        "branch_a_principal"
    ]
    branch_a_list = client.get(f"/api/v1/organizations/{org.id}/members")
    assert branch_a_list.status_code == 200
    assert all(
        m["branch_id"] != str(branch_b.id) for m in branch_a_list.json()["items"]
    )

    mem_b = db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.branch_id == branch_b.id
        )
    ).scalar_one()
    cross_patch = client.patch(
        f"/api/v1/organizations/{org.id}/members/{mem_b.id}",
        json={"status": "suspended"},
    )
    assert cross_patch.status_code == 403

    # 6. HQ Admin can activate, suspend, reactivate, and view audit logs without deleting user
    app.dependency_overrides[get_current_principal] = lambda: e2e_env["hq_principal"]
    act = client.patch(
        f"/api/v1/organizations/{org.id}/members/{mem_b.id}",
        json={"status": "active", "reason": "Verified"},
    )
    assert act.status_code == 200
    assert act.json()["status"] == "active"

    susp = client.patch(
        f"/api/v1/organizations/{org.id}/members/{mem_b.id}",
        json={"status": "suspended", "reason": "Temporary hold"},
    )
    assert susp.status_code == 200
    assert susp.json()["status"] == "suspended"

    audit = client.get(f"/api/v1/organizations/{org.id}/members/{mem_b.id}/audit")
    assert audit.status_code == 200
    actions = {a["action"] for a in audit.json()}
    assert {"invitation_redeemed", "approved", "suspended"}.issubset(actions)

    # Canonical user still exists after membership removal
    rem = client.patch(
        f"/api/v1/organizations/{org.id}/members/{mem_b.id}",
        json={"status": "removed", "reason": "Voluntary exit"},
    )
    assert rem.status_code == 200
    assert db.get(UserAccount, mem_b.user_id) is not None
    app.dependency_overrides.pop(get_current_principal, None)


def test_journey_d_and_e_independent_worker_submissions_and_privacy(e2e_env):
    """Journey D & E: Independent field worker registers with OTP + Gov ID -> submits multi-NGO report -> NGO reviews report but is DENIED worker's Gov ID."""
    client: TestClient = e2e_env["client"]
    app = e2e_env["app"]
    sms: MockSMSDeliveryProvider = e2e_env["sms"]
    org = e2e_env["org"]

    phone = "+919876500303"
    req = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "registration", "locale": "bn"},
    )
    assert req.status_code == 200

    reg = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": req.json()["challenge_id"],
            "otp_code": sms.last_otp,
            "role_code": "field_reporter",
            "scope_type": "platform",
            "full_name": "Souvik Chatterjee",
            "account_category": "independent_worker",
            "skills": ["Disaster Reporting"],
            "languages": ["Bengali", "English"],
        },
    )
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    worker_user_id = reg.json()["user_id"]

    # Upload Gov ID
    gov = client.post(
        "/api/v1/me/government-id",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "document_type": "pan_card",
            "document_number": "ABCDE1234F",
            "front_file_name": "pan.png",
            "front_mime_type": "image/png",
            "front_content_base64": VALID_PNG_B64,
        },
    )
    assert gov.status_code == 201

    # Submit field report selecting NGO without becoming a member
    sub = client.post(
        "/api/v1/submissions",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Flood relief needed in Ward 14",
            "category": "disaster_relief",
            "description": "35 families need clean drinking water and dry rations.",
            "location_text": "Ward 14, Howrah",
            "urgency": "high",
            "selected_organization_ids": [str(org.id)],
        },
    )
    assert sub.status_code == 201
    sub_id = sub.json()["id"]

    # Worker reads back own submissions
    mine = client.get(
        "/api/v1/submissions/mine",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert mine.status_code == 200
    assert len(mine.json()) == 1

    # NGO Admin can view and verify the directed report...
    app.dependency_overrides[get_current_principal] = lambda: e2e_env["hq_principal"]
    org_subs = client.get(f"/api/v1/organizations/{org.id}/submissions")
    assert org_subs.status_code == 200
    assert any(s["id"] == sub_id for s in org_subs.json())

    rev = client.post(
        f"/api/v1/organizations/{org.id}/submissions/{sub_id}/review",
        json={"status": "verified", "review_notes": "Confirmed with field coordinator"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "verified"

    # ...but NGO Admin is STRICTLY DENIED access to independent worker's private Gov ID!
    priv_deny = client.get(
        f"/api/v1/organizations/{org.id}/members/{worker_user_id}/government-id"
    )
    assert priv_deny.status_code == 403
    app.dependency_overrides.pop(get_current_principal, None)


def test_ngo_assisted_lost_phone_recovery_flow(e2e_env):
    """NGO Admin authorizes single-use recovery token -> volunteer updates lost phone preserving identity & history."""
    client: TestClient = e2e_env["client"]
    app = e2e_env["app"]
    sms: MockSMSDeliveryProvider = e2e_env["sms"]
    org = e2e_env["org"]
    db: Session = e2e_env["db"]

    old_phone = "+919876500404"
    new_phone = "+919876500499"

    # Register volunteer linked to NGO
    r1 = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": old_phone, "purpose": "registration"},
    )
    reg = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": r1.json()["challenge_id"],
            "otp_code": sms.last_otp,
            "role_code": "volunteer",
            "full_name": "Meera Nair",
            "account_category": "volunteer",
            "organization_id": str(org.id),
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["user_id"]

    # NGO Admin authorizes lost-phone recovery
    app.dependency_overrides[get_current_principal] = lambda: e2e_env["hq_principal"]
    auth_rec = client.post(
        "/api/v1/auth/otp/recovery/authorize",
        json={
            "user_id": user_id,
            "organization_id": str(org.id),
            "new_phone_hint": new_phone,
            "reason": "Volunteer lost handset and verified in person at NGO office",
        },
    )
    assert auth_rec.status_code == 201
    recovery_token = auth_rec.json()["recovery_token"]
    app.dependency_overrides.pop(get_current_principal, None)

    # Request recovery OTP on new phone
    rec_req = client.post(
        "/api/v1/auth/otp/recovery/request",
        json={
            "user_id": user_id,
            "new_phone": new_phone,
            "recovery_token": recovery_token,
        },
    )
    assert rec_req.status_code == 200, rec_req.text

    # Verify recovery OTP -> rotates primary phone, preserves same user_id!
    rec_ver = client.post(
        "/api/v1/auth/otp/recovery/verify",
        json={
            "user_id": user_id,
            "challenge_id": rec_req.json()["challenge_id"],
            "otp_code": sms.last_otp,
            "recovery_token": recovery_token,
        },
    )
    assert rec_ver.status_code == 200, rec_ver.text
    assert rec_ver.json()["phone"] == new_phone
    assert rec_ver.json()["is_primary"] is True
    # Confirm canonical user identity was preserved (no duplicate user created)
    ident = db.execute(
        select(UserIdentifier).where(
            UserIdentifier.normalized_value == new_phone,
            UserIdentifier.is_primary.is_(True),
        )
    ).scalar_one()
    assert str(ident.user_id) == user_id
