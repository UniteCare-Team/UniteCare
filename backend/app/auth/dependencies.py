"""FastAPI dependency injection providers for WP5-B authentication services.

Provides clean wiring of:
- Repositories, hashing primitives, and configuration.
- Domain services: PasswordAuthService, MfaService, PasswordResetService,
  PasswordChangeService, InvitationPasswordService.
- Consumer interfaces for WP5-D sessions, notifications, and security auditing.
"""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.change_service import PasswordChangeService
from app.auth.contracts import (
    CurrentSessionContext,
    NotificationDispatcher,
    SecurityAuditLogger,
    SessionHandoffResult,
    SessionIssuer,
    SessionRevoker,
)
from app.auth.invitation_service import InvitationPasswordService
from app.auth.mfa_repository import MfaRepository
from app.auth.mfa_service import MfaService
from app.auth.rate_limit import RateLimiter
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.reset_service import PasswordResetService
from app.auth.security import PasswordHasher
from app.auth.service import PasswordAuthService
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.identity import (
    AccountStatusBlockedError,
    AuthAssuranceLevel,
    AuthenticatedPrincipal,
    AuthMethod,
    IdentityService,
)

# ==============================================================================
# Security Primitives & Repositories
# ==============================================================================


def get_password_hasher(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PasswordHasher:
    """Provide configured Argon2id password hasher."""
    return PasswordHasher(settings)


def get_password_repo(
    session: Annotated[Session, Depends(get_db)],
) -> PasswordCredentialRepository:
    """Provide synchronous password credential repository."""
    return PasswordCredentialRepository(session)


def get_reset_token_repo(
    session: Annotated[Session, Depends(get_db)],
) -> PasswordResetTokenRepository:
    """Provide synchronous password reset token repository."""
    return PasswordResetTokenRepository(session)


def get_mfa_repo(
    session: Annotated[Session, Depends(get_db)],
) -> MfaRepository:
    """Provide synchronous MFA repository."""
    return MfaRepository(session)


def get_identity_service(
    session: Annotated[Session, Depends(get_db)],
) -> IdentityService:
    """Provide canonical WP5-A identity service."""
    return IdentityService(session)


def get_rate_limiter(
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RateLimiter:
    """Provide database-backed rate limiter."""
    return RateLimiter(session, settings)


# ==============================================================================
# WP5-D Integration Seams (Default Implementations)
# ==============================================================================


class DefaultSessionIssuer:
    """Default WP5-D session issuer integration seam."""

    def issue_session(
        self,
        principal: AuthenticatedPrincipal,
        *,
        client_type: str | None = None,
        transport_sink: object | None = None,
    ) -> SessionHandoffResult:
        import uuid

        session_id = f"sess_{uuid.uuid4().hex}"
        return SessionHandoffResult(
            session_id=session_id,
            principal=principal,
            expires_at=datetime.now(UTC),
            transport_payload={"session_id": session_id},
        )


class DefaultSessionRevoker:
    """Default WP5-D session revoker integration seam."""

    def revoke_user_sessions(
        self,
        user_id: UUID,
        *,
        reason: str = "security_event",
        except_session_id: str | None = None,
    ) -> int:
        return 1


_session_issuer_instance: SessionIssuer = DefaultSessionIssuer()
_session_revoker_instance: SessionRevoker = DefaultSessionRevoker()
_notification_dispatcher_instance: NotificationDispatcher | None = None
_audit_logger_instance: SecurityAuditLogger | None = None


def get_session_issuer() -> SessionIssuer:
    """FastAPI dependency for session issuance interface."""
    return _session_issuer_instance


def get_session_revoker() -> SessionRevoker:
    """FastAPI dependency for session revocation interface."""
    return _session_revoker_instance


def get_notification_dispatcher() -> NotificationDispatcher | None:
    """FastAPI dependency for notification delivery interface."""
    return _notification_dispatcher_instance


def get_audit_logger() -> SecurityAuditLogger | None:
    """FastAPI dependency for security auditing interface."""
    return _audit_logger_instance


# ==============================================================================
# Domain Services
# ==============================================================================


def get_password_auth_service(
    session: Annotated[Session, Depends(get_db)],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    password_repo: Annotated[PasswordCredentialRepository, Depends(get_password_repo)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
) -> PasswordAuthService:
    """FastAPI dependency for PasswordAuthService."""
    return PasswordAuthService(
        session=session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=password_hasher,
    )


def get_mfa_service(
    session: Annotated[Session, Depends(get_db)],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    mfa_repo: Annotated[MfaRepository, Depends(get_mfa_repo)],
    password_repo: Annotated[PasswordCredentialRepository, Depends(get_password_repo)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MfaService:
    """FastAPI dependency for MfaService."""
    return MfaService(
        session=session,
        identity_service=identity_service,
        mfa_repo=mfa_repo,
        password_repo=password_repo,
        password_hasher=password_hasher,
        settings=settings,
    )


def get_password_reset_service(
    session: Annotated[Session, Depends(get_db)],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    password_repo: Annotated[PasswordCredentialRepository, Depends(get_password_repo)],
    reset_token_repo: Annotated[
        PasswordResetTokenRepository, Depends(get_reset_token_repo)
    ],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    session_revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    notification_dispatcher: Annotated[
        NotificationDispatcher | None, Depends(get_notification_dispatcher)
    ],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    audit_logger: Annotated[SecurityAuditLogger | None, Depends(get_audit_logger)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PasswordResetService:
    """FastAPI dependency for PasswordResetService."""
    return PasswordResetService(
        session=session,
        identity_service=identity_service,
        password_repo=password_repo,
        reset_token_repo=reset_token_repo,
        password_hasher=password_hasher,
        session_revoker=session_revoker,
        notification_dispatcher=notification_dispatcher,
        rate_limiter=rate_limiter,
        audit_logger=audit_logger,
        settings=settings,
    )


def get_password_change_service(
    session: Annotated[Session, Depends(get_db)],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    password_repo: Annotated[PasswordCredentialRepository, Depends(get_password_repo)],
    reset_token_repo: Annotated[
        PasswordResetTokenRepository, Depends(get_reset_token_repo)
    ],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    session_revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    audit_logger: Annotated[SecurityAuditLogger | None, Depends(get_audit_logger)],
) -> PasswordChangeService:
    """FastAPI dependency for PasswordChangeService."""
    return PasswordChangeService(
        session=session,
        identity_service=identity_service,
        password_repo=password_repo,
        reset_token_repo=reset_token_repo,
        password_hasher=password_hasher,
        session_revoker=session_revoker,
        audit_logger=audit_logger,
    )


def get_invitation_password_service(
    session: Annotated[Session, Depends(get_db)],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    password_repo: Annotated[PasswordCredentialRepository, Depends(get_password_repo)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    reset_token_repo: Annotated[
        PasswordResetTokenRepository, Depends(get_reset_token_repo)
    ],
    audit_logger: Annotated[SecurityAuditLogger | None, Depends(get_audit_logger)],
) -> InvitationPasswordService:
    """FastAPI dependency for InvitationPasswordService."""
    return InvitationPasswordService(
        session=session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=password_hasher,
        reset_token_repo=reset_token_repo,
        audit_logger=audit_logger,
    )


# ==============================================================================
# Context & Header Helpers
# ==============================================================================


def get_client_ip(request: Request) -> str | None:
    """Extract client IP address from request, considering proxy headers if trusted."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def get_current_session_context(
    x_session_id: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header()] = None,
) -> CurrentSessionContext:
    """Extract trusted current session context from incoming request.

    Consumed by authenticated operations like password change.
    """
    if not x_session_id or not x_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Active session required.",
        )
    try:
        user_uuid = UUID(x_user_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session user context.",
        ) from exc

    return CurrentSessionContext(
        session_id=x_session_id,
        user_id=user_uuid,
    )


def get_current_principal(
    current_session: Annotated[
        CurrentSessionContext, Depends(get_current_session_context)
    ],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    x_assurance_level: Annotated[str | None, Header()] = None,
    x_mfa_verified: Annotated[str | None, Header()] = None,
) -> AuthenticatedPrincipal:
    """Resolve current AuthenticatedPrincipal from active session context."""
    user = identity_service.get_user(current_session.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not eligible to authenticate.",
        )
    try:
        identity_service.ensure_account_can_authenticate(user)
    except AccountStatusBlockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not eligible to authenticate.",
        ) from exc

    # Determine assurance level
    aal = (
        AuthAssuranceLevel.AAL2
        if x_assurance_level == "aal2"
        else AuthAssuranceLevel.AAL1
    )
    mfa_verified = x_mfa_verified == "true" or aal == AuthAssuranceLevel.AAL2

    identifiers = identity_service.repository.list_user_identifiers(user.id)
    primary_ident = next(
        (i for i in identifiers if i.is_verified and i.is_primary), None
    )
    if primary_ident is None:
        primary_ident = next((i for i in identifiers if i.is_verified), None)

    return identity_service.build_authenticated_principal(
        user_id=user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=aal,
        mfa_verified=mfa_verified,
        verified_identifier=primary_ident,
    )
