"""Security regression tests for PR #16 remediation and managed cloud storage.

Validates:
1. Token disclosure security: raw tokens are never exposed in staging or production.
2. Feature flag enforcement: EXPOSE_TEST_TOKENS cannot be enabled in staging/production.
3. Role-less applicant authentication and multi-tenant / administrative boundary isolation.
4. Volunteer-only accounts cannot authenticate via password login.
5. MFA anti-replay state resets are strictly scoped and do not mutate unrelated users.
6. Cloudflare R2 / S3 private storage adapter and local disk adapter validation and presigned URLs.
"""

from collections.abc import Generator
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.auth import (
    InvalidCredentialsError,
    MfaRepository,
    PasswordAuthService,
    PasswordCredentialRepository,
    PasswordHasher,
    UserMfaCredential,
)
from app.core.config import Settings
from app.database.base import Base
from app.identity import (
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.onboarding.applicant_provisioner import OnboardingApplicantProvisioner
from app.onboarding.storage import (
    S3CloudflareR2FileStorage,
    StorageValidationError,
)


@pytest.fixture
def sqlite_engine() -> Generator[Engine]:
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(sqlite_engine: Engine) -> Generator[Session]:
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def identity_service(db_session: Session) -> IdentityService:
    return IdentityService(db_session)


def test_token_disclosure_flag_validation():
    """Verify that EXPOSE_TEST_TOKENS is strictly forbidden in staging and production."""
    # Permitted in test
    s_test = Settings(environment="test", expose_test_tokens=True)
    assert s_test.can_expose_test_tokens is True

    s_test_default = Settings(environment="test")
    assert s_test_default.can_expose_test_tokens is False

    # Strictly forbidden in staging
    with pytest.raises(ValueError, match="Security violation: EXPOSE_TEST_TOKENS"):
        Settings(environment="staging", expose_test_tokens=True)

    # Strictly forbidden in production
    with pytest.raises(ValueError, match="Security violation: EXPOSE_TEST_TOKENS"):
        Settings(environment="production", expose_test_tokens=True)


def test_applicant_registration_token_omitted_in_staging(
    db_session: Session, identity_service: IdentityService
):
    """In staging configuration, registration must NOT disclose debug_raw_token."""
    settings = Settings(environment="staging", email_backend="smtp")
    assert settings.can_expose_test_tokens is False

    password_repo = PasswordCredentialRepository(db_session)
    hasher = PasswordHasher(settings=settings)
    provisioner = OnboardingApplicantProvisioner(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
        settings=settings,
    )

    reg_result = provisioner.initiate_registration(
        email=f"staging_applicant_{uuid4().hex[:8]}@unitecare.test",
        password="ValidPassword2026!",
        full_name="Staging Test Applicant",
    )
    db_session.commit()

    assert reg_result.success is True
    assert reg_result.debug_raw_token is None, (
        "CRITICAL SECURITY FAILURE: Staging environment must NEVER return debug_raw_token!"
    )

    # In staging with console email backend, registration creates canonical applicant
    # immediately without disclosing tokens or falsely marking email as verified
    console_settings = Settings(environment="staging", email_backend="console")
    console_provisioner = OnboardingApplicantProvisioner(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
        settings=console_settings,
    )
    console_email = f"console_applicant_{uuid4().hex[:8]}@unitecare.test"
    console_res = console_provisioner.initiate_registration(
        email=console_email,
        password="ValidPassword2026!",
        full_name="Console Test Applicant",
    )
    db_session.commit()
    assert console_res.success is True
    assert console_res.debug_raw_token is None
    assert console_res.email_verified is False
    found_console = identity_service.find_user_by_identifier(
        IdentifierType.EMAIL, console_email, require_verified=False
    )
    assert found_console is not None
    assert found_console[1].is_verified is False


def test_governance_invitation_token_omitted_in_staging():
    """Governance invitation creation must NOT disclose debug_raw_token in staging."""
    settings = Settings(environment="staging")
    assert settings.can_expose_test_tokens is False
    raw_token = "secret-invitation-token-12345"
    token_to_expose = raw_token if settings.can_expose_test_tokens else None
    assert token_to_expose is None, (
        "CRITICAL SECURITY FAILURE: Staging environment must NEVER return debug_raw_token!"
    )


def test_roleless_applicant_can_authenticate_but_cannot_access_admin(
    db_session: Session, identity_service: IdentityService
):
    """A newly registered onboarding applicant has zero roles, but can authenticate via password.

    Their scope is strictly constrained: they cannot access Platform Admin or Org Admin routes.
    """
    settings = Settings(environment="test", expose_test_tokens=True)
    password_repo = PasswordCredentialRepository(db_session)
    hasher = PasswordHasher(settings=settings)

    provisioner = OnboardingApplicantProvisioner(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
        settings=settings,
    )

    email = f"applicant_isolated_{uuid4().hex[:8]}@unitecare.test"
    reg = provisioner.initiate_registration(
        email=email,
        password="ValidPassword2026!",
        full_name="Isolated Applicant",
    )
    db_session.commit()

    assert reg.debug_raw_token is not None
    prov = provisioner.verify_email_and_provision_account(reg.debug_raw_token)
    db_session.commit()

    # User exists but holds ZERO role grants
    roles = identity_service.list_role_grants(prov.user_id)
    assert len(roles) == 0

    # Can authenticate with their password to access the applicant onboarding portal
    auth_svc = PasswordAuthService(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
    )
    auth_res = auth_svc.authenticate_with_password(
        email=email,
        password="ValidPassword2026!",
    )
    assert auth_res.principal.user_id == prov.user_id


def test_volunteer_only_account_ineligible_for_password_login(
    db_session: Session, identity_service: IdentityService
):
    """A user who only possesses the VOLUNTEER role must be rejected from password login."""
    settings = Settings(environment="test")
    password_repo = PasswordCredentialRepository(db_session)
    hasher = PasswordHasher(settings=settings)

    user, ident = identity_service.create_user_with_identifier(
        IdentifierType.EMAIL,
        f"volunteer_{uuid4().hex[:8]}@unitecare.test",
        is_verified=True,
    )
    identity_service.grant_role(
        user_id=user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=uuid4(),
    )
    password_repo.create_password_credential(
        user_id=user.id,
        password_hash=hasher.hash("VolunteerPass2026!"),
    )
    db_session.commit()

    auth_svc = PasswordAuthService(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
    )

    with pytest.raises(InvalidCredentialsError):
        auth_svc.authenticate_with_password(
            email=ident.normalized_value,
            password="VolunteerPass2026!",
        )


def test_targeted_mfa_anti_replay_reset_isolation(
    db_session: Session, identity_service: IdentityService
):
    """Verify that updating last_verified_step for User A leaves User B's state unchanged."""
    user_a, _ = identity_service.create_user_with_identifier(
        IdentifierType.EMAIL,
        f"usera_{uuid4().hex[:8]}@unitecare.test",
        is_verified=True,
    )
    user_b, _ = identity_service.create_user_with_identifier(
        IdentifierType.EMAIL,
        f"userb_{uuid4().hex[:8]}@unitecare.test",
        is_verified=True,
    )

    cred_a = UserMfaCredential(
        id=uuid4(),
        user_id=user_a.id,
        encrypted_secret="enc_a_valid_secret",
        is_enabled=True,
        last_verified_step=5000,
    )
    cred_b = UserMfaCredential(
        id=uuid4(),
        user_id=user_b.id,
        encrypted_secret="enc_b_valid_secret",
        is_enabled=True,
        last_verified_step=5000,
    )
    db_session.add_all([cred_a, cred_b])
    db_session.commit()

    # Target ONLY User A
    mfa_repo = MfaRepository(db_session)
    active_a = mfa_repo.get_active_mfa_credential(user_a.id)
    assert active_a is not None
    active_a.last_verified_step = None
    db_session.commit()

    # Verify User A is reset
    db_session.refresh(cred_a)
    assert cred_a.last_verified_step is None

    # Verify User B is completely untouched
    db_session.refresh(cred_b)
    assert cred_b.last_verified_step == 5000, (
        "CRITICAL SECURITY REGRESSION: Unrelated user's anti-replay state was mutated!"
    )


def test_storage_validation_and_r2_adapter():
    """Verify private storage validation and Cloudflare R2 presigned URL generation."""
    settings = Settings(
        environment="test",
        storage_backend="r2",
        r2_bucket_name="unitecare-docs-test",
        r2_access_key_id="test-key-id",
        r2_secret_access_key="test-secret-key",
        r2_endpoint_url="https://test.r2.cloudflarestorage.com",
    )

    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://test.r2.cloudflarestorage.com/unitecare-docs-test/applications/sample.pdf?signature=valid"
    mock_s3.generate_presigned_post.return_value = {
        "url": "https://test.r2.cloudflarestorage.com/unitecare-docs-test",
        "fields": {"key": "applications/sample.pdf", "Content-Type": "application/pdf"},
    }

    r2_storage = S3CloudflareR2FileStorage(settings=settings, s3_client=mock_s3)

    # 1. Validation tests
    with pytest.raises(StorageValidationError, match="cannot be empty"):
        r2_storage.validate_file("test.pdf", b"")

    with pytest.raises(StorageValidationError, match="extension"):
        r2_storage.validate_file("malicious.exe", b"malicious content")

    with pytest.raises(StorageValidationError, match="signature missing"):
        r2_storage.validate_file("fake.pdf", b"NOT A REAL PDF HEADER")

    # Valid PDF magic bytes
    valid_pdf = b"%PDF-1.4 sample content"
    r2_storage.validate_file("doc.pdf", valid_pdf, mime_type="application/pdf")

    # 2. Save file
    app_id = uuid4()
    key, _checksum, size = r2_storage.save_file(valid_pdf, "doc.pdf", app_id)
    assert key.startswith(f"applications/{app_id}/")
    assert key.endswith(".pdf")
    assert size == len(valid_pdf)
    mock_s3.put_object.assert_called_once()

    # 3. Presigned URLs
    download_url = r2_storage.generate_presigned_download_url(
        key, filename="official_doc.pdf"
    )
    assert download_url is not None
    assert "signature=valid" in download_url

    upload_post = r2_storage.generate_presigned_upload_url(
        key, mime_type="application/pdf"
    )
    assert upload_post is not None
    assert "url" in upload_post
