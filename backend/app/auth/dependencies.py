"""FastAPI dependency injection providers for WP5-B authentication services.

Provides clean wiring of:
- Repositories, hashing primitives, and configuration.
- Domain services: PasswordAuthService, MfaService, PasswordResetService,
  PasswordChangeService, InvitationPasswordService.
- Consumer interfaces for WP5-D sessions, notifications, and security auditing.
"""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth.change_service import PasswordChangeService
from app.auth.contracts import (
    InvitationValidator,
    NotificationDispatcher,
    SecurityAuditLogger,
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
from app.auth.session_adapter import (
    WP5DSessionIssuerAdapter,
    WP5DSessionRevokerAdapter,
)
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.identity import AuthenticatedPrincipal, IdentityService
from app.sessions.contracts import CurrentSessionContext
from app.sessions.dependencies import (
    get_current_principal as get_wp5d_current_principal,
)
from app.sessions.dependencies import (
    get_current_session as get_wp5d_current_session,
)
from app.sessions.dependencies import (
    get_session_service as get_wp5d_session_service,
)
from app.sessions.service import SessionService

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
# WP5-D Session Integration
# ==============================================================================


def get_session_issuer(
    service: Annotated[SessionService, Depends(get_wp5d_session_service)],
) -> SessionIssuer:
    """Provide the real WP5-D session issuer through the WP5-B contract."""
    return WP5DSessionIssuerAdapter(service)


def get_session_revoker(
    service: Annotated[SessionService, Depends(get_wp5d_session_service)],
) -> SessionRevoker:
    """Provide the real WP5-D session revoker through the WP5-B contract."""
    return WP5DSessionRevokerAdapter(service)


_notification_dispatcher_instance: NotificationDispatcher | None = None
_audit_logger_instance: SecurityAuditLogger | None = None
_invitation_validator_instance: InvitationValidator | None = None


def get_notification_dispatcher() -> NotificationDispatcher | None:
    """FastAPI dependency for notification delivery interface."""
    return _notification_dispatcher_instance


def get_audit_logger() -> SecurityAuditLogger | None:
    """FastAPI dependency for security auditing interface."""
    return _audit_logger_instance


def get_invitation_validator(
    session: Annotated[Session, Depends(get_db)],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    settings: Annotated[Settings, Depends(get_settings)] = None,
) -> InvitationValidator | None:
    """FastAPI dependency for WP6 invitation validator interface."""
    if _invitation_validator_instance is not None:
        return _invitation_validator_instance
    from app.governance.dependencies import get_org_validator
    from app.governance.invitation_validator import WP6InvitationValidator

    org_validator = get_org_validator(
        session=session, settings=settings or get_settings()
    )
    return WP6InvitationValidator(
        session=session,
        identity_service=identity_service,
        org_validator=org_validator,
    )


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
    invitation_validator: Annotated[
        InvitationValidator | None, Depends(get_invitation_validator)
    ] = None,
    settings: Annotated[Settings, Depends(get_settings)] = None,
) -> InvitationPasswordService:
    """FastAPI dependency for InvitationPasswordService."""
    return InvitationPasswordService(
        session=session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=password_hasher,
        reset_token_repo=reset_token_repo,
        invitation_validator=invitation_validator,
        audit_logger=audit_logger,
        settings=settings,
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
    context: Annotated[CurrentSessionContext, Depends(get_wp5d_current_session)],
) -> CurrentSessionContext:
    """Return the validated WP5-D session context."""
    return context


def get_current_principal(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_wp5d_current_principal)],
) -> AuthenticatedPrincipal:
    """Return the principal reconstructed and validated by WP5-D."""
    return principal


def get_optional_principal(
    request: Request,
    session_service: Annotated[SessionService, Depends(get_wp5d_session_service)],
) -> AuthenticatedPrincipal | None:
    """Return the authenticated principal if a valid session cookie/bearer token is present, else None."""
    auth_header = request.headers.get("Authorization")
    raw_token: str | None = None
    if auth_header and auth_header.lower().startswith("bearer "):
        raw_token = auth_header.split(" ", 1)[1].strip()
    elif request.cookies.get("uc_session"):
        raw_token = request.cookies.get("uc_session")
    if not raw_token:
        return None
    try:
        principal, _session_record = session_service.validate_session(raw_token)
        return principal
    except Exception:  # noqa: BLE001
        return None
