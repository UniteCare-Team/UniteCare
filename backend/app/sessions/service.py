"""Session management service orchestrating lifecycle, validation, and principal reconstruction."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentityRepository,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
)
from app.identity.contracts import AuthenticatedPrincipal
from app.identity.eligibility import is_unverified_email_login_eligible
from app.identity.exceptions import AccountStatusBlockedError, IdentityError
from app.sessions.contracts import (
    SessionHandoffResult,
    SessionMetadataDTO,
)
from app.sessions.enums import ClientType, SessionRevocationReason
from app.sessions.exceptions import (
    InvalidActiveScopeError,
    InvalidSessionTokenError,
    MissingTransportSinkError,
    MissingVerifiedIdentifierError,
    SessionExpiredError,
    SessionRevokedError,
)
from app.sessions.models import UserSession
from app.sessions.repository import SessionRepository
from app.sessions.tokens import compute_token_hash, generate_session_token
from app.sessions.transport import TokenTransportSink


def _utcnow() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """Ensure a datetime is timezone-aware in UTC (guards against SQLite naive datetimes)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


# High privilege roles requiring strict 2-hour idle / 12-hour absolute lifetime
_HIGH_PRIVILEGE_ROLES: frozenset[RoleCode] = frozenset(
    {RoleCode.PLATFORM_ADMIN, RoleCode.FINANCE_MANAGER}
)

# Government roles requiring 4-hour idle / 24-hour absolute lifetime
_GOV_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.GOVERNMENT_DISTRICT,
        RoleCode.GOVERNMENT_STATE,
        RoleCode.GOVERNMENT_CENTRAL,
    }
)


