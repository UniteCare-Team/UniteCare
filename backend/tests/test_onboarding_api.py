"""API integration tests for NGO Onboarding and Verification endpoints (WP6-B)."""

import base64
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthenticatedPrincipal,
    AuthMethod,
    IdentifierType,
    RoleCode,
    RoleGrantDTO,
    ScopeContext,
    ScopeType,
)
from app.main import create_app
from app.onboarding.dependencies import (
    require_authenticated_applicant,
    require_platform_admin,
)


@pytest.fixture
def sqlite_engine() -> Engine:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def db_session(sqlite_engine: Engine):
    factory = sessionmaker(bind=sqlite_engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def applicant_principal():
    user_id = uuid4()
    return AuthenticatedPrincipal(
        user_id=user_id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=(
            RoleGrantDTO(
                grant_id=uuid4(),
                role_code=RoleCode.NGO_OWNER,
                scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=uuid4()),
                granted_at=datetime.now(UTC),
            ),
        ),
        active_scope=None,
        authenticated_at=datetime.now(UTC),
    )


@pytest.fixture
def admin_principal():
    user_id = uuid4()
    return AuthenticatedPrincipal(
        user_id=user_id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier_id=uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=(
            RoleGrantDTO(
                grant_id=uuid4(),
                role_code=RoleCode.PLATFORM_ADMIN,
                scope=ScopeContext(scope_type=ScopeType.PLATFORM),
                granted_at=datetime.now(UTC),
            ),
        ),
        active_scope=ScopeContext(scope_type=ScopeType.PLATFORM),
        authenticated_at=datetime.now(UTC),
    )


@pytest.fixture
def api_client(sqlite_engine, db_session, applicant_principal, admin_principal):
    settings = Settings(environment="development")
    app = create_app(settings=settings)

    def _get_test_db():
        yield db_session

    app.dependency_overrides[get_db] = _get_test_db
    app.dependency_overrides[require_authenticated_applicant] = lambda: (
        applicant_principal
    )
    app.dependency_overrides[require_platform_admin] = lambda: admin_principal

    # Create dummy users in db matching principals to satisfy foreign keys
    from app.identity.models import UserAccount, UserIdentifier

    app_u = UserAccount(
        id=applicant_principal.user_id,
        status=AccountStatus.ACTIVE.value,
        status_changed_at=datetime.now(UTC),
    )
    admin_u = UserAccount(
        id=admin_principal.user_id,
        status=AccountStatus.ACTIVE.value,
        status_changed_at=datetime.now(UTC),
    )
    db_session.add_all([app_u, admin_u])
    db_session.flush()

    app_ident = UserIdentifier(
        user_id=app_u.id,
        identifier_type=IdentifierType.EMAIL.value,
        normalized_value="applicant@kolkata.org",
        is_verified=True,
        verified_at=datetime.now(UTC),
        is_primary=True,
    )
    admin_ident = UserIdentifier(
        user_id=admin_u.id,
        identifier_type=IdentifierType.EMAIL.value,
        normalized_value="admin@unitecare.gov.in",
        is_verified=True,
        verified_at=datetime.now(UTC),
        is_primary=True,
    )
    db_session.add_all([app_ident, admin_ident])
    db_session.commit()

    with TestClient(app) as client:
        yield client


# ==============================================================================
# Public Applicant Registration Endpoints
# ==============================================================================


def test_api_applicant_registration_and_verification(api_client: TestClient):
    """Test POST /api/v1/onboarding/register and /verify-email."""
    # 1. Register
    reg_resp = api_client.post(
        "/api/v1/onboarding/register",
        json={
            "email": "testapplicant@kolkatango.org",
            "password": "ValidPassword!123",
            "full_name": "Arun Roy",
            "phone": "+919830554433",
        },
    )
    assert reg_resp.status_code == status.HTTP_201_CREATED
    data = reg_resp.json()
    assert data["success"] is True
    assert "debug_raw_token" in data
    raw_token = data["debug_raw_token"]

    # 2. Verify email
    verif_resp = api_client.post(
        "/api/v1/onboarding/verify-email",
        json={"token": raw_token},
    )
    assert verif_resp.status_code == status.HTTP_200_OK
    verif_data = verif_resp.json()
    assert verif_data["success"] is True
    assert "user_id" in verif_data


