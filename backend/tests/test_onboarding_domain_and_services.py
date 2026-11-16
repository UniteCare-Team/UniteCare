"""Unit and domain integration tests for NGO Onboarding, Provisioning, and Verification (WP6-B)."""

from datetime import date
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.exceptions import PasswordPolicyViolationError, TokenInvalidOrExpiredError
from app.auth.repository import PasswordCredentialRepository
from app.auth.security import PasswordHasher
from app.core.config import Settings
from app.database.base import Base
from app.identity import (
    AccountStatus,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.onboarding.applicant_provisioner import OnboardingApplicantProvisioner
from app.onboarding.duplicate_detection import DuplicateDetectionEngine
from app.onboarding.enums import (
    ApplicationStatus,
    CorrectionStatus,
    DocumentType,
    NgoCategory,
    ReviewDecision,
    VerificationStatus,
)
from app.onboarding.models import (
    OrganizationApplication,
)
from app.onboarding.repository import OnboardingRepository
from app.onboarding.review_service import (
    ApplicationReviewService,
    ReviewAuthorizationError,
)
from app.onboarding.service import (
    NgoOnboardingService,
)
from app.onboarding.storage import LocalDiskFileStorage, StorageValidationError


@pytest.fixture
def sqlite_engine() -> Engine:
    """Create in-memory SQLite engine with foreign keys enabled."""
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
    """Provide transactional session."""
    factory = sessionmaker(bind=sqlite_engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def temp_storage():
    """Provide isolated temp directory for storage tests."""
    with TemporaryDirectory() as tmp_dir:
        yield LocalDiskFileStorage(base_directory=tmp_dir)


@pytest.fixture
def identity_service(db_session: Session) -> IdentityService:
    return IdentityService(db_session)


@pytest.fixture
def applicant_user(identity_service: IdentityService, db_session: Session):
    user, ident = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="applicant@kolkatango.org",
        status=AccountStatus.ACTIVE,
        is_verified=True,
        is_primary=True,
    )
    db_session.commit()
    return user, ident


@pytest.fixture
def admin_user(identity_service: IdentityService, db_session: Session):
    user, ident = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="admin@unitecare.gov.in",
        status=AccountStatus.ACTIVE,
        is_verified=True,
        is_primary=True,
    )
    identity_service.grant_role(
        user_id=user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )
    db_session.commit()
    return user, ident


class MockOrgCoreAdapter:
    """Mock OrganizationCore adapter recording calls."""

    def __init__(self):
        self.draft_orgs = {}
        self.activated_orgs = []

    def create_draft_organization(self, **kwargs) -> uuid4:
        org_id = uuid4()
        self.draft_orgs[org_id] = kwargs
        return org_id

    def activate_organization(self, organization_id, **kwargs) -> None:
        self.activated_orgs.append(organization_id)

    def get_organization(self, organization_id):
        return self.draft_orgs.get(organization_id)


# ==============================================================================
# 1. Applicant Provisioning Tests
# ==============================================================================


