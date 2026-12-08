"""Mobile OTP Authentication API endpoints for UniteCare (WP5-C)."""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_principal
from app.auth.otp.eligibility import (
    DatabaseVolunteerEligibilityProvider,
    FailClosedVolunteerEligibilityProvider,
    VolunteerEligibilityProvider,
    get_membership_provider,
)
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
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal, ScopeContext
from app.identity.enums import RoleCode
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
from app.sessions.tokens import generate_csrf_token
from app.sessions.transport import MobileMemoryTokenSink, WebCookieTransportSink

router = APIRouter()

_WEB_OTP_DISALLOWED_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.PLATFORM_ADMIN,
        RoleCode.GOVERNMENT_DISTRICT,
        RoleCode.GOVERNMENT_STATE,
        RoleCode.GOVERNMENT_CENTRAL,
    }
)


def get_otp_service(db: Annotated[Session, Depends(get_db)]) -> OTPService:
    """Dependency providing an instance of OTPService with configured SMS provider and authoritative volunteer eligibility."""
    from app.auth.otp.delivery import (
        build_delivery_provider_from_settings,
        get_delivery_provider,
        is_delivery_provider_overridden,
    )
    from app.core.config import get_settings

    delivery = (
        get_delivery_provider()
        if is_delivery_provider_overridden()
        else build_delivery_provider_from_settings(get_settings())
    )
    configured_provider = get_membership_provider()
    membership_provider: VolunteerEligibilityProvider = (
        DatabaseVolunteerEligibilityProvider(db)
        if isinstance(configured_provider, FailClosedVolunteerEligibilityProvider)
        else configured_provider
    )
    return OTPService(
        session=db,
        delivery_provider=delivery,
        membership_provider=membership_provider,
    )


