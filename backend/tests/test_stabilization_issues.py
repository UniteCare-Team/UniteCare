"""End-to-end backend integration tests for NGO Portal & Platform Admin stabilization fixes.

Covers:
- Issue 1: Separate AAL2 Platform Admin document preview (inline) vs download (attachment) + unauthorized rejection
- Issue 2: Full NGO application correction-request lifecycle (validation, persistence, NGO view, edit, resubmit, admin review)
- Issue 4: Verified NGO dashboard routes for /achievements and /membership-requests
- Issue 5: Incoming membership requests tenant isolation & non-admin authorization
- Issue 6: Pending admin applicants excluded from active administrators directory until authorized approval
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import UserPasswordCredential
from app.auth.security import PasswordHasher
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.enums import OwnerStatus
from app.governance.models import OrganizationOwner
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
)
from app.identity.models import UserAccount
from app.main import create_app
from app.onboarding.dependencies import get_file_storage
from app.onboarding.enums import DocumentType
from app.onboarding.storage import LocalDiskFileStorage
from app.organizations.enums import (
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink

SAMPLE_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
SAMPLE_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite:///:memory:",
        csrf_secret_key="test-csrf-secret-key-at-least-32-bytes-long!!",
        csrf_trusted_origins=["https://testserver", "http://testserver"],
        storage_backend="local",
        document_storage_backend="local",
        document_storage_dir=str(tmp_path / "storage"),
        expose_test_tokens=True,
    )


@pytest.fixture
def db_session(test_settings: Settings, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.ngo_onboarding.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.governance.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.sessions.dependencies.get_settings", lambda: test_settings)
    monkeypatch.setattr(
        "app.onboarding.dependencies.get_settings", lambda: test_settings
    )

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client(db_session: Session, test_settings: Settings) -> TestClient:
    app = create_app()
    storage = LocalDiskFileStorage(settings=test_settings)

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_file_storage] = lambda: storage
    return TestClient(app, base_url="https://testserver")


def _issue_bearer(
    session: Session,
    test_settings: Settings,
    user: UserAccount,
    ident,
    *,
    active_scope: ScopeContext | None = None,
    assurance_level: AuthAssuranceLevel = AuthAssuranceLevel.AAL1,
    mfa_verified: bool = False,
) -> str:
    identity_service = IdentityService(session)
    principal = identity_service.build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        active_scope=active_scope,
        assurance_level=assurance_level,
        mfa_verified=mfa_verified,
    )
    session_service = SessionService(session=session, settings=test_settings)
    sink = MobileMemoryTokenSink()
    session_service.issue_session(
        principal,
        client_type=ClientType.ANDROID,
        transport_sink=sink,
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return token


def _create_platform_admin(
    session: Session, test_settings: Settings, *, aal2: bool = True
) -> tuple[UserAccount, str]:
    identity_service = IdentityService(session)
    user, ident = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"padmin-{uuid4().hex[:8]}@unitecare.org",
        status=AccountStatus.ACTIVE,
        full_name="Platform Admin Reviewer",
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
    identity_service.grant_role(
        user_id=user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
        scope_id=None,
    )
    session.commit()
    token = _issue_bearer(
        session,
        test_settings,
        user,
        ident,
        active_scope=ScopeContext(scope_type=ScopeType.PLATFORM),
        assurance_level=AuthAssuranceLevel.AAL2 if aal2 else AuthAssuranceLevel.AAL1,
        mfa_verified=aal2,
    )
    return user, token


def _create_user(
    session: Session,
    test_settings: Settings,
    *,
    email: str,
    full_name: str,
) -> tuple[UserAccount, object, str]:
    identity_service = IdentityService(session)
    hasher = PasswordHasher(settings=test_settings)
    user, ident = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        status=AccountStatus.ACTIVE,
        full_name=full_name,
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
    session.add(
        UserPasswordCredential(
            user_id=user.id,
            password_hash=hasher.hash("ValidPass#2026"),
        )
    )
    session.commit()
    token = _issue_bearer(session, test_settings, user, ident)
    return user, ident, token


def _seed_verified_ngo(
    session: Session,
    test_settings: Settings,
    *,
    name: str,
    slug: str,
    reg_no: str,
    owner_email: str,
) -> tuple[Organization, OrganizationBranch, UserAccount, str]:
    identity_service = IdentityService(session)
    owner_user, owner_ident, _ = _create_user(
        session, test_settings, email=owner_email, full_name=f"{name} Owner"
    )
    org = Organization(
        name=name,
        display_name=name,
        slug=slug,
        category=OrganizationCategory.HEALTHCARE.value,
        registration_number=reg_no,
        contact_email=f"contact@{slug}.org",
        contact_phone="+919876543210",
        address_line1="10 Park Street",
        city="Kolkata",
        state_province="West Bengal",
        postal_code="700016",
        country_code="IN",
        jurisdiction="West Bengal",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        verified_at=datetime.now(UTC),
    )
    session.add(org)
    session.flush()

    hq_branch = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} HQ",
        branch_code="HQ-01",
        is_headquarters=True,
        address_line1="10 Park Street",
        city="Kolkata",
        state_province="West Bengal",
        postal_code="700016",
        country_code="IN",
        operational_status="active",
    )
    session.add(hq_branch)
    session.flush()

    session.add(
        OrganizationOwner(
            organization_id=org.id,
            user_id=owner_user.id,
            is_primary_representative=True,
            status=OwnerStatus.ACTIVE.value,
        )
    )
    identity_service.grant_role(
        user_id=owner_user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    session.commit()

    owner_token = _issue_bearer(
        session,
        test_settings,
        owner_user,
        owner_ident,
        active_scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org.id),
    )
    return org, hq_branch, owner_user, owner_token


def _submit_sample_ngo_application(
    client: TestClient, applicant_token: str
) -> tuple[str, list[dict]]:
    headers = {"Authorization": f"Bearer {applicant_token}"}
    draft_res = client.post(
        "/api/v1/onboarding/applications",
        headers=headers,
        json={
            "legal_name": "Seva Relief Society",
            "display_name": "Seva Relief",
            "ngo_category": "society",
            "registration_number": f"WB-REG-{uuid4().hex[:6].upper()}",
            "registration_date": "2020-05-15",
            "official_email": "office@sevarelief.org",
            "official_phone": "+919830011223",
            "address_line1": "24 Salt Lake Sector V",
            "city": "Kolkata",
            "district": "North 24 Parganas",
            "state": "West Bengal",
            "postal_code": "700091",
            "country": "India",
            "mission_statement": "Disaster relief and healthcare outreach.",
            "assistance_categories": ["healthcare", "disaster_relief"],
            "areas_of_operation": ["Kolkata", "North 24 Parganas"],
            "primary_representative_name": "Subhashis Roy",
            "primary_representative_designation": "Secretary",
            "primary_representative_email": "subhashis@sevarelief.org",
            "primary_representative_phone": "+919830011224",
        },
    )
    assert draft_res.status_code == 201, draft_res.text
    app_id = draft_res.json()["id"]

    pdf_b64 = base64.b64encode(SAMPLE_PDF_BYTES).decode("ascii")
    png_b64 = base64.b64encode(SAMPLE_PNG_BYTES).decode("ascii")
    uploads = [
        (
            DocumentType.REGISTRATION_CERTIFICATE.value,
            "Registration Cert 2026.pdf",
            pdf_b64,
            "application/pdf",
        ),
        (DocumentType.PAN_CARD.value, "org_pan_scan.png", png_b64, "image/png"),
        (
            DocumentType.ADDRESS_PROOF.value,
            "address_proof.pdf",
            pdf_b64,
            "application/pdf",
        ),
        (
            DocumentType.BYLAWS_TRUST_DEED.value,
            "bylaws.pdf",
            pdf_b64,
            "application/pdf",
        ),
    ]
    docs = []
    for doc_type, file_name, b64, mime in uploads:
        up_res = client.post(
            f"/api/v1/onboarding/applications/{app_id}/documents",
            headers=headers,
            json={
                "document_type": doc_type,
                "file_name": file_name,
                "file_content_base64": b64,
                "mime_type": mime,
            },
        )
        assert up_res.status_code == 201, up_res.text
        docs.append(up_res.json())

    submit_res = client.post(
        f"/api/v1/onboarding/applications/{app_id}/submit",
        headers=headers,
        json={"submission_notes": "Initial statutory submission."},
    )
    assert submit_res.status_code == 200, submit_res.text
    return app_id, docs


# ==============================================================================
# ISSUE 1 — Separate Document Preview (Inline) and Download (Attachment) + Auth
# ==============================================================================


def test_issue1_admin_document_preview_and_download_are_separate_and_secured(
    client: TestClient, db_session: Session, test_settings: Settings
):
    _, _, applicant_token = _create_user(
        db_session,
        test_settings,
        email="founder.doc@sevarelief.org",
        full_name="Founder Doc",
    )
    _, aal2_admin_token = _create_platform_admin(db_session, test_settings, aal2=True)
    _, aal1_admin_token = _create_platform_admin(db_session, test_settings, aal2=False)

    app_id, docs = _submit_sample_ngo_application(client, applicant_token)
    pdf_doc = next(
        d
        for d in docs
        if d["document_type"] == DocumentType.REGISTRATION_CERTIFICATE.value
    )
    png_doc = next(d for d in docs if d["document_type"] == DocumentType.PAN_CARD.value)

    # 1. AAL2 Platform Admin preview returns inline disposition + original PDF bytes + nosniff
    preview_res = client.get(
        f"/api/v1/onboarding/admin/applications/{app_id}/documents/{pdf_doc['id']}/preview",
        headers={"Authorization": f"Bearer {aal2_admin_token}"},
    )
    assert preview_res.status_code == 200
    assert preview_res.content == SAMPLE_PDF_BYTES
    assert preview_res.headers["content-type"].startswith("application/pdf")
    assert preview_res.headers["content-disposition"].startswith("inline;")
    assert "Registration Cert 2026.pdf" in preview_res.headers["content-disposition"]
    assert preview_res.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in preview_res.headers["cache-control"]

    # Image preview works with inline disposition
    img_preview_res = client.get(
        f"/api/v1/onboarding/admin/applications/{app_id}/documents/{png_doc['id']}/preview",
        headers={"Authorization": f"Bearer {aal2_admin_token}"},
    )
    assert img_preview_res.status_code == 200
    assert img_preview_res.content == SAMPLE_PNG_BYTES
    assert img_preview_res.headers["content-type"].startswith("image/png")
    assert img_preview_res.headers["content-disposition"].startswith("inline;")

    # 2. Separate AAL2 Platform Admin download returns attachment disposition + exact original bytes
    download_res = client.get(
        f"/api/v1/onboarding/admin/applications/{app_id}/documents/{pdf_doc['id']}/download",
        headers={"Authorization": f"Bearer {aal2_admin_token}"},
    )
    assert download_res.status_code == 200
    assert download_res.content == SAMPLE_PDF_BYTES
    assert download_res.headers["content-disposition"].startswith("attachment;")
    assert "Registration Cert 2026.pdf" in download_res.headers["content-disposition"]
    assert download_res.headers["x-content-type-options"] == "nosniff"

    # 3. Security: Unauthenticated caller gets 401
    unauth_preview = client.get(
        f"/api/v1/onboarding/admin/applications/{app_id}/documents/{pdf_doc['id']}/preview"
    )
    assert unauth_preview.status_code == 401

    # 4. Security: Non-admin NGO applicant cannot access admin preview/download endpoints (403)
    applicant_admin_preview = client.get(
        f"/api/v1/onboarding/admin/applications/{app_id}/documents/{pdf_doc['id']}/preview",
        headers={"Authorization": f"Bearer {applicant_token}"},
    )
    assert applicant_admin_preview.status_code == 403

    # 5. Security: AAL1 Platform Admin without MFA cannot access preview or download (403)
    aal1_preview = client.get(
        f"/api/v1/onboarding/admin/applications/{app_id}/documents/{pdf_doc['id']}/preview",
        headers={"Authorization": f"Bearer {aal1_admin_token}"},
    )
    assert aal1_preview.status_code == 403


# ==============================================================================
# ISSUE 2 — Complete NGO Application Correction Request & Resubmission Cycle
# ==============================================================================


def test_issue2_complete_correction_request_and_resubmission_lifecycle(
    client: TestClient, db_session: Session, test_settings: Settings
):
    _, _, applicant_token = _create_user(
        db_session,
        test_settings,
        email="founder.corr@sevarelief.org",
        full_name="Correction Applicant",
    )
    _, admin_token = _create_platform_admin(db_session, test_settings, aal2=True)

    app_id, _ = _submit_sample_ngo_application(client, applicant_token)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    applicant_headers = {"Authorization": f"Bearer {applicant_token}"}

    # 1. Invalid correction payloads fail cleanly with 422 (whitespace instructions / short comment)
    invalid_blank_instr = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/request-correction",
        headers=admin_headers,
        json={
            "general_comments": "Please fix your compliance document.",
            "requested_changes": [
                {"field_or_doc": "postal_code", "instructions": "   "}
            ],
        },
    )
    assert invalid_blank_instr.status_code == 422

    invalid_short_comment = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/request-correction",
        headers=admin_headers,
        json={
            "general_comments": "Fix",
            "requested_changes": [
                {"field_or_doc": "postal_code", "instructions": "Use 6-digit PIN"}
            ],
        },
    )
    assert invalid_short_comment.status_code == 422

    # 2. Valid correction request transitions status & returns persisted correction_requests + reviews
    corr_res = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/request-correction",
        headers=admin_headers,
        json={
            "general_comments": "PIN code and mission statement need clarification.",
            "requested_changes": [
                {
                    "field_or_doc": "postal_code",
                    "instructions": "Confirm official 6-digit Kolkata PIN code.",
                },
                {
                    "field_or_doc": "mission_statement",
                    "instructions": "Specify primary beneficiary groups.",
                },
            ],
        },
    )
    assert corr_res.status_code == 200, corr_res.text
    corr_bundle = corr_res.json()
    assert corr_bundle["status"] == "correction_requested"
    assert len(corr_bundle["correction_requests"]) == 1
    assert corr_bundle["correction_requests"][0]["status"] == "pending"
    assert (
        corr_bundle["correction_requests"][0]["general_comments"]
        == "PIN code and mission statement need clarification."
    )
    assert len(corr_bundle["correction_requests"][0]["requested_changes"]) == 2
    assert any(r["decision"] == "request_correction" for r in corr_bundle["reviews"])

    # 3. Duplicate correction request while already in correction_requested fails cleanly with 400
    dup_corr = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/request-correction",
        headers=admin_headers,
        json={
            "general_comments": "Duplicate request should fail.",
            "requested_changes": [
                {"field_or_doc": "postal_code", "instructions": "Duplicate"}
            ],
        },
    )
    assert dup_corr.status_code == 400

    # 4. NGO applicant sees correction details on both application detail and dashboard endpoints
    app_detail = client.get(
        f"/api/v1/onboarding/applications/{app_id}", headers=applicant_headers
    )
    assert app_detail.status_code == 200
    detail_data = app_detail.json()
    assert detail_data["status"] == "correction_requested"
    assert len(detail_data["correction_requests"]) == 1
    assert detail_data["correction_requests"][0]["status"] == "pending"

    dash_res = client.get("/api/v1/onboarding/dashboard", headers=applicant_headers)
    assert dash_res.status_code == 200
    dash_data = dash_res.json()
    assert dash_data["display_status"] == "Action Required"
    assert dash_data["application"]["status"] == "correction_requested"
    assert len(dash_data["application"]["correction_requests"]) == 1

    # 5. NGO updates fields (including empty registration_date="" handled cleanly) and resubmits
    update_res = client.put(
        f"/api/v1/onboarding/applications/{app_id}",
        headers=applicant_headers,
        json={
            "postal_code": "700016",
            "mission_statement": "Emergency relief and rural healthcare for families in West Bengal.",
            "registration_date": "",
        },
    )
    assert update_res.status_code == 200, update_res.text
    assert update_res.json()["postal_code"] == "700016"

    resubmit_res = client.post(
        f"/api/v1/onboarding/applications/{app_id}/resubmit",
        headers=applicant_headers,
        json={"submission_notes": "Updated PIN code and clarified mission statement."},
    )
    assert resubmit_res.status_code == 200, resubmit_res.text
    assert resubmit_res.json()["revision_number"] == 2

    # 6. Platform Admin sees updated application (revision 2, resolved correction) and can approve
    admin_recheck = client.get(
        f"/api/v1/onboarding/admin/applications/{app_id}", headers=admin_headers
    )
    assert admin_recheck.status_code == 200
    recheck_data = admin_recheck.json()
    assert recheck_data["status"] == "submitted"
    assert recheck_data["current_revision_number"] == 2
    assert recheck_data["postal_code"] == "700016"
    assert recheck_data["correction_requests"][0]["status"] == "resolved"

    approve_res = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/approve",
        headers=admin_headers,
        json={"decision_reason": "All requested corrections verified and approved."},
    )
    assert approve_res.status_code == 200, approve_res.text
    assert approve_res.json()["status"] == "approved"
    assert approve_res.json()["verification_status"] == "verified"


# ==============================================================================
# ISSUES 4, 5 & 6 — Dashboard Routes, Membership Isolation & Admin Separation
# ==============================================================================


def test_issues4_5_6_dashboard_routes_membership_isolation_and_admin_applicant_separation(
    client: TestClient, db_session: Session, test_settings: Settings
):
    org_a, _hq_a, _, owner_a_token = _seed_verified_ngo(
        db_session,
        test_settings,
        name="Alpha Relief NGO",
        slug="alpha-relief-ngo",
        reg_no="WB-ALPHA-001",
        owner_email="owner@alpha.org",
    )
    _, _, _, owner_b_token = _seed_verified_ngo(
        db_session,
        test_settings,
        name="Beta Aid Trust",
        slug="beta-aid-trust",
        reg_no="WB-BETA-002",
        owner_email="owner@beta.org",
    )

    # Create an HQ Admin inside Org A (to verify HQ Admin cannot escalate another user to HQ Admin)
    hq_admin_user, hq_admin_ident, _ = _create_user(
        db_session,
        test_settings,
        email="hqadmin@alpha.org",
        full_name="Alpha HQ Admin",
    )
    IdentityService(db_session).grant_role(
        user_id=hq_admin_user.id,
        role_code=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a.id,
    )
    db_session.commit()
    hq_admin_token = _issue_bearer(
        db_session,
        test_settings,
        hq_admin_user,
        hq_admin_ident,
        active_scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org_a.id),
    )

    # Create a new applicant applying to become an HQ Administrator of existing Org A
    admin_applicant_user, _, applicant_token = _create_user(
        db_session,
        test_settings,
        email="aspiring.admin@alpha.org",
        full_name="Priya Chatterjee",
    )

    # Submit Path A membership request requesting ngo_hq_admin
    req_res = client.post(
        "/api/v1/onboarding/membership-requests",
        headers={"Authorization": f"Bearer {applicant_token}"},
        json={
            "organization_id": str(org_a.id),
            "applicant_full_name": "Priya Chatterjee",
            "applicant_email": "aspiring.admin@alpha.org",
            "requested_role": "ngo_hq_admin",
            "message": "Applying to join as HQ administrator.",
        },
    )
    assert req_res.status_code == 201, req_res.text
    req_id = req_res.json()["id"]

    # ISSUE 6: Pending admin applicant MUST NOT appear in active administrators directory before approval
    admins_before = client.get(
        f"/api/v1/organizations/{org_a.id}/administrators?status=active",
        headers={"Authorization": f"Bearer {owner_a_token}"},
    )
    assert admins_before.status_code == 200
    admin_ids_before = {a["user_id"] for a in admins_before.json()["administrators"]}
    assert str(admin_applicant_user.id) not in admin_ids_before

    # ISSUE 5: Pending admin request DOES appear in Org A's incoming membership requests
    pending_reqs = client.get(
        f"/api/v1/organizations/{org_a.id}/membership-requests?status=pending",
        headers={"Authorization": f"Bearer {owner_a_token}"},
    )
    assert pending_reqs.status_code == 200
    items = pending_reqs.json()["items"]
    assert any(
        r["id"] == req_id and r["requested_role"] == "ngo_hq_admin" for r in items
    )

    # ISSUE 5 SECURITY: Org B's owner cannot view Org A's incoming membership requests (403)
    cross_tenant = client.get(
        f"/api/v1/organizations/{org_a.id}/membership-requests",
        headers={"Authorization": f"Bearer {owner_b_token}"},
    )
    assert cross_tenant.status_code == 403

    # ISSUE 5 SECURITY: Applicant themselves (non-admin) cannot view Org A's incoming requests (403)
    non_admin = client.get(
        f"/api/v1/organizations/{org_a.id}/membership-requests",
        headers={"Authorization": f"Bearer {applicant_token}"},
    )
    assert non_admin.status_code == 403

    # ISSUE 4: Verified NGO dashboard routes membership_requests -> /membership-requests & includes /achievements
    dash_res = client.get(
        f"/api/v1/organizations/{org_a.id}/dashboard",
        headers={"Authorization": f"Bearer {owner_a_token}"},
    )
    assert dash_res.status_code == 200
    dash = dash_res.json()
    modules = {m["key"]: m for m in dash["operational_summary"]["permitted_modules"]}
    assert modules["membership_requests"]["route"] == "/membership-requests"
    assert modules["achievements"]["route"] == "/achievements"
    assert modules["administrators"]["route"] == "/administrators"
    pending_notif = next(n for n in dash["notifications"] if "membership" in n["id"])
    assert pending_notif["action_route"] == "/membership-requests"

    # ISSUE 6 GOVERNANCE: HQ Admin cannot approve ngo_hq_admin escalation (403 Forbidden)
    escalation_attempt = client.post(
        f"/api/v1/organizations/{org_a.id}/membership-requests/{req_id}/approve",
        headers={"Authorization": f"Bearer {hq_admin_token}"},
        json={"assigned_role": "ngo_hq_admin"},
    )
    assert escalation_attempt.status_code == 403

    # Authorized NGO Owner approves the request -> user now appears in active administrators
    owner_approve = client.post(
        f"/api/v1/organizations/{org_a.id}/membership-requests/{req_id}/approve",
        headers={"Authorization": f"Bearer {owner_a_token}"},
        json={
            "assigned_role": "ngo_hq_admin",
            "decision_reason": "Verified credentials and board approval.",
        },
    )
    assert owner_approve.status_code == 200, owner_approve.text
    assert owner_approve.json()["status"] == "approved"

    admins_after = client.get(
        f"/api/v1/organizations/{org_a.id}/administrators?status=active",
        headers={"Authorization": f"Bearer {owner_a_token}"},
    )
    assert admins_after.status_code == 200
    admin_ids_after = {a["user_id"] for a in admins_after.json()["administrators"]}
    assert str(admin_applicant_user.id) in admin_ids_after
