"""Domain service for WP5-B password reset workflows.

Orchestrates:
- Password reset request handling with account enumeration prevention.
- Cryptographically secure token generation and SHA-256 database storage.
- Rate limiting enforcement for request endpoints.
- Secure notification delivery of raw reset tokens.
- Reset token verification, atomic consumption, and concurrency serialization.
- Password policy validation and Argon2id re-credentialing.
- Revocation of all existing user sessions via WP5-D SessionRevoker.
- Invalidation of outstanding user reset tokens.
"""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy.orm import Session

from app.auth.contracts import (
    NotificationDispatcher,
    PasswordResetConfirmResult,
    PasswordResetRequestResult,
    SecurityAuditLogger,
    SessionRevoker,
)
from app.auth.exceptions import (
    TokenInvalidOrExpiredError,
)
from app.auth.rate_limit import RateLimiter
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.security import (
    PasswordHasher,
    hash_token,
    validate_password_policy,
)
from app.core.config import Settings, get_settings
from app.identity import (
    AccountStatusBlockedError,
    IdentifierType,
    IdentityService,
    InvalidIdentifierError,
    RoleCode,
    normalize_email,
)

PASSWORD_RESET_ALLOWED_ROLES: Final[frozenset[RoleCode]] = frozenset(
    {
        RoleCode.PLATFORM_ADMIN,
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.FINANCE_MANAGER,
        RoleCode.NEEDS_OFFICER,
        RoleCode.FIELD_COORDINATOR,
    }
)


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class PasswordResetService:
    """Orchestrates password reset requests and confirmations."""

    def __init__(
        self,
        session: Session,
        identity_service: IdentityService,
        password_repo: PasswordCredentialRepository,
        reset_token_repo: PasswordResetTokenRepository,
        password_hasher: PasswordHasher,
        *,
        session_revoker: SessionRevoker | None = None,
        notification_dispatcher: NotificationDispatcher | None = None,
        rate_limiter: RateLimiter | None = None,
        audit_logger: SecurityAuditLogger | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._identity_service = identity_service
        self._password_repo = password_repo
        self._reset_token_repo = reset_token_repo
        self._password_hasher = password_hasher
        self._session_revoker = session_revoker
        self._notification_dispatcher = notification_dispatcher
        self._rate_limiter = rate_limiter
        self._audit_logger = audit_logger
        self._settings = settings or get_settings()

    def request_password_reset(
        self,
        email: str,
        *,
        client_ip: str | None = None,
    ) -> PasswordResetRequestResult:
        """Process a password reset request without disclosing account existence.

        Never logs raw tokens or leaks account existence to public callers.
        """
        # 1. Enforce rate limiting if configured
        if self._rate_limiter is not None:
            self._rate_limiter.check_limits(
                action="password_reset_request",
                client_ip=client_ip,
                target=email,
            )

        generic_result = PasswordResetRequestResult(success=True)

        # 2. Normalize email format
        try:
            cleaned_email = normalize_email(email)
        except InvalidIdentifierError:
            self._password_hasher.verify_dummy("dummy_password_constant_time")
            return generic_result

        # 3. Resolve user by verified email identifier
        user_ident = self._identity_service.find_user_by_identifier(
            IdentifierType.EMAIL,
            cleaned_email,
            require_verified=True,
        )
        if user_ident is None:
            self._password_hasher.verify_dummy("dummy_password_constant_time")
            return generic_result

        user, identifier = user_ident

        # 4. Check account eligibility (blocked accounts cannot reset passwords)
        try:
            self._identity_service.ensure_account_can_authenticate(user)
        except AccountStatusBlockedError:
            self._password_hasher.verify_dummy("dummy_password_constant_time")
            return generic_result

        # 5. Confirm account has an eligible password-authentication role
        grants = self._identity_service.list_role_grants(user.id)
        user_roles = frozenset(g.role_code for g in grants)
        if not (user_roles & PASSWORD_RESET_ALLOWED_ROLES):
            self._password_hasher.verify_dummy("dummy_password_constant_time")
            return generic_result

        # 6. Revoke prior outstanding reset tokens for this user before issuing new one
        self._reset_token_repo.revoke_user_tokens(user.id, token_type="reset")

        # 7. Generate cryptographically secure random token and hash
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)
        ttl = getattr(self._settings, "password_reset_token_ttl_seconds", 900)
        expires_at = _utcnow() + timedelta(seconds=ttl)

        # 8. Persist token in database (SHA-256 hash only)
        self._reset_token_repo.create_token(
            user_id=user.id,
            verified_identifier_id=identifier.id,
            token_hash=token_hash,
            expires_at=expires_at,
            token_type="reset",
        )

        # 9. Deliver raw token via notification dispatcher (if configured)
        if self._notification_dispatcher is not None:
            self._notification_dispatcher.send_password_reset_email(
                user_id=user.id,
                email=cleaned_email,
                raw_token=raw_token,
                expires_at=expires_at,
            )

        # 10. Audit logging
        if self._audit_logger is not None:
            self._audit_logger.log_auth_event(
                "password_reset_requested",
                user_id=user.id,
                details={"verified_identifier_id": str(identifier.id)},
            )

        return generic_result

    def confirm_password_reset(
        self,
        raw_token: str,
        new_password: str,
    ) -> PasswordResetConfirmResult:
        """Confirm password reset using token and update user credentials.

        Invalidates all user sessions via WP5-D SessionRevoker and consumes the token.
        """
        # 1. Validate password policy first
        validate_password_policy(new_password)

        # 2. Hash supplied token and retrieve with row lock
        token_hash = hash_token(raw_token)
        token = self._reset_token_repo.get_by_hash(token_hash, for_update=True)

        if token is None or token.token_type != "reset":
            raise TokenInvalidOrExpiredError(
                "Password reset token is invalid or expired."
            )

        if token.is_consumed or token.is_expired:
            raise TokenInvalidOrExpiredError(
                "Password reset token is invalid or expired."
            )

        # 3. Re-verify user account eligibility
        user = self._identity_service.get_user(token.user_id, raise_if_missing=True)
        assert user is not None
        try:
            self._identity_service.ensure_account_can_authenticate(user)
        except AccountStatusBlockedError as exc:
            # Token cannot be redeemed if account is blocked
            raise TokenInvalidOrExpiredError(
                "Account is not eligible to authenticate."
            ) from exc

        # 4. Re-verify active role eligibility
        grants = self._identity_service.list_role_grants(user.id)
        user_roles = frozenset(g.role_code for g in grants)
        if not (user_roles & PASSWORD_RESET_ALLOWED_ROLES):
            raise TokenInvalidOrExpiredError("Account does not hold an eligible role.")

        # 5. Atomically consume the token (prevents concurrent race conditions)
        consumed = self._reset_token_repo.consume_token(token)
        if not consumed:
            raise TokenInvalidOrExpiredError(
                "Password reset token has already been consumed."
            )

        # 6. Hash replacement password and update credential
        new_hash = self._password_hasher.hash(new_password)
        self._password_repo.update_password_hash(user.id, new_hash)

        # 7. Revoke any other outstanding reset tokens for this user
        self._reset_token_repo.revoke_user_tokens(user.id, token_type="reset")

        # 8. Revoke ALL active user sessions via WP5-D contract
        if self._session_revoker is not None:
            self._session_revoker.revoke_user_sessions(
                user.id,
                reason="password_reset",
                except_session_id=None,
            )

        # 9. Audit event
        if self._audit_logger is not None:
            self._audit_logger.log_auth_event(
                "password_reset_completed",
                user_id=user.id,
            )

        return PasswordResetConfirmResult(success=True)
