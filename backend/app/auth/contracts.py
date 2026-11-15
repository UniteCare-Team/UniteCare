"""Internal authentication result contracts for the WP5-B module.

These typed, immutable dataclasses represent primary password authentication
and MFA challenge/verification outcomes internally before session issuance (WP5-D).
Never serialize directly to API clients.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from app.identity.contracts import AuthenticatedPrincipal


@dataclass(frozen=True, slots=True)
class PasswordAuthCompleted:
    """Password authentication completed successfully for single-factor principal."""

    principal: AuthenticatedPrincipal


@dataclass(frozen=True, slots=True)
class MfaRequired:
    """Password verified for Platform Admin; second factor challenge required."""

    user_id: UUID
    verified_identifier_id: UUID


@dataclass(frozen=True, slots=True)
class MfaEnrollmentInitiated:
    """Initial MFA enrollment initiated for Platform Admin; pending TOTP verification."""

    raw_token: str
    totp_uri: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class MfaEnrollmentCompleted:
    """MFA enrollment completed; returns principal and one-time backup recovery codes."""

    principal: AuthenticatedPrincipal
    recovery_codes: list[str]


@dataclass(frozen=True, slots=True)
class MfaLoginInitiated:
    """Normal MFA login challenge initiated for Platform Admin."""

    challenge_token: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class MfaAuthCompleted:
    """MFA authentication completed successfully (via TOTP or recovery code)."""

    principal: AuthenticatedPrincipal


@dataclass(frozen=True, slots=True)
class MfaVerificationFailed:
    """MFA verification attempt failed; returned without raising exception to allow commit."""

    remaining_attempts: int
    is_exhausted: bool
    message: str = "Invalid MFA verification code."


@dataclass(frozen=True, slots=True)
class ReauthContext:
    """Trusted re-authentication proof for sensitive MFA factor management operations."""

    user_id: UUID
    password: str | None = None
    second_factor_code: str | None = None
    aal2_authenticated_at: datetime | None = None


type PasswordAuthResult = PasswordAuthCompleted | MfaRequired
type MfaEnrollmentConfirmResult = MfaEnrollmentCompleted | MfaVerificationFailed
type MfaVerifyResult = MfaAuthCompleted | MfaVerificationFailed


# ==============================================================================
# WP5-D Session Integration Contracts
# ==============================================================================


@dataclass(frozen=True, slots=True)
class SessionHandoffResult:
    """Result of WP5-D session issuance handed off to client transport sink."""

    session_id: str
    principal: AuthenticatedPrincipal
    expires_at: datetime | None = None
    transport_payload: dict[str, object] | None = None
    absolute_expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CurrentSessionContext:
    """Trusted session identity for the active request (consumed by WP5-B)."""

    session_id: str
    user_id: UUID
    client_type: str | None = None


@runtime_checkable
class SessionIssuer(Protocol):
    """Consumer interface for WP5-D session issuance."""

    def issue_session(
        self,
        principal: AuthenticatedPrincipal,
        *,
        client_type: str | None = None,
        transport_sink: object | None = None,
    ) -> SessionHandoffResult:
        """Issue a new session for an authenticated principal."""
        ...


@runtime_checkable
class SessionRevoker(Protocol):
    """Consumer interface for WP5-D session revocation."""

    def revoke_session(
        self,
        session_id: UUID | str,
        *,
        reason: str = "security_event",
    ) -> None:
        """Revoke one specific session by its ID."""
        ...

    def revoke_user_sessions(
        self,
        user_id: UUID,
        *,
        reason: str = "security_event",
        except_session_id: UUID | str | None = None,
    ) -> int:
        """Revoke all or other active sessions for a user."""
        ...


# ==============================================================================
# Shared Notification & Audit Contracts
# ==============================================================================


@runtime_checkable
class NotificationDispatcher(Protocol):
    """Interface for delivering sensitive authentication notifications (e.g. reset tokens)."""

    def send_password_reset_email(
        self,
        *,
        user_id: UUID,
        email: str,
        raw_token: str,
        expires_at: datetime,
    ) -> bool:
        """Dispatch a password reset link/token to the user's verified email."""
        ...


@runtime_checkable
class SecurityAuditLogger(Protocol):
    """Interface for logging sensitive security events."""

    def log_auth_event(
        self,
        event_name: str,
        *,
        user_id: UUID | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        """Record an immutable audit log entry."""
        ...


# ==============================================================================
# WP6 NGO Administrator Invitation Contracts
# ==============================================================================


@dataclass(frozen=True, slots=True)
class InvitationTokenData:
    """Validated metadata associated with an NGO Administrator invitation token."""

    user_id: UUID
    identifier_id: UUID
    email: str
    is_expired: bool = False
    is_consumed: bool = False
    organization_id: UUID | None = None
    branch_id: UUID | None = None
    role_code: str | None = None
    scope_type: str | None = None
    scope_id: UUID | None = None
    expires_at: datetime | None = None
    invitation_id: UUID | None = None


@runtime_checkable
class InvitationValidator(Protocol):
    """Consumer interface for validating and redeeming WP6 invitations."""

    def validate_invitation(self, raw_token: str) -> InvitationTokenData | None:
        """Validate invitation token and return associated metadata, or None if invalid."""
        ...

    def consume_invitation(self, raw_token: str) -> bool:
        """Atomically mark the invitation token as redeemed."""
        ...


# ==============================================================================
# Service Outcome Contracts
# ==============================================================================


@dataclass(frozen=True, slots=True)
class PasswordResetRequestResult:
    """Public generic response for password reset requests."""

    success: bool
    message: str = "If an account with this email exists and is eligible, password reset instructions have been sent."


@dataclass(frozen=True, slots=True)
class PasswordResetConfirmResult:
    """Public outcome for successful password reset completion."""

    success: bool
    message: str = "Password has been successfully reset. All existing sessions have been terminated."


@dataclass(frozen=True, slots=True)
class PasswordChangeResult:
    """Public outcome for authenticated password change."""

    success: bool
    message: str = "Password has been successfully changed. All other sessions have been terminated."


@dataclass(frozen=True, slots=True)
class InvitationSetupResult:
    """Outcome of initial password setup for an invited NGO administrator."""

    success: bool
    user_id: UUID
    verified_identifier_id: UUID
    message: str = "Account password successfully initialized and email verified."
