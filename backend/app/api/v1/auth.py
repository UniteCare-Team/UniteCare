"""FastAPI authentication router for WP5-B email/password and Platform Admin MFA.

Exposes endpoints for:
- Email/password login with optional scope selection.
- Platform Admin TOTP enrollment and challenge verification.
- Single-use recovery code authentication and factor management.
- Password reset request and confirmation.
- Authenticated password change.
- NGO Administrator invitation password setup.
"""

import hmac
import logging
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.change_service import PasswordChangeService
from app.auth.contracts import (
    MfaAuthCompleted,
    MfaEnrollmentCompleted,
    MfaRequired,
    MfaVerificationFailed,
    PasswordAuthCompleted,
    ReauthContext,
    SecurityAuditLogger,
    SessionHandoffResult,
    SessionIssuer,
    SessionRevoker,
)
from app.auth.dependencies import (
    get_audit_logger,
    get_client_ip,
    get_current_principal,
    get_current_session_context,
    get_identity_service,
    get_invitation_password_service,
    get_mfa_repo,
    get_mfa_service,
    get_password_auth_service,
    get_password_change_service,
    get_password_hasher,
    get_password_repo,
    get_password_reset_service,
    get_rate_limiter,
    get_session_issuer,
    get_session_revoker,
)
from app.auth.exceptions import (
    AssuranceLevelRequiredError,
    DuplicateCredentialError,
    InvalidCredentialsError,
    InvitationError,
    MfaChallengeError,
    MfaFactorNotFoundError,
    MfaFactorRevokedError,
    MfaReauthRequiredError,
    PasswordPolicyViolationError,
    RateLimitExceededError,
    TokenInvalidOrExpiredError,
)
from app.auth.invitation_service import InvitationPasswordService
from app.auth.mfa_repository import MfaRepository
from app.auth.mfa_service import MfaService
from app.auth.rate_limit import RateLimiter
from app.auth.repository import PasswordCredentialRepository
from app.auth.reset_service import PasswordResetService
from app.auth.schemas import (
    BootstrapAdminRequest,
    BootstrapAdminResponse,
    BootstrapStatusResponse,
    InvitationSetupRequest,
    InvitationSetupResponse,
    MfaEnrollConfirmRequest,
    MfaEnrollConfirmResponse,
    MfaLoginVerifyRequest,
    MfaReauthContextSchema,
    MfaRecoveryVerifyRequest,
    MfaRegenerateCodesResponse,
    MfaVerifyResponse,
    PasswordChangeRequestSchema,
    PasswordChangeResponseSchema,
    PasswordLoginRequest,
    PasswordLoginResponse,
    PasswordResetConfirmSchema,
    PasswordResetGenericResponse,
    PasswordResetRequestSchema,
    SessionResponseSchema,
)
from app.auth.security import PasswordHasher
from app.auth.service import PasswordAuthService
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.identity import (
    AuthenticatedPrincipal,
    IdentifierType,
    IdentityService,
    InvalidIdentifierError,
    RoleCode,
    ScopeContext,
    ScopeType,
    normalize_email,
)
from app.identity.models import UserRoleGrant
from app.sessions.contracts import CurrentSessionContext
from app.sessions.enums import ClientType
from app.sessions.exceptions import SessionError
from app.sessions.tokens import generate_csrf_token
from app.sessions.transport import WebCookieTransportSink

router = APIRouter()
logger = logging.getLogger("unitecare.auth")


