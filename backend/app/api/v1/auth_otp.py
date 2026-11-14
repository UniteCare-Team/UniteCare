"""Mobile OTP Authentication API endpoints for UniteCare (WP5-C)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session


from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_principal
from app.auth.otp.exceptions import (
    ChallengeAlreadyConsumedError,
    ChallengeExpiredError,
    ChallengeLockedError,
    ChallengeNotFoundError,
    InactiveNGOMembershipError,
    InvalidOTPError,
    InvalidPhoneError,
    InvalidRecoveryAuthorizationError,
    NGOMembershipUnavailableError,
    PrivilegedRoleAssignmentForbiddenError,
    RateLimitExceededError,
    RecoveryAuthorizationUnavailableError,
    ResendCooldownActiveError,
    SessionServiceUnavailableError,
    SMSDeliveryError,
)
from app.auth.otp.schemas import (
    OTPLoginResponse,
    OTPRegisterPayload,
    OTPRegisterResponse,
    OTPRequestPayload,
    OTPRequestResponse,
    OTPVerifyPayload,
    PhoneChangeRequestPayload,
    PhoneChangeResponse,
    PhoneChangeVerifyPayload,
    RecoveryRequestPayload,
    RecoveryVerifyPayload,
)
from app.auth.otp.service import OTPService
from app.database.session import get_db
from app.identity.contracts import ScopeContext
from app.identity.contracts import AuthenticatedPrincipal, ScopeContext
from app.identity.exceptions import (
    AccountStatusBlockedError,
    DuplicateIdentifierError,
    DuplicateRoleGrantError,
    UserNotFoundError,
)
from app.sessions.dependencies import get_session_service
from app.sessions.enums import ClientType, SessionRevocationReason
from app.sessions.exceptions import SessionError
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink

router = APIRouter()


def get_otp_service(db: Annotated[Session, Depends(get_db)]) -> OTPService:
    """Dependency providing an instance of OTPService."""
    return OTPService(session=db)


def get_current_authenticated_user_id(
    request: Request,
    x_user_id: Annotated[str | None, Header(alias="X-User-ID")] = None,
) -> UUID:
    """Extract authenticated user ID from request state or testing header.

    Fails closed when no authenticated identity is present.
    """
    # 1. Inspect request state populated by future WP5-D middleware
    principal = getattr(request.state, "principal", None)
    if principal is not None and hasattr(principal, "user_id"):
        return principal.user_id

    # 2. Support explicit test header when provided
    if x_user_id:
        try:
            return UUID(x_user_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-User-ID header format.",
            ) from exc

    # Fail closed: authenticated identity required
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authenticated session required for this operation. WP5-D integration required.",
    )
def _issue_android_session(
    principal: AuthenticatedPrincipal,
    session_service: SessionService,
    db: Session,
) -> tuple[dict[str, Any], str]:
    """Commit OTP work and WP5-D session together; release token only afterward."""
    sink = MobileMemoryTokenSink()

    try:
        result = session_service.issue_session(
            principal,
            client_type=ClientType.ANDROID,
            transport_sink=sink,
        )
        db.commit()
    except Exception:
        sink.discard()
        db.rollback()
        raise

    try:
        sink.publish_after_commit()
        access_token = sink.extract_token_for_response()
    except Exception:
        # Compensate if the database committed but token publication failed.
        try:
            session_service.revoke_session(
                result.session_id,
                reason=SessionRevocationReason.SECURITY_ROTATION,
            )
            db.commit()
        except SQLAlchemyError, RuntimeError, SessionError:
            db.rollback()
        raise

    metadata = {
        "session_id": str(result.session_id),
        "auth_method": result.auth_method,
        "original_auth_method": result.original_auth_method,
        "assurance_level": result.assurance_level,
        "mfa_verified": result.mfa_verified,
    }
    return metadata, access_token


def _extract_source_fingerprint(
    request: Request,
    payload_fingerprint: str | None = None,
) -> str | None:
    """Extract or derive client source fingerprint for rate limiting."""
    if payload_fingerprint:
        return payload_fingerprint.strip()
    client = request.client
    if client and client.host:
        return client.host
    return None


# ----------------------------------------------------------------------
# 1. Request OTP
# ----------------------------------------------------------------------


@router.post(
    "/request",
    response_model=OTPRequestResponse,
    status_code=status.HTTP_200_OK,
    summary="Request mobile OTP",
    description="Generate and transmit a cryptographically secure OTP code via SMS.",
)
def request_otp(
    payload: OTPRequestPayload,
    request: Request,
    response: Response,
    service: Annotated[OTPService, Depends(get_otp_service)],
) -> OTPRequestResponse:
    """Request a numeric OTP code for login, registration, phone change, or recovery."""
    fingerprint = _extract_source_fingerprint(
        request, payload.request_source_fingerprint
    )

    try:
        challenge, _account_eligible = service.request_otp(
            raw_phone=payload.phone,
            purpose=payload.purpose,
            request_source_fingerprint=fingerprint,
        )
        service._session.commit()
    except InvalidPhoneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ResendCooldownActiveError as exc:
        response.headers["Retry-After"] = str(exc.retry_after_seconds)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except RateLimitExceededError as exc:
        response.headers["Retry-After"] = str(exc.retry_after_seconds)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except DuplicateIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except AccountStatusBlockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except SMSDeliveryError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="SMS delivery provider failed to transmit OTP.",
        ) from exc

    # Anti-enumeration response: generic message returned regardless of account existence
    return OTPRequestResponse(
        status="ok",
        message="If the phone number is eligible, an OTP has been sent.",
        challenge_id=challenge.id,
        resend_cooldown_seconds=service._settings.otp_resend_cooldown_seconds,
        expires_in_seconds=service._settings.otp_expiry_seconds,
    )


# ----------------------------------------------------------------------
# 2. Login with OTP
# ----------------------------------------------------------------------


@router.post(
    "/login",
    response_model=OTPLoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Login with verified OTP",
    description="Authenticate an existing user using verified OTP and hand off to WP5-D for session issuance.",
)
def login_with_otp(
    payload: OTPVerifyPayload,
    service: Annotated[OTPService, Depends(get_otp_service)],
    session_service: Annotated[SessionService, Depends(get_session_service)],
    db: Annotated[Session, Depends(get_db)],
) -> OTPLoginResponse:
    """Verify OTP and authenticate the user."""
    active_scope: ScopeContext | None = None
    if payload.active_scope_type:
        active_scope = ScopeContext(
            scope_type=payload.active_scope_type,
            scope_id=payload.active_scope_id,
            jurisdiction_code=payload.active_jurisdiction_code,
        )

    try:
        principal = service.authenticate_login_with_otp(
            challenge_id=payload.challenge_id,
            provided_otp=payload.otp_code,
            active_scope=active_scope,
        )
        service._session.commit()
    except ChallengeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="OTP challenge not found.",
        ) from exc
    except ChallengeExpiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP challenge has expired. Please request a new code.",
        ) from exc
    except ChallengeLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="OTP challenge is locked due to maximum failed attempts.",
        ) from exc
    except ChallengeAlreadyConsumedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="OTP challenge has already been consumed or invalidated.",
        ) from exc
    except InvalidOTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OTP code. {exc.attempts_remaining} attempts remaining.",
        ) from exc
    except AccountStatusBlockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except InactiveNGOMembershipError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except NGOMembershipUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    # Session issuance delegated to WP5-D (fails closed if unconfigured)
    session_data: dict[str, Any] | None = None
    try:
        session_result = service.issue_session_for_principal(principal)
        session_data = {
            "session_id": str(session_result.session_id),
            "auth_method": session_result.auth_method,
            "original_auth_method": session_result.original_auth_method,
            "assurance_level": session_result.assurance_level,
            "mfa_verified": session_result.mfa_verified,
        }
    except SessionServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
    # OTP challenge consumption and session creation commit atomically.
    try:
        session_data, access_token = _issue_android_session(
            principal, session_service, db
        )
    except SessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session issuance is temporarily unavailable.",
        ) from exc

    role_codes = [g.role_code.value for g in principal.grants]

    return OTPLoginResponse(
        status="ok",
        user_id=principal.user_id,
        auth_method=principal.auth_method.value,
        assurance_level=principal.assurance_level.value,
        mfa_verified=principal.mfa_verified,
        is_restricted=principal.is_restricted,
        roles=role_codes,
        session=session_data,
        access_token=access_token,
    )


# ----------------------------------------------------------------------
# 3. Register with OTP
# ----------------------------------------------------------------------


@router.post(
    "/register",
    response_model=OTPRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register user with verified OTP",
    description="Create or attach independent worker / volunteer capabilities to a canonical identity.",
)
def register_with_otp(
    payload: OTPRegisterPayload,
    service: Annotated[OTPService, Depends(get_otp_service)],
    session_service: Annotated[SessionService, Depends(get_session_service)],
    db: Annotated[Session, Depends(get_db)],
) -> OTPRegisterResponse:
    """Register or acquire capabilities using a verified OTP challenge."""
    try:
        user, identifier, principal = service.register_user_with_otp(
            challenge_id=payload.challenge_id,
            provided_otp=payload.otp_code,
            role_code=payload.role_code,
            scope_type=payload.scope_type,
            scope_id=payload.scope_id,
            jurisdiction_code=payload.jurisdiction_code,
        )
        service._session.commit()
    except ChallengeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="OTP challenge not found.",
        ) from exc
    except ChallengeExpiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP challenge has expired.",
        ) from exc
    except ChallengeLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="OTP challenge is locked.",
        ) from exc
    except ChallengeAlreadyConsumedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="OTP challenge has already been consumed.",
        ) from exc
    except InvalidOTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OTP code. {exc.attempts_remaining} attempts remaining.",
        ) from exc
    except PrivilegedRoleAssignmentForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except DuplicateIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except DuplicateRoleGrantError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except InactiveNGOMembershipError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except NGOMembershipUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    # Session issuance delegated to WP5-D
    session_data: dict[str, Any] | None = None
    try:
        session_result = service.issue_session_for_principal(principal)
        session_data = {
            "session_id": str(session_result.session_id),
            "auth_method": session_result.auth_method,
            "original_auth_method": session_result.original_auth_method,
            "assurance_level": session_result.assurance_level,
            "mfa_verified": session_result.mfa_verified,
        }
    except SessionServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
    # Identity, role grant, OTP consumption and session commit atomically.
    try:
        session_data, access_token = _issue_android_session(
            principal, session_service, db
        )
    except SessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session issuance is temporarily unavailable.",
        ) from exc

    return OTPRegisterResponse(
        status="ok",
        user_id=user.id,
        identifier_id=identifier.id,
        phone=identifier.normalized_value,
        role_code=payload.role_code.value,
        scope_type=payload.scope_type.value,
        session=session_data,
        access_token=access_token,
    )


# ----------------------------------------------------------------------
# 4. Phone Change Request & Verification
# ----------------------------------------------------------------------


@router.post(
    "/phone-change/request",
    response_model=OTPRequestResponse,
    status_code=status.HTTP_200_OK,
    summary="Request phone change OTP",
    description="Initiate phone number update by creating an unverified identifier and sending an OTP.",
)
def request_phone_change(
    payload: PhoneChangeRequestPayload,
    request: Request,
    response: Response,
    service: Annotated[OTPService, Depends(get_otp_service)],
    user_id: Annotated[UUID, Depends(get_current_authenticated_user_id)],
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> OTPRequestResponse:
    """Request OTP to verify a new phone number for an authenticated user."""
    fingerprint = _extract_source_fingerprint(request)

    try:
        challenge = service.request_phone_change(
            user_id=user_id,
            user_id=principal.user_id,
            new_phone=payload.new_phone,
            request_source_fingerprint=fingerprint,
        )
        service._session.commit()
    except InvalidPhoneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ResendCooldownActiveError as exc:
        response.headers["Retry-After"] = str(exc.retry_after_seconds)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except RateLimitExceededError as exc:
        response.headers["Retry-After"] = str(exc.retry_after_seconds)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except DuplicateIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except SMSDeliveryError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="SMS delivery provider failed to transmit OTP.",
        ) from exc

    return OTPRequestResponse(
        status="ok",
        message="OTP code has been sent to the new phone number.",
        challenge_id=challenge.id,
        resend_cooldown_seconds=service._settings.otp_resend_cooldown_seconds,
        expires_in_seconds=service._settings.otp_expiry_seconds,
    )


@router.post(
    "/phone-change/verify",
    response_model=PhoneChangeResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify phone change OTP",
    description="Verify OTP for the new phone number and promote it to primary.",
)
def verify_phone_change(
    payload: PhoneChangeVerifyPayload,
    service: Annotated[OTPService, Depends(get_otp_service)],
    user_id: Annotated[UUID, Depends(get_current_authenticated_user_id)],
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> PhoneChangeResponse:
    """Verify phone change OTP and promote the new number."""
    try:
        identifier = service.verify_phone_change(
            user_id=user_id,
            user_id=principal.user_id,
            challenge_id=payload.challenge_id,
            provided_otp=payload.otp_code,
        )
        service._session.commit()
    except ChallengeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="OTP challenge not found or does not belong to the user.",
        ) from exc
    except ChallengeExpiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP challenge has expired.",
        ) from exc
    except ChallengeLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="OTP challenge is locked.",
        ) from exc
    except ChallengeAlreadyConsumedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="OTP challenge has already been consumed.",
        ) from exc
    except InvalidOTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OTP code. {exc.attempts_remaining} attempts remaining.",
        ) from exc

    return PhoneChangeResponse(
        status="ok",
        identifier_id=identifier.id,
        phone=identifier.normalized_value,
        is_primary=identifier.is_primary,
    )


# ----------------------------------------------------------------------
# 5. Account Recovery Request & Verification
# ----------------------------------------------------------------------


@router.post(
    "/recovery/request",
    response_model=OTPRequestResponse,
    status_code=status.HTTP_200_OK,
    summary="Request recovery OTP",
    description="Initiate authorized account recovery for a lost phone number.",
)
def request_recovery(
    payload: RecoveryRequestPayload,
    request: Request,
    response: Response,
    service: Annotated[OTPService, Depends(get_otp_service)],
) -> OTPRequestResponse:
    """Initiate account recovery with recovery authorization credentials."""
    fingerprint = _extract_source_fingerprint(request)

    try:
        challenge = service.request_account_recovery(
            user_id=payload.user_id,
            new_phone=payload.new_phone,
            recovery_token=payload.recovery_token,
            request_source_fingerprint=fingerprint,
        )
        service._session.commit()
    except InvalidPhoneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except RecoveryAuthorizationUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except InvalidRecoveryAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found.",
        ) from exc
    except ResendCooldownActiveError as exc:
        response.headers["Retry-After"] = str(exc.retry_after_seconds)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except RateLimitExceededError as exc:
        response.headers["Retry-After"] = str(exc.retry_after_seconds)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except DuplicateIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except SMSDeliveryError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="SMS delivery provider failed to transmit OTP.",
        ) from exc

    return OTPRequestResponse(
        status="ok",
        message="Recovery OTP sent to the new phone number.",
        challenge_id=challenge.id,
        resend_cooldown_seconds=service._settings.otp_resend_cooldown_seconds,
        expires_in_seconds=service._settings.otp_expiry_seconds,
    )


@router.post(
    "/recovery/verify",
    response_model=PhoneChangeResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify recovery OTP",
    description="Verify recovery OTP and commit phone update to the canonical identity.",
)
def verify_recovery(
    payload: RecoveryVerifyPayload,
    service: Annotated[OTPService, Depends(get_otp_service)],
) -> PhoneChangeResponse:
    """Verify recovery OTP and promote new phone to primary."""
    try:
        identifier = service.verify_account_recovery(
            user_id=payload.user_id,
            challenge_id=payload.challenge_id,
            provided_otp=payload.otp_code,
            recovery_token=payload.recovery_token,
        )
        service._session.commit()
    except ChallengeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery challenge not found or does not belong to the user.",
        ) from exc
    except ChallengeExpiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Recovery OTP challenge has expired.",
        ) from exc
    except ChallengeLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Recovery OTP challenge is locked.",
        ) from exc
    except ChallengeAlreadyConsumedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Recovery OTP challenge has already been consumed.",
        ) from exc
    except InvalidOTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OTP code. {exc.attempts_remaining} attempts remaining.",
        ) from exc
    except RecoveryAuthorizationUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except InvalidRecoveryAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    return PhoneChangeResponse(
        status="ok",
        identifier_id=identifier.id,
        phone=identifier.normalized_value,
        is_primary=identifier.is_primary,
    )