def test_applicant_registration_and_verification_flow(
    db_session: Session, identity_service: IdentityService
):
    """Test complete self-service applicant registration and email verification."""
    password_repo = PasswordCredentialRepository(db_session)
    settings = Settings(
        environment="development",
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )
    hasher = PasswordHasher(settings=settings)

    provisioner = OnboardingApplicantProvisioner(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
        settings=settings,
    )

    # 1. Initiate registration
    reg_result = provisioner.initiate_registration(
        email="newapplicant@kolkata-aid.org",
        password="SecurePassw0rd!2026",
        full_name="Debabrata Ghosh",
        phone="+919830112233",
    )
    db_session.commit()

    assert reg_result.success is True
    assert reg_result.debug_raw_token is not None
    raw_token = reg_result.debug_raw_token

    # 2. Verify and provision account
    prov_result = provisioner.verify_email_and_provision_account(raw_token)
    db_session.commit()

    assert prov_result.success is True
    assert prov_result.email == "newapplicant@kolkata-aid.org"
    assert prov_result.user_id is not None

    # 3. Verify canonical user and identifier in database
    user_record = identity_service.get_user(prov_result.user_id)
    assert user_record is not None
    assert user_record.status == AccountStatus.ACTIVE

    ident_record = identity_service.find_user_by_identifier(
        IdentifierType.EMAIL, "newapplicant@kolkata-aid.org", require_verified=True
    )
    assert ident_record is not None
    assert ident_record[1].is_verified is True

    # 4. Verify password credential can authenticate
    cred = password_repo.get_password_credential(prov_result.user_id)
    assert cred is not None
    assert hasher.verify(cred.password_hash, "SecurePassw0rd!2026") is True

    # 5. Token replay must fail
    with pytest.raises(TokenInvalidOrExpiredError):
        provisioner.verify_email_and_provision_account(raw_token)


def test_applicant_registration_password_policy_violation(
    db_session: Session, identity_service: IdentityService
):
    """Short or weak passwords must be rejected."""
    password_repo = PasswordCredentialRepository(db_session)
    settings = Settings(
        environment="development",
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )
    hasher = PasswordHasher(settings=settings)
    provisioner = OnboardingApplicantProvisioner(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
    )

    with pytest.raises(PasswordPolicyViolationError):
        provisioner.initiate_registration(
            email="weak@kolkata.org",
            password="short",
            full_name="Test User",
        )


def test_applicant_registration_prevents_email_enumeration(
    db_session: Session, identity_service: IdentityService, applicant_user
):
    """Attempting to register with an already verified email returns generic success without duplicate challenge."""
    _user, _ident = applicant_user
    password_repo = PasswordCredentialRepository(db_session)
    settings = Settings(
        environment="development",
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )
    hasher = PasswordHasher(settings=settings)
    provisioner = OnboardingApplicantProvisioner(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
    )

    res = provisioner.initiate_registration(
        email="applicant@kolkatango.org",  # already exists and verified
        password="ValidPassword!123",
        full_name="Duplicate Attempt",
    )
    assert res.success is True
    assert res.debug_raw_token is None  # no challenge generated


# ==============================================================================
# 2. File Storage Tests
# ==============================================================================


def test_file_storage_validation_and_saving(temp_storage: LocalDiskFileStorage):
    """Test private file storage saving, checksum, and validation."""
    app_id = uuid4()
    pdf_content = b"%PDF-1.4 test document content for verification"

    storage_path, checksum, size = temp_storage.save_file(
        file_content=pdf_content,
        filename="registration_cert.pdf",
        application_id=app_id,
    )

    assert storage_path.startswith(str(app_id))
    assert size == len(pdf_content)
    assert len(checksum) == 64

    # Read back
    read_bytes = temp_storage.read_file(storage_path)
    assert read_bytes == pdf_content

    # Path traversal protection
    with pytest.raises(StorageValidationError):
        temp_storage.read_file("../../../etc/passwd")

    # Invalid extension rejection
    with pytest.raises(StorageValidationError):
        temp_storage.save_file(
            file_content=b"malicious script",
            filename="hack.exe",
            application_id=app_id,
        )


# ==============================================================================
# 3. Application Lifecycle, Revisions, and Review Workspace Tests
# ==============================================================================