def _issue_web_session(
    principal: AuthenticatedPrincipal,
    session_issuer: SessionIssuer,
    session_revoker: SessionRevoker,
    response: Response,
    session: Session,
    settings: Settings,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> SessionHandoffResult:
    """Issue a Web session and publish its cookies only after database commit."""
    secret_key = settings.csrf_secret_key
    trusted_origins = settings.csrf_trusted_origins

    if (
        not isinstance(secret_key, str)
        or len(secret_key) < 32
        or not isinstance(trusted_origins, list)
        or not trusted_origins
        or any(
            not isinstance(origin, str) or not origin.strip()
            for origin in trusted_origins
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CSRF protection is not configured.",
        )

    sink = WebCookieTransportSink(response, max_age_seconds=1)

    try:
        try:
            handoff = session_issuer.issue_session(
                principal,
                client_type=ClientType.WEB,
                transport_sink=sink,
                ip_address=ip_address,
                user_agent=user_agent,
            )
        except TypeError:
            handoff = session_issuer.issue_session(
                principal,
                client_type=ClientType.WEB,
                transport_sink=sink,
            )

        if handoff.absolute_expires_at is None:
            raise RuntimeError(
                "Issued session did not include an absolute expiry timestamp."
            )

        expires_at = handoff.absolute_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)

        max_age_seconds = max(
            1,
            int((expires_at - datetime.now(UTC)).total_seconds()),
        )
        sink.set_max_age_seconds(max_age_seconds)

        csrf_token = generate_csrf_token(UUID(handoff.session_id), secret_key)

        # The session and its mandatory audit events commit before either cookie is published.
        session.commit()
    except Exception:
        sink.discard()
        session.rollback()
        raise

    try:
        sink.publish_after_commit()
        response.set_cookie(
            key="uc_csrf_token",
            value=csrf_token,
            max_age=max_age_seconds,
            httponly=False,
            secure=True,
            samesite="lax",
            path="/",
        )
    except Exception as exc:
        response.delete_cookie(
            key="uc_session",
            path="/",
            secure=True,
            httponly=True,
            samesite="lax",
        )
        response.delete_cookie(
            key="uc_csrf_token",
            path="/",
            secure=True,
            httponly=False,
            samesite="lax",
        )

        try:
            session_revoker.revoke_session(
                handoff.session_id,
                reason="security_rotation",
            )
            session.commit()
        except SQLAlchemyError, RuntimeError, SessionError:
            session.rollback()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to establish the authenticated session.",
        ) from exc

    return handoff


# ==============================================================================
# Platform Administrator Bootstrap Endpoints
# ==============================================================================


