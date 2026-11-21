"""Applicant Account Provisioning implementation extending WP5 authentication (WP6-B).

Provides direct self-service applicant account creation without requiring Platform Admin
approval, while keeping email ownership verification and NGO application approval as
strictly separate concepts.
"""

import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import or_, select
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

logger = logging.getLogger("unitecare.onboarding.provisioning")

DIRECT_REGISTRATION_SUCCESS_MESSAGE: Final[str] = (
    "Your account has been created successfully. "
    "You can now sign in and complete your NGO application."
)

# Non-secret sentinel persisted in legacy NOT NULL password_hash column of
# applicant_email_verifications when a separate email-ownership token is issued
# for an already-provisioned applicant account (avoids duplicating credential hashes
# and requires zero schema migration).
_CREDENTIAL_ALREADY_PROVISIONED_MARKER: Final[str] = "credential_provisioned"


class ExistingAccountSignInRequiredError(Exception):
    """Raised when an unauthenticated registration attempt uses an email belonging to an existing account."""


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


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
        """Create a canonical applicant account immediately for direct password login.

        - Does NOT require Platform Admin approval or a live email provider.
        - Does NOT falsely mark email as verified (is_verified=False until separate
          email ownership verification completes).
        - Does NOT grant NGO operational roles or create/activate any Organization.
        - Prevents email enumeration, duplicate accounts, and credential overwrites.
        - Executes atomically inside a nested savepoint so failures leave zero orphan rows.
        """
        # 1. Enforce rate limiting if configured
        if self._rate_limiter is not None:
            self._rate_limiter.check_limits(
                action="applicant_registration",
                client_ip=client_ip,
                target=email,
            )

        # 2. Validate and normalize email format
        try:
            normalized_email = normalize_email(email)
        except InvalidIdentifierError as exc:
            raise ValueError(f"Invalid email format: {exc}") from exc

        # 3. Validate password policy (8-128 chars, never trimmed)
        validate_password_policy(
            password,
            min_length=self._settings.auth_password_min_length,
            max_length=self._settings.auth_password_max_length,
        )

        if not full_name or not full_name.strip():
            raise ValueError("Full name is required for registration.")

        # 4. Protect existing accounts from duplication, password overwrite, and enumeration.
        # Only incomplete/partial unprivileged applicant records with no password credential,
        # no roles, no verified phones, and no pending invitations are eligible for safe completion.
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
                self._password_hasher.verify_dummy("constant_time_dummy_delay")
                return ApplicantRegistrationResult(
                    success=True,
                    email=normalized_email,
                    message=DIRECT_REGISTRATION_SUCCESS_MESSAGE,
                    user_id=None,
                    email_verified=False,
                    challenge_id=None,
                    debug_raw_token=None,
                )

        # 5. Hash password using Argon2id before mutating database state
        password_hash = self._password_hasher.hash(password)
        now = _utcnow()

        email_backend = (
            getattr(self._settings, "email_backend", "console").strip().lower()
        )
        is_live_email = email_backend in ("smtp", "resend", "ses", "sendgrid")
        should_issue_optional_email_token = (
            is_live_email
            or self._settings.can_expose_test_tokens
            or self._settings.is_development
        )

        reused_partial_account = False
        challenge: ApplicantEmailVerificationChallenge | None = None
        raw_token: str | None = None
        expires_at: datetime | None = None

        # 6. Atomically create (or safely complete) canonical WP5 identity + Argon2id credential
        with self._session.begin_nested():
            existing_in_tx = self._identity_service.find_user_by_identifier(
                IdentifierType.EMAIL,
                normalized_email,
                require_verified=False,
            )
            if existing_in_tx is not None:
                existing_user, existing_identifier = existing_in_tx
                if not self._can_safely_complete_partial_applicant_account(
                    existing_user, existing_identifier
                ):
                    self._password_hasher.verify_dummy("constant_time_dummy_delay")
                    return ApplicantRegistrationResult(
                        success=True,
                        email=normalized_email,
                        message=DIRECT_REGISTRATION_SUCCESS_MESSAGE,
                        user_id=None,
                        email_verified=False,
                        challenge_id=None,
                        debug_raw_token=None,
                    )
                user = existing_user
                user.full_name = full_name.strip()
                identifier = existing_identifier
                reused_partial_account = True
            else:
                try:
                    # Keep email verification state strictly honest (is_verified=False,
                    # is_primary=False, verified_at=None) until real email ownership
                    # verification completes separately.
                    user, identifier = (
                        self._identity_service.create_user_with_identifier(
                            identifier_type=IdentifierType.EMAIL,
                            raw_identifier=normalized_email,
                            status=AccountStatus.ACTIVE,
                            is_verified=False,
                            is_primary=False,
                            verified_at=None,
                            full_name=full_name.strip(),
                        )
                    )
                except DuplicateIdentifierError:
                    self._password_hasher.verify_dummy("constant_time_dummy_delay")
                    return ApplicantRegistrationResult(
                        success=True,
                        email=normalized_email,
                        message=DIRECT_REGISTRATION_SUCCESS_MESSAGE,
                        user_id=None,
                        email_verified=False,
                        challenge_id=None,
                        debug_raw_token=None,
                    )

            # Attach optional unverified phone identifier without blocking registration
            cleaned_phone = phone.strip() if phone else None
            if cleaned_phone:
                existing_phones = (
                    self._identity_service.repository.list_user_identifiers(
                        user.id,
                        identifier_type=IdentifierType.PHONE,
                    )
                )
                if not existing_phones:
                    try:
                        with self._session.begin_nested():
                            self._identity_service.register_identifier(
                                user_id=user.id,
                                identifier_type=IdentifierType.PHONE,
                                raw_value=cleaned_phone,
                                is_verified=False,
                                make_primary=False,
                            )
                    except (
                        InvalidIdentifierError,
                        DuplicateIdentifierError,
                        ValueError,
                    ):
                        if self._audit_logger is not None:
                            self._audit_logger.log_auth_event(
                                "applicant_optional_phone_skipped",
                                user_id=user.id,
                                details={"email": normalized_email},
                            )

            # Create canonical Argon2id password credential
            self._password_repo.create_password_credential(
                user_id=user.id,
                password_hash=password_hash,
            )

            # Supersede any prior unconsumed verification challenges for this email
            prior_challenges = (
                self._session.execute(
                    select(ApplicantEmailVerificationChallenge)
                    .where(
                        ApplicantEmailVerificationChallenge.email == normalized_email
                    )
                    .where(ApplicantEmailVerificationChallenge.consumed_at.is_(None))
                    .where(ApplicantEmailVerificationChallenge.expires_at > now)
                )
                .scalars()
                .all()
            )
            for prior in prior_challenges:
                prior.expires_at = now

            # Optional separate email-ownership verification token (never blocks login)
            if should_issue_optional_email_token:
                raw_token = secrets.token_urlsafe(32)
                token_hash = hash_token(raw_token)
                ttl_seconds = getattr(
                    self._settings, "applicant_verification_ttl_seconds", 86400
                )
                expires_at = now + timedelta(seconds=ttl_seconds)
                challenge = ApplicantEmailVerificationChallenge(
                    email=normalized_email,
                    token_hash=token_hash,
                    password_hash=_CREDENTIAL_ALREADY_PROVISIONED_MARKER,
                    full_name=full_name.strip(),
                    phone=cleaned_phone,
                    expires_at=expires_at,
                    user_id=user.id,
                )
                self._session.add(challenge)

            self._session.flush()

        # 7. Best-effort dispatch of separate email ownership verification (never fails registration)
        if (
            challenge is not None
            and raw_token is not None
            and expires_at is not None
            and self._notification_dispatcher is not None
        ):
            try:
                delivered = (
                    self._notification_dispatcher.send_applicant_verification_email(
                        email=normalized_email,
                        full_name=full_name.strip(),
                        raw_token=raw_token,
                        expires_at=expires_at,
                    )
                )
                if not delivered:
                    logger.warning(
                        "Optional applicant email verification dispatch returned False for user_id=%s",
                        user.id,
                    )
            except RuntimeError, OSError, TimeoutError:
                logger.warning(
                    "Optional applicant email verification dispatch failed for user_id=%s; account remains usable.",
                    user.id,
                )

        # 8. Audit event (never logs passwords, hashes, or tokens)
        if self._audit_logger is not None:
            self._audit_logger.log_auth_event(
                "applicant_account_registered",
                user_id=user.id,
                details={
                    "email": normalized_email,
                    "identifier_id": str(identifier.id),
                    "email_verified": False,
                    "reused_partial_account": reused_partial_account,
                },
            )

        debug_token = (
            raw_token
            if raw_token is not None and self._settings.can_expose_test_tokens
            else None
        )

        return ApplicantRegistrationResult(
            success=True,
            email=normalized_email,
            message=DIRECT_REGISTRATION_SUCCESS_MESSAGE,
            user_id=user.id,
            email_verified=False,
            challenge_id=challenge.id if challenge is not None else None,
            debug_raw_token=debug_token,
        )

    def provision_or_require_existing_sign_in(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        phone: str | None = None,
        client_ip: str | None = None,
    ) -> tuple[UserAccount, UserIdentifier]:
        """Provision a new individual account or raise ExistingAccountSignInRequiredError if email belongs to an existing account.

        Used by integrated Path A (apply to join an existing NGO) and Path B (register a new NGO)
        when submitted without an authenticated session. Never overwrites existing passwords
        or duplicates existing accounts.
        """
        try:
            normalized_email = normalize_email(email)
        except InvalidIdentifierError as exc:
            raise ValueError(f"Invalid email format: {exc}") from exc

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
                self._password_hasher.verify_dummy("constant_time_dummy_delay")
                raise ExistingAccountSignInRequiredError(
                    "An account with this email address already exists. Please sign in with your existing account or use password recovery to continue."
                )

        result = self.initiate_registration(
            email=email,
            password=password,
            full_name=full_name,
            phone=phone,
            client_ip=client_ip,
        )
        if result.user_id is None:
            raise ExistingAccountSignInRequiredError(
                "An account with this email address already exists. Please sign in with your existing account or use password recovery to continue."
            )

        resolved = self._identity_service.find_user_by_identifier(
            IdentifierType.EMAIL,
            result.email,
            require_verified=False,
        )
        if resolved is None:
            raise RuntimeError("Provisioned user account could not be resolved.")
        return resolved

    def verify_email_and_provision_account(
        self,
        raw_token: str,
    ) -> ApplicantProvisionResult:
        """Redeem a separate email-ownership verification token.

        - For accounts provisioned directly by initiate_registration (challenge.user_id set
          or marker sentinel), marks the existing email identifier verified without creating
          duplicate accounts or modifying the existing password credential.
        - For legacy pre-direct-registration unconsumed challenges (challenge.user_id is None
          with an Argon2id password_hash), safely provisions or completes the canonical account
          so existing verification links remain lossless.
        """
        if not raw_token or not raw_token.strip():
            raise TokenInvalidOrExpiredError("Verification token cannot be empty.")

        token_hash = hash_token(raw_token.strip())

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

        normalized_email = normalize_email(challenge.email)
        now = _utcnow()

        # Path A: Separate email ownership verification for an already-created direct account
        if (
            challenge.user_id is not None
            or challenge.password_hash == _CREDENTIAL_ALREADY_PROVISIONED_MARKER
        ):
            with self._session.begin_nested():
                existing = self._identity_service.find_user_by_identifier(
                    IdentifierType.EMAIL,
                    normalized_email,
                    require_verified=False,
                )
                if existing is None:
                    raise TokenInvalidOrExpiredError(
                        "Associated applicant account was not found."
                    )
                user, identifier = existing
                if challenge.user_id is not None and user.id != challenge.user_id:
                    raise TokenInvalidOrExpiredError(
                        "Verification token does not match the associated applicant account."
                    )
                if not identifier.is_verified:
                    identifier = self._identity_service.verify_identifier(
                        identifier.id,
                        make_primary=True,
                    )
                challenge.consumed_at = now
                challenge.user_id = user.id
                self._supersede_other_challenges(normalized_email, challenge.id, now)
                self._session.flush()

            if self._audit_logger is not None:
                self._audit_logger.log_auth_event(
                    "applicant_email_verified",
                    user_id=user.id,
                    details={
                        "email": normalized_email,
                        "verified_identifier_id": str(identifier.id),
                        "challenge_id": str(challenge.id),
                    },
                )

            return ApplicantProvisionResult(
                success=True,
                user_id=user.id,
                email=normalized_email,
                message="Your email address has been successfully verified.",
            )

        # Path B: Lossless fallback for legacy unconsumed challenges created prior to direct registration
        return self._provision_from_legacy_challenge(challenge)

    def _supersede_other_challenges(
        self,
        normalized_email: str,
        current_challenge_id,
        now: datetime,
    ) -> None:
        other_pending = (
            self._session.execute(
                select(ApplicantEmailVerificationChallenge)
                .where(ApplicantEmailVerificationChallenge.email == normalized_email)
                .where(ApplicantEmailVerificationChallenge.id != current_challenge_id)
                .where(ApplicantEmailVerificationChallenge.consumed_at.is_(None))
                .where(ApplicantEmailVerificationChallenge.expires_at > now)
            )
            .scalars()
            .all()
        )
        for other in other_pending:
            other.expires_at = now

    def _can_safely_complete_partial_applicant_account(
        self,
        user: UserAccount,
        identifier: UserIdentifier,
    ) -> bool:
        """Return True strictly when an existing email record is an incomplete unverified applicant account.

        Guarantees that applicant registration can never:
        - take over an already-verified email account,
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

    def _provision_from_legacy_challenge(
        self,
        challenge: ApplicantEmailVerificationChallenge,
    ) -> ApplicantProvisionResult:
        """Safely provision a legacy unconsumed verification challenge without overwriting credentials."""
        normalized_email = normalize_email(challenge.email)
        now = _utcnow()
        reused_partial_account = False

        with self._session.begin_nested():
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

            if challenge.phone:
                existing_phones = (
                    self._identity_service.repository.list_user_identifiers(
                        user.id,
                        identifier_type=IdentifierType.PHONE,
                    )
                )
                if not existing_phones:
                    try:
                        with self._session.begin_nested():
                            self._identity_service.register_identifier(
                                user_id=user.id,
                                identifier_type=IdentifierType.PHONE,
                                raw_value=challenge.phone,
                                is_verified=False,
                                make_primary=False,
                            )
                    except (
                        InvalidIdentifierError,
                        DuplicateIdentifierError,
                        ValueError,
                    ):
                        if self._audit_logger is not None:
                            self._audit_logger.log_auth_event(
                                "applicant_optional_phone_skipped",
                                user_id=user.id,
                                details={"challenge_id": str(challenge.id)},
                            )

            self._password_repo.create_password_credential(
                user_id=user.id,
                password_hash=challenge.password_hash,
            )

            challenge.consumed_at = now
            challenge.user_id = user.id
            self._supersede_other_challenges(normalized_email, challenge.id, now)
            self._session.flush()

        if self._audit_logger is not None:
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
            message="Your account has been successfully verified and provisioned.",
        )