def test_ngo_application_full_lifecycle(
    db_session: Session, applicant_user, admin_user, temp_storage
):
    """Test full application flow: draft -> upload -> submit -> review correction -> resubmit -> approve."""
    applicant, _ = applicant_user
    admin, _ = admin_user

    repo = OnboardingRepository(db_session)
    dup_engine = DuplicateDetectionEngine(db_session)
    mock_org_core = MockOrgCoreAdapter()

    onboarding_service = NgoOnboardingService(
        repository=repo,
        storage_service=temp_storage,
        duplicate_engine=dup_engine,
        organization_core_adapter=mock_org_core,
    )

    review_service = ApplicationReviewService(
        repository=repo,
        organization_core_adapter=mock_org_core,
    )

    # 1. Create draft application
    app = onboarding_service.create_draft_application(
        applicant_user_id=applicant.id,
        legal_name="Kolkata Relief Foundation",
        display_name="Kolkata Relief",
        ngo_category=NgoCategory.SOCIETY.value,
        registration_number="WB/2026/001928",
        registration_date=date(2020, 1, 15),
        official_email="contact@kolkatarelief.org",
        official_phone="+919830123456",
        address_line1="12/A Park Street",
        city="Kolkata",
        district="Kolkata",
        state="West Bengal",
        postal_code="700016",
        assistance_categories=["disaster_relief", "healthcare"],
        areas_of_operation=["Kolkata", "Howrah"],
        primary_representative_name="Debabrata Ghosh",
        primary_representative_designation="Secretary",
        primary_representative_email="debabrata@kolkatarelief.org",
        primary_representative_phone="+919830123456",
    )
    db_session.commit()

    assert app.status == ApplicationStatus.DRAFT.value
    assert app.verification_status == VerificationStatus.NOT_SUBMITTED.value
    assert app.current_revision_number == 1
    assert app.organization_id is not None
    assert app.organization_id in mock_org_core.draft_orgs

    # 2. Upload compliance document
    doc_content = b"%PDF-1.4 official society registration certificate bytes"
    doc = onboarding_service.upload_document(
        application_id=app.id,
        applicant_user_id=applicant.id,
        document_type=DocumentType.REGISTRATION_CERTIFICATE.value,
        filename="wb_reg_cert.pdf",
        file_content=doc_content,
        mime_type="application/pdf",
    )
    db_session.commit()

    assert doc.application_id == app.id
    assert doc.file_name == "wb_reg_cert.pdf"

    # 3. Submit application
    rev1 = onboarding_service.submit_application(
        application_id=app.id,
        applicant_user_id=applicant.id,
        submission_notes="Initial onboarding application submission.",
    )
    db_session.commit()

    assert rev1.revision_number == 1
    assert rev1.snapshot_data["legal_name"] == "Kolkata Relief Foundation"
    assert len(rev1.snapshot_data["documents"]) == 1

    app_refreshed = repo.get_application_by_id(app.id)
    assert app_refreshed.status == ApplicationStatus.SUBMITTED.value
    assert app_refreshed.verification_status == VerificationStatus.PENDING.value

    # 4. Platform Admin review workspace: Request Correction
    review_service.request_correction(
        application_id=app.id,
        reviewer_user_id=admin.id,
        general_comments="Please update registered postal code and provide PAN card.",
        requested_changes=[
            {
                "field_or_doc": "postal_code",
                "instructions": "Postal code must be 700016 matching Park Street locality.",
            },
            {"field_or_doc": "pan_card", "instructions": "Upload NGO entity PAN card."},
        ],
    )
    db_session.commit()

    app_after_corr = repo.get_application_by_id(app.id)
    assert app_after_corr.status == ApplicationStatus.CORRECTION_REQUESTED.value
    corr_requests = repo.get_correction_requests(app.id)
    assert len(corr_requests) == 1
    assert corr_requests[0].status == CorrectionStatus.PENDING.value

    # 5. Applicant makes corrections and uploads second document
    onboarding_service.update_draft_application(
        application_id=app.id,
        applicant_user_id=applicant.id,
        updates={"postal_code": "700016"},
    )
    pan_content = b"%PDF-1.4 pan card official copy"
    onboarding_service.upload_document(
        application_id=app.id,
        applicant_user_id=applicant.id,
        document_type=DocumentType.PAN_CARD.value,
        filename="ngo_pan.pdf",
        file_content=pan_content,
        mime_type="application/pdf",
    )
    db_session.commit()

    # 6. Resubmit application -> Revision 2
    rev2 = onboarding_service.resubmit_application(
        application_id=app.id,
        applicant_user_id=applicant.id,
        submission_notes="Addressed postal code and uploaded PAN card.",
    )
    db_session.commit()

    assert rev2.revision_number == 2
    assert len(rev2.snapshot_data["documents"]) == 2

    app_resubmitted = repo.get_application_by_id(app.id)
    assert app_resubmitted.status == ApplicationStatus.SUBMITTED.value
    assert app_resubmitted.current_revision_number == 2
    corr_after_resubmit = repo.get_correction_requests(app.id)
    assert corr_after_resubmit[0].status == CorrectionStatus.RESOLVED.value

    # 7. Self-verification prevention check: Applicant CANNOT approve own application
    with pytest.raises(ReviewAuthorizationError):
        review_service.approve_application(
            application_id=app.id,
            reviewer_user_id=applicant.id,  # Conflict of interest
            decision_reason="Self-approving my own NGO.",
        )

    # 8. Platform Admin approves application
    approved_app = review_service.approve_application(
        application_id=app.id,
        reviewer_user_id=admin.id,
        decision_reason="All statutory documents and registration verified against West Bengal societies portal.",
        review_checklist={"society_act_verified": True, "pan_verified": True},
    )
    db_session.commit()

    assert approved_app.status == ApplicationStatus.APPROVED.value
    assert approved_app.verification_status == VerificationStatus.VERIFIED.value
    assert app.organization_id in mock_org_core.activated_orgs

    # 9. Verify history preservation: 2 revisions and 2 review decisions exist
    revisions = repo.get_revisions(app.id)
    assert len(revisions) == 2
    reviews = repo.get_reviews(app.id)
    assert len(reviews) == 2
    assert reviews[0].decision == ReviewDecision.APPROVE.value
    assert reviews[1].decision == ReviewDecision.REQUEST_CORRECTION.value