def test_api_applicant_registration_validation_error(api_client: TestClient):
    """Invalid password length returns 422 or 400."""
    resp = api_client.post(
        "/api/v1/onboarding/register",
        json={
            "email": "bad@kolkata.org",
            "password": "short",
            "full_name": "Test User",
        },
    )
    assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


# ==============================================================================
# NGO Application Lifecycle via REST API
# ==============================================================================


def test_api_ngo_application_e2e_flow(api_client: TestClient):
    """Test full application journey via REST endpoints."""
    # 1. Create draft application
    create_resp = api_client.post(
        "/api/v1/onboarding/applications",
        json={
            "legal_name": "Bengal Healthcare Society",
            "display_name": "Bengal Health",
            "ngo_category": "society",
            "registration_number": "WB/2026/009988",
            "official_email": "info@bengalhealth.org",
            "official_phone": "+919830991122",
            "address_line1": "44 Chowringhee Road",
            "city": "Kolkata",
            "district": "Kolkata",
            "state": "West Bengal",
            "postal_code": "700071",
            "assistance_categories": ["healthcare", "nutrition"],
            "areas_of_operation": ["Kolkata", "South 24 Parganas"],
            "primary_representative_name": "Dr. Subir Sen",
            "primary_representative_designation": "President",
            "primary_representative_email": "subir@bengalhealth.org",
            "primary_representative_phone": "+919830991122",
        },
    )
    assert create_resp.status_code == status.HTTP_201_CREATED
    app_data = create_resp.json()
    app_id = app_data["id"]
    assert app_data["status"] == "draft"
    assert app_data["legal_name"] == "Bengal Healthcare Society"

    # 2. List applicant's own applications
    mine_resp = api_client.get("/api/v1/onboarding/applications/mine")
    assert mine_resp.status_code == status.HTTP_200_OK
    assert len(mine_resp.json()) >= 1

    # 3. Upload document (base64)
    dummy_pdf_bytes = b"%PDF-1.4 official society registration test document bytes"
    b64_content = base64.b64encode(dummy_pdf_bytes).decode("ascii")

    upload_resp = api_client.post(
        f"/api/v1/onboarding/applications/{app_id}/documents",
        json={
            "document_type": "registration_certificate",
            "file_name": "society_reg.pdf",
            "file_content_base64": b64_content,
            "mime_type": "application/pdf",
        },
    )
    assert upload_resp.status_code == status.HTTP_201_CREATED
    doc_data = upload_resp.json()
    doc_id = doc_data["id"]
    assert doc_data["document_type"] == "registration_certificate"

    # 4. Download document
    dl_resp = api_client.get(
        f"/api/v1/onboarding/applications/{app_id}/documents/{doc_id}/download"
    )
    assert dl_resp.status_code == status.HTTP_200_OK
    assert dl_resp.content == dummy_pdf_bytes

    # 5. Submit application
    submit_resp = api_client.post(
        f"/api/v1/onboarding/applications/{app_id}/submit",
        json={"submission_notes": "First submission ready for review."},
    )
    assert submit_resp.status_code == status.HTTP_200_OK
    rev_data = submit_resp.json()
    assert rev_data["revision_number"] == 1

    # 6. Admin listing applications
    admin_list_resp = api_client.get(
        "/api/v1/onboarding/admin/applications?status=submitted"
    )
    assert admin_list_resp.status_code == status.HTTP_200_OK
    list_data = admin_list_resp.json()
    assert list_data["total"] >= 1

    # 7. Admin retrieves review bundle
    bundle_resp = api_client.get(f"/api/v1/onboarding/admin/applications/{app_id}")
    assert bundle_resp.status_code == status.HTTP_200_OK
    bundle_data = bundle_resp.json()
    assert bundle_data["status"] == "submitted"
    assert len(bundle_data["documents"]) == 1

    # 8. Admin requests correction
    corr_resp = api_client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/request-correction",
        json={
            "general_comments": "Please update Chowringhee address proof.",
            "requested_changes": [
                {
                    "field_or_doc": "address_proof",
                    "instructions": "Attach utility bill or lease agreement for Kolkata HQ.",
                }
            ],
        },
    )
    assert corr_resp.status_code == status.HTTP_200_OK
    assert corr_resp.json()["status"] == "correction_requested"

    # 9. Applicant resubmits after correction
    resubmit_resp = api_client.post(
        f"/api/v1/onboarding/applications/{app_id}/resubmit",
        json={"submission_notes": "Addressed Kolkata address proof requirement."},
    )
    assert resubmit_resp.status_code == status.HTTP_200_OK
    assert resubmit_resp.json()["revision_number"] == 2

    # 10. Admin approves application
    approve_resp = api_client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/approve",
        json={
            "decision_reason": "Approved: All statutory documents and address verification complete.",
            "review_checklist": {"address_verified": True, "society_verified": True},
        },
    )
    assert approve_resp.status_code == status.HTTP_200_OK
    assert approve_resp.json()["status"] == "approved"
    assert approve_resp.json()["verification_status"] == "verified"


