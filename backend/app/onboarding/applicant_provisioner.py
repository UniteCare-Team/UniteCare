"""Applicant Account Provisioning implementation extending WP5 authentication (WP6-B).

Provides secure self-service email registration and verification challenges without
creating competing user, identity, credential, or session subsystems.
"""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.contracts import SecurityAuditLogger
from app.auth.exceptions import (
    DuplicateCredentialError,
    TokenInvalidOrExpiredError,
)
from app.auth.rate_limit import RateLimiter
from app.auth.repository import PasswordCredentialRepository
from app.auth.security import PasswordHasher, hash_token, validate_password_policy
from app.core.config import Settings, get_settings
from app.identity import (
    AccountStatus,
    DuplicateIdentifierError,
    IdentifierType,
    IdentityService,
    InvalidIdentifierError,
    normalize_email,
)
from app.onboarding.contracts import (
    ApplicantProvisionResult,
    ApplicantRegistrationResult,
    OnboardingNotificationDispatcher,
)
from app.onboarding.models import ApplicantEmailVerificationChallenge


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class EmailDeliveryUnavailableError(RuntimeError):
    """Raised when an applicant initiates registration but no operational email delivery provider is configured."""


class OnboardingApplicantProvisioner:
    """Concrete implementation of ApplicantAccountProvisioner extending WP5."""

    def __init__(
        self,
        session: Session,
        identity_service: IdentityService,
        password_repo: PasswordCredentialRepository,
        password_hasher: PasswordHasher,
        *,
        notification_dispatcher: OnboardingNotificationDispatcher | None = None,
        rate_limiter: RateLimiter | None = None,
        audit_logger: SecurityAuditLogger | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._identity_service = identity_service
        self._password_repo = password_repo
        self._password_hasher = password_hasher
        self._notification_dispatcher = notification_dispatcher
        self._rate_limiter = rate_limiter
        self._audit_logger = audit_logger
        self._settings = settings or get_settings()

    def initiate_registration(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        phone: str | None = None,
        client_ip: str | None = None,
    ) -> ApplicantRegistrationResult:
        """Validate applicant credentials and issue an email verification challenge.

        Prevents email enumeration by returning a generic success response if the email
        already belongs to a verified user account.
        """
        # 1. Enforce rate limiting if configured
        if self._rate_limiter is not None:
            self._rate_limiter.check_limits(
                action="applicant_registration",
                client_ip=client_ip,
                target=email,
            )

        # 2. Validate email format
        try:
            normalized_email = normalize_email(email)
        except InvalidIdentifierError as exc:
            raise ValueError(f"Invalid email format: {exc}") from exc

        # 3. Validate password policy (Argon2id compliant)
        validate_password_policy(password)

        if not full_name or not full_name.strip():
            raise ValueError("Full name is required for registration.")

        # 4. Check for existing verified account to prevent duplicate accounts and enumeration
        existing = self._identity_service.find_user_by_identifier(
            IdentifierType.EMAIL,
            normalized_email,
            require_verified=True,
        )
        if existing is not None:
            # Generic success message to prevent enumeration in production
            self._password_hasher.verify_dummy("constant_time_dummy_delay")
            return ApplicantRegistrationResult(
                success=True,
                email=normalized_email,
                message="If this email is eligible for registration, verification instructions have been dispatched.",
            )

        # 5. In staging or production, require an authoritative live email delivery provider
        email_backend = (
            getattr(self._settings, "email_backend", "console").strip().lower()
        )
        is_live_email = email_backend in ("smtp", "resend", "ses", "sendgrid")

        if (
            self._settings.is_staging or self._settings.is_production
        ) and not is_live_email:
            raise EmailDeliveryUnavailableError(
                "Email delivery service is currently unavailable. Live applicant self-registration "
                "requires an active email delivery provider. For demonstrations, please use seeded administrative accounts."
            )

        # 6. Generate cryptographically secure token and protected digest
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)

        # Hash password securely upfront with Argon2id
        password_hash = self._password_hasher.hash(password)

        ttl_seconds = getattr(
            self._settings, "applicant_verification_ttl_seconds", 86400
        )  # 24 hours
        expires_at = _utcnow() + timedelta(seconds=ttl_seconds)

        challenge = ApplicantEmailVerificationChallenge(
            email=normalized_email,
            token_hash=token_hash,
            password_hash=password_hash,
            full_name=full_name.strip(),
            phone=phone.strip() if phone else None,
            expires_at=expires_at,
        )
        self._session.add(challenge)
        self._session.flush()

        # 7. Deliver verification email
        email_sent = True
        if self._notification_dispatcher is not None:
            email_sent = (
                self._notification_dispatcher.send_applicant_verification_email(
                    email=normalized_email,
                    full_name=full_name.strip(),
                    raw_token=raw_token,
                    expires_at=expires_at,
                )
            )
            if self._settings.is_production and not email_sent:
                raise RuntimeError(
                    "Notification dispatcher reported email delivery failure."
                )

        # 8. Log audit event
        if self._audit_logger is not None:
            self._audit_logger.log_auth_event(
                "applicant_registration_initiated",
                details={"email": normalized_email, "challenge_id": str(challenge.id)},
            )

        debug_token = raw_token if self._settings.can_expose_test_tokens else None

        return ApplicantRegistrationResult(
            success=True,
            email=normalized_email,
            message="Verification instructions have been dispatched to your email address.",
            challenge_id=challenge.id,
            debug_raw_token=debug_token,
        )

    def verify_email_and_provision_account(
        self,
        raw_token: str,
    ) -> ApplicantProvisionResult:
        """Validate token and atomically provision canonical UserAccount + verified email + password."""
        if not raw_token or not raw_token.strip():
            raise TokenInvalidOrExpiredError("Verification token cannot be empty.")

        token_hash = hash_token(raw_token.strip())

        # Retrieve challenge with row lock for update
        stmt = (
            select(ApplicantEmailVerificationChallenge)
            .where(ApplicantEmailVerificationChallenge.token_hash == token_hash)
            .with_for_update()
        )
        challenge = self._session.execute(stmt).scalar_one_or_none()

        if challenge is None:
            raise TokenInvalidOrExpiredError(
                "Verification token is invalid or does not exist."
            )

        if challenge.is_consumed:
            raise TokenInvalidOrExpiredError(
                "Verification token has already been consumed."
            )

        if challenge.is_expired:
            raise TokenInvalidOrExpiredError(
                "Verification token has expired. Please register again."
            )

        # Atomic provisioning in transaction
        # 1. Create canonical UserAccount and verified primary email identifier
        try:
            user, identifier = self._identity_service.create_user_with_identifier(
                identifier_type=IdentifierType.EMAIL,
                raw_identifier=challenge.email,
                status=AccountStatus.ACTIVE,
                is_verified=True,
                is_primary=True,
                verified_at=_utcnow(),
            )
        except DuplicateIdentifierError as exc:
            raise DuplicateCredentialError(
                f"Email {challenge.email} is already registered."
            ) from exc

        # 2. Add unverified phone identifier if provided during registration
        if challenge.phone:
            try:
                self._identity_service.register_identifier(
                    user_id=user.id,
                    identifier_type=IdentifierType.PHONE,
                    raw_value=challenge.phone,
                    is_verified=False,
                    make_primary=False,
                )
            except InvalidIdentifierError, DuplicateIdentifierError, ValueError:
                # If optional phone fails normalization or is already registered, do not break account creation
                if self._audit_logger is not None:
                    self._audit_logger.log_auth_event(
                        "applicant_optional_phone_skipped",
                        user_id=user.id,
                        details={"phone": challenge.phone},
                    )

        # 3. Initialize password credential using WP5 repository and precomputed Argon2id hash
        self._password_repo.create_password_credential(
            user_id=user.id,
            password_hash=challenge.password_hash,
        )

        # 5. Mark challenge consumed
        challenge.consumed_at = _utcnow()
        challenge.user_id = user.id

        # 6. Audit log
        if self._audit_logger is not None:
            self._audit_logger.log_auth_event(
                "applicant_account_provisioned",
                user_id=user.id,
                details={
                    "email": challenge.email,
                    "verified_identifier_id": str(identifier.id),
                    "challenge_id": str(challenge.id),
                },
            )

        return ApplicantProvisionResult(
            success=True,
            user_id=user.id,
            email=challenge.email,
            message="Your account has been successfully verified and provisioned.",
        )
