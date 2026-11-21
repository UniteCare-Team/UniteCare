"""Shared typed identity contracts exchanged across WP5 modules.

WP5-B (password/MFA), WP5-C (OTP), and WP5-D (sessions/authorization) share
these immutable principal and scope structures without duplicating schemas.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.identity.enums import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)


@dataclass(frozen=True, slots=True)
class ScopeContext:
    """Typed authorization scope context."""

    scope_type: ScopeType
    scope_id: UUID | None = None
    jurisdiction_code: str | None = None


@dataclass(frozen=True, slots=True)
class RoleGrantDTO:
    """Immutable view of an active role grant held by a user."""

    grant_id: UUID
    role_code: RoleCode
    scope: ScopeContext
    granted_at: datetime


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """Canonical verified identity principal handed between WP5-B/C and WP5-D.

    Password, OTP, and session verification flows all resolve to this same
    conceptual principal contract.

    A session-backed principal (auth_method=SESSION) preserves the assurance
    level (AAL1/AAL2), MFA state, and original authentication method established
    at primary login.

    Accounts with status=RESTRICTED may authenticate (is_restricted=True),
    signaling WP5-D to enforce read-only / remediation restrictions rather than
    unrestricted capability access.
    """

    user_id: UUID
    status: AccountStatus
    auth_method: AuthMethod
    assurance_level: AuthAssuranceLevel
    mfa_verified: bool
    verified_identifier_id: UUID | None
    verified_identifier_type: IdentifierType | None
    grants: tuple[RoleGrantDTO, ...]
    active_scope: ScopeContext | None
    authenticated_at: datetime
    original_auth_method: AuthMethod | None = None
    identifier_verified: bool = True

    @property
    def is_active(self) -> bool:
        """Return True if the account status is strictly active."""
        return self.status == AccountStatus.ACTIVE

    @property
    def is_restricted(self) -> bool:
        """Return True if the account is under capability restrictions.

        Restricted accounts may authenticate, but WP5-D authorization
        middleware must restrict access to agreed read-only and self-service
        remediation workflows.
        """
        return self.status.is_restricted

    @property
    def role_codes(self) -> frozenset[RoleCode]:
        """Return the set of distinct role codes granted to this principal."""
        return frozenset(grant.role_code for grant in self.grants)

    def has_role(
        self,
        role_code: RoleCode,
        scope: ScopeContext | None = None,
    ) -> bool:
        """Return True if the principal holds role_code (optionally in scope)."""
        for grant in self.grants:
            if grant.role_code != role_code:
                continue
            if scope is None or grant.scope == scope:
                return True
        return False
