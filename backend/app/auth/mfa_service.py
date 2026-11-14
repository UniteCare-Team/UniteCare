"""Application and domain service for Platform Admin MFA authentication and factor management.

Orchestrates:
- Initial MFA TOTP enrollment and challenge creation.
- Enrollment confirmation, secret promotion, and single-use recovery code generation.
- Normal MFA login challenge creation and TOTP code verification with drift & replay protection.
- Emergency recovery-code authentication and atomic code consumption.
- Factor management (recovery code regeneration, factor replacement).
- Re-authentication enforcement via recent AAL2 session or password + second factor.
- Atomicity and transaction neutrality: never calls commit() or rollback().
"""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth.contracts import (
    MfaAuthCompleted,
    MfaEnrollmentCompleted,
    MfaEnrollmentConfirmResult,
    MfaEnrollmentInitiated,
    MfaLoginInitiated,
    MfaRequired,
    MfaVerificationFailed,
    MfaVerifyResult,
    ReauthContext,
)
from app.auth.exceptions import (
    AuthError,
    InvalidCredentialsError,
    InvalidCredentialStateError,
    MfaChallengeConsumedError,
    MfaChallengeError,
    MfaChallengeExhaustedError,
    MfaChallengeExpiredError,
    MfaChallengeNotFoundError,
    MfaFactorNotFoundError,
    MfaFactorRevokedError,
    MfaReauthRequiredError,
)
from app.auth.mfa_repository import MfaRepository
from app.auth.repository import PasswordCredentialRepository
from app.auth.security import (
    PasswordHasher,
    SecretCipher,
    TotpManager,
    generate_recovery_code_pairs,
    hash_token,
    verify_recovery_code,
)
from app.core.config import Settings, get_settings
from app.identity import (
    AccountStatusBlockedError,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
)


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class MfaService:
    """Orchestrates MFA enrollment, login challenges, verification, and factor lifecycle."""

    def __init__(
        self,
        session: Session,
        identity_service: IdentityService,
        mfa_repo: MfaRepository,
        password_repo: PasswordCredentialRepository,
        password_hasher: PasswordHasher,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._identity_service = identity_service
        self._mfa_repo = mfa_repo
        self._password_repo = password_repo
        self._password_hasher = password_hasher
        self._settings = settings or get_settings()

    def initiate_mfa_enrollment(
        self, mfa_required: MfaRequired
    ) -> MfaEnrollmentInitiated:
        """Initiate initial MFA enrollment for Platform Admin upon first password login.

        Raises:
            AccountStatusBlockedError: If account is not in an authenticatable status.
            InvalidCredentialsError: If Platform Admin role is missing.
            InvalidCredentialStateError: If an active MFA credential already exists.
        """
        # 1. Re-read user and active role grants
        user = self._identity_service.get_user(
            mfa_required.user_id, raise_if_missing=True
        )
        assert user is not None
        self._identity_service.ensure_account_can_authenticate(user)

        grants = self._identity_service.list_role_grants(user.id)
        if RoleCode.PLATFORM_ADMIN not in {g.role_code for g in grants}:
            raise InvalidCredentialsError(internal_reason="platform_admin_role_missing")

        # 2. Confirm no active MFA credential already exists
        active_cred = self._mfa_repo.get_active_mfa_credential(user.id)
        if active_cred is not None:
            raise InvalidCredentialStateError(
                "Active MFA credential already exists for this user."
            )

        # 3. Generate TOTP secret and encrypt with pending-enrollment AAD
        secret_base32 = TotpManager.generate_secret()
        aad = f"user:{user.id}:purpose:mfa_enrollment_pending".encode()
        key_bytes = self._settings.get_mfa_encryption_key()
        key_version = self._settings.mfa_current_key_version
        pending_encrypted_secret = SecretCipher.encrypt(
            key_bytes,
            secret_base32,
            aad,
            key_version=key_version,
        )

        # 4. Generate opaque enrollment token and compute SHA-256 hash
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)

        # 5. Determine challenge expiration and attempt limits
        ttl_seconds = self._settings.mfa_enrollment_challenge_ttl_seconds
        expires_at = _utcnow() + timedelta(seconds=ttl_seconds)
        max_attempts = self._settings.mfa_challenge_max_attempts

        # 6. Persist enrollment challenge
        self._mfa_repo.create_enrollment_challenge(
            user_id=user.id,
            verified_identifier_id=mfa_required.verified_identifier_id,
            token_hash=token_hash,
            pending_encrypted_secret=pending_encrypted_secret,
            expires_at=expires_at,
            max_attempts=max_attempts,
        )

        # 7. Construct otpauth:// URI
        ident = self._identity_service.repository.get_identifier_by_id(
            mfa_required.verified_identifier_id
        )
        email = ident.normalized_value if ident is not None else ""
        totp_uri = TotpManager.build_totp_uri(secret_base32, email, issuer="UniteCare")

        return MfaEnrollmentInitiated(
            raw_token=raw_token,
            totp_uri=totp_uri,
            expires_at=expires_at,
        )

    def confirm_mfa_enrollment(
        self,
        raw_token: str,
        totp_code: str,
    ) -> MfaEnrollmentConfirmResult:
        """Confirm enrollment with the initial TOTP code and generate one-time recovery codes.

        Returns MfaVerificationFailed on wrong code without raising, allowing the caller
        to commit the incremented attempt counter.
        """
        token_hash = hash_token(raw_token)
        challenge = self._mfa_repo.get_challenge_by_token_hash(
            token_hash, for_update=True
        )
        if challenge is None:
            raise MfaChallengeNotFoundError("MFA enrollment challenge token not found.")

        if challenge.challenge_type != "enrollment":
            raise MfaChallengeError(
                "Invalid challenge type for enrollment confirmation."
            )

        if challenge.is_consumed:
            raise MfaChallengeConsumedError(
                "MFA enrollment challenge has already been consumed."
            )

        if challenge.is_expired:
            raise MfaChallengeExpiredError("MFA enrollment challenge has expired.")

        if challenge.attempts_count >= challenge.max_attempts:
            raise MfaChallengeExhaustedError(
                "MFA enrollment challenge failed attempt limit exhausted."
            )

        # Re-check user account status and role
        user = self._identity_service.get_user(challenge.user_id, raise_if_missing=True)
        assert user is not None
        try:
            self._identity_service.ensure_account_can_authenticate(user)
        except AccountStatusBlockedError:
            self._mfa_repo.consume_challenge(challenge)
            raise

        grants = self._identity_service.list_role_grants(user.id)
        if RoleCode.PLATFORM_ADMIN not in {g.role_code for g in grants}:
            self._mfa_repo.consume_challenge(challenge)
            raise InvalidCredentialsError(internal_reason="platform_admin_role_missing")

        # Decrypt pending secret
        if challenge.pending_encrypted_secret is None:
            raise MfaChallengeError(
                "Pending encrypted secret missing from enrollment challenge."
            )

        key_ring = self._settings.get_mfa_key_ring()
        aad = f"user:{challenge.user_id}:purpose:mfa_enrollment_pending".encode()
        _, secret_base32 = SecretCipher.decrypt(
            key_ring,
            challenge.pending_encrypted_secret,
            aad,
        )

        # Verify TOTP code
        verified_step = TotpManager.verify_code(
            secret_base32,
            totp_code,
            last_verified_step=None,
        )
        if verified_step is None:
            new_attempts = self._mfa_repo.increment_challenge_attempts(challenge)
            remaining = max(0, challenge.max_attempts - new_attempts)
            return MfaVerificationFailed(
                remaining_attempts=remaining,
                is_exhausted=(new_attempts >= challenge.max_attempts),
            )

        # Code is valid
        # Re-read user and active role grants immediately before activating credential
        user = self._identity_service.get_user(challenge.user_id, raise_if_missing=True)
        assert user is not None
        try:
            self._identity_service.ensure_account_can_authenticate(user)
        except AccountStatusBlockedError:
            self._mfa_repo.consume_challenge(challenge)
            raise

        grants = self._identity_service.list_role_grants(user.id)
        if RoleCode.PLATFORM_ADMIN not in {g.role_code for g in grants}:
            self._mfa_repo.consume_challenge(challenge)
            raise InvalidCredentialsError(internal_reason="platform_admin_role_missing")

        # Authorization verified: consume challenge atomically
        self._mfa_repo.consume_challenge(challenge)

        # Re-encrypt secret under active TOTP AAD
        active_aad = f"user:{challenge.user_id}:purpose:mfa_totp_active".encode()
        key_bytes = self._settings.get_mfa_encryption_key()
        key_version = self._settings.mfa_current_key_version
        active_encrypted = SecretCipher.encrypt(
            key_bytes,
            secret_base32,
            active_aad,
            key_version=key_version,
        )

        # Create active MFA credential
        cred = self._mfa_repo.create_mfa_credential(
            user_id=challenge.user_id,
            encrypted_secret=active_encrypted,
            mfa_type="totp",
            is_enabled=True,
            last_verified_step=verified_step,
        )

        # Generate 10 recovery codes and store Argon2id hashes
        pairs = generate_recovery_code_pairs(10, hasher=self._password_hasher)
        plaintexts = [p[0] for p in pairs]
        hashes = [p[1] for p in pairs]
        self._mfa_repo.create_recovery_codes(challenge.user_id, cred.id, hashes)

        # Build authenticated principal with AAL2 and mfa_verified=True
        ident = self._identity_service.repository.get_identifier_by_id(
            challenge.verified_identifier_id
        )
        principal = self._identity_service.build_authenticated_principal(
            user_id=challenge.user_id,
            auth_method=AuthMethod.PASSWORD,
            assurance_level=AuthAssuranceLevel.AAL2,
            mfa_verified=True,
            verified_identifier=ident,
            active_scope=None,
        )

        return MfaEnrollmentCompleted(
            principal=principal,
            recovery_codes=plaintexts,
        )

    def initiate_mfa_login(self, mfa_required: MfaRequired) -> MfaLoginInitiated:
        """Create a persistent MFA login challenge bound to the user's active MFA factor.

        Raises:
            MfaFactorNotFoundError: If the Platform Admin does not have an active MFA factor.
            InvalidCredentialsError: If Platform Admin role is missing.
        """
        # Re-check user status and role
        user = self._identity_service.get_user(
            mfa_required.user_id, raise_if_missing=True
        )
        assert user is not None
        self._identity_service.ensure_account_can_authenticate(user)

        grants = self._identity_service.list_role_grants(user.id)
        if RoleCode.PLATFORM_ADMIN not in {g.role_code for g in grants}:
            raise InvalidCredentialsError(internal_reason="platform_admin_role_missing")

        # Require an enabled and unrevoked MFA factor
        cred = self._mfa_repo.get_active_mfa_credential(user.id)
        if cred is None:
            raise MfaFactorNotFoundError(
                "Platform Admin requires enrolled MFA factor; none found."
            )

        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)
        expires_at = _utcnow() + timedelta(
            seconds=self._settings.mfa_login_challenge_ttl_seconds
        )

        self._mfa_repo.create_login_challenge(
            user_id=user.id,
            verified_identifier_id=mfa_required.verified_identifier_id,
            mfa_credential_id=cred.id,
            token_hash=token_hash,
            expires_at=expires_at,
            max_attempts=self._settings.mfa_challenge_max_attempts,
        )

        return MfaLoginInitiated(
            challenge_token=raw_token,
            expires_at=expires_at,
        )

    def verify_mfa_login(
        self,
        challenge_token: str,
        totp_code: str,
    ) -> MfaVerifyResult:
        """Verify normal TOTP code against an active login challenge.

        Returns MfaVerificationFailed on wrong code without raising, allowing the caller
        to commit the incremented attempt counter.
        """
        token_hash = hash_token(challenge_token)
        challenge = self._mfa_repo.get_challenge_by_token_hash(
            token_hash, for_update=True
        )
        if challenge is None:
            raise MfaChallengeNotFoundError("MFA login challenge token not found.")

        if challenge.challenge_type != "login":
            raise MfaChallengeError("Invalid challenge type for login verification.")

        if challenge.is_consumed:
            raise MfaChallengeConsumedError(
                "MFA login challenge has already been consumed."
            )

        if challenge.is_expired:
            raise MfaChallengeExpiredError("MFA login challenge has expired.")

        if challenge.attempts_count >= challenge.max_attempts:
            raise MfaChallengeExhaustedError(
                "MFA login challenge failed attempt limit exhausted."
            )

        # Re-check user account status and role
        user = self._identity_service.get_user(challenge.user_id, raise_if_missing=True)
        assert user is not None
        try:
            self._identity_service.ensure_account_can_authenticate(user)
        except AccountStatusBlockedError:
            self._mfa_repo.consume_challenge(challenge)
            raise

        grants = self._identity_service.list_role_grants(user.id)
        if RoleCode.PLATFORM_ADMIN not in {g.role_code for g in grants}:
            self._mfa_repo.consume_challenge(challenge)
            raise InvalidCredentialsError(internal_reason="platform_admin_role_missing")

        # Verify credential is active and lock credential row
        assert challenge.mfa_credential_id is not None
        cred = self._mfa_repo.get_mfa_credential_by_id(
            challenge.mfa_credential_id,
            for_update=True,
        )
        if cred is None or not cred.is_active:
            raise MfaFactorRevokedError(
                "MFA credential has been revoked or is inactive."
            )

        # Decrypt active secret
        key_ring = self._settings.get_mfa_key_ring()
        aad = f"user:{challenge.user_id}:purpose:mfa_totp_active".encode()
        _, secret_base32 = SecretCipher.decrypt(key_ring, cred.encrypted_secret, aad)

        # Verify TOTP code with replay check
        verified_step = TotpManager.verify_code(
            secret_base32,
            totp_code,
            last_verified_step=cred.last_verified_step,
        )
        if verified_step is None:
            new_attempts = self._mfa_repo.increment_challenge_attempts(challenge)
            remaining = max(0, challenge.max_attempts - new_attempts)
            return MfaVerificationFailed(
                remaining_attempts=remaining,
                is_exhausted=(new_attempts >= challenge.max_attempts),
            )

        # Atomically advance last_verified_step
        advanced = self._mfa_repo.advance_last_verified_step(cred.id, verified_step)
        if not advanced:
            # Concurrently advanced step indicates a replay attempt
            new_attempts = self._mfa_repo.increment_challenge_attempts(challenge)
            remaining = max(0, challenge.max_attempts - new_attempts)
            return MfaVerificationFailed(
                remaining_attempts=remaining,
                is_exhausted=(new_attempts >= challenge.max_attempts),
                message="TOTP code replay detected.",
            )

        # Consume challenge atomically
        self._mfa_repo.consume_challenge(challenge)

        # Build principal with AAL2 and mfa_verified=True
        ident = self._identity_service.repository.get_identifier_by_id(
            challenge.verified_identifier_id
        )
        principal = self._identity_service.build_authenticated_principal(
            user_id=challenge.user_id,
            auth_method=AuthMethod.PASSWORD,
            assurance_level=AuthAssuranceLevel.AAL2,
            mfa_verified=True,
            verified_identifier=ident,
            active_scope=None,
        )

        return MfaAuthCompleted(principal=principal)

    def verify_mfa_recovery_code(
        self,
        challenge_token: str,
        recovery_code: str,
    ) -> MfaVerifyResult:
        """Verify a single-use backup recovery code against an active login challenge."""
        token_hash = hash_token(challenge_token)
        challenge = self._mfa_repo.get_challenge_by_token_hash(
            token_hash, for_update=True
        )
        if challenge is None:
            raise MfaChallengeNotFoundError("MFA login challenge token not found.")

        if challenge.challenge_type != "login":
            raise MfaChallengeError(
                "Invalid challenge type for recovery code verification."
            )

        if challenge.is_consumed:
            raise MfaChallengeConsumedError(
                "MFA login challenge has already been consumed."
            )

        if challenge.is_expired:
            raise MfaChallengeExpiredError("MFA login challenge has expired.")

        if challenge.attempts_count >= challenge.max_attempts:
            raise MfaChallengeExhaustedError(
                "MFA login challenge failed attempt limit exhausted."
            )

        # Re-check user account status and role
        user = self._identity_service.get_user(challenge.user_id, raise_if_missing=True)
        assert user is not None
        try:
            self._identity_service.ensure_account_can_authenticate(user)
        except AccountStatusBlockedError:
            self._mfa_repo.consume_challenge(challenge)
            raise

        grants = self._identity_service.list_role_grants(user.id)
        if RoleCode.PLATFORM_ADMIN not in {g.role_code for g in grants}:
            self._mfa_repo.consume_challenge(challenge)
            raise InvalidCredentialsError(internal_reason="platform_admin_role_missing")

        # Verify credential is active
        assert challenge.mfa_credential_id is not None
        cred = self._mfa_repo.get_mfa_credential_by_id(
            challenge.mfa_credential_id,
            for_update=True,
        )
        if cred is None or not cred.is_active:
            raise MfaFactorRevokedError(
                "MFA credential has been revoked or is inactive."
            )

        # Check active recovery codes bound strictly to this challenge's credential
        active_codes = self._mfa_repo.get_active_recovery_codes(
            challenge.user_id,
            mfa_credential_id=challenge.mfa_credential_id,
            for_update=True,
        )
        matched_rec = None
        for code_rec in active_codes:
            if verify_recovery_code(
                code_rec.code_hash,
                recovery_code,
                hasher=self._password_hasher,
            ):
                matched_rec = code_rec
                break

        if matched_rec is None:
            new_attempts = self._mfa_repo.increment_challenge_attempts(challenge)
            remaining = max(0, challenge.max_attempts - new_attempts)
            return MfaVerificationFailed(
                remaining_attempts=remaining,
                is_exhausted=(new_attempts >= challenge.max_attempts),
                message="Invalid recovery code.",
            )

        # Atomically consume recovery code and challenge
        self._mfa_repo.consume_recovery_code(matched_rec)
        self._mfa_repo.consume_challenge(challenge)

        # Build principal with AAL2 and mfa_verified=True
        ident = self._identity_service.repository.get_identifier_by_id(
            challenge.verified_identifier_id
        )
        principal = self._identity_service.build_authenticated_principal(
            user_id=challenge.user_id,
            auth_method=AuthMethod.PASSWORD,
            assurance_level=AuthAssuranceLevel.AAL2,
            mfa_verified=True,
            verified_identifier=ident,
            active_scope=None,
        )

        return MfaAuthCompleted(principal=principal)

    def _validate_reauth_context(
        self, user_id: UUID, reauth_context: ReauthContext
    ) -> None:
        """Validate recent re-authentication proof for sensitive factor operations.

        Requires either:
        1. An active AAL2 session authenticated within recent window (default 15 minutes).
        2. Valid current password + valid second factor (TOTP code or recovery code).
        """
        if reauth_context.user_id != user_id:
            raise MfaReauthRequiredError("Re-authentication user mismatch.")

        reauth_window_seconds = getattr(
            self._settings, "mfa_reauth_window_seconds", 300
        )
        now = _utcnow()

        # Condition 1: Recent AAL2 session
        if reauth_context.aal2_authenticated_at is not None:
            auth_time = reauth_context.aal2_authenticated_at
            if auth_time.tzinfo is None:
                auth_time = auth_time.replace(tzinfo=UTC)
            age_seconds = (now - auth_time).total_seconds()
            if 0.0 <= age_seconds and int(age_seconds) <= reauth_window_seconds:
                return

        # Condition 2: Password + second factor
        if reauth_context.password and reauth_context.second_factor_code:
            pwd_cred = self._password_repo.get_password_credential(user_id)
            if pwd_cred is None or not self._password_hasher.verify(
                pwd_cred.password_hash, reauth_context.password
            ):
                raise MfaReauthRequiredError("Invalid password for re-authentication.")

            mfa_cred = self._mfa_repo.get_active_mfa_credential(user_id)
            if mfa_cred is None:
                raise MfaFactorNotFoundError(
                    "No active MFA factor for re-authentication."
                )

            # Try TOTP
            key_ring = self._settings.get_mfa_key_ring()
            aad = f"user:{user_id}:purpose:mfa_totp_active".encode()
            _, secret_base32 = SecretCipher.decrypt(
                key_ring, mfa_cred.encrypted_secret, aad
            )
            step = TotpManager.verify_code(
                secret_base32,
                reauth_context.second_factor_code,
                last_verified_step=mfa_cred.last_verified_step,
            )
            if step is not None:
                self._mfa_repo.advance_last_verified_step(mfa_cred.id, step)
                return

            # Try recovery code
            active_codes = self._mfa_repo.get_active_recovery_codes(
                user_id,
                mfa_credential_id=mfa_cred.id,
                for_update=True,
            )
            matched = None
            for code_rec in active_codes:
                if verify_recovery_code(
                    code_rec.code_hash,
                    reauth_context.second_factor_code,
                    hasher=self._password_hasher,
                ):
                    matched = code_rec
                    break

            if matched is not None:
                self._mfa_repo.consume_recovery_code(matched)
                return

            raise MfaReauthRequiredError(
                "Invalid second factor code for re-authentication."
            )

        raise MfaReauthRequiredError(
            "Re-authentication required: provide recent AAL2 session or current password and second factor."
        )

    def regenerate_recovery_codes(
        self,
        user_id: UUID,
        reauth_context: ReauthContext,
    ) -> list[str]:
        """Revoke existing recovery codes and generate 10 new single-use recovery codes.

        Requires recent re-authentication proof. Plaintext codes returned exactly once.
        """
        self._validate_reauth_context(user_id, reauth_context)

        user = self._identity_service.get_user(user_id, raise_if_missing=True)
        assert user is not None
        self._identity_service.ensure_account_can_authenticate(user)

        grants = self._identity_service.list_role_grants(user.id)
        if RoleCode.PLATFORM_ADMIN not in {g.role_code for g in grants}:
            raise InvalidCredentialsError(internal_reason="platform_admin_role_missing")

        mfa_cred = self._mfa_repo.get_active_mfa_credential(user.id, for_update=True)
        if mfa_cred is None:
            raise MfaFactorNotFoundError(
                "Cannot regenerate recovery codes: no active MFA factor found."
            )

        # Revoke old recovery codes
        self._mfa_repo.revoke_recovery_codes_for_credential(mfa_cred.id)

        # Generate new recovery codes
        pairs = generate_recovery_code_pairs(10, hasher=self._password_hasher)
        plaintexts = [p[0] for p in pairs]
        hashes = [p[1] for p in pairs]
        self._mfa_repo.create_recovery_codes(user.id, mfa_cred.id, hashes)

        return plaintexts

    def replace_mfa_factor(
        self,
        user_id: UUID,
        reauth_context: ReauthContext,
    ) -> MfaEnrollmentInitiated:
        """Replace the active MFA factor with a new one, invalidating outstanding challenges.

        Requires recent re-authentication proof.
        """
        self._validate_reauth_context(user_id, reauth_context)

        user = self._identity_service.get_user(user_id, raise_if_missing=True)
        assert user is not None
        self._identity_service.ensure_account_can_authenticate(user)

        grants = self._identity_service.list_role_grants(user.id)
        if RoleCode.PLATFORM_ADMIN not in {g.role_code for g in grants}:
            raise InvalidCredentialsError(internal_reason="platform_admin_role_missing")

        mfa_cred = self._mfa_repo.get_active_mfa_credential(user.id, for_update=True)
        if mfa_cred is None:
            raise MfaFactorNotFoundError("No active MFA factor to replace.")

        # Invalidate outstanding challenges
        self._mfa_repo.invalidate_outstanding_challenges(user_id=user.id)

        # Revoke recovery codes
        self._mfa_repo.revoke_recovery_codes_for_credential(mfa_cred.id)

        # Revoke existing MFA credential
        self._mfa_repo.revoke_mfa_credential(mfa_cred.id, reason="factor_replaced")

        # Find verified email identifier for enrollment
        identifiers = self._identity_service.repository.list_user_identifiers(user.id)
        verified_emails = [
            i
            for i in identifiers
            if i.identifier_type == IdentifierType.EMAIL and i.is_verified
        ]
        if not verified_emails:
            raise AuthError(
                "Cannot initiate MFA replacement: no verified email identifier found."
            )

        primary_email = next(
            (i for i in verified_emails if i.is_primary), verified_emails[0]
        )

        mfa_required = MfaRequired(
            user_id=user.id,
            verified_identifier_id=primary_email.id,
        )
        return self.initiate_mfa_enrollment(mfa_required)
