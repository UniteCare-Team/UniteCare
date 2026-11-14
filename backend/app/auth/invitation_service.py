"""Domain service for WP5-B invited NGO Administrator initial password setup.

Orchestrates:
- Validation of invitation tokens (either through WP6 invitation adapter or DB invitation tokens).
- Enforcement of email identifier association and single-use redemption.
- Password policy validation and Argon2id credential initialization.
- Verification of the associated email identifier via WP5-A IdentityService.
- Transaction atomicity without partial state corruption.
"""

from sqlalchemy.orm import Session

from app.auth.contracts import (
    InvitationSetupResult,
    InvitationValidator,
    SecurityAuditLogger,
)
from app.auth.exceptions import (
    DuplicateCredentialError,
    InvitationError,
)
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
    IdentifierType,
    IdentityService,
)


class InvitationPasswordService:
    """Orchestrates initial password creation for invited NGO administrators."""

    def __init__(
        self,
        session: Session,
        identity_service: IdentityService,
        password_repo: PasswordCredentialRepository,
        password_hasher: PasswordHasher,
        *,
        reset_token_repo: PasswordResetTokenRepository | None = None,
        invitation_validator: InvitationValidator | None = None,
        audit_logger: SecurityAuditLogger | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._identity_service = identity_service
        self._password_repo = password_repo
        self._password_hasher = password_hasher
        self._reset_token_repo = reset_token_repo or PasswordResetTokenRepository(
            session
        )
        self._invitation_validator = invitation_validator
        self._audit_logger = audit_logger
        self._settings = settings or get_settings()

    def setup_invited_password(
        self,
        raw_token: str,
        password: str,
    ) -> InvitationSetupResult:
        """Redeem an invitation token, initialize user password credential, and verify email.

        Atomic execution: failure raises domain exceptions and rolls back in caller transaction.
        """
        # 1. Validate proposed password against policy first
        validate_password_policy(password)

        user_id = None
        identifier_id = None

        # 2. Validate invitation token via injected validator or database repository
        if self._invitation_validator is not None:
            token_data = self._invitation_validator.validate_invitation(raw_token)
            if token_data is None or token_data.is_expired or token_data.is_consumed:
                raise InvitationError(
                    "Invitation token is invalid, expired, or already used."
                )
            user_id = token_data.user_id
            identifier_id = token_data.identifier_id
        else:
            if self._settings.is_production:
                raise InvitationError(
                    "Authoritative WP6 invitation service is not configured in production. Failing closed."
                )
            token_hash = hash_token(raw_token)
            token = self._reset_token_repo.get_by_hash(token_hash, for_update=True)
            if token is None or token.token_type != "invitation":
                raise InvitationError("Invitation token not found or invalid type.")
            if token.is_consumed or token.is_expired:
                raise InvitationError(
                    "Invitation token has expired or already been consumed."
                )
            user_id = token.user_id
            identifier_id = token.verified_identifier_id

        # 3. Verify target identifier exists and is of type EMAIL
        ident = self._identity_service.repository.get_identifier_by_id(identifier_id)
        if ident is None or ident.user_id != user_id:
            raise InvitationError(
                "Invitation identifier does not belong to the target user."
            )
        if ident.identifier_type != IdentifierType.EMAIL:
            raise InvitationError(
                "Invitation must be associated with an email identifier."
            )

        # 4. Check for existing credential conflict
        existing_cred = self._password_repo.get_password_credential(user_id)
        if existing_cred is not None:
            raise DuplicateCredentialError(
                f"Password credential already exists for invited user {user_id}."
            )

        # 5. Hash password and create password credential
        password_hash = self._password_hasher.hash(password)
        self._password_repo.create_password_credential(user_id, password_hash)

        # 6. Verify email identifier via WP5-A IdentityService
        self._identity_service.verify_identifier(identifier_id, make_primary=True)

        # 7. Consume invitation token to prevent replay
        if self._invitation_validator is not None:
            consumed = self._invitation_validator.consume_invitation(raw_token)
            if not consumed:
                raise InvitationError("Failed to redeem invitation token.")
        else:
            consumed = self._reset_token_repo.consume_token(token)
            if not consumed:
                raise InvitationError("Failed to redeem invitation token.")

        # 8. Record audit log
        if self._audit_logger is not None:
            self._audit_logger.log_auth_event(
                "invitation_password_initialized",
                user_id=user_id,
                details={"verified_identifier_id": str(identifier_id)},
            )

        return InvitationSetupResult(
            success=True,
            user_id=user_id,
            verified_identifier_id=identifier_id,
        )
