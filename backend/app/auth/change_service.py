"""Domain service for WP5-B authenticated password changes.

Orchestrates:
- Verification of current password via Argon2id.
- Password policy validation on proposed replacement password.
- Updating password hash and credential timestamps.
- Preserving the active caller session while revoking all other concurrent sessions.
- Invalidation of outstanding password reset tokens.
- Platform Admin AAL2 MFA assurance enforcement.
- Account status re-validation.
"""

from typing import Final

from sqlalchemy.orm import Session

from app.auth.contracts import (
    PasswordChangeResult,
    SecurityAuditLogger,
    SessionRevoker,
)
from app.auth.exceptions import (
    AssuranceLevelRequiredError,
    InvalidCredentialsError,
)
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.security import (
    PasswordHasher,
    validate_password_policy,
)
from app.identity import (
    AccountStatusBlockedError,
    AuthAssuranceLevel,
    AuthenticatedPrincipal,
    IdentityService,
    RoleCode,
)
from app.sessions.contracts import CurrentSessionContext

PASSWORD_CHANGE_ALLOWED_ROLES: Final[frozenset[RoleCode]] = frozenset(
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


class PasswordChangeService:
    """Orchestrates authenticated password change operations."""

    def __init__(
        self,
        session: Session,
        identity_service: IdentityService,
        password_repo: PasswordCredentialRepository,
        reset_token_repo: PasswordResetTokenRepository,
        password_hasher: PasswordHasher,
        *,
        session_revoker: SessionRevoker | None = None,
        audit_logger: SecurityAuditLogger | None = None,
    ) -> None:
        self._session = session
        self._identity_service = identity_service
        self._password_repo = password_repo
        self._reset_token_repo = reset_token_repo
        self._password_hasher = password_hasher
        self._session_revoker = session_revoker
        self._audit_logger = audit_logger

    def change_password(
        self,
        principal: AuthenticatedPrincipal,
        current_session: CurrentSessionContext,
        current_password: str,
        new_password: str,
    ) -> PasswordChangeResult:
        """Change password for an authenticated principal.

        Validates current password, updates to new hash, invalidates outstanding reset tokens,
        and revokes all other active sessions while preserving current_session.
        """
        # 1. Re-validate user account status and role eligibility
        user = self._identity_service.get_user(principal.user_id, raise_if_missing=True)
        assert user is not None
        try:
            self._identity_service.ensure_account_can_authenticate(user)
        except AccountStatusBlockedError as exc:
            raise InvalidCredentialsError(
                "Account is not eligible to change credentials."
            ) from exc

        grants = self._identity_service.list_role_grants(user.id)
        user_roles = frozenset(g.role_code for g in grants)
        if not (user_roles & PASSWORD_CHANGE_ALLOWED_ROLES):
            raise InvalidCredentialsError(
                "User does not hold a password-eligible role."
            )

        # 2. Enforce Platform Admin assurance requirements
        if RoleCode.PLATFORM_ADMIN in user_roles and (
            principal.assurance_level != AuthAssuranceLevel.AAL2
            or not principal.mfa_verified
        ):
            raise AssuranceLevelRequiredError(
                "Platform Administrator password changes require AAL2 MFA verification."
            )

        # 3. Retrieve existing credential and verify current password
        cred = self._password_repo.get_password_credential(user.id)
        if cred is None:
            self._password_hasher.verify_dummy(current_password)
            raise InvalidCredentialsError("Password credential not found for user.")

        if not self._password_hasher.verify(cred.password_hash, current_password):
            raise InvalidCredentialsError(internal_reason="current_password_mismatch")

        # 4. Validate new password against policy
        validate_password_policy(new_password)

        # 5. Hash new password with Argon2id and update credential timestamp
        new_hash = self._password_hasher.hash(new_password)
        self._password_repo.update_password_hash(user.id, new_hash)

        # 6. Revoke outstanding reset tokens for this user
        self._reset_token_repo.revoke_user_tokens(user.id)

        # 7. Revoke all user sessions EXCEPT current session via WP5-D contract
        if self._session_revoker is not None:
            self._session_revoker.revoke_user_sessions(
                user.id,
                reason="password_change",
                except_session_id=current_session.session_id,
            )

        # 8. Record audit log
        if self._audit_logger is not None:
            self._audit_logger.log_auth_event(
                "password_changed",
                user_id=user.id,
                details={"session_preserved": current_session.session_id},
            )

        return PasswordChangeResult(success=True)
