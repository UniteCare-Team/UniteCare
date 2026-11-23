"""Integration adapters connecting WP5-B authentication to WP5-D sessions."""

from uuid import UUID

from app.auth.contracts import SessionHandoffResult
from app.identity.contracts import AuthenticatedPrincipal
from app.sessions.enums import ClientType, SessionRevocationReason
from app.sessions.service import SessionService
from app.sessions.transport import TokenTransportSink


class WP5DSessionIssuerAdapter:
    """Issue real WP5-D sessions through the WP5-B handoff contract."""

    def __init__(self, service: SessionService) -> None:
        self._service = service

    def issue_session(
        self,
        principal: AuthenticatedPrincipal,
        *,
        client_type: ClientType,
        transport_sink: TokenTransportSink,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> SessionHandoffResult:
        result = self._service.issue_session(
            principal,
            client_type=client_type,
            transport_sink=transport_sink,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        metadata = self._service.get_session_metadata(result.session_id)
        if metadata is None:
            raise RuntimeError("Issued session metadata could not be retrieved.")

        return SessionHandoffResult(
            session_id=str(result.session_id),
            principal=principal,
            expires_at=metadata.expires_at,
            transport_payload=None,
            absolute_expires_at=metadata.absolute_expires_at,
        )


class WP5DSessionRevokerAdapter:
    """Revoke real WP5-D sessions through the WP5-B revocation contract."""

    def __init__(self, service: SessionService) -> None:
        self._service = service

    def revoke_session(
        self,
        session_id: UUID | str,
        *,
        reason: str = "security_rotation",
    ) -> None:
        """Revoke one WP5-D session through the WP5-B contract."""
        parsed_session_id = (
            session_id if isinstance(session_id, UUID) else UUID(session_id)
        )

        if reason == "password_change":
            reason = SessionRevocationReason.PASSWORD_CHANGED.value

        try:
            revocation_reason = SessionRevocationReason(reason)
        except ValueError as exc:
            raise ValueError(
                f"Unsupported session revocation reason: {reason}"
            ) from exc

        self._service.revoke_session(
            parsed_session_id,
            reason=revocation_reason,
        )

    def revoke_user_sessions(
        self,
        user_id: UUID,
        *,
        reason: str = "security_rotation",
        except_session_id: UUID | str | None = None,
    ) -> int:
        # WP5-B compatibility: WP5-D uses "password_changed".
        if reason == "password_change":
            reason = SessionRevocationReason.PASSWORD_CHANGED.value

        try:
            revocation_reason = SessionRevocationReason(reason)
        except ValueError as exc:
            raise ValueError(
                f"Unsupported session revocation reason: {reason}"
            ) from exc

        if isinstance(except_session_id, UUID):
            parsed_except_session_id = except_session_id
        elif except_session_id is not None:
            parsed_except_session_id = UUID(except_session_id)
        else:
            parsed_except_session_id = None

        return self._service.revoke_user_sessions(
            user_id,
            reason=revocation_reason,
            except_session_id=parsed_except_session_id,
        )