def test_api_application_withdraw(api_client: TestClient):
    """Applicant can withdraw a draft or in-progress application."""
    create_resp = api_client.post(
        "/api/v1/onboarding/applications",
        json={
            "legal_name": "Withdrawn NGO",
            "display_name": "Withdrawn",
            "registration_number": "WB/2026/000001",
            "official_email": "withdraw@kolkata.org",
            "official_phone": "+919830000000",
            "address_line1": "1 Strand Road",
            "city": "Kolkata",
            "district": "Kolkata",
            "state": "West Bengal",
            "postal_code": "700001",
            "primary_representative_name": "Test Rep",
            "primary_representative_designation": "Director",
            "primary_representative_email": "rep@kolkata.org",
            "primary_representative_phone": "+919830000000",
        },
    )
    assert create_resp.status_code == status.HTTP_201_CREATED
    app_id = create_resp.json()["id"]

    withdraw_resp = api_client.post(
        f"/api/v1/onboarding/applications/{app_id}/withdraw",
        json={"reason": "Voluntary withdrawal by applicant."},
    )
    assert withdraw_resp.status_code == status.HTTP_200_OK
    assert withdraw_resp.json()["status"] == "withdrawn"


def test_api_admin_rejection_flow(api_client: TestClient):
    """Platform Admin can reject an application with formal reason."""
    create_resp = api_client.post(
        "/api/v1/onboarding/applications",
        json={
            "legal_name": "Non Compliant Society",
            "display_name": "Non Compliant",
            "registration_number": "WB/2026/000002",
            "official_email": "nc@kolkata.org",
            "official_phone": "+919830000002",
            "address_line1": "2 Strand Road",
            "city": "Kolkata",
            "district": "Kolkata",
            "state": "West Bengal",
            "postal_code": "700001",
            "primary_representative_name": "Test Rep",
            "primary_representative_designation": "Director",
            "primary_representative_email": "rep2@kolkata.org",
            "primary_representative_phone": "+919830000002",
        },
    )
    app_id = create_resp.json()["id"]

    # Upload doc and submit
    dummy_pdf = base64.b64encode(b"%PDF-1.4 test").decode("ascii")
    api_client.post(
        f"/api/v1/onboarding/applications/{app_id}/documents",
        json={
            "document_type": "registration_certificate",
            "file_name": "doc.pdf",
            "file_content_base64": dummy_pdf,
        },
    )
    api_client.post(f"/api/v1/onboarding/applications/{app_id}/submit", json={})

    # Admin rejects
    reject_resp = api_client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/reject",
        json={
            "rejection_reason": "Registration certificate could not be verified against the official portal."
        },
    )
    assert reject_resp.status_code == status.HTTP_200_OK
    assert reject_resp.json()["status"] == "rejected"
    assert "rejection_reason" in reject_resp.json()