@router.get(
    "/bootstrap/status",
    response_model=BootstrapStatusResponse,
    summary="Check First-Time Platform Administrator Bootstrap Availability",
    status_code=status.HTTP_200_OK,
)
def get_bootstrap_status(
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BootstrapStatusResponse:
    """Check if the system requires first-time platform administrator setup.

    Returns bootstrap_available=True only when no platform administrators exist
    AND UNITECARE_BOOTSTRAP_SECRET is configured on the backend.
    Never exposes secrets, tokens, or private administrator data.
    """
    admin_grant = (
        session.query(UserRoleGrant)
        .filter(UserRoleGrant.role_code == RoleCode.PLATFORM_ADMIN.value)
        .first()
    )
    if admin_grant is not None:
        return BootstrapStatusResponse(
            bootstrap_available=False,
            reason="administrator_already_exists",
        )

    configured_secret = settings.bootstrap_secret
    if not configured_secret or len(configured_secret.strip()) < 32:
        return BootstrapStatusResponse(
            bootstrap_available=False,
            reason="bootstrap_secret_not_configured",
        )

    return BootstrapStatusResponse(
        bootstrap_available=True,
        reason=None,
    )


@router.post(
    "/bootstrap",
    response_model=BootstrapAdminResponse,
    summary="Bootstrap Initial Platform Administrator Account",
    status_code=status.HTTP_201_CREATED,
)
def bootstrap_platform_admin(
    payload: BootstrapAdminRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    password_repo: Annotated[PasswordCredentialRepository, Depends(get_password_repo)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    audit_logger: Annotated[SecurityAuditLogger | None, Depends(get_audit_logger)],
) -> BootstrapAdminResponse:
    """Bootstrap the very first Platform Administrator.

    Requirements:
    - Exactly one bootstrap execution permitted when no Platform Admin exists.
    - Protected by strong server-side secret (UNITECARE_BOOTSTRAP_SECRET).
    - Constant-time HMAC comparison.
    - Concurrency-safe via transaction isolation / advisory lock.
    - Requires strong password (at least 10 chars, uppercase, lowercase, numbers).
    - Enrolls mandatory TOTP MFA.
    - Records immutable security audit event.
    - Does not establish an automatic permanent session; requires login.
    """
    client_ip = get_client_ip(request)
    try:
        rate_limiter.check_limits(
            action="admin_bootstrap",
            client_ip=client_ip,
            target="bootstrap",
        )
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    # Permanent bootstrap disablement check: once a platform administrator exists,
    # bootstrap is permanently closed with 409 Conflict regardless of server secret configuration.
    existing_admin_grant = (
        session.query(UserRoleGrant)
        .filter(UserRoleGrant.role_code == RoleCode.PLATFORM_ADMIN.value)
        .first()
    )
    if existing_admin_grant is not None:
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Platform Administrator already exists. Initial bootstrap is no longer available and is permanently disabled.",
        )

    configured_secret = settings.bootstrap_secret
    if not configured_secret or len(configured_secret.strip()) < 32:
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Platform Administrator bootstrap is not configured on this server.",
        )

    if not hmac.compare_digest(
        payload.bootstrap_secret.strip().encode("utf-8"),
        configured_secret.strip().encode("utf-8"),
    ):
        logger.warning(
            "Platform admin bootstrap rejected: invalid secret from IP %s", client_ip
        )
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid bootstrap secret.",
        )

    # Concurrency guard: serialize on PostgreSQL via advisory xact lock
    if session.bind and session.bind.dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(849203847293847102)"))

    # Check if ANY Platform Admin role grant already exists in database (double-check under lock)
    existing_admin_grant_locked = (
        session.query(UserRoleGrant)
        .filter(UserRoleGrant.role_code == RoleCode.PLATFORM_ADMIN.value)
        .first()
    )
    if existing_admin_grant_locked is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Platform Administrator already exists. Initial bootstrap is no longer available and is permanently disabled.",
        )

    password = payload.password
    if (
        len(password) < 10
        or not any(c.isupper() for c in password)
        or not any(c.islower() for c in password)
        or not any(c.isdigit() for c in password)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 10 characters long and contain uppercase, lowercase, and numbers.",
        )

    try:
        cleaned_email = normalize_email(payload.email)
    except InvalidIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email format.",
        ) from exc

    existing_user_tuple = identity_service.find_user_by_identifier(
        IdentifierType.EMAIL, cleaned_email, require_verified=False
    )
    if existing_user_tuple is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    # 1. Create canonical user account with verified email identifier
    user, ident = identity_service.create_user_with_identifier(
        IdentifierType.EMAIL,
        cleaned_email,
        is_verified=True,
    )
    user.full_name = payload.full_name.strip()

    # 2. Grant PLATFORM_ADMIN role in PLATFORM scope
    identity_service.grant_role(
        user_id=user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )

    # 3. Create Argon2id password credential
    password_repo.create_password_credential(
        user_id=user.id,
        password_hash=password_hasher.hash(password),
    )

    # 4. Initiate mandatory TOTP MFA enrollment
    initiated = mfa_service.initiate_mfa_enrollment(
        MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    )

    # 5. Record immutable security audit event
    if audit_logger is not None:
        audit_logger.log_auth_event(
            "platform_admin_bootstrapped",
            user_id=user.id,
            details={"email": cleaned_email, "client_ip": client_ip},
        )
    logger.info(
        "Initial Platform Administrator account bootstrapped: user_id=%s email=%s",
        user.id,
        cleaned_email,
    )

    session.commit()

    return BootstrapAdminResponse(
        status="bootstrap_completed",
        message="Initial Platform Administrator established successfully. Proceed with MFA enrollment.",
        user_id=user.id,
        email=cleaned_email,
        mfa_required=True,
        enrollment_token=initiated.raw_token,
        totp_uri=initiated.totp_uri,
    )


# ==============================================================================
# Password Authentication Endpoints
# ==============================================================================


