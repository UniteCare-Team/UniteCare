"""Session handoff contract delegating session issuance to WP5-D.

WP5-C hands off the approved AuthenticatedPrincipal and never creates its own
parallel sessions table, tokens, or JWT framework.
Fails closed when WP5-D is not configured.
"""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid4

from app.auth.otp.exceptions import SessionServiceUnavailableError
from app.identity.contracts import AuthenticatedPrincipal


@dataclass(frozen=True, slots=True)
class SessionHandoffResult:
    """Represents a session record created by WP5-D."""

    session_id: UUID
    user_id: UUID
    auth_method: str
    original_auth_method: str
    assurance_level: str
    mfa_verified: bool


class SessionIssuer(Protocol):
    """Protocol for the external WP5-D session issuance service."""

    def issue_session(self, principal: AuthenticatedPrincipal) -> SessionHandoffResult:
        """Create a session for the authenticated principal.

        Raises:
            SessionServiceUnavailableError: If session service is unconfigured or unreachable.
        """
        ...


class FailClosedSessionIssuer:
    """Default session issuer that fails closed until WP5-D is integrated."""

    def issue_session(self, principal: AuthenticatedPrincipal) -> SessionHandoffResult:
        """Fail closed when WP5-D session service is not provided."""
        raise SessionServiceUnavailableError(
            "WP5-D session issuance service is not configured. Failing closed."
        )


class MockSessionIssuer:
    """Mock session issuer for testing WP5-D integration."""

    def __init__(self) -> None:
        self.issued_sessions: list[AuthenticatedPrincipal] = []
        self.is_available: bool = True

    def issue_session(self, principal: AuthenticatedPrincipal) -> SessionHandoffResult:
        """Record the handoff and return simulated session metadata."""
        if not self.is_available:
            raise SessionServiceUnavailableError(
                "WP5-D session service is unreachable."
            )

        self.issued_sessions.append(principal)
        return SessionHandoffResult(
            session_id=uuid4(),
            user_id=principal.user_id,
            auth_method=principal.auth_method.value,
            original_auth_method=(
                principal.original_auth_method.value
                if principal.original_auth_method
                else principal.auth_method.value
            ),
            assurance_level=principal.assurance_level.value,
            mfa_verified=principal.mfa_verified,
        )


_default_session_issuer: SessionIssuer = FailClosedSessionIssuer()


def get_session_issuer() -> SessionIssuer:
    """Return the configured session issuer."""
    return _default_session_issuer


def set_session_issuer(issuer: SessionIssuer) -> None:
    """Set the active session issuer (used in testing or WP5-D integration)."""
    global _default_session_issuer
    _default_session_issuer = issuer
