"""FastAPI authentication router for WP5-B email/password and Platform Admin MFA.

Exposes endpoints for:
- Email/password login with optional scope selection.
- Platform Admin TOTP enrollment and challenge verification.
- Single-use recovery code authentication and factor management.
- Password reset request and confirmation.
- Authenticated password change.
- NGO Administrator invitation password setup.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.change_service import PasswordChangeService
from app.auth.contracts import (
    CurrentSessionContext,
    MfaAuthCompleted,
    MfaEnrollmentCompleted,
    MfaRequired,
    MfaVerificationFailed,
    PasswordAuthCompleted,
    ReauthContext,
    SessionIssuer,
)
from app.auth.dependencies import (
    get_client_ip,
    get_current_principal,
    get_current_session_context,
    get_invitation_password_service,
    get_mfa_repo,
    get_mfa_service,
    get_password_auth_service,
    get_password_change_service,
    get_password_reset_service,
    get_rate_limiter,
    get_session_issuer,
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
from app.auth.reset_service import PasswordResetService
from app.auth.schemas import (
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
from app.auth.service import PasswordAuthService
from app.database.session import get_db
from app.identity import (
    AuthenticatedPrincipal,
    ScopeContext,
    ScopeType,
)

router = APIRouter()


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
    auth_service: Annotated[PasswordAuthService, Depends(get_password_auth_service)],
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    mfa_repo: Annotated[MfaRepository, Depends(get_mfa_repo)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    session: Annotated[Session, Depends(get_db)],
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        ) from exc

    # Case 1: Non-Platform Admin single-factor authentication complete
    if isinstance(result, PasswordAuthCompleted):
        handoff = session_issuer.issue_session(result.principal)
        session.commit()
        return PasswordLoginResponse(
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
            mfa_required=True,
            enrollment_token=enroll_init.raw_token,
            totp_uri=enroll_init.totp_uri,
            message="Platform Administrator MFA enrollment required.",
        )

    # Normal MFA login challenge
    login_init = mfa_service.initiate_mfa_login(result)
    session.commit()
    return PasswordLoginResponse(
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
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session: Annotated[Session, Depends(get_db)],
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
    handoff = session_issuer.issue_session(result.principal)
    session.commit()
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
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session: Annotated[Session, Depends(get_db)],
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
    handoff = session_issuer.issue_session(result.principal)
    session.commit()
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
    mfa_service: Annotated[MfaService, Depends(get_mfa_service)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session: Annotated[Session, Depends(get_db)],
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
    handoff = session_issuer.issue_session(result.principal)
    session.commit()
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
