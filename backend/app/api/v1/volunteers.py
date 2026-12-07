"""API v1 endpoints for Complete Volunteer Onboarding, Applications, Direct Registration & Invitations."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.members.encryption import GovernmentIDStorageError
from app.members.schemas import (
    GovernmentIDMetadataResponse,
    GovernmentIDReviewRequest,
    MemberSummaryResponse,
)
from app.members.service import IdempotencyService, MemberDomainError
from app.onboarding.document_validation import (
    DocumentValidationError,
    sanitize_document_filename,
)
from app.onboarding.supabase_storage import StorageProviderError
from app.sessions.dependencies import get_current_principal, get_optional_principal
from app.volunteers.schemas import (
    BackgroundCheckUpdateRequest,
    DirectRegisterVolunteerRequest,
    DirectRegisterVolunteerResponse,
    EligibleVolunteerNgoItem,
    InlineSupportingDocumentInput,
    ResignMembershipRequest,
    VolunteerApplicationCreateRequest,
    VolunteerApplicationCreateResponse,
    VolunteerApplicationDetailResponse,
    VolunteerApplicationDocumentResponse,
    VolunteerApplicationListResponse,
    VolunteerApplicationReviewRequest,
    VolunteerApplicationSummaryResponse,
    VolunteerApplicationTrackRequest,
    VolunteerApplicationTrackResponse,
    VolunteerApplicationUpdateRequest,
    VolunteerDashboardSummaryResponse,
    VolunteerInvitationAcceptRequest,
    VolunteerInvitationAcceptResponse,
    VolunteerInvitationPublicLookupResponse,
)
from app.volunteers.service import VolunteerOnboardingService

router = APIRouter()


def get_volunteer_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> VolunteerOnboardingService:
    return VolunteerOnboardingService(session=db, settings=settings)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http(exc: MemberDomainError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def _build_private_document_response(
    *,
    content: bytes,
    mime_type: str,
    file_name: str,
    download: bool = False,
) -> Response:
    safe_name = sanitize_document_filename(file_name)
    disposition = "attachment" if download else "inline"
    return Response(
        content=content,
        media_type=mime_type,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
        },
    )


# ----------------------------------------------------------------------
# 1. Public Volunteer Onboarding Discovery & Config
# ----------------------------------------------------------------------


@router.get(
    "/volunteers/config",
    summary="Get configurable volunteer onboarding options (districts, skills, interests, safeguarding policy)",
)
def get_volunteer_onboarding_config(
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
) -> dict:
    return service.get_onboarding_config()


@router.get(
    "/volunteers/eligible-ngos",
    response_model=list[EligibleVolunteerNgoItem],
    summary="List verified and operational NGOs eligible for public volunteer applications",
)
def list_eligible_volunteer_ngos(
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    search: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[EligibleVolunteerNgoItem]:
    items = service.list_eligible_ngos_for_volunteers(search=search, limit=limit)
    return [EligibleVolunteerNgoItem(**item) for item in items]


# ----------------------------------------------------------------------
# 2. Route A — Public & Applicant Volunteer Application Lifecycle
# ----------------------------------------------------------------------


@router.post(
    "/volunteers/applications",
    response_model=VolunteerApplicationCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit or save draft of a public volunteer application (no email+password required)",
)
def create_volunteer_application(
    payload: VolunteerApplicationCreateRequest,
    request: Request,
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
    principal: Annotated[
        AuthenticatedPrincipal | None, Depends(get_optional_principal)
    ] = None,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> VolunteerApplicationCreateResponse | JSONResponse:
    idem = IdempotencyService(db)
    req_data = {
        "organization_id": str(payload.organization_id),
        "primary_phone": payload.primary_phone,
        "email": payload.email,
        "save_as_draft": payload.save_as_draft,
    }
    try:
        cached = idem.check(
            idempotency_key=idempotency_key,
            scope="volunteer_application_create",
            request_payload=req_data,
        )
        if cached is not None:
            return JSONResponse(status_code=cached[0], content=cached[1])

        result = service.create_volunteer_application(
            payload=payload,
            authenticated_user_id=principal.user_id if principal else None,
            ip_address=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
        resp_model = VolunteerApplicationCreateResponse(**result)
        idem.store(
            idempotency_key=idempotency_key,
            scope="volunteer_application_create",
            request_payload=req_data,
            response_status=status.HTTP_201_CREATED,
            response_body=resp_model.model_dump(mode="json"),
        )
        db.commit()
        return resp_model
    except StorageProviderError, DocumentValidationError:
        db.rollback()
        raise
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/volunteers/applications/track",
    response_model=VolunteerApplicationTrackResponse,
    summary="Track volunteer application status using reference code and primary phone",
)
def track_volunteer_application(
    payload: VolunteerApplicationTrackRequest,
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerApplicationTrackResponse:
    try:
        data = service.track_volunteer_application(
            application_code=payload.application_code,
            raw_phone=payload.primary_phone,
        )
        db.commit()
        return VolunteerApplicationTrackResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/volunteers/applications/mine",
    response_model=list[VolunteerApplicationSummaryResponse],
    summary="List authenticated user's own volunteer applications",
)
def list_my_volunteer_applications(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
) -> list[VolunteerApplicationSummaryResponse]:
    items = service.list_my_applications(principal.user_id)
    return [VolunteerApplicationSummaryResponse(**item) for item in items]


@router.get(
    "/volunteers/applications/{application_id}",
    response_model=VolunteerApplicationDetailResponse,
    summary="Get applicant's own volunteer application detail (authenticated owner or tracking token)",
)
def get_volunteer_application_detail(
    application_id: UUID,
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    principal: Annotated[
        AuthenticatedPrincipal | None, Depends(get_optional_principal)
    ] = None,
    tracking_token: Annotated[str | None, Header(alias="X-Tracking-Token")] = None,
) -> VolunteerApplicationDetailResponse:
    try:
        data = service.get_applicant_application_detail(
            application_id=application_id,
            principal=principal,
            tracking_token=tracking_token,
        )
        return VolunteerApplicationDetailResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.patch(
    "/volunteers/applications/{application_id}",
    response_model=VolunteerApplicationDetailResponse,
    summary="Edit permitted fields and resubmit when draft or additional info requested",
)
def update_volunteer_application(
    application_id: UUID,
    payload: VolunteerApplicationUpdateRequest,
    request: Request,
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
    principal: Annotated[
        AuthenticatedPrincipal | None, Depends(get_optional_principal)
    ] = None,
    tracking_token: Annotated[str | None, Header(alias="X-Tracking-Token")] = None,
) -> VolunteerApplicationDetailResponse:
    try:
        data = service.update_applicant_application(
            application_id=application_id,
            payload=payload,
            principal=principal,
            tracking_token=tracking_token,
            ip_address=_client_ip(request),
        )
        db.commit()
        return VolunteerApplicationDetailResponse(**data)
    except StorageProviderError, DocumentValidationError:
        db.rollback()
        raise
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/volunteers/applications/{application_id}/withdraw",
    response_model=VolunteerApplicationSummaryResponse,
    summary="Withdraw an open volunteer application",
)
def withdraw_volunteer_application(
    application_id: UUID,
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
    reason: Annotated[str | None, Query(max_length=500)] = None,
    principal: Annotated[
        AuthenticatedPrincipal | None, Depends(get_optional_principal)
    ] = None,
    tracking_token: Annotated[str | None, Header(alias="X-Tracking-Token")] = None,
) -> VolunteerApplicationSummaryResponse:
    try:
        data = service.withdraw_application(
            application_id=application_id,
            principal=principal,
            tracking_token=tracking_token,
            reason=reason,
        )
        db.commit()
        return VolunteerApplicationSummaryResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/volunteers/applications/{application_id}/documents",
    response_model=VolunteerApplicationDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload an encrypted supporting/qualification/guardian document to a volunteer application",
)
def upload_volunteer_application_document(
    application_id: UUID,
    payload: InlineSupportingDocumentInput,
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
    principal: Annotated[
        AuthenticatedPrincipal | None, Depends(get_optional_principal)
    ] = None,
    tracking_token: Annotated[str | None, Header(alias="X-Tracking-Token")] = None,
) -> VolunteerApplicationDocumentResponse:
    try:
        data = service.upload_application_document(
            application_id=application_id,
            doc_input=payload,
            principal=principal,
            tracking_token=tracking_token,
        )
        db.commit()
        return VolunteerApplicationDocumentResponse(**data)
    except StorageProviderError, DocumentValidationError:
        db.rollback()
        raise
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/volunteers/applications/{application_id}/documents/{document_id}/file",
    summary="Authorized decrypted preview/download stream for a volunteer application document",
)
def download_volunteer_application_document(
    application_id: UUID,
    document_id: UUID,
    request: Request,
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    principal: Annotated[
        AuthenticatedPrincipal | None, Depends(get_optional_principal)
    ] = None,
    tracking_token: Annotated[str | None, Header(alias="X-Tracking-Token")] = None,
    download: Annotated[bool, Query()] = False,
) -> Response:
    has_session_credential = bool(
        (request.headers.get("Authorization") or "")
        .strip()
        .lower()
        .startswith("bearer ")
        or request.cookies.get("uc_session")
    )
    if principal is None and has_session_credential and not tracking_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        content, mime_type, file_name = service.download_application_document(
            application_id=application_id,
            document_id=document_id,
            principal=principal,
            tracking_token=tracking_token,
        )
        return _build_private_document_response(
            content=content,
            mime_type=mime_type,
            file_name=file_name,
            download=download,
        )
    except StorageProviderError, GovernmentIDStorageError, DocumentValidationError:
        raise
    except MemberDomainError as exc:
        _raise_http(exc)


# ----------------------------------------------------------------------
# 3. Route C — Public Volunteer Invitation Lookup & OTP Acceptance
# ----------------------------------------------------------------------


@router.get(
    "/volunteers/invitations/lookup",
    response_model=VolunteerInvitationPublicLookupResponse,
    summary="Inspect a volunteer invitation code safely (masked phone, NGO/branch, expiry)",
)
def lookup_volunteer_invitation(
    invite_code: Annotated[str, Query(min_length=4, max_length=32)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerInvitationPublicLookupResponse:
    try:
        data = service.lookup_volunteer_invitation(invite_code)
        db.commit()
        return VolunteerInvitationPublicLookupResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/volunteers/invitations/accept",
    response_model=VolunteerInvitationAcceptResponse,
    summary="Accept a volunteer invitation with verified OTP (links existing account or creates new)",
)
def accept_volunteer_invitation(
    payload: VolunteerInvitationAcceptRequest,
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerInvitationAcceptResponse:
    try:
        data = service.accept_volunteer_invitation_with_otp(
            invite_code=payload.invite_code,
            challenge_id=payload.challenge_id,
            otp_code=payload.otp_code,
            full_name=payload.full_name,
        )
        db.commit()
        return VolunteerInvitationAcceptResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


# ----------------------------------------------------------------------
# 4. Volunteer Membership Resignation (Single Active Primary NGO Policy)
# ----------------------------------------------------------------------


@router.post(
    "/me/memberships/{membership_id}/resign",
    response_model=MemberSummaryResponse,
    summary="Formally resign from an active NGO membership (preserves history & independent roles)",
)
def resign_my_membership(
    membership_id: UUID,
    payload: ResignMembershipRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> MemberSummaryResponse:
    try:
        data = service.resign_membership(
            principal=principal,
            membership_id=membership_id,
            reason=payload.reason,
        )
        db.commit()
        return MemberSummaryResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


# ----------------------------------------------------------------------
# 5. NGO Admin Volunteer Management Dashboard, Review & Direct Registration
# ----------------------------------------------------------------------


@router.get(
    "/organizations/{organization_id}/volunteers/dashboard",
    response_model=VolunteerDashboardSummaryResponse,
    summary="Get real backend volunteer dashboard metrics scoped to NGO/branch",
)
def get_ngo_volunteer_dashboard(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
) -> VolunteerDashboardSummaryResponse:
    try:
        data = service.get_volunteer_dashboard_summary(
            principal=principal, organization_id=organization_id
        )
        return VolunteerDashboardSummaryResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/volunteers/applications",
    response_model=VolunteerApplicationListResponse,
    summary="List volunteer applications for authorized NGO/branch with search, filters, and pagination",
)
def list_ngo_volunteer_applications(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    search: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
    sort: Annotated[str, Query()] = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> VolunteerApplicationListResponse:
    try:
        data = service.list_organization_applications(
            principal=principal,
            organization_id=organization_id,
            search=search,
            status_filter=status_filter,
            branch_id=branch_id,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        return VolunteerApplicationListResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/volunteers/applications/{application_id}",
    response_model=VolunteerApplicationDetailResponse,
    summary="Get full volunteer application detail for authorized NGO/branch reviewer",
)
def get_ngo_volunteer_application_detail(
    organization_id: UUID,
    application_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
) -> VolunteerApplicationDetailResponse:
    try:
        data = service.get_organization_application_detail(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
        )
        return VolunteerApplicationDetailResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/volunteers/applications/{application_id}/government-id/file/{side}",
    summary="Stream decrypted volunteer application Government ID front/back for authorized NGO/branch reviewer",
)
def download_org_volunteer_application_gov_id(
    organization_id: UUID,
    application_id: UUID,
    side: str,
    request: Request,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
    download: Annotated[bool, Query()] = False,
) -> Response:
    try:
        content, mime_type, file_name = service.download_org_application_government_id(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
            side=side,
            ip_address=_client_ip(request),
        )
        db.commit()
        return _build_private_document_response(
            content=content,
            mime_type=mime_type,
            file_name=file_name,
            download=download,
        )
    except StorageProviderError, GovernmentIDStorageError, DocumentValidationError:
        db.rollback()
        raise
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/volunteers/applications/{application_id}/government-id/review",
    response_model=GovernmentIDMetadataResponse,
    summary="Human reviewer verification decision for a volunteer application's Government ID",
)
def review_org_volunteer_application_gov_id(
    organization_id: UUID,
    application_id: UUID,
    payload: GovernmentIDReviewRequest,
    request: Request,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> GovernmentIDMetadataResponse:
    try:
        data = service.review_org_application_government_id(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
            decision=payload.decision,
            notes=payload.notes,
            ip_address=_client_ip(request),
        )
        db.commit()
        return GovernmentIDMetadataResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/volunteers/applications/{application_id}/documents/{document_id}/file",
    summary="Stream decrypted supporting document for a volunteer application to authorized NGO/branch reviewer",
)
def download_org_volunteer_application_document(
    organization_id: UUID,
    application_id: UUID,
    document_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    download: Annotated[bool, Query()] = False,
) -> Response:
    try:
        content, mime_type, file_name = service.download_org_application_document(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
            document_id=document_id,
        )
        return _build_private_document_response(
            content=content,
            mime_type=mime_type,
            file_name=file_name,
            download=download,
        )
    except StorageProviderError, GovernmentIDStorageError, DocumentValidationError:
        raise
    except MemberDomainError as exc:
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/volunteers/applications/{application_id}/review",
    response_model=VolunteerApplicationDetailResponse,
    summary="Review volunteer application: mark under_review, request info, approve, or reject",
)
def review_ngo_volunteer_application(
    organization_id: UUID,
    application_id: UUID,
    payload: VolunteerApplicationReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerApplicationDetailResponse:
    try:
        data = service.review_application(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
            decision=payload.decision,
            branch_id=payload.branch_id,
            reason=payload.reason,
            internal_notes=payload.internal_notes,
        )
        db.commit()
        return VolunteerApplicationDetailResponse(**data)
    except StorageProviderError, DocumentValidationError:
        db.rollback()
        raise
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.patch(
    "/organizations/{organization_id}/volunteers/applications/{application_id}/background-check",
    response_model=VolunteerApplicationDetailResponse,
    summary="Update background/safeguarding check status (authorized NGO admin only)",
)
def update_volunteer_background_check(
    organization_id: UUID,
    application_id: UUID,
    payload: BackgroundCheckUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerApplicationDetailResponse:
    try:
        data = service.update_background_check(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
            new_status=payload.status,
            notes=payload.notes,
        )
        db.commit()
        return VolunteerApplicationDetailResponse(**data)
    except StorageProviderError, DocumentValidationError:
        db.rollback()
        raise
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/volunteers/direct-register",
    response_model=DirectRegisterVolunteerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Route B: NGO admin directly registers a volunteer (reuses existing person identity, no password)",
)
def direct_register_volunteer(
    organization_id: UUID,
    payload: DirectRegisterVolunteerRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[VolunteerOnboardingService, Depends(get_volunteer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> DirectRegisterVolunteerResponse:
    try:
        data = service.direct_register_volunteer(
            principal=principal,
            organization_id=organization_id,
            payload=payload,
        )
        db.commit()
        return DirectRegisterVolunteerResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)