@router.post(
    "/login",
    response_model=PasswordLoginResponse,
    summary="Email and Password Authentication",
    status_code=status.HTTP_200_OK,
)
def login_with_password(
    payload: PasswordLoginRequest,
    request: Request,
    response: Response,
    auth_service: Annotated[PasswordAuthService, Depends(get_password_auth_service)],
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    mfa_repo: Annotated[MfaRepository, Depends(get_mfa_repo)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session_revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PasswordLoginResponse:
    """Authenticate a user using email and password.

    Issues an authenticated session for single-factor principals or initiates MFA for Platform Admins.
    """
    client_ip = get_client_ip(request)
    try:
        rate_limiter.check_limits(
            action="password_login",
            client_ip=client_ip,
            target=payload.email,
        )
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    scope = None
    if payload.scope is not None:
        scope = ScopeContext(
            scope_type=ScopeType(payload.scope.scope_type),
            scope_id=payload.scope.scope_id,
            jurisdiction_code=payload.scope.jurisdiction_code,
        )

    try:
        result = auth_service.authenticate_with_password(
            email=payload.email,
            password=payload.password,
            requested_scope=scope,
        )
    except InvalidCredentialsError as exc:
        logger.info("Password login rejected: reason=%s", exc.internal_reason)
        # Persist the failed login rate-limit counter so brute-force attempts are enforced
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        ) from exc

    # Valid credentials verified: clear target/IP failure counter so legitimate users
    # logging out and signing back in are not erroneously locked out.
    rate_limiter.reset_target_limit(
        action="password_login",
        client_ip=client_ip,
        target=payload.email,
    )

    # Case 1: Non-Platform Admin single-factor authentication complete
    if isinstance(result, PasswordAuthCompleted):
        handoff = _issue_web_session(
            result.principal,
            session_issuer,
            session_revoker,
            response,
            session,
            settings,
            ip_address=client_ip,
            user_agent=request.headers.get("User-Agent"),
        )
        return PasswordLoginResponse(
            status="authenticated",
            mfa_required=False,
            session=SessionResponseSchema(
                session_id=handoff.session_id,
                user_id=result.principal.user_id,
                assurance_level=result.principal.assurance_level.value,
                mfa_verified=result.principal.mfa_verified,
            ),
            message="Authentication successful.",
        )

    # Case 2: Platform Admin requires MFA
    assert isinstance(result, MfaRequired)
    active_cred = mfa_repo.get_active_mfa_credential(result.user_id)
    if active_cred is None:
        # Initial enrollment required
        enroll_init = mfa_service.initiate_mfa_enrollment(result)
        session.commit()
        return PasswordLoginResponse(
            status="mfa_required",
            mfa_required=True,
            enrollment_token=enroll_init.raw_token,
            totp_uri=enroll_init.totp_uri,
            message="Platform Administrator MFA enrollment required.",
        )

    # Normal MFA login challenge
    login_init = mfa_service.initiate_mfa_login(result)
    session.commit()
    return PasswordLoginResponse(
        status="mfa_required",
        mfa_required=True,
        challenge_token=login_init.challenge_token,
        message="Platform Administrator MFA verification challenge required.",
    )


# ==============================================================================
# Platform Admin MFA Endpoints
# ==============================================================================


@router.post(
    "/mfa/enroll/confirm",
    response_model=MfaEnrollConfirmResponse,
    summary="Confirm Platform Admin MFA Enrollment",
    status_code=status.HTTP_200_OK,
)
def confirm_mfa_enrollment(
    payload: MfaEnrollConfirmRequest,
    response: Response,
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session_revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MfaEnrollConfirmResponse:
    """Confirm initial TOTP enrollment with first 6-digit code and generate recovery codes."""
    try:
        result = mfa_service.confirm_mfa_enrollment(
            raw_token=payload.enrollment_token,
            totp_code=payload.totp_code,
        )
    except MfaChallengeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not eligible for MFA enrollment.",
        ) from exc

    if isinstance(result, MfaVerificationFailed):
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Verification failed. Remaining attempts: {result.remaining_attempts}",
        )

    assert isinstance(result, MfaEnrollmentCompleted)
    handoff = _issue_web_session(
        result.principal,
        session_issuer,
        session_revoker,
        response,
        session,
        settings,
    )
    return MfaEnrollConfirmResponse(
        success=True,
        session=SessionResponseSchema(
            session_id=handoff.session_id,
            user_id=result.principal.user_id,
            assurance_level=result.principal.assurance_level.value,
            mfa_verified=result.principal.mfa_verified,
        ),
        recovery_codes=result.recovery_codes,
        message="MFA enrolled successfully. Save your backup recovery codes securely.",
    )