class SessionService:
    """Orchestrates session creation, validation, touch, and principal reconstruction."""

    def __init__(self, session: Session, settings: Settings | None = None) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._repo = SessionRepository(session)
        self._id_repo = IdentityRepository(session)
        self._id_service = IdentityService(session)

    def _resolve_session_durations(
        self,
        principal: AuthenticatedPrincipal,
        client_type: ClientType,
    ) -> tuple[timedelta, timedelta]:
        """Compute the strictest applicable idle timeout and absolute lifetime."""
        roles = principal.role_codes

        # Rule 1: High privilege roles enforce 2h idle / 12h absolute regardless of client
        if any(r in _HIGH_PRIVILEGE_ROLES for r in roles):
            return timedelta(hours=2), timedelta(hours=12)

        # Rule 2: Government roles enforce 4h idle / 24h absolute on Web
        if any(r in _GOV_ROLES for r in roles):
            return timedelta(hours=4), timedelta(hours=24)

        # Rule 3: Mobile field workers receive 30d idle / 90d absolute
        if client_type == ClientType.ANDROID:
            return timedelta(days=30), timedelta(days=90)

        # Rule 4: Standard Web users receive 24h idle / 7d absolute
        return timedelta(hours=24), timedelta(days=7)

    def issue_session(
        self,
        principal: AuthenticatedPrincipal,
        client_type: ClientType,
        transport_sink: TokenTransportSink,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
        active_scope: ScopeContext | None = None,
    ) -> SessionHandoffResult:
        """Issue a new session, stage the raw token into the sink, and return secret-free metadata."""
        if transport_sink is None:
            raise MissingTransportSinkError(
                "A valid TokenTransportSink is mandatory for session issuance."
            )

        if principal.verified_identifier_id is None:
            raise MissingVerifiedIdentifierError(
                "Cannot issue user session: AuthenticatedPrincipal must have a verified_identifier_id."
            )

        # Blocked accounts must never receive an active session
        if principal.status in (
            AccountStatus.SUSPENDED,
            AccountStatus.DEACTIVATED,
            AccountStatus.BANNED,
        ):
            raise SessionRevokedError(
                f"Cannot issue session for account in '{principal.status.value}' standing."
            )

        # A requested active scope must match a currently active role grant.
        # Do not trust principal.grants here because the supplied principal may be stale.
        if active_scope is not None:
            if not isinstance(active_scope, ScopeContext) or not isinstance(
                active_scope.scope_type, ScopeType
            ):
                raise InvalidActiveScopeError(
                    "The requested active scope has an invalid structure."
                )

            current_grants = self._id_service.list_role_grants(principal.user_id)
            if not any(grant.scope == active_scope for grant in current_grants):
                raise InvalidActiveScopeError(
                    "The user has no current active role grant for the requested scope."
                )

        idle_duration, absolute_duration = self._resolve_session_durations(
            principal, client_type
        )
        now = _utcnow()
        expires_at = now + idle_duration
        absolute_expires_at = now + absolute_duration

        raw_token = generate_session_token()
        token_hash = compute_token_hash(raw_token)

        scope_type_str = active_scope.scope_type.value if active_scope else None
        scope_id_val = active_scope.scope_id if active_scope else None
        jurisdiction_val = active_scope.jurisdiction_code if active_scope else None

        orig_method_str = (
            principal.original_auth_method.value
            if principal.original_auth_method
            else principal.auth_method.value
        )

        session_record = self._repo.create(
            user_id=principal.user_id,
            token_hash=token_hash,
            client_type=client_type.value,
            original_auth_method=orig_method_str,
            assurance_level=principal.assurance_level.value,
            mfa_verified=principal.mfa_verified,
            verified_identifier_id=principal.verified_identifier_id,
            authenticated_at=principal.authenticated_at,
            expires_at=expires_at,
            absolute_expires_at=absolute_expires_at,
            active_scope_type=scope_type_str,
            active_scope_id=scope_id_val,
            active_scope_jurisdiction_code=jurisdiction_val,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        # Stage raw token into private transport sink; published post-commit
        transport_sink.stage(raw_token)

        return SessionHandoffResult(
            session_id=session_record.id,
            user_id=session_record.user_id,
            auth_method="session",
            original_auth_method=orig_method_str,
            assurance_level=session_record.assurance_level,
            mfa_verified=session_record.mfa_verified,
        )

    def validate_session(
        self,
        raw_token: str,
        *,
        touch_threshold_seconds: int = 300,
    ) -> tuple[AuthenticatedPrincipal, UserSession]:
        """Validate an opaque session token and reconstruct the AuthenticatedPrincipal."""
        if not raw_token or not isinstance(raw_token, str):
            raise InvalidSessionTokenError("Invalid session token format.")

        token_hash = compute_token_hash(raw_token)
        session_record = self._repo.get_by_token_hash(token_hash)
        if session_record is None:
            raise InvalidSessionTokenError("Session not found or invalid token.")

        if session_record.is_revoked:
            raise SessionRevokedError(
                f"Session has been revoked ({session_record.revocation_reason or 'unknown reason'})."
            )

        if session_record.is_expired:
            raise SessionExpiredError("Session has expired.")

        # Verify authentication evidence
        identifier = self._id_repo.get_identifier_by_id(
            session_record.verified_identifier_id
        )
        if identifier is None:
            self._repo.revoke(
                session_record, reason=SessionRevocationReason.IDENTIFIER_DELETED
            )
            raise SessionRevokedError("Session authentication evidence was deleted.")

        if identifier.user_id != session_record.user_id:
            self._repo.revoke(
                session_record, reason=SessionRevocationReason.IDENTIFIER_MISMATCH
            )
            raise SessionRevokedError("Session authentication identifier mismatch.")

        allow_unverified_identifier = False
        if not identifier.is_verified:
            user = self._id_repo.get_user_by_id(session_record.user_id)
            grants = self._id_service.list_role_grants(session_record.user_id)
            user_roles = frozenset(g.role_code for g in grants)
            if (
                user is None
                or session_record.original_auth_method != AuthMethod.PASSWORD.value
                or not is_unverified_email_login_eligible(
                    self._session, user, identifier, user_roles
                )
            ):
                self._repo.revoke(
                    session_record, reason=SessionRevocationReason.IDENTIFIER_UNVERIFIED
                )
                raise SessionRevokedError(
                    "Session authentication identifier is no longer verified."
                )
            allow_unverified_identifier = True

        # Reconstruct canonical principal
        client_type = ClientType(session_record.client_type)
        active_scope: ScopeContext | None = None
        if session_record.active_scope_type:
            active_scope = ScopeContext(
                scope_type=ScopeType(session_record.active_scope_type),
                scope_id=session_record.active_scope_id,
                jurisdiction_code=session_record.active_scope_jurisdiction_code,
            )

        try:
            principal = self._id_service.build_authenticated_principal(
                user_id=session_record.user_id,
                auth_method=AuthMethod.SESSION,
                original_auth_method=AuthMethod(session_record.original_auth_method),
                assurance_level=AuthAssuranceLevel(session_record.assurance_level),
                mfa_verified=session_record.mfa_verified,
                verified_identifier=identifier,
                active_scope=active_scope,
                authenticated_at=_ensure_utc(session_record.authenticated_at)
                or _utcnow(),
                allow_unverified_identifier=allow_unverified_identifier,
            )
        except AccountStatusBlockedError as exc:
            self._repo.revoke(
                session_record, reason=SessionRevocationReason.ACCOUNT_BLOCKED
            )
            raise SessionRevokedError(f"Account standing blocks access: {exc}") from exc
        except IdentityError as exc:
            raise InvalidSessionTokenError(
                f"Failed to reconstruct principal: {exc}"
            ) from exc

        # Touch idle timer if threshold exceeded
        now = _utcnow()
        last_seen = _ensure_utc(session_record.last_seen_at)
        if (
            last_seen is not None
            and (now - last_seen).total_seconds() >= touch_threshold_seconds
        ):
            idle_duration, _ = self._resolve_session_durations(principal, client_type)
            self._repo.touch(session_record, idle_duration=idle_duration)

        return principal, session_record

    def revoke_session(
        self,
        session_id: UUID,
        *,
        reason: SessionRevocationReason | str,
        revoked_by_user_id: UUID | None = None,
    ) -> None:
        """Revoke a single session record by its ID."""
        session_record = self._repo.get_by_id(session_id)
        if session_record is None or session_record.is_revoked:
            return
        reason_str = (
            reason.value if isinstance(reason, SessionRevocationReason) else str(reason)
        )
        self._repo.revoke(
            session_record, reason=reason_str, revoked_by_user_id=revoked_by_user_id
        )

    def revoke_user_sessions(
        self,
        user_id: UUID,
        *,
        reason: SessionRevocationReason | str,
        revoked_by_user_id: UUID | None = None,
        except_session_id: UUID | None = None,
    ) -> int:
        """Revoke all active sessions for a user, optionally preserving one designated session."""
        reason_str = (
            reason.value if isinstance(reason, SessionRevocationReason) else str(reason)
        )
        return self._repo.revoke_all_for_user(
            user_id,
            reason=reason_str,
            revoked_by_user_id=revoked_by_user_id,
            except_session_id=except_session_id,
        )

    def get_session_metadata(self, session_id: UUID) -> SessionMetadataDTO | None:
        """Retrieve safe, internal session metadata without exposing token digests."""
        record = self._repo.get_by_id(session_id)
        if record is None:
            return None

        active_scope: ScopeContext | None = None
        if record.active_scope_type:
            active_scope = ScopeContext(
                scope_type=ScopeType(record.active_scope_type),
                scope_id=record.active_scope_id,
                jurisdiction_code=record.active_scope_jurisdiction_code,
            )

        return SessionMetadataDTO(
            session_id=record.id,
            user_id=record.user_id,
            client_type=ClientType(record.client_type),
            original_auth_method=AuthMethod(record.original_auth_method),
            assurance_level=AuthAssuranceLevel(record.assurance_level),
            mfa_verified=record.mfa_verified,
            verified_identifier_id=record.verified_identifier_id,
            verified_identifier_type=None,
            authenticated_at=record.authenticated_at,
            created_at=record.created_at,
            last_seen_at=record.last_seen_at,
            expires_at=record.expires_at,
            absolute_expires_at=record.absolute_expires_at,
            revoked_at=record.revoked_at,
            revocation_reason=record.revocation_reason,
            active_scope=active_scope,
            ip_address=record.ip_address,
            user_agent=record.user_agent,
        )