def _issue_web_otp_session(
    principal: AuthenticatedPrincipal,
    session_service: SessionService,
    response: Response,
    db: Session,
    settings: Settings,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> dict[str, Any]:
    """Commit OTP verification and Web cookie session together; publish cookies strictly post-commit."""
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
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CSRF protection is not configured.",
        )

    sink = WebCookieTransportSink(response, max_age_seconds=1)
    try:
        result = session_service.issue_session(
            principal,
            client_type=ClientType.WEB,
            transport_sink=sink,
            ip_address=ip_address,
            user_agent=user_agent,
            active_scope=principal.active_scope,
        )
        session_meta = session_service.get_session_metadata(result.session_id)
        if session_meta is None:
            raise RuntimeError("Issued session metadata could not be resolved.")
        expires_at = session_meta.absolute_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        max_age_seconds = max(
            1,
            int((expires_at - datetime.now(UTC)).total_seconds()),
        )
        sink.set_max_age_seconds(max_age_seconds)
        csrf_token = generate_csrf_token(result.session_id, secret_key)
        db.commit()
    except Exception:
        sink.discard()
        db.rollback()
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
    except Exception:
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
            session_service.revoke_session(
                result.session_id,
                reason=SessionRevocationReason.SECURITY_ROTATION,
            )
            db.commit()
        except SQLAlchemyError, RuntimeError, SessionError:
            db.rollback()
        raise

    return {
        "session_id": str(result.session_id),
        "auth_method": result.auth_method,
        "original_auth_method": result.original_auth_method,
        "assurance_level": result.assurance_level,
        "mfa_verified": result.mfa_verified,
    }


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
            locale=payload.locale,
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
    request: Request,
    response: Response,
    service: Annotated[OTPService, Depends(get_otp_service)],
    session_service: Annotated[SessionService, Depends(get_session_service)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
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
        service._session.commit()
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

    # OTP challenge consumption and session creation commit atomically.
    if payload.client_type == "web":
        user_roles = {g.role_code for g in principal.grants}
        if RoleCode.PLATFORM_ADMIN in user_roles:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform Administrators must sign in through the dedicated Platform Admin Portal with password and MFA.",
            )
        if user_roles & _WEB_OTP_DISALLOWED_ROLES:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account type is not eligible for NGO Portal web OTP authentication.",
            )

        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        try:
            session_data = _issue_web_otp_session(
                principal,
                session_service,
                response,
                db,
                settings,
                ip_address=ip_address,
                user_agent=user_agent,
            )
        except SessionError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Session issuance is temporarily unavailable.",
            ) from exc
        access_token: str | None = None
    else:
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

    # Enrich login response with member_code & membership_status when available
    member_code: str | None = None
    membership_status: str | None = None
    active_org_id = None
    active_branch_id = None
    try:
        from app.members.service import MemberService

        prof = MemberService(db).get_user_profile(principal.user_id)
        member_code = prof.get("member_code")
        memberships = prof.get("memberships") or []
        if memberships:
            primary_m = next(
                (m for m in memberships if m.get("status") == "active"),
                memberships[0],
            )
            membership_status = primary_m.get("status")
            active_org_id = primary_m.get("organization_id")
            active_branch_id = primary_m.get("branch_id")
    except Exception:  # noqa: BLE001, S110
        pass

    return OTPLoginResponse(
        status="ok",
        user_id=principal.user_id,
        auth_method=principal.auth_method.value,
        assurance_level=principal.assurance_level.value,
        mfa_verified=principal.mfa_verified,
        is_restricted=principal.is_restricted,
        roles=role_codes,
        member_code=member_code,
        membership_status=membership_status,
        active_organization_id=active_org_id,
        active_branch_id=active_branch_id,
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
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> OTPRegisterResponse | JSONResponse:
    """Register or acquire capabilities using a verified OTP challenge."""
    from app.identity.enums import RoleCode
    from app.members.enums import AccountCategory
    from app.members.service import IdempotencyService, MemberDomainError, MemberService

    idem = IdempotencyService(db)
    req_fingerprint = {
        "challenge_id": str(payload.challenge_id),
        "role_code": payload.role_code.value,
        "invite_code": payload.invite_code,
        "organization_id": str(payload.organization_id),
    }
    try:
        cached = idem.check(
            idempotency_key=idempotency_key,
            scope="otp_register",
            request_payload=req_fingerprint,
        )
        if cached is not None:
            return JSONResponse(status_code=cached[0], content=cached[1])
    except MemberDomainError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    is_volunteer_onboarding = payload.role_code == RoleCode.VOLUNTEER and (
        payload.invite_code is not None
        or payload.organization_id is not None
        or payload.account_category == AccountCategory.VOLUNTEER.value
    )

    try:
        user, identifier, principal = service.register_user_with_otp(
            challenge_id=payload.challenge_id,
            provided_otp=payload.otp_code,
            role_code=payload.role_code,
            scope_type=payload.scope_type,
            scope_id=payload.scope_id,
            jurisdiction_code=payload.jurisdiction_code,
            defer_volunteer_grant=is_volunteer_onboarding,
        )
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
        service._session.commit()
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

    # Persist worker profile, member_code, and optional invitation redemption / membership request
    member_code: str | None = None
    membership_status: str | None = None
    resolved_org_id = payload.organization_id
    resolved_branch_id = payload.branch_id
    if (
        payload.full_name
        or payload.account_category
        or payload.invite_code
        or payload.organization_id
        or payload.skills
        or payload.languages
    ):
        member_svc = MemberService(db)
        if (
            payload.account_category == AccountCategory.DONOR.value
            or payload.role_code == RoleCode.DONOR
        ):
            category = AccountCategory.DONOR
        elif (
            payload.account_category == AccountCategory.INDEPENDENT_WORKER.value
            or payload.role_code
            in (RoleCode.INDEPENDENT_SOCIAL_WORKER, RoleCode.FIELD_REPORTER)
        ):
            category = AccountCategory.INDEPENDENT_WORKER
        else:
            category = AccountCategory.VOLUNTEER
        try:
            profile = member_svc.ensure_worker_profile(
                user_id=user.id,
                account_category=category,
                full_name=payload.full_name,
                skills=payload.skills,
                languages=payload.languages,
                availability=payload.availability,
                experience_summary=payload.experience_summary,
                location_city=payload.location_city,
                location_state=payload.location_state,
                location_postal_code=payload.location_postal_code,
                emergency_contact_name=payload.emergency_contact_name,
                emergency_contact_phone=payload.emergency_contact_phone,
            )
            member_code = profile.member_code
            if payload.invite_code:
                mem = member_svc.redeem_volunteer_invitation(
                    user_id=user.id,
                    verified_phone=identifier.normalized_value,
                    invite_code=payload.invite_code,
                )
                membership_status = mem["status"]
                resolved_org_id = mem["organization_id"]
                resolved_branch_id = mem["branch_id"]
            elif payload.organization_id and is_volunteer_onboarding:
                mem = member_svc.create_mobile_membership_request(
                    user_id=user.id,
                    organization_id=payload.organization_id,
                    branch_id=payload.branch_id,
                    requested_role=RoleCode.VOLUNTEER.value,
                )
                membership_status = mem["status"]
                resolved_org_id = mem["organization_id"]
                resolved_branch_id = mem["branch_id"]
        except MemberDomainError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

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

    resp_model = OTPRegisterResponse(
        status="ok",
        user_id=user.id,
        identifier_id=identifier.id,
        phone=identifier.normalized_value,
        role_code=payload.role_code.value,
        scope_type=payload.scope_type.value,
        member_code=member_code,
        membership_status=membership_status,
        organization_id=resolved_org_id,
        branch_id=resolved_branch_id,
        session=session_data,
        access_token=access_token,
    )
    if idempotency_key:
        try:
            idem.store(
                idempotency_key=idempotency_key,
                scope="otp_register",
                request_payload=req_fingerprint,
                response_status=status.HTTP_201_CREATED,
                response_body=resp_model.model_dump(mode="json"),
            )
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
    return resp_model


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
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> OTPRequestResponse:
    """Request OTP to verify a new phone number for an authenticated user."""
    fingerprint = _extract_source_fingerprint(request)

    try:
        challenge = service.request_phone_change(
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
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> PhoneChangeResponse:
    """Verify phone change OTP and promote the new number."""
    try:
        identifier = service.verify_phone_change(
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
        service._session.commit()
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