@router.post(
    "/mfa/login/verify",
    response_model=MfaVerifyResponse,
    summary="Verify TOTP Login Challenge",
    status_code=status.HTTP_200_OK,
)
def verify_mfa_login(
    payload: MfaLoginVerifyRequest,
    response: Response,
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session_revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MfaVerifyResponse:
    """Verify normal TOTP login challenge code and issue AAL2 session."""
    try:
        result = mfa_service.verify_mfa_login(
            challenge_token=payload.challenge_token,
            totp_code=payload.totp_code,
        )
    except (MfaChallengeError, MfaFactorRevokedError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not eligible to authenticate.",
        ) from exc

    if isinstance(result, MfaVerificationFailed):
        session.commit()
        return MfaVerifyResponse(
            success=False,
            remaining_attempts=result.remaining_attempts,
            is_exhausted=result.is_exhausted,
            message=result.message,
        )

    assert isinstance(result, MfaAuthCompleted)
    handoff = _issue_web_session(
        result.principal,
        session_issuer,
        session_revoker,
        response,
        session,
        settings,
    )
    return MfaVerifyResponse(
        success=True,
        session=SessionResponseSchema(
            session_id=handoff.session_id,
            user_id=result.principal.user_id,
            assurance_level=result.principal.assurance_level.value,
            mfa_verified=result.principal.mfa_verified,
        ),
        message="MFA authentication successful.",
    )


@router.post(
    "/mfa/recovery/verify",
    response_model=MfaVerifyResponse,
    summary="Verify Backup Recovery Code",
    status_code=status.HTTP_200_OK,
)
def verify_mfa_recovery_code(
    payload: MfaRecoveryVerifyRequest,
    response: Response,
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session_revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MfaVerifyResponse:
    """Verify a single-use backup recovery code during MFA login challenge."""
    try:
        result = mfa_service.verify_mfa_recovery_code(
            challenge_token=payload.challenge_token,
            recovery_code=payload.recovery_code,
        )
    except (MfaChallengeError, MfaFactorRevokedError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not eligible to authenticate.",
        ) from exc

    if isinstance(result, MfaVerificationFailed):
        session.commit()
        return MfaVerifyResponse(
            success=False,
            remaining_attempts=result.remaining_attempts,
            is_exhausted=result.is_exhausted,
            message=result.message,
        )

    assert isinstance(result, MfaAuthCompleted)
    handoff = _issue_web_session(
        result.principal,
        session_issuer,
        session_revoker,
        response,
        session,
        settings,
    )
    return MfaVerifyResponse(
        success=True,
        session=SessionResponseSchema(
            session_id=handoff.session_id,
            user_id=result.principal.user_id,
            assurance_level=result.principal.assurance_level.value,
            mfa_verified=result.principal.mfa_verified,
        ),
        message="Recovery code accepted. MFA authentication successful.",
    )


@router.post(
    "/mfa/recovery/regenerate",
    response_model=MfaRegenerateCodesResponse,
    summary="Regenerate MFA Backup Recovery Codes",
    status_code=status.HTTP_200_OK,
)
def regenerate_recovery_codes(
    payload: MfaReauthContextSchema,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    session: Annotated[Session, Depends(get_db)],
) -> MfaRegenerateCodesResponse:
    """Regenerate 10 new recovery codes for the authenticated user, revoking prior codes."""
    reauth = ReauthContext(
        user_id=principal.user_id,
        password=payload.password,
        second_factor_code=payload.second_factor_code,
        aal2_authenticated_at=principal.authenticated_at
        if principal.mfa_verified
        else None,
    )
    try:
        new_codes = mfa_service.regenerate_recovery_codes(principal.user_id, reauth)
    except (MfaReauthRequiredError, MfaFactorNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    session.commit()
    return MfaRegenerateCodesResponse(
        recovery_codes=new_codes,
        message="New backup recovery codes generated successfully.",
    )


# ==============================================================================
# Password Reset Endpoints
# ==============================================================================


@router.post(
    "/password-reset/request",
    response_model=PasswordResetGenericResponse,
    summary="Request Password Reset Link",
    status_code=status.HTTP_200_OK,
)
def request_password_reset(
    payload: PasswordResetRequestSchema,
    request: Request,
    reset_service: Annotated[PasswordResetService, Depends(get_password_reset_service)],
    session: Annotated[Session, Depends(get_db)],
) -> PasswordResetGenericResponse:
    """Initiate a password reset request. Never discloses account existence."""
    client_ip = get_client_ip(request)
    try:
        result = reset_service.request_password_reset(
            email=payload.email,
            client_ip=client_ip,
        )
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    session.commit()
    return PasswordResetGenericResponse(
        success=result.success,
        message=result.message,
    )


@router.post(
    "/password-reset/confirm",
    response_model=PasswordResetGenericResponse,
    summary="Confirm Password Reset",
    status_code=status.HTTP_200_OK,
)
def confirm_password_reset(
    payload: PasswordResetConfirmSchema,
    reset_service: Annotated[PasswordResetService, Depends(get_password_reset_service)],
    session: Annotated[Session, Depends(get_db)],
) -> PasswordResetGenericResponse:
    """Confirm password reset using token and update account password."""
    try:
        result = reset_service.confirm_password_reset(
            raw_token=payload.token,
            new_password=payload.new_password,
        )
    except PasswordPolicyViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except TokenInvalidOrExpiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token is invalid, expired, or already used.",
        ) from exc

    session.commit()
    return PasswordResetGenericResponse(
        success=result.success,
        message=result.message,
    )


# ==============================================================================
# Authenticated Password Change Endpoint
# ==============================================================================


@router.post(
    "/password-change",
    response_model=PasswordChangeResponseSchema,
    summary="Authenticated Password Change",
    status_code=status.HTTP_200_OK,
)
def change_password(
    payload: PasswordChangeRequestSchema,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    current_session: Annotated[
        CurrentSessionContext, Depends(get_current_session_context)
    ],
    change_service: Annotated[
        PasswordChangeService, Depends(get_password_change_service)
    ],
    session: Annotated[Session, Depends(get_db)],
) -> PasswordChangeResponseSchema:
    """Change account password for an authenticated session."""
    try:
        result = change_service.change_password(
            principal=principal,
            current_session=current_session,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
    except PasswordPolicyViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password verification failed.",
        ) from exc
    except AssuranceLevelRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    session.commit()
    return PasswordChangeResponseSchema(
        success=result.success,
        message=result.message,
    )


# ==============================================================================
# NGO Administrator Invitation Endpoint
# ==============================================================================


@router.post(
    "/invitation/setup-password",
    response_model=InvitationSetupResponse,
    summary="Redeem NGO Administrator Invitation",
    status_code=status.HTTP_200_OK,
)
def setup_invited_password(
    payload: InvitationSetupRequest,
    invitation_service: Annotated[
        InvitationPasswordService, Depends(get_invitation_password_service)
    ],
    session: Annotated[Session, Depends(get_db)],
) -> InvitationSetupResponse:
    """Redeem an invitation token, initialize user password credential, and verify email."""
    try:
        result = invitation_service.setup_invited_password(
            raw_token=payload.token,
            password=payload.password,
        )
    except PasswordPolicyViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except DuplicateCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Password credential already exists for this user.",
        ) from exc
    except InvitationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation token is invalid, expired, or already used.",
        ) from exc

    session.commit()
    return InvitationSetupResponse(
        success=result.success,
        user_id=result.user_id,
        message=result.message,
    )
