"""Domain service orchestrating identity lifecycle, normalization, and principals.

Provides a unified interface consumed by WP5-B (passwords/MFA), WP5-C (OTP),
and WP5-D (sessions/authorization) without exposing raw ORM session mechanics.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.identity.contracts import (
    AuthenticatedPrincipal,
    RoleGrantDTO,
    ScopeContext,
)
from app.identity.enums import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.exceptions import (
    AccountStatusBlockedError,
    IdentifierNotFoundError,
    IdentifierNotVerifiedError,
    InvalidAuthMethodError,
    InvalidIdentifierError,
    UserNotFoundError,
)
from app.identity.models import UserAccount, UserIdentifier, UserRoleGrant
from app.identity.normalizers import (
    build_scope_key,
    normalize_identifier,
    validate_role_scope,
)
from app.identity.repository import IdentityRepository


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class IdentityService:
    """Identity domain service."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = IdentityRepository(session)

    @property
    def repository(self) -> IdentityRepository:
        """Access the underlying IdentityRepository."""
        return self._repo

    # ------------------------------------------------------------------
    # User Account Lifecycle
    # ------------------------------------------------------------------

    def create_user_with_identifier(
        self,
        identifier_type: IdentifierType | str,
        raw_identifier: str,
        *,
        status: AccountStatus = AccountStatus.ACTIVE,
        status_reason: str | None = None,
        full_name: str | None = None,
        is_verified: bool = False,
        is_primary: bool = True,
        verified_at: datetime | None = None,
    ) -> tuple[UserAccount, UserIdentifier]:
        """Create a new canonical UserAccount and register its initial identifier.

        Note: An unverified initial identifier will have is_primary=False until verified.
        """
        normalized_value = normalize_identifier(identifier_type, raw_identifier)
        resolved_type = IdentifierType(identifier_type)

        user = self._repo.create_user(
            status=status,
            status_reason=status_reason,
            full_name=full_name,
        )

        effective_primary = is_primary and is_verified

        identifier = self._repo.add_identifier(
            user_id=user.id,
            identifier_type=resolved_type,
            normalized_value=normalized_value,
            is_verified=is_verified,
            verified_at=verified_at,
            is_primary=effective_primary,
        )
        return user, identifier

    def get_user(
        self,
        user_id: UUID,
        *,
        raise_if_missing: bool = False,
    ) -> UserAccount | None:
        """Fetch a canonical user by UUID."""
        user = self._repo.get_user_by_id(user_id)
        if user is None and raise_if_missing:
            raise UserNotFoundError(f"User account '{user_id}' does not exist.")
        return user

    def update_account_status(
        self,
        user_id: UUID,
        new_status: AccountStatus,
        *,
        reason: str | None = None,
    ) -> UserAccount:
        """Update an account's lifecycle status."""
        user = self.get_user(user_id, raise_if_missing=True)
        assert user is not None
        return self._repo.update_user_status(user, new_status, reason=reason)

    def ensure_account_can_authenticate(self, user: UserAccount) -> None:
        """Verify that an account is eligible to authenticate.

        Raises:
            AccountStatusBlockedError: If the account is suspended, deactivated, or banned.
        """
        status = user.account_status
        if not status.allows_authentication:
            raise AccountStatusBlockedError(status)

    # ------------------------------------------------------------------
    # Identifier Resolution & Verification
    # ------------------------------------------------------------------

    def find_user_by_identifier(
        self,
        identifier_type: IdentifierType | str,
        raw_value: str,
        *,
        require_verified: bool = True,
    ) -> tuple[UserAccount, UserIdentifier] | None:
        """Look up a user and identifier record by channel and raw value.

        Args:
            identifier_type: Email or phone channel.
            raw_value: Raw input to be normalized according to channel rules.
            require_verified: When True (default for login), returns None if unverified.
        """
        normalized_value = normalize_identifier(identifier_type, raw_value)
        resolved_type = IdentifierType(identifier_type)

        identifier = self._repo.get_identifier(resolved_type, normalized_value)
        if identifier is None:
            return None

        if require_verified and not identifier.is_verified:
            return None

        user = identifier.user
        return user, identifier

    def register_identifier(
        self,
        user_id: UUID,
        identifier_type: IdentifierType | str,
        raw_value: str,
        *,
        is_verified: bool = False,
        make_primary: bool = False,
    ) -> UserIdentifier:
        """Normalize and attach a new login identifier to an existing account."""
        self.get_user(user_id, raise_if_missing=True)
        normalized_value = normalize_identifier(identifier_type, raw_value)
        resolved_type = IdentifierType(identifier_type)

        effective_primary = make_primary and is_verified

        return self._repo.add_identifier(
            user_id=user_id,
            identifier_type=resolved_type,
            normalized_value=normalized_value,
            is_verified=is_verified,
            is_primary=effective_primary,
        )

    def verify_identifier(
        self,
        identifier_id: UUID,
        *,
        make_primary: bool = False,
    ) -> UserIdentifier:
        """Mark an identifier as verified and optionally promote it to primary."""
        identifier = self._repo.get_identifier_by_id(identifier_id)
        if identifier is None:
            raise IdentifierNotFoundError(
                f"Identifier '{identifier_id}' does not exist."
            )
        return self._repo.mark_identifier_verified(
            identifier,
            make_primary=make_primary,
        )

    def promote_to_primary_identifier(
        self,
        user_id: UUID,
        identifier_id: UUID,
    ) -> UserIdentifier:
        """Set a verified identifier as the primary identifier for its channel."""
        identifier = self._repo.get_identifier_by_id(identifier_id)
        if identifier is None:
            raise IdentifierNotFoundError(
                f"Identifier '{identifier_id}' does not exist."
            )
        if not identifier.is_verified:
            raise IdentifierNotVerifiedError(
                "Cannot make an unverified identifier primary."
            )
        return self._repo.set_primary_identifier(user_id, identifier)

    # ------------------------------------------------------------------
    # Role & Scope Capabilities
    # ------------------------------------------------------------------

    def grant_role(
        self,
        user_id: UUID,
        role_code: RoleCode | str,
        scope_type: ScopeType | str,
        *,
        scope_id: UUID | None = None,
        jurisdiction_code: str | None = None,
        granted_by_user_id: UUID | None = None,
    ) -> UserRoleGrant:
        """Validate, compute canonical scope_key, and grant an active role."""
        self.get_user(user_id, raise_if_missing=True)
        resolved_role, resolved_scope = validate_role_scope(role_code, scope_type)
        _, clean_scope_id, clean_jurisdiction, scope_key = build_scope_key(
            resolved_scope,
            scope_id=scope_id,
            jurisdiction_code=jurisdiction_code,
        )

        return self._repo.add_role_grant(
            user_id=user_id,
            role_code=resolved_role,
            scope_type=resolved_scope,
            scope_id=clean_scope_id,
            jurisdiction_code=clean_jurisdiction,
            scope_key=scope_key,
            granted_by_user_id=granted_by_user_id,
        )

    def revoke_role(
        self,
        user_id: UUID,
        role_code: RoleCode | str,
        scope_type: ScopeType | str,
        *,
        scope_id: UUID | None = None,
        jurisdiction_code: str | None = None,
        revoked_by_user_id: UUID | None = None,
    ) -> UserRoleGrant | None:
        """Soft-revoke an active role grant matching the specified role and scope."""
        resolved_role, resolved_scope = validate_role_scope(role_code, scope_type)
        _, _, _, scope_key = build_scope_key(
            resolved_scope,
            scope_id=scope_id,
            jurisdiction_code=jurisdiction_code,
        )
        grant = self._repo.get_active_role_grant(user_id, resolved_role, scope_key)
        if grant is None:
            return None
        return self._repo.revoke_role_grant(
            grant,
            revoked_by_user_id=revoked_by_user_id,
        )

    def list_role_grants(self, user_id: UUID) -> tuple[RoleGrantDTO, ...]:
        """Return all active role grants for a user as immutable DTOs."""
        grants = self._repo.list_active_role_grants(user_id)
        dtos: list[RoleGrantDTO] = []
        for g in grants:
            dtos.append(
                RoleGrantDTO(
                    grant_id=g.id,
                    role_code=RoleCode(g.role_code),
                    scope=ScopeContext(
                        scope_type=ScopeType(g.scope_type),
                        scope_id=g.scope_id,
                        jurisdiction_code=g.jurisdiction_code,
                    ),
                    granted_at=g.granted_at,
                )
            )
        return tuple(dtos)

    # ------------------------------------------------------------------
    # Authenticated Principal Generation
    # ------------------------------------------------------------------

    def build_authenticated_principal(
        self,
        user_id: UUID,
        *,
        auth_method: AuthMethod = AuthMethod.PASSWORD,
        original_auth_method: AuthMethod | None = None,
        assurance_level: AuthAssuranceLevel = AuthAssuranceLevel.AAL1,
        mfa_verified: bool = False,
        verified_identifier: UserIdentifier | None = None,
        active_scope: ScopeContext | None = None,
        authenticated_at: datetime | None = None,
        allow_unverified_identifier: bool = False,
    ) -> AuthenticatedPrincipal:
        """Construct a verified AuthenticatedPrincipal for cross-WP5 handoff.

        Raises:
            UserNotFoundError: If user_id is unknown.
            AccountStatusBlockedError: If account status blocks authentication.
            InvalidIdentifierError: If verified_identifier does not belong to user_id
                or has an invalid shape.
            IdentifierNotVerifiedError: If verified_identifier is not marked verified
                and allow_unverified_identifier is False.
            InvalidAuthMethodError: If auth_method or original_auth_method combination
                is invalid or unsupported.
        """
        user = self.get_user(user_id, raise_if_missing=True)
        assert user is not None
        self.ensure_account_can_authenticate(user)

        grants = self.list_role_grants(user_id)

        identifier_id: UUID | None = None
        identifier_type: IdentifierType | None = None
        identifier_verified = True
        if verified_identifier is not None:
            if verified_identifier.user_id != user.id:
                raise InvalidIdentifierError(
                    "Supplied identifier does not belong to the requested user."
                )
            if not verified_identifier.is_verified and not allow_unverified_identifier:
                raise IdentifierNotVerifiedError("Supplied identifier is not verified.")
            if not isinstance(verified_identifier.id, UUID):
                raise InvalidIdentifierError(
                    "Supplied identifier has an invalid identifier ID."
                )
            try:
                identifier_type = IdentifierType(verified_identifier.identifier_type)
            except ValueError as exc:
                raise InvalidIdentifierError(
                    "Supplied identifier has an unsupported identifier type."
                ) from exc
            identifier_id = verified_identifier.id
            identifier_verified = bool(verified_identifier.is_verified)

        timestamp = authenticated_at or _utcnow()

        try:
            resolved_auth_method = AuthMethod(auth_method)
        except ValueError as exc:
            raise InvalidAuthMethodError(
                f"Unsupported authentication method: '{auth_method}'."
            ) from exc

        if resolved_auth_method == AuthMethod.SESSION:
            if original_auth_method is None:
                raise InvalidAuthMethodError(
                    "original_auth_method is mandatory when auth_method is SESSION."
                )
            try:
                resolved_original_method = AuthMethod(original_auth_method)
            except ValueError as exc:
                raise InvalidAuthMethodError(
                    f"Unsupported original authentication method: '{original_auth_method}'."
                ) from exc

            if resolved_original_method == AuthMethod.SESSION:
                raise InvalidAuthMethodError(
                    "SESSION cannot be used as original_auth_method."
                )
            if resolved_original_method not in (AuthMethod.PASSWORD, AuthMethod.OTP):
                raise InvalidAuthMethodError(
                    "original_auth_method for a SESSION principal must be PASSWORD or OTP."
                )
        else:
            if original_auth_method is None:
                resolved_original_method = resolved_auth_method
            else:
                try:
                    resolved_original_method = AuthMethod(original_auth_method)
                except ValueError as exc:
                    raise InvalidAuthMethodError(
                        f"Unsupported original authentication method: '{original_auth_method}'."
                    ) from exc

                if resolved_original_method == AuthMethod.SESSION:
                    raise InvalidAuthMethodError(
                        "SESSION cannot be used as original_auth_method."
                    )
                if resolved_original_method not in (
                    AuthMethod.PASSWORD,
                    AuthMethod.OTP,
                ):
                    raise InvalidAuthMethodError(
                        "original_auth_method must be PASSWORD or OTP."
                    )

        return AuthenticatedPrincipal(
            user_id=user.id,
            status=user.account_status,
            auth_method=resolved_auth_method,
            assurance_level=assurance_level,
            mfa_verified=mfa_verified,
            verified_identifier_id=identifier_id,
            verified_identifier_type=identifier_type,
            grants=grants,
            active_scope=active_scope,
            authenticated_at=timestamp,
            original_auth_method=resolved_original_method,
            identifier_verified=identifier_verified,
        )