def test_duplicate_detection_engine(db_session: Session, applicant_user, temp_storage):
    """Test deterministic duplicate detection flags matching reg number, legal name, or email."""
    applicant, _ = applicant_user
    repo = OnboardingRepository(db_session)
    dup_engine = DuplicateDetectionEngine(db_session)

    # First app
    app1 = OrganizationApplication(
        applicant_user_id=applicant.id,
        legal_name="Bengal Welfare Trust",
        display_name="Bengal Welfare",
        registration_number="REG-WB-998811",
        official_email="info@bengalwelfare.org",
        official_phone="+919830999888",
        address_line1="10 College Street",
        city="Kolkata",
        district="Kolkata",
        state="West Bengal",
        postal_code="700073",
        status=ApplicationStatus.SUBMITTED.value,
        primary_representative_name="Sunil Das",
        primary_representative_designation="Trustee",
        primary_representative_email="sunil@bengalwelfare.org",
        primary_representative_phone="+919830999888",
    )
    repo.create_application(app1)
    db_session.commit()

    # Second app with identical registration number
    app2 = OrganizationApplication(
        applicant_user_id=applicant.id,
        legal_name="Bengal Welfare Samiti",
        display_name="Bengal Welfare",
        registration_number="reg wb 998811",  # formatting variation
        official_email="contact@bengalwelfare.org",
        official_phone="+919830999888",
        address_line1="12 College Street",
        city="Kolkata",
        district="Kolkata",
        state="West Bengal",
        postal_code="700073",
        status=ApplicationStatus.DRAFT.value,
        primary_representative_name="Sunil Das",
        primary_representative_designation="Trustee",
        primary_representative_email="sunil@bengalwelfare.org",
        primary_representative_phone="+919830999888",
    )
    repo.create_application(app2)
    db_session.commit()

    candidates = dup_engine.scan_for_duplicates(app2)
    assert len(candidates) >= 1
    assert candidates[0].matched_application_id == app1.id
    assert candidates[0].confidence_score >= 0.95
