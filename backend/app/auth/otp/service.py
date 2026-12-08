"""Core service orchestrating WP5-C Mobile OTP Authentication."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.otp.delivery import (
    SMSDeliveryProvider,
    get_delivery_provider,
)
from app.auth.otp.eligibility import (
    VolunteerEligibilityProvider,
    check_volunteer_membership_eligibility,
    get_membership_provider,
)
from app.auth.otp.enums import OTPDeliveryStatus, OTPPurpose, OTPStatus
from app.auth.otp.exceptions import (
    ChallengeAlreadyConsumedError,
    ChallengeExpiredError,
    ChallengeLockedError,
    ChallengeNotFoundError,
    InvalidOTPError,
    InvalidPhoneError,
    PrivilegedRoleAssignmentForbiddenError,
    RateLimitExceededError,
    ResendCooldownActiveError,
    SMSDeliveryError,
)
from app.auth.otp.models import OTPChallenge
from app.auth.otp.recovery import (
    RecoveryAuthorizer,
    get_recovery_authorizer,
)
from app.auth.otp.security import (
    compute_otp_digest,
    generate_otp,
    generate_salt,
    verify_otp_digest,
)
from app.auth.otp.session_handoff import (
    SessionHandoffResult,
    SessionIssuer,
    get_session_issuer,
)
from app.core.config import Settings, get_settings
from app.identity.contracts import AuthenticatedPrincipal, ScopeContext
from app.identity.enums import (
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.exceptions import (
    DuplicateIdentifierError,
    DuplicateRoleGrantError,
    InvalidIdentifierError,
)
from app.identity.models import UserAccount, UserIdentifier
from app.identity.normalizers import normalize_phone
from app.identity.service import IdentityService

_PRIVILEGED_ROLES: set[RoleCode] = {
    RoleCode.PLATFORM_ADMIN,
    RoleCode.NGO_OWNER,
    RoleCode.NGO_HQ_ADMIN,
    RoleCode.BRANCH_ADMIN,
    RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
    RoleCode.FINANCE_MANAGER,
    RoleCode.NEEDS_OFFICER,
    RoleCode.FIELD_COORDINATOR,
    RoleCode.GOVERNMENT_DISTRICT,
    RoleCode.GOVERNMENT_STATE,
    RoleCode.GOVERNMENT_CENTRAL,
}

_ALLOWED_SELF_REGISTRATION_ROLES: set[RoleCode] = {
    RoleCode.VOLUNTEER,
    RoleCode.FIELD_REPORTER,
    RoleCode.DONOR,
    RoleCode.INDEPENDENT_SOCIAL_WORKER,
}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime) -> datetime:
    """Ensure a datetime object is timezone-aware in UTC (supports SQLite naive datetimes)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class OTPService:
    """Service encapsulating OTP challenge creation, delivery, verification, and authentication."""

    def __init__(
        self,
        session: Session,
        *,
        settings: Settings | None = None,
        delivery_provider: SMSDeliveryProvider | None = None,
        membership_provider: VolunteerEligibilityProvider | None = None,
        session_issuer: SessionIssuer | None = None,
        recovery_authorizer: RecoveryAuthorizer | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._delivery_provider = delivery_provider or get_delivery_provider()
        self._membership_provider = membership_provider or get_membership_provider()
        self._session_issuer = session_issuer or get_session_issuer()
        self._recovery_authorizer = recovery_authorizer or get_recovery_authorizer()
        self._identity_service = IdentityService(session)

    @property
    def identity_service(self) -> IdentityService:
        """Access the underlying IdentityService."""
        return self._identity_service

    # ------------------------------------------------------------------
    # Rate Limiting & Cooldown
    # ------------------------------------------------------------------

    def _check_rate_limits_and_cooldown(
        self,
        normalized_phone: str,
        purpose: str,
        request_source_fingerprint: str | None = None,
    ) -> None:
        """Enforce window, daily, source fingerprint, and resend cooldown rate limits."""
        now = _utcnow()
        window_ago = now - timedelta(
            minutes=self._settings.otp_rate_limit_window_minutes
        )
        one_day_ago = now - timedelta(hours=24)

        # 1. Rolling window rate limit per phone
        window_count = (
            self._session.scalar(
                select(func.count(OTPChallenge.id)).where(
                    OTPChallenge.phone == normalized_phone,
                    OTPChallenge.created_at >= window_ago,
                )
            )
            or 0
        )
        if window_count >= self._settings.otp_rate_limit_per_phone_window:
            raise RateLimitExceededError(
                f"Rate limit exceeded: maximum {self._settings.otp_rate_limit_per_phone_window} "
                f"requests per {self._settings.otp_rate_limit_window_minutes} minutes for this phone.",
                retry_after_seconds=self._settings.otp_rate_limit_window_minutes * 60,
            )

        # 2. Daily rate limit per phone
        daily_count = (
            self._session.scalar(
                select(func.count(OTPChallenge.id)).where(
                    OTPChallenge.phone == normalized_phone,
                    OTPChallenge.created_at >= one_day_ago,
                )
            )
            or 0
        )
        if daily_count >= self._settings.otp_rate_limit_daily:
            raise RateLimitExceededError(
                "Daily OTP request limit exceeded for this phone number.",
                retry_after_seconds=86400,
            )

        # 3. Source fingerprint daily rate limit
        if request_source_fingerprint:
            source_count = (
                self._session.scalar(
                    select(func.count(OTPChallenge.id)).where(
                        OTPChallenge.request_source_fingerprint
                        == request_source_fingerprint,
                        OTPChallenge.created_at >= one_day_ago,
                    )
                )
                or 0
            )
            if source_count >= self._settings.otp_rate_limit_source_daily:
                raise RateLimitExceededError(
                    "Daily OTP request limit exceeded for this request source.",
                    retry_after_seconds=86400,
                )

        # 4. Resend cooldown on latest challenge
        latest_challenge = self._session.scalars(
            select(OTPChallenge)
            .where(
                OTPChallenge.phone == normalized_phone,
                OTPChallenge.purpose == purpose,
            )
            .order_by(OTPChallenge.created_at.desc())
            .limit(1)
        ).first()

        if latest_challenge is not None:
            cooldown_dt = _ensure_utc(latest_challenge.resend_cooldown_until)
            if cooldown_dt > now:
                remaining = int((cooldown_dt - now).total_seconds()) + 1
                raise ResendCooldownActiveError(
                    f"Please wait {remaining} seconds before requesting a new OTP.",
                    retry_after_seconds=remaining,
                )

    def _supersede_prior_pending_challenges(
        self,
        normalized_phone: str,
        purpose: str,
    ) -> None:
        """Mark all prior pending challenges for this phone and purpose as superseded."""
        now = _utcnow()
        prior_pending = self._session.scalars(
            select(OTPChallenge).where(
                OTPChallenge.phone == normalized_phone,
                OTPChallenge.purpose == purpose,
                OTPChallenge.status == OTPStatus.PENDING.value,
            )
        ).all()
        for challenge in prior_pending:
            challenge.status = OTPStatus.SUPERSEDED.value
            challenge.superseded_at = now

    # ------------------------------------------------------------------
    # Request OTP
    # ------------------------------------------------------------------

    def request_otp(
        self,
        raw_phone: str,
        purpose: OTPPurpose | str,
        *,
        user_id: UUID | None = None,
        request_source_fingerprint: str | None = None,
        locale: str = "en",
    ) -> tuple[OTPChallenge, bool]:
        """Validate input, rate limits, and generate a new cryptographically secure OTP challenge.

        Returns:
            Tuple of (OTPChallenge, account_found_and_eligible: bool).
        """
        try:
            normalized_phone = normalize_phone(raw_phone)
        except InvalidIdentifierError as exc:
            raise InvalidPhoneError(str(exc)) from exc

        resolved_purpose = OTPPurpose(purpose)

        # Rate limits & cooldown check
        self._check_rate_limits_and_cooldown(
            normalized_phone,
            resolved_purpose.value,
            request_source_fingerprint=request_source_fingerprint,
        )

        user_match: UserAccount | None = None
        identifier_match: UserIdentifier | None = None
        account_eligible = True

        if resolved_purpose == OTPPurpose.LOGIN:
            lookup = self._identity_service.find_user_by_identifier(
                IdentifierType.PHONE,
                normalized_phone,
                require_verified=True,
            )
            if lookup is None:
                # Also allow OTP login for volunteers pre-registered by an NGO admin or
                # approved via public application whose phone verification is pending.
                unverified_lookup = self._identity_service.find_user_by_identifier(
                    IdentifierType.PHONE,
                    normalized_phone,
                    require_verified=False,
                )
                if unverified_lookup is not None:
                    cand_user, cand_ident = unverified_lookup
                    from app.members.enums import MembershipStatus
                    from app.members.models import OrganizationMembership

                    pending_mem = self._session.execute(
                        select(OrganizationMembership).where(
                            OrganizationMembership.user_id == cand_user.id,
                            OrganizationMembership.status
                            == MembershipStatus.REGISTRATION_PENDING.value,
                        )
                    ).scalar_one_or_none()
                    if pending_mem is not None:
                        user_match, identifier_match = cand_user, cand_ident
                        self._identity_service.ensure_account_can_authenticate(
                            user_match
                        )
                    else:
                        account_eligible = False
                else:
                    # Anti-enumeration: generate challenge record to maintain timing consistency,
                    # but flag as ineligible to suppress SMS transmission
                    account_eligible = False
            else:
                user_match, identifier_match = lookup
                self._identity_service.ensure_account_can_authenticate(user_match)

        elif resolved_purpose == OTPPurpose.REGISTRATION:
            existing = self._identity_service.repository.get_identifier(
                IdentifierType.PHONE,
                normalized_phone,
            )
            if existing is not None and existing.is_verified:
                user_match = self._identity_service.get_user(
                    existing.user_id, raise_if_missing=True
                )
                assert user_match is not None
                self._identity_service.ensure_account_can_authenticate(user_match)
                identifier_match = existing

        elif resolved_purpose == OTPPurpose.PHONE_CHANGE:
            if user_id is None:
                raise ValueError("user_id is required for phone change OTP request.")
            user_match = self._identity_service.get_user(user_id, raise_if_missing=True)
            assert user_match is not None
            self._identity_service.ensure_account_can_authenticate(user_match)

            existing = self._identity_service.repository.get_identifier(
                IdentifierType.PHONE,
                normalized_phone,
            )
            if existing is not None:
                if existing.is_verified:
                    raise DuplicateIdentifierError(
                        f"Phone '{normalized_phone}' is already registered to an account."
                    )
                if existing.user_id != user_id:
                    raise DuplicateIdentifierError(
                        f"Phone '{normalized_phone}' is pending verification by another account."
                    )

        elif resolved_purpose == OTPPurpose.RECOVERY:
            if user_id is None:
                raise ValueError(
                    "user_id is required for account recovery OTP request."
                )
            user_match = self._identity_service.get_user(user_id, raise_if_missing=True)
            assert user_match is not None
            self._identity_service.ensure_account_can_authenticate(user_match)

        # Supersede prior pending challenges
        self._supersede_prior_pending_challenges(
            normalized_phone, resolved_purpose.value
        )

        # Generate unique challenge ID first to bind to the HMAC digest
        challenge_id = uuid4()
        otp_code = generate_otp(self._settings.otp_length)
        salt = generate_salt()
        digest = compute_otp_digest(
            challenge_id,
            otp_code,
            salt,
            self._settings.otp_hmac_secret,
        )

        now = _utcnow()
        expires_at = now + timedelta(seconds=self._settings.otp_expiry_seconds)
        cooldown_until = now + timedelta(
            seconds=self._settings.otp_resend_cooldown_seconds
        )

        effective_user_id = user_id or (user_match.id if user_match else None)
        effective_identifier_id = identifier_match.id if identifier_match else None

        challenge = OTPChallenge(
            id=challenge_id,
            phone=normalized_phone,
            user_id=effective_user_id,
            identifier_id=effective_identifier_id,
            purpose=resolved_purpose.value,
            otp_digest=digest,
            salt=salt,
            status=OTPStatus.PENDING.value,
            delivery_status=OTPDeliveryStatus.PENDING.value,
            attempts_count=0,
            max_attempts=self._settings.otp_max_attempts,
            resend_cooldown_until=cooldown_until,
            expires_at=expires_at,
            request_source_fingerprint=request_source_fingerprint,
            created_at=now,
            updated_at=now,
        )
        self._session.add(challenge)
        self._session.flush()

        # Transmit via delivery provider only if account is eligible
        if account_eligible:
            try:
                try:
                    self._delivery_provider.send_otp(
                        normalized_phone,
                        otp_code,
                        resolved_purpose.value,
                        locale=locale,
                    )
                except TypeError:
                    self._delivery_provider.send_otp(
                        normalized_phone,
                        otp_code,
                        resolved_purpose.value,
                    )
                challenge.delivery_status = OTPDeliveryStatus.SENT.value
                challenge.sent_at = _utcnow()
                self._session.flush()
            except SMSDeliveryError:
                challenge.delivery_status = OTPDeliveryStatus.FAILED.value
                challenge.status = OTPStatus.FAILED.value
                self._session.flush()
                raise

        return challenge, account_eligible

    # ------------------------------------------------------------------
    # Verify OTP
    # ------------------------------------------------------------------

    def verify_otp(
        self,
        challenge_id: UUID,
        provided_otp: str,
    ) -> OTPChallenge:
        """Verify the provided OTP against the challenge with concurrency row locking."""
        now = _utcnow()

        # Concurrency protection using SELECT ... FOR UPDATE where supported
        query = select(OTPChallenge).where(OTPChallenge.id == challenge_id)
        dialect_name = self._session.bind.dialect.name if self._session.bind else ""
        if dialect_name != "sqlite":
            query = query.with_for_update()

        challenge = self._session.scalars(query).first()
        if challenge is None:
            raise ChallengeNotFoundError("OTP challenge not found.")

        # Check status & lifecycle
        if (
            challenge.status == OTPStatus.EXPIRED.value
            or _ensure_utc(challenge.expires_at) < now
        ):
            challenge.status = OTPStatus.EXPIRED.value
            self._session.flush()
            raise ChallengeExpiredError("OTP challenge has expired.")

        if (
            challenge.status == OTPStatus.LOCKED.value
            or challenge.attempts_count >= challenge.max_attempts
        ):
            challenge.status = OTPStatus.LOCKED.value
            if not challenge.locked_at:
                challenge.locked_at = now
            self._session.flush()
            raise ChallengeLockedError(
                "OTP challenge is locked due to too many failed attempts."
            )

        if challenge.status in (
            OTPStatus.VERIFIED.value,
            OTPStatus.SUPERSEDED.value,
            OTPStatus.FAILED.value,
        ):
            raise ChallengeAlreadyConsumedError(
                f"OTP challenge has already been consumed or invalidated (status: {challenge.status})."
            )

        # Constant-time comparison bound to challenge ID
        is_match = verify_otp_digest(
            challenge.id,
            provided_otp,
            challenge.salt,
            challenge.otp_digest,
            self._settings.otp_hmac_secret,
        )

        if not is_match:
            challenge.attempts_count += 1
            if challenge.attempts_count >= challenge.max_attempts:
                challenge.status = OTPStatus.LOCKED.value
                challenge.locked_at = now
                self._session.flush()
                raise ChallengeLockedError(
                    "Maximum verification attempts exceeded. Challenge locked."
                )
            self._session.flush()
            remaining = challenge.max_attempts - challenge.attempts_count
            raise InvalidOTPError(
                "Invalid OTP code.",
                attempts_remaining=remaining,
            )

        # Verification successful: prevent replay
        challenge.status = OTPStatus.VERIFIED.value
        challenge.verified_at = now
        challenge.consumed_at = now
        self._session.flush()
        return challenge

    # ------------------------------------------------------------------
    # Login Authentication Flow
    # ------------------------------------------------------------------

    def authenticate_login_with_otp(
        self,
        challenge_id: UUID,
        provided_otp: str,
        *,
        active_scope: ScopeContext | None = None,
    ) -> AuthenticatedPrincipal:
        """Verify OTP for login purpose and return the authenticated principal."""
        challenge = self.verify_otp(challenge_id, provided_otp)
        if challenge.purpose != OTPPurpose.LOGIN.value:
            raise ValueError(
                f"Challenge purpose '{challenge.purpose}' cannot be used for login."
            )

        lookup = self._identity_service.find_user_by_identifier(
            IdentifierType.PHONE,
            challenge.phone,
            require_verified=True,
        )
        if lookup is None:
            # Check if this is a pre-registered / approved volunteer completing first OTP phone verification
            unverified_lookup = self._identity_service.find_user_by_identifier(
                IdentifierType.PHONE,
                challenge.phone,
                require_verified=False,
            )
            if unverified_lookup is not None:
                cand_user, cand_ident = unverified_lookup
                from app.members.enums import MembershipStatus
                from app.members.models import OrganizationMembership

                pending_mem = self._session.execute(
                    select(OrganizationMembership).where(
                        OrganizationMembership.user_id == cand_user.id,
                        OrganizationMembership.status
                        == MembershipStatus.REGISTRATION_PENDING.value,
                    )
                ).scalar_one_or_none()
                if pending_mem is not None:
                    self._identity_service.ensure_account_can_authenticate(cand_user)
                    self._identity_service.verify_identifier(
                        cand_ident.id, make_primary=True
                    )
                    # Activate pre-approved membership while respecting single-active-primary-NGO policy
                    other_active = self._session.execute(
                        select(OrganizationMembership).where(
                            OrganizationMembership.user_id == cand_user.id,
                            OrganizationMembership.role_code
                            == RoleCode.VOLUNTEER.value,
                            OrganizationMembership.status
                            == MembershipStatus.ACTIVE.value,
                            OrganizationMembership.is_primary_ngo.is_(True),
                            OrganizationMembership.organization_id
                            != pending_mem.organization_id,
                        )
                    ).scalar_one_or_none()
                    if other_active is None:
                        pending_mem.status = MembershipStatus.ACTIVE.value
                        if pending_mem.joined_at is None:
                            pending_mem.joined_at = _utcnow()
                        pending_mem.status_changed_at = _utcnow()
                        scope_type = (
                            ScopeType.BRANCH
                            if pending_mem.branch_id
                            else ScopeType.ORGANIZATION
                        )
                        scope_id = pending_mem.branch_id or pending_mem.organization_id
                        try:
                            self._identity_service.grant_role(
                                user_id=cand_user.id,
                                role_code=RoleCode.VOLUNTEER,
                                scope_type=scope_type,
                                scope_id=scope_id,
                            )
                        except DuplicateRoleGrantError:
                            pass
                        if scope_type == ScopeType.BRANCH:
                            try:
                                self._identity_service.grant_role(
                                    user_id=cand_user.id,
                                    role_code=RoleCode.VOLUNTEER,
                                    scope_type=ScopeType.ORGANIZATION,
                                    scope_id=pending_mem.organization_id,
                                )
                            except DuplicateRoleGrantError:
                                pass
                        self._session.flush()
                    lookup = (cand_user, cand_ident)

        if lookup is None:
            raise InvalidOTPError(
                "No eligible account matches this phone challenge.", 0
            )

        user, identifier = lookup
        # Check account status (blocks suspended, deactivated, banned; permits active & restricted)
        self._identity_service.ensure_account_can_authenticate(user)

        # Volunteer NGO membership verification
        check_volunteer_membership_eligibility(
            user.id,
            tuple(user.role_grants),
            self._membership_provider,
        )

        # Build authenticated principal
        principal = self._identity_service.build_authenticated_principal(
            user_id=user.id,
            auth_method=AuthMethod.OTP,
            assurance_level=AuthAssuranceLevel.AAL1,
            mfa_verified=False,
            verified_identifier=identifier,
            active_scope=active_scope,
            original_auth_method=AuthMethod.OTP,
        )
        return principal

    # ------------------------------------------------------------------
    # Registration Flow
    # ------------------------------------------------------------------

    def register_user_with_otp(
        self,
        challenge_id: UUID,
        provided_otp: str,
        role_code: RoleCode | str,
        *,
        scope_type: ScopeType | str = ScopeType.PLATFORM,
        scope_id: UUID | None = None,
        jurisdiction_code: str | None = None,
        defer_volunteer_grant: bool = False,
    ) -> tuple[UserAccount, UserIdentifier, AuthenticatedPrincipal]:
        """Complete user registration or role capability acquisition with verified OTP."""
        resolved_role = RoleCode(role_code)
        resolved_scope = ScopeType(scope_type)

        # Prevent clients from self-assigning privileged roles
        if (
            resolved_role in _PRIVILEGED_ROLES
            or resolved_role not in _ALLOWED_SELF_REGISTRATION_ROLES
        ):
            raise PrivilegedRoleAssignmentForbiddenError(
                f"Clients cannot self-assign privileged role '{resolved_role.value}'."
            )

        # Scope restrictions for independent / donor roles
        if (
            resolved_role
            in (
                RoleCode.INDEPENDENT_SOCIAL_WORKER,
                RoleCode.FIELD_REPORTER,
                RoleCode.DONOR,
            )
            and resolved_scope != ScopeType.PLATFORM
        ):
            raise ValueError(
                f"Role '{resolved_role.value}' can only be registered at platform scope."
            )

        challenge = self.verify_otp(challenge_id, provided_otp)
        if challenge.purpose != OTPPurpose.REGISTRATION.value:
            raise ValueError(
                f"Challenge purpose '{challenge.purpose}' cannot be used for registration."
            )

        # Check if an identifier already exists for this phone
        existing = self._identity_service.repository.get_identifier(
            IdentifierType.PHONE,
            challenge.phone,
        )

        user: UserAccount
        identifier: UserIdentifier

        if existing is not None:
            # Identity already exists: verify that account can authenticate
            user_opt = self._identity_service.get_user(
                existing.user_id, raise_if_missing=True
            )
            assert user_opt is not None
            user = user_opt
            self._identity_service.ensure_account_can_authenticate(user)

            # Ensure identifier is verified
            if not existing.is_verified:
                identifier = self._identity_service.verify_identifier(
                    existing.id,
                    make_primary=True,
                )
            else:
                identifier = existing

            # Check if role grant already exists
            if not (defer_volunteer_grant and resolved_role == RoleCode.VOLUNTEER):
                existing_active_grants = [
                    g
                    for g in user.role_grants
                    if g.is_active and g.role_code == resolved_role.value
                ]
                if not existing_active_grants:
                    self._identity_service.grant_role(
                        user.id,
                        role_code=resolved_role,
                        scope_type=resolved_scope,
                        scope_id=scope_id,
                        jurisdiction_code=jurisdiction_code,
                    )
        else:
            # Create canonical user and verified phone identifier
            user, identifier = self._identity_service.create_user_with_identifier(
                IdentifierType.PHONE,
                challenge.phone,
                is_verified=True,
                is_primary=True,
                verified_at=_utcnow(),
            )
            # Grant requested role (deferred for volunteers pending NGO approval)
            if not (defer_volunteer_grant and resolved_role == RoleCode.VOLUNTEER):
                self._identity_service.grant_role(
                    user.id,
                    role_code=resolved_role,
                    scope_type=resolved_scope,
                    scope_id=scope_id,
                    jurisdiction_code=jurisdiction_code,
                )

        # If volunteer role, check active membership
        check_volunteer_membership_eligibility(
            user.id,
            tuple(user.role_grants),
            self._membership_provider,
        )

        principal = self._identity_service.build_authenticated_principal(
            user_id=user.id,
            auth_method=AuthMethod.OTP,
            assurance_level=AuthAssuranceLevel.AAL1,
            mfa_verified=False,
            verified_identifier=identifier,
            original_auth_method=AuthMethod.OTP,
        )
        return user, identifier, principal

    # ------------------------------------------------------------------
    # Phone Change / Re-verification Flow
    # ------------------------------------------------------------------

    def request_phone_change(
        self,
        user_id: UUID,
        new_phone: str,
        *,
        request_source_fingerprint: str | None = None,
    ) -> OTPChallenge:
        """Initiate a phone change by creating an unverified identifier and sending an OTP."""
        try:
            normalized_phone = normalize_phone(new_phone)
        except InvalidIdentifierError as exc:
            raise InvalidPhoneError(str(exc)) from exc

        user = self._identity_service.get_user(user_id, raise_if_missing=True)
        assert user is not None
        self._identity_service.ensure_account_can_authenticate(user)

        # Verify new phone is not already registered to an account
        existing = self._identity_service.repository.get_identifier(
            IdentifierType.PHONE,
            normalized_phone,
        )
        if existing is not None:
            if existing.is_verified:
                raise DuplicateIdentifierError(
                    f"Phone '{normalized_phone}' is already registered to an account."
                )
            if existing.user_id != user_id:
                raise DuplicateIdentifierError(
                    f"Phone '{normalized_phone}' is pending verification by another account."
                )
            identifier = existing
        else:
            identifier = self._identity_service.register_identifier(
                user_id=user.id,
                identifier_type=IdentifierType.PHONE,
                raw_value=normalized_phone,
                is_verified=False,
                make_primary=False,
            )

        challenge, _ = self.request_otp(
            normalized_phone,
            purpose=OTPPurpose.PHONE_CHANGE,
            user_id=user.id,
            request_source_fingerprint=request_source_fingerprint,
        )
        challenge.identifier_id = identifier.id
        self._session.flush()
        return challenge

    def verify_phone_change(
        self,
        user_id: UUID,
        challenge_id: UUID,
        provided_otp: str,
    ) -> UserIdentifier:
        """Verify the phone change OTP and promote the new phone to primary."""
        challenge = self.verify_otp(challenge_id, provided_otp)
        if challenge.purpose != OTPPurpose.PHONE_CHANGE.value:
            raise ValueError(
                f"Challenge purpose '{challenge.purpose}' cannot be used for phone change."
            )

        if challenge.user_id != user_id:
            raise ChallengeNotFoundError(
                "Challenge does not belong to the authenticated user."
            )

        if challenge.identifier_id is None:
            raise ValueError("Challenge has no associated identifier record.")

        # Verify and promote to primary
        identifier = self._identity_service.verify_identifier(
            challenge.identifier_id,
            make_primary=True,
        )
        return identifier

    # ------------------------------------------------------------------
    # Account Recovery Flow
    # ------------------------------------------------------------------

    def request_account_recovery(
        self,
        user_id: UUID,
        new_phone: str,
        recovery_token: str,
        *,
        request_source_fingerprint: str | None = None,
    ) -> OTPChallenge:
        """Initiate account recovery for a lost phone via authorized recovery process."""
        try:
            normalized_phone = normalize_phone(new_phone)
        except InvalidIdentifierError as exc:
            raise InvalidPhoneError(str(exc)) from exc

        # Explicit recovery authorization verification (fails closed if unconfigured)
        self._recovery_authorizer.authorize_recovery(
            user_id,
            recovery_token,
            normalized_phone,
        )

        user = self._identity_service.get_user(user_id, raise_if_missing=True)
        assert user is not None
        self._identity_service.ensure_account_can_authenticate(user)

        existing = self._identity_service.repository.get_identifier(
            IdentifierType.PHONE,
            normalized_phone,
        )
        if existing is not None:
            if existing.is_verified:
                raise DuplicateIdentifierError(
                    f"Phone '{normalized_phone}' is already registered."
                )
            if existing.user_id != user_id:
                raise DuplicateIdentifierError(
                    f"Phone '{normalized_phone}' is pending verification by another account."
                )
            identifier = existing
        else:
            identifier = self._identity_service.register_identifier(
                user_id=user.id,
                identifier_type=IdentifierType.PHONE,
                raw_value=normalized_phone,
                is_verified=False,
                make_primary=False,
            )

        challenge, _ = self.request_otp(
            normalized_phone,
            purpose=OTPPurpose.RECOVERY,
            user_id=user.id,
            request_source_fingerprint=request_source_fingerprint,
        )
        challenge.identifier_id = identifier.id
        self._session.flush()
        return challenge

    def verify_account_recovery(
        self,
        user_id: UUID,
        challenge_id: UUID,
        provided_otp: str,
        recovery_token: str,
    ) -> UserIdentifier:
        """Verify recovery OTP and recovery authorization to promote new phone."""
        challenge = self.verify_otp(challenge_id, provided_otp)
        if challenge.purpose != OTPPurpose.RECOVERY.value:
            raise ValueError(
                f"Challenge purpose '{challenge.purpose}' cannot be used for recovery."
            )

        if challenge.user_id != user_id:
            raise ChallengeNotFoundError("Challenge does not belong to the user.")

        if challenge.identifier_id is None:
            raise ValueError("Challenge has no associated identifier record.")

        # Re-verify recovery authorization
        self._recovery_authorizer.authorize_recovery(
            user_id,
            recovery_token,
            challenge.phone,
        )

        # Verify and promote to primary
        identifier = self._identity_service.verify_identifier(
            challenge.identifier_id,
            make_primary=True,
        )
        return identifier

    # ------------------------------------------------------------------
    # Session Handoff (WP5-D)
    # ------------------------------------------------------------------

    def issue_session_for_principal(
        self,
        principal: AuthenticatedPrincipal,
    ) -> SessionHandoffResult:
        """Delegate session creation to WP5-D session issuer.

        Fails closed when WP5-D is not configured.
        """
        return self._session_issuer.issue_session(principal)
