"""Applicant Account Provisioning implementation extending WP5 authentication (WP6-B).

Provides secure self-service email registration and verification challenges without
creating competing user, identity, credential, or session subsystems.
"""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.auth.contracts import SecurityAuditLogger
from app.auth.exceptions import (
    DuplicateCredentialError,
    TokenInvalidOrExpiredError,
)
from app.auth.models import PasswordResetToken
from app.auth.rate_limit import RateLimiter
from app.auth.repository import PasswordCredentialRepository
from app.auth.security import PasswordHasher, hash_token, validate_password_policy
from app.core.config import Settings, get_settings
from app.governance.enums import InvitationStatus
from app.governance.models import OrganizationAdminInvitation
from app.identity import (
    AccountStatus,
    DuplicateIdentifierError,
    IdentifierType,
    IdentityService,
    InvalidIdentifierError,
    normalize_email,
)
from app.identity.models import UserAccount, UserIdentifier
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


class AdminVerificationDisabledError(PermissionError):
    """Raised when controlled Platform Admin applicant verification is disabled or attempted in production."""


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
        validate_password_policy(
            password,
            min_length=self._settings.auth_password_min_length,
            max_length=self._settings.auth_password_max_length,
        )

        if not full_name or not full_name.strip():
            raise ValueError("Full name is required for registration.")

        email_backend = (
            getattr(self._settings, "email_backend", "console").strip().lower()
        )
        is_live_email = email_backend in ("smtp", "resend", "ses", "sendgrid")
        use_admin_verification = (
            (
                self._settings.is_staging
                or self._settings.is_development
                or self._settings.is_test
            )
            and not is_live_email
            and not self._settings.can_expose_test_tokens
            and self._settings.can_use_admin_applicant_verification
        )

        # 4. Check for existing account to prevent duplicate accounts, credential overwrite,
        # and email enumeration. Only incomplete/partial unprivileged applicant records with
        # no password credential and no pending invitations are eligible for safe completion.
        existing = self._identity_service.find_user_by_identifier(
            IdentifierType.EMAIL,
            normalized_email,
            require_verified=False,
        )
        if existing is not None:
            existing_user, existing_identifier = existing
            if not self._can_safely_complete_partial_applicant_account(
                existing_user, existing_identifier
            ):
                # Generic success message to prevent enumeration in production
                self._password_hasher.verify_dummy("constant_time_dummy_delay")
                return ApplicantRegistrationResult(
                    success=True,
                    email=normalized_email,
                    message=(
                        "If this email is eligible for registration, it has been queued for "
                        "Platform Administrator verification."
                        if use_admin_verification
                        else "If this email is eligible for registration, verification instructions have been dispatched."
                    ),
                    verification_mode="admin_approval"
                    if use_admin_verification
                    else "email",
                )

        # 5. In staging or production, require either a live email delivery provider or
        # explicit non-production Platform Admin verification mode (strictly forbidden in production).
        if (
            (self._settings.is_staging or self._settings.is_production)
            and not is_live_email
            and not self._settings.can_use_admin_applicant_verification
        ):
            raise EmailDeliveryUnavailableError(
                "Email delivery service is currently unavailable. Applicant self-registration "
                "requires an active verification channel. Please try again later or contact your platform administrator."
            )

        # 6. Supersede any prior unconsumed pending challenges for this email to keep retries clean
        now = _utcnow()
        prior_challenges = (
            self._session.execute(
                select(ApplicantEmailVerificationChallenge)
                .where(ApplicantEmailVerificationChallenge.email == normalized_email)
                .where(ApplicantEmailVerificationChallenge.consumed_at.is_(None))
                .where(ApplicantEmailVerificationChallenge.expires_at > now)
            )
            .scalars()
            .all()
        )
        for prior in prior_challenges:
            prior.expires_at = now

        # 7. Generate cryptographically secure token and protected digest
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)

        # Hash password securely upfront with Argon2id
        password_hash = self._password_hasher.hash(password)

        ttl_seconds = getattr(
            self._settings, "applicant_verification_ttl_seconds", 86400
        )  # 24 hours
        expires_at = now + timedelta(seconds=ttl_seconds)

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

        # 8. Controlled staging/non-production Platform Admin verification mode
        # Never exposes tokens/OTPs in API responses, logs, or browser.
        if use_admin_verification and not is_live_email:
            if self._audit_logger is not None:
                self._audit_logger.log_auth_event(
                    "applicant_registration_pending_admin_verification",
                    details={
                        "email": normalized_email,
                        "challenge_id": str(challenge.id),
                    },
                )
            return ApplicantRegistrationResult(
                success=True,
                email=normalized_email,
                message=(
                    "Registration received. A Platform Administrator must verify your "
                    "applicant account before you can sign in."
                ),
                challenge_id=challenge.id,
                debug_raw_token=None,
                verification_mode="admin_approval",
            )

        # 9. Deliver verification email (live email backend or local dev/test console)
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

        # 10. Log audit event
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
            verification_mode="email",
        )

    def list_pending_verifications(self) -> list[ApplicantEmailVerificationChallenge]:
        """List unconsumed, unexpired applicant verifications for controlled admin review.

        Strictly blocked in production and whenever admin-assisted verification is disabled.
        """
        if not self._settings.can_use_admin_applicant_verification:
            raise AdminVerificationDisabledError(
                "Admin-assisted applicant verification is disabled in this environment."
            )

        now = _utcnow()
        stmt = (
            select(ApplicantEmailVerificationChallenge)
            .where(ApplicantEmailVerificationChallenge.consumed_at.is_(None))
            .where(ApplicantEmailVerificationChallenge.expires_at > now)
            .order_by(desc(ApplicantEmailVerificationChallenge.created_at))
        )
        return list(self._session.execute(stmt).scalars().all())

    def admin_verify_and_provision_account(
        self,
        challenge_id: UUID,
        *,
        reviewer_user_id: UUID,
    ) -> ApplicantProvisionResult:
        """Verify an applicant challenge via an authenticated Platform Admin in non-production.

        Strictly blocked in production and whenever admin-assisted verification is disabled.
        Does NOT grant any NGO role or activate any organization; only verifies the applicant account.
        """
        if not self._settings.can_use_admin_applicant_verification:
            raise AdminVerificationDisabledError(
                "Admin-assisted applicant verification is disabled in this environment."
            )

        stmt = (
            select(ApplicantEmailVerificationChallenge)
            .where(ApplicantEmailVerificationChallenge.id == challenge_id)
            .with_for_update()
        )
        challenge = self._session.execute(stmt).scalar_one_or_none()

        if challenge is None:
            raise TokenInvalidOrExpiredError(
                "Pending applicant verification record was not found."
            )

        if challenge.is_consumed:
            raise TokenInvalidOrExpiredError(
                "This applicant account has already been verified."
            )

        if challenge.is_expired:
            raise TokenInvalidOrExpiredError(
                "This registration request has expired. Please ask the applicant to register again."
            )

        return self._provision_from_challenge(
            challenge,
            verified_by_admin_id=reviewer_user_id,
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

        return self._provision_from_challenge(challenge)

    def _can_safely_complete_partial_applicant_account(
        self,
        user: UserAccount,
        identifier: UserIdentifier,
    ) -> bool:
        """Return True strictly when an existing email record is an incomplete unverified applicant account.

        Guarantees that applicant verification can never:
        - issue challenges or take over an already-verified email account,
        - overwrite an existing password credential,
        - reactivate a suspended/restricted/deactivated/banned account,
        - hijack an account holding any role grant or verified mobile OTP identity, or
        - hijack an invited NGO administrator with a pending invitation.
        """
        if identifier.is_verified:
            return False

        if user.account_status != AccountStatus.ACTIVE:
            return False

        if self._password_repo.get_password_credential(user.id) is not None:
            return False

        if self._identity_service.list_role_grants(user.id):
            return False

        verified_phones = self._identity_service.repository.list_user_identifiers(
            user.id,
            identifier_type=IdentifierType.PHONE,
            verified_only=True,
        )
        if verified_phones:
            return False

        has_pending_invite_token = (
            self._session.execute(
                select(PasswordResetToken.id)
                .where(PasswordResetToken.user_id == user.id)
                .where(PasswordResetToken.token_type == "invitation")
                .where(PasswordResetToken.consumed_at.is_(None))
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        if has_pending_invite_token:
            return False

        has_pending_admin_invite = (
            self._session.execute(
                select(OrganizationAdminInvitation.id)
                .where(
                    OrganizationAdminInvitation.status == InvitationStatus.PENDING.value
                )
                .where(
                    or_(
                        OrganizationAdminInvitation.intended_user_id == user.id,
                        OrganizationAdminInvitation.recipient_email
                        == identifier.normalized_value,
                    )
                )
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        return not has_pending_admin_invite

    def _provision_from_challenge(
        self,
        challenge: ApplicantEmailVerificationChallenge,
        *,
        verified_by_admin_id: UUID | None = None,
    ) -> ApplicantProvisionResult:
        """Atomically provision canonical UserAccount + verified email + password from a challenge.

        Executes inside a nested savepoint so any failure leaves zero partial account,
        identifier, credential, or consumed-challenge state behind.
        """
        normalized_email = normalize_email(challenge.email)
        now = _utcnow()
        reused_partial_account = False

        with self._session.begin_nested():
            # 1. Inspect existing email identity before creating any UserAccount so conflicts
            # never flush orphaned accounts and safe partial records can be completed cleanly.
            existing = self._identity_service.find_user_by_identifier(
                IdentifierType.EMAIL,
                normalized_email,
                require_verified=False,
            )
            if existing is not None:
                existing_user, existing_identifier = existing
                if not self._can_safely_complete_partial_applicant_account(
                    existing_user, existing_identifier
                ):
                    raise DuplicateCredentialError(
                        "An account with this email address already exists. Please sign in instead."
                    )
                user = existing_user
                identifier = self._identity_service.verify_identifier(
                    existing_identifier.id,
                    make_primary=True,
                )
                reused_partial_account = True
            else:
                try:
                    user, identifier = (
                        self._identity_service.create_user_with_identifier(
                            identifier_type=IdentifierType.EMAIL,
                            raw_identifier=normalized_email,
                            status=AccountStatus.ACTIVE,
                            is_verified=True,
                            is_primary=True,
                            verified_at=now,
                        )
                    )
                except DuplicateIdentifierError as exc:
                    raise DuplicateCredentialError(
                        "An account with this email address already exists. Please sign in instead."
                    ) from exc

            # 2. Add unverified phone identifier if provided during registration
            if challenge.phone:
                existing_phones = (
                    self._identity_service.repository.list_user_identifiers(
                        user.id,
                        identifier_type=IdentifierType.PHONE,
                    )
                )
                if not existing_phones:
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
                                details={"challenge_id": str(challenge.id)},
                            )

            # 3. Initialize password credential using WP5 repository and precomputed Argon2id hash
            self._password_repo.create_password_credential(
                user_id=user.id,
                password_hash=challenge.password_hash,
            )

            # 4. Mark challenge consumed and supersede any other pending challenges for this email
            challenge.consumed_at = now
            challenge.user_id = user.id

            other_pending = (
                self._session.execute(
                    select(ApplicantEmailVerificationChallenge)
                    .where(
                        ApplicantEmailVerificationChallenge.email == normalized_email
                    )
                    .where(ApplicantEmailVerificationChallenge.id != challenge.id)
                    .where(ApplicantEmailVerificationChallenge.consumed_at.is_(None))
                    .where(ApplicantEmailVerificationChallenge.expires_at > now)
                )
                .scalars()
                .all()
            )
            for other in other_pending:
                other.expires_at = now

            self._session.flush()

        # 5. Audit log (never logs raw tokens, hashes, or passwords)
        if self._audit_logger is not None:
            if verified_by_admin_id is not None:
                self._audit_logger.log_auth_event(
                    "admin_verified_applicant_account",
                    user_id=verified_by_admin_id,
                    details={
                        "applicant_user_id": str(user.id),
                        "email": normalized_email,
                        "verified_identifier_id": str(identifier.id),
                        "challenge_id": str(challenge.id),
                        "reused_partial_account": reused_partial_account,
                    },
                )
            else:
                self._audit_logger.log_auth_event(
                    "applicant_account_provisioned",
                    user_id=user.id,
                    details={
                        "email": normalized_email,
                        "verified_identifier_id": str(identifier.id),
                        "challenge_id": str(challenge.id),
                        "reused_partial_account": reused_partial_account,
                    },
                )

        return ApplicantProvisionResult(
            success=True,
            user_id=user.id,
            email=normalized_email,
            message=(
                "Applicant account verified and provisioned by Platform Administration."
                if verified_by_admin_id is not None
                else "Your account has been successfully verified and provisioned."
            ),
        )
