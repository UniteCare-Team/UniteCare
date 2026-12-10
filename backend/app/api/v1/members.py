"""API v1 endpoints for Members, Volunteer Invitations, Government ID KYC, Independent Worker Profiles & Field Submissions."""

from __future__ import annotations

import base64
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

from app.auth.dependencies import get_current_principal
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.members.encryption import GovernmentIDStorageError
from app.members.schemas import (
    AssignmentCancelRequest,
    AssignmentCompleteRequest,
    AssignmentDeclineRequest,
    AssignmentProgressUpdateRequest,
    AssignmentReassignRequest,
    AvailabilityStatusResponse,
    AvailabilityUpdateRequest,
    FieldSubmissionCreateRequest,
    FieldSubmissionResponse,
    FieldSubmissionReviewRequest,
    GovernmentIDMetadataResponse,
    GovernmentIDReviewRequest,
    GovernmentIDUploadRequest,
    MemberAuditLogResponse,
    MemberListResponse,
    MemberSummaryResponse,
    MemberUpdateRequest,
    MobileMembershipRequestCreate,
    OrganizationAssignmentDetailResponse,
    OrganizationAssignmentListResponse,
    RecoveryAuthorizeRequest,
    RecoveryAuthorizeResponse,
    RequestCorrectionPayload,
    UserProfileResponse,
    VolunteerAssignmentResponse,
    VolunteerInvitationCreateRequest,
    VolunteerInvitationRedeemRequest,
    VolunteerInvitationResponse,
    VolunteerTaskAssignmentActionResponse,
    VolunteerTaskAssignmentCreateRequest,
    VolunteerTaskAssignmentListResponse,
    VolunteerTaskAssignmentResponse,
    WorkerProfileUpdateRequest,
)
from app.members.service import (
    IdempotencyService,
    MemberDomainError,
    MemberService,
)
from app.onboarding.document_validation import CANONICAL_MIME_TO_DEFAULT_EXTENSION
from app.onboarding.supabase_storage import StorageProviderError

router = APIRouter()


def get_member_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MemberService:
    return MemberService(session=db, settings=settings)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http(exc: MemberDomainError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


# ----------------------------------------------------------------------
# 1. Authenticated Mobile User Profile, Member ID & Assignments
# ----------------------------------------------------------------------


@router.get(
    "/me/profile",
    response_model=UserProfileResponse,
    summary="Get authenticated user profile and member ID",
)
def get_my_profile(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> UserProfileResponse:
    try:
        data = service.get_user_profile(principal.user_id)
        return UserProfileResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.patch(
    "/me/profile",
    response_model=UserProfileResponse,
    summary="Update volunteer or independent worker profile",
)
def update_my_profile(
    payload: WorkerProfileUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> UserProfileResponse:
    try:
        from app.members.enums import AccountCategory

        roles = {g.role_code.value for g in principal.grants}
        if "donor" in roles and not (
            roles & {"volunteer", "independent_social_worker", "field_reporter"}
        ):
            category = AccountCategory.DONOR
        elif roles & {"independent_social_worker", "field_reporter"}:
            category = AccountCategory.INDEPENDENT_WORKER
        else:
            category = AccountCategory.VOLUNTEER
        service.ensure_worker_profile(
            user_id=principal.user_id,
            account_category=category,
            **payload.model_dump(exclude_unset=True),
        )
        db.commit()
        return UserProfileResponse(**service.get_user_profile(principal.user_id))
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/me/availability",
    response_model=AvailabilityStatusResponse,
    summary="Get authenticated volunteer's authoritative availability and assignment lock status",
)
def get_my_availability(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AvailabilityStatusResponse:
    try:
        data = service.get_my_availability(principal)
        db.commit()
        return AvailabilityStatusResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.patch(
    "/me/availability",
    response_model=AvailabilityStatusResponse,
    summary="Update volunteer availability (rejected when locked by active accepted assignment)",
)
def update_my_availability(
    payload: AvailabilityUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AvailabilityStatusResponse:
    try:
        data = service.update_my_availability(
            principal=principal,
            is_available=payload.is_available,
            unavailable_reason=payload.unavailable_reason,
            availability_preference=payload.availability_preference,
        )
        db.commit()
        return AvailabilityStatusResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/me/volunteer-assignments",
    response_model=VolunteerTaskAssignmentListResponse,
    summary="List NGO-dispatched assignments for the authenticated volunteer",
)
def list_my_volunteer_assignments(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> VolunteerTaskAssignmentListResponse:
    try:
        data = service.list_my_volunteer_assignments(
            principal=principal, status_filter=status_filter
        )
        db.commit()
        return VolunteerTaskAssignmentListResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/me/volunteer-assignments/{assignment_id}",
    response_model=VolunteerTaskAssignmentResponse,
    summary="Get details for a specific assignment assigned to the authenticated volunteer",
)
def get_my_volunteer_assignment(
    assignment_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> VolunteerTaskAssignmentResponse:
    try:
        data = service.get_my_volunteer_assignment(
            principal=principal, assignment_id=assignment_id
        )
        return VolunteerTaskAssignmentResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.post(
    "/me/volunteer-assignments/{assignment_id}/accept",
    response_model=VolunteerTaskAssignmentActionResponse,
    summary="Accept an NGO assignment and automatically lock volunteer availability OFF",
)
def accept_my_volunteer_assignment(
    assignment_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerTaskAssignmentActionResponse:
    try:
        data = service.accept_my_assignment(
            principal=principal, assignment_id=assignment_id
        )
        db.commit()
        return VolunteerTaskAssignmentActionResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/me/volunteer-assignments/{assignment_id}/decline",
    response_model=VolunteerTaskAssignmentActionResponse,
    summary="Decline a pending NGO assignment",
)
def decline_my_volunteer_assignment(
    assignment_id: UUID,
    payload: AssignmentDeclineRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerTaskAssignmentActionResponse:
    try:
        data = service.decline_my_assignment(
            principal=principal,
            assignment_id=assignment_id,
            reason=payload.reason,
        )
        db.commit()
        return VolunteerTaskAssignmentActionResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.patch(
    "/me/volunteer-assignments/{assignment_id}/progress",
    response_model=VolunteerTaskAssignmentActionResponse,
    summary="Update progress on an accepted or in-progress volunteer assignment",
)
def update_my_volunteer_assignment_progress(
    assignment_id: UUID,
    payload: AssignmentProgressUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerTaskAssignmentActionResponse:
    try:
        data = service.update_my_assignment_progress(
            principal=principal,
            assignment_id=assignment_id,
            new_status=payload.status,
            progress_percent=payload.progress_percent,
            progress_notes=payload.progress_notes,
        )
        db.commit()
        return VolunteerTaskAssignmentActionResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/me/volunteer-assignments/{assignment_id}/complete",
    response_model=VolunteerTaskAssignmentActionResponse,
    summary="Complete an accepted assignment and unlock availability when no other active assignments remain",
)
def complete_my_volunteer_assignment(
    assignment_id: UUID,
    payload: AssignmentCompleteRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerTaskAssignmentActionResponse:
    try:
        data = service.complete_my_assignment(
            principal=principal,
            assignment_id=assignment_id,
            completion_notes=payload.completion_notes,
            completion_evidence=[e.model_dump() for e in payload.completion_evidence],
        )
        db.commit()
        return VolunteerTaskAssignmentActionResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/assignments",
    response_model=OrganizationAssignmentListResponse,
    summary="List volunteer assignments within authorized organization and branch scope",
)
def list_organization_volunteer_assignments(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    need_id: Annotated[UUID | None, Query()] = None,
    collaboration_id: Annotated[UUID | None, Query()] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
    assigned_user_id: Annotated[UUID | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> OrganizationAssignmentListResponse:
    try:
        data = service.list_organization_assignments(
            principal=principal,
            organization_id=organization_id,
            need_id=need_id,
            collaboration_id=collaboration_id,
            branch_id=branch_id,
            assigned_user_id=assigned_user_id,
            status_filter=status_filter,
        )
        return OrganizationAssignmentListResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/assignments/{assignment_id}",
    response_model=OrganizationAssignmentDetailResponse,
    summary="Get volunteer assignment details and audit history",
)
def get_organization_volunteer_assignment(
    organization_id: UUID,
    assignment_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> OrganizationAssignmentDetailResponse:
    try:
        data = service.get_organization_assignment(
            principal=principal,
            organization_id=organization_id,
            assignment_id=assignment_id,
        )
        return OrganizationAssignmentDetailResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/assignments",
    response_model=VolunteerTaskAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Dispatch a volunteer assignment to an active member of this organization",
)
def create_organization_volunteer_assignment(
    organization_id: UUID,
    payload: VolunteerTaskAssignmentCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerTaskAssignmentResponse:
    try:
        data = service.create_volunteer_assignment(
            principal=principal,
            organization_id=organization_id,
            assigned_user_id=payload.assigned_user_id,
            branch_id=payload.branch_id,
            need_id=payload.need_id,
            collaboration_id=payload.collaboration_id,
            title=payload.title,
            description=payload.description,
            instructions=payload.instructions,
            location_text=payload.location_text,
            city=payload.city,
            state_province=payload.state_province,
            required_skills=payload.required_skills,
            urgency=payload.urgency,
            scheduled_date=payload.scheduled_date,
            due_at=payload.due_at,
            coordinator_name=payload.coordinator_name,
            coordinator_phone=payload.coordinator_phone,
            coordinator_email=payload.coordinator_email,
        )
        db.commit()
        return VolunteerTaskAssignmentResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/assignments/{assignment_id}/cancel",
    response_model=VolunteerTaskAssignmentResponse,
    summary="Cancel a volunteer assignment with an audit reason",
)
def cancel_organization_volunteer_assignment(
    organization_id: UUID,
    assignment_id: UUID,
    payload: AssignmentCancelRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerTaskAssignmentResponse:
    try:
        data = service.cancel_organization_assignment(
            principal=principal,
            organization_id=organization_id,
            assignment_id=assignment_id,
            reason=payload.reason,
        )
        db.commit()
        return VolunteerTaskAssignmentResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/assignments/{assignment_id}/reassign",
    response_model=VolunteerTaskAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Reassign a volunteer assignment non-destructively while preserving history",
)
def reassign_organization_volunteer_assignment(
    organization_id: UUID,
    assignment_id: UUID,
    payload: AssignmentReassignRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerTaskAssignmentResponse:
    try:
        data = service.reassign_organization_assignment(
            principal=principal,
            organization_id=organization_id,
            assignment_id=assignment_id,
            new_assigned_user_id=payload.new_assigned_user_id,
            branch_id=payload.branch_id,
            reason=payload.reason,
            instructions=payload.instructions,
        )
        db.commit()
        return VolunteerTaskAssignmentResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/me/assignments",
    response_model=list[VolunteerAssignmentResponse],
    summary="List active NGO/branch assignments for approved volunteers",
)
def list_my_assignments(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> list[VolunteerAssignmentResponse]:
    try:
        items = service.list_my_assignments(principal.user_id)
        return [VolunteerAssignmentResponse(**item) for item in items]
    except MemberDomainError as exc:
        _raise_http(exc)


@router.get(
    "/me/invitations",
    response_model=list[VolunteerInvitationResponse],
    summary="List pending volunteer invitations for authenticated user's phone",
)
def list_my_invitations(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> list[VolunteerInvitationResponse]:
    items = service.list_my_volunteer_invitations(principal.user_id)
    db.commit()
    return [VolunteerInvitationResponse(**item) for item in items]


@router.post(
    "/me/invitations/redeem",
    response_model=MemberSummaryResponse,
    summary="Redeem a volunteer invitation code for an existing verified account",
)
def redeem_my_invitation(
    payload: VolunteerInvitationRedeemRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> MemberSummaryResponse:
    try:
        profile = service.get_user_profile(principal.user_id)
        phone = profile.get("phone")
        if not phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verified mobile number is required to redeem a volunteer invitation.",
            )
        result = service.redeem_volunteer_invitation(
            user_id=principal.user_id,
            verified_phone=phone,
            invite_code=payload.invite_code,
        )
        db.commit()
        return MemberSummaryResponse(**result)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/me/membership-requests",
    response_model=MemberSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Request NGO membership as a mobile-verified volunteer (no email required)",
)
def create_my_membership_request(
    payload: MobileMembershipRequestCreate,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> MemberSummaryResponse | JSONResponse:
    idem = IdempotencyService(db)
    req_data = {
        "user_id": str(principal.user_id),
        "organization_id": str(payload.organization_id),
        "branch_id": str(payload.branch_id),
        "requested_role": payload.requested_role,
    }
    try:
        cached = idem.check(
            idempotency_key=idempotency_key,
            scope="mobile_membership_request",
            request_payload=req_data,
        )
        if cached is not None:
            return JSONResponse(status_code=cached[0], content=cached[1])

        result = service.create_mobile_membership_request(
            user_id=principal.user_id,
            organization_id=payload.organization_id,
            branch_id=payload.branch_id,
            requested_role=payload.requested_role,
            message=payload.message,
        )
        resp_model = MemberSummaryResponse(**result)
        idem.store(
            idempotency_key=idempotency_key,
            scope="mobile_membership_request",
            request_payload=req_data,
            response_status=status.HTTP_201_CREATED,
            response_body=resp_model.model_dump(mode="json"),
        )
        db.commit()
        return resp_model
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


# ----------------------------------------------------------------------
# 2. Government ID Upload & Authorized Review (Private, Encrypted)
# ----------------------------------------------------------------------


@router.post(
    "/me/government-id",
    response_model=GovernmentIDMetadataResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload encrypted government-issued ID document (Volunteer / Independent Worker)",
)
def upload_my_government_id(
    payload: GovernmentIDUploadRequest,
    request: Request,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> GovernmentIDMetadataResponse:
    raw_front_b64 = (payload.front_content_base64 or "").strip()
    if not raw_front_b64:
        raise GovernmentIDStorageError(
            "Government ID document file cannot be empty. Accepted formats: PDF (.pdf), PNG (.png), and JPEG (.jpg, .jpeg) up to 10 MB.",
            error_code="DOCUMENT_MISSING_FILE",
            http_status=400,
            diagnostic_reason="missing_or_empty_file",
        )
    try:
        front_bytes = base64.b64decode(raw_front_b64, validate=True)
        back_b64 = (payload.back_content_base64 or "").strip()
        back_bytes = base64.b64decode(back_b64, validate=True) if back_b64 else None
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 encoding for government ID document.",
        ) from exc
    try:
        data = service.upload_government_id(
            user_id=principal.user_id,
            document_type=payload.document_type,
            document_number=payload.document_number,
            front_bytes=front_bytes,
            front_filename=payload.front_file_name,
            front_mime_type=payload.front_mime_type,
            back_bytes=back_bytes,
            back_filename=payload.back_file_name,
            back_mime_type=payload.back_mime_type,
            ip_address=_client_ip(request),
        )
        db.commit()
        return GovernmentIDMetadataResponse(**data)
    except StorageProviderError, GovernmentIDStorageError:
        db.rollback()
        raise
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/me/government-id",
    response_model=GovernmentIDMetadataResponse | None,
    summary="Get authenticated user's government ID verification metadata",
)
def get_my_government_id(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> GovernmentIDMetadataResponse | None:
    profile = service.get_user_profile(principal.user_id)
    gov_id = profile.get("government_id")
    return GovernmentIDMetadataResponse(**gov_id) if gov_id else None


@router.get(
    "/organizations/{organization_id}/members/{user_id}/government-id",
    response_model=GovernmentIDMetadataResponse,
    summary="View member/applicant government ID metadata (authorized NGO reviewers only)",
)
def get_member_gov_id_metadata(
    organization_id: UUID,
    user_id: UUID,
    request: Request,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> GovernmentIDMetadataResponse:
    try:
        data = service.get_member_government_id_metadata(
            principal=principal,
            organization_id=organization_id,
            target_user_id=user_id,
            ip_address=_client_ip(request),
        )
        db.commit()
        return GovernmentIDMetadataResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/members/{user_id}/government-id/{document_id}/file/{side}",
    summary="Stream decrypted government ID file for authorized reviewer (audited, no-store)",
)
def download_member_gov_id_file(
    organization_id: UUID,
    user_id: UUID,
    document_id: UUID,
    side: str,
    request: Request,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
    download: Annotated[bool, Query()] = False,
) -> Response:
    try:
        content, mime_type = service.download_member_government_id_file(
            principal=principal,
            organization_id=organization_id,
            target_user_id=user_id,
            document_id=document_id,
            side=side,
            ip_address=_client_ip(request),
        )
        db.commit()
        ext = CANONICAL_MIME_TO_DEFAULT_EXTENSION.get(mime_type, "")
        disposition = "attachment" if download else "inline"
        safe_side = "back" if side == "back" else "front"
        return Response(
            content=content,
            media_type=mime_type,
            headers={
                "Content-Disposition": f'{disposition}; filename="government-id-{safe_side}{ext}"',
                "Cache-Control": "no-store, no-cache, must-revalidate, private",
                "Pragma": "no-cache",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox; default-src 'none'",
            },
        )
    except StorageProviderError, GovernmentIDStorageError:
        db.rollback()
        raise
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/members/{user_id}/government-id/{document_id}/review",
    response_model=GovernmentIDMetadataResponse,
    summary="Review a member/applicant government ID document",
)
def review_member_gov_id(
    organization_id: UUID,
    user_id: UUID,
    document_id: UUID,
    payload: GovernmentIDReviewRequest,
    request: Request,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> GovernmentIDMetadataResponse:
    try:
        data = service.review_member_government_id(
            principal=principal,
            organization_id=organization_id,
            target_user_id=user_id,
            document_id=document_id,
            decision=payload.decision,
            notes=payload.notes,
            ip_address=_client_ip(request),
        )
        db.commit()
        return GovernmentIDMetadataResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


# ----------------------------------------------------------------------
# 3. NGO Portal Member Directory, Administration & Phone Invitations
# ----------------------------------------------------------------------


@router.get(
    "/organizations/{organization_id}/members",
    response_model=MemberListResponse,
    summary="List organization/branch members with search, filters, and pagination",
)
def list_organization_members(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    search: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    role_code: Annotated[str | None, Query()] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> MemberListResponse:
    try:
        data = service.list_organization_members(
            principal=principal,
            organization_id=organization_id,
            search=search,
            status_filter=status_filter,
            role_filter=role_code,
            branch_id=branch_id,
            page=page,
            page_size=page_size,
        )
        return MemberListResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/members/{membership_id}",
    response_model=MemberSummaryResponse,
    summary="Get organization member details",
)
def get_organization_member(
    organization_id: UUID,
    membership_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> MemberSummaryResponse:
    try:
        data = service.get_organization_member(
            principal=principal,
            organization_id=organization_id,
            membership_id=membership_id,
        )
        return MemberSummaryResponse(**data)
    except MemberDomainError as exc:
        _raise_http(exc)


@router.patch(
    "/organizations/{organization_id}/members/{membership_id}",
    response_model=MemberSummaryResponse,
    summary="Update member branch, role, or status (suspend/restrict/deactivate/reactivate/remove)",
)
def update_organization_member(
    organization_id: UUID,
    membership_id: UUID,
    payload: MemberUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> MemberSummaryResponse:
    try:
        data = service.update_organization_member(
            principal=principal,
            organization_id=organization_id,
            membership_id=membership_id,
            branch_id=payload.branch_id,
            clear_branch=payload.clear_branch,
            role_code=payload.role_code,
            status=payload.status,
            reason=payload.reason,
        )
        db.commit()
        return MemberSummaryResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/members/{membership_id}/audit",
    response_model=list[MemberAuditLogResponse],
    summary="Get member audit history",
)
def get_member_audit_logs(
    organization_id: UUID,
    membership_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> list[MemberAuditLogResponse]:
    try:
        items = service.list_member_audit_logs(
            principal=principal,
            organization_id=organization_id,
            membership_id=membership_id,
        )
        return [MemberAuditLogResponse(**item) for item in items]
    except MemberDomainError as exc:
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/volunteer-invitations",
    response_model=VolunteerInvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a new or existing volunteer by mobile number",
)
def create_volunteer_invitation(
    organization_id: UUID,
    payload: VolunteerInvitationCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> VolunteerInvitationResponse | JSONResponse:
    idem = IdempotencyService(db)
    req_data = {
        "organization_id": str(organization_id),
        "phone": payload.phone,
        "branch_id": str(payload.branch_id),
        "intended_role": payload.intended_role,
    }
    try:
        cached = idem.check(
            idempotency_key=idempotency_key,
            scope="volunteer_invitation_create",
            request_payload=req_data,
        )
        if cached is not None:
            return JSONResponse(status_code=cached[0], content=cached[1])

        data = service.create_volunteer_invitation(
            principal=principal,
            organization_id=organization_id,
            raw_phone=payload.phone,
            email=payload.email,
            invitee_name=payload.invitee_name,
            branch_id=payload.branch_id,
            intended_role=payload.intended_role,
            message=payload.message,
            expires_in_days=payload.expires_in_days,
            locale=payload.locale,
        )
        resp_model = VolunteerInvitationResponse(**data)
        idem.store(
            idempotency_key=idempotency_key,
            scope="volunteer_invitation_create",
            request_payload=req_data,
            response_status=status.HTTP_201_CREATED,
            response_body=resp_model.model_dump(mode="json"),
        )
        db.commit()
        return resp_model
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/organizations/{organization_id}/volunteer-invitations",
    response_model=list[VolunteerInvitationResponse],
    summary="List phone-based volunteer invitations for an organization or branch",
)
def list_volunteer_invitations(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
) -> list[VolunteerInvitationResponse]:
    try:
        items = service.list_volunteer_invitations(
            principal=principal,
            organization_id=organization_id,
            status_filter=status_filter,
            branch_id=branch_id,
        )
        db.commit()
        return [VolunteerInvitationResponse(**item) for item in items]
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/volunteer-invitations/{invitation_id}/resend",
    response_model=VolunteerInvitationResponse,
    summary="Resend a volunteer invitation",
)
def resend_volunteer_invitation(
    organization_id: UUID,
    invitation_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerInvitationResponse:
    try:
        data = service.resend_volunteer_invitation(
            principal=principal,
            organization_id=organization_id,
            invitation_id=invitation_id,
        )
        db.commit()
        return VolunteerInvitationResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/volunteer-invitations/{invitation_id}/revoke",
    response_model=VolunteerInvitationResponse,
    summary="Revoke a pending volunteer invitation",
)
def revoke_volunteer_invitation(
    organization_id: UUID,
    invitation_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> VolunteerInvitationResponse:
    try:
        data = service.revoke_volunteer_invitation(
            principal=principal,
            organization_id=organization_id,
            invitation_id=invitation_id,
        )
        db.commit()
        return VolunteerInvitationResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/membership-requests/{request_id}/request-correction",
    summary="Request corrections on an incoming membership request",
)
def request_membership_correction(
    organization_id: UUID,
    request_id: UUID,
    payload: RequestCorrectionPayload,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    try:
        data = service.request_membership_correction(
            principal=principal,
            organization_id=organization_id,
            request_id=request_id,
            correction_notes=payload.correction_notes,
        )
        db.commit()
        return data
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


# ----------------------------------------------------------------------
# 4. Independent Field Worker / Reporter Submissions & Review
# ----------------------------------------------------------------------


@router.post(
    "/submissions",
    response_model=FieldSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a field submission/report with optional multi-NGO selection",
)
def create_field_submission(
    payload: FieldSubmissionCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionResponse:
    try:
        data = service.create_field_submission(
            principal=principal,
            title=payload.title,
            category=payload.category,
            description=payload.description,
            location_text=payload.location_text,
            urgency=payload.urgency,
            selected_organization_ids=payload.selected_organization_ids,
        )
        db.commit()
        return FieldSubmissionResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


@router.get(
    "/submissions/mine",
    response_model=list[FieldSubmissionResponse],
    summary="Read back authenticated worker's own field submissions and review status",
)
def list_my_submissions(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> list[FieldSubmissionResponse]:
    items = service.list_my_submissions(principal.user_id)
    return [FieldSubmissionResponse(**item) for item in items]


@router.get(
    "/organizations/{organization_id}/submissions",
    response_model=list[FieldSubmissionResponse],
    summary="List field submissions directed to this NGO (no private worker data exposed)",
)
def list_organization_submissions(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
) -> list[FieldSubmissionResponse]:
    try:
        items = service.list_organization_submissions(
            principal=principal,
            organization_id=organization_id,
        )
        return [FieldSubmissionResponse(**item) for item in items]
    except MemberDomainError as exc:
        _raise_http(exc)


@router.post(
    "/organizations/{organization_id}/submissions/{submission_id}/review",
    response_model=FieldSubmissionResponse,
    summary="Review/verify an incoming field submission",
)
def review_organization_submission(
    organization_id: UUID,
    submission_id: UUID,
    payload: FieldSubmissionReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionResponse:
    try:
        data = service.review_organization_submission(
            principal=principal,
            organization_id=organization_id,
            submission_id=submission_id,
            new_status=payload.status,
            review_notes=payload.review_notes,
        )
        db.commit()
        return FieldSubmissionResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)


# ----------------------------------------------------------------------
# 5. NGO-Assisted & Platform-Admin Recovery Authorization
# ----------------------------------------------------------------------


@router.post(
    "/auth/otp/recovery/authorize",
    response_model=RecoveryAuthorizeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Issue a time-limited single-use recovery token for lost-phone account recovery",
)
def authorize_account_recovery(
    payload: RecoveryAuthorizeRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[MemberService, Depends(get_member_service)],
    db: Annotated[Session, Depends(get_db)],
) -> RecoveryAuthorizeResponse:
    try:
        data = service.issue_recovery_authorization(
            principal=principal,
            target_user_id=payload.user_id,
            organization_id=payload.organization_id,
            new_phone_hint=payload.new_phone_hint,
            reason=payload.reason,
            expires_in_minutes=payload.expires_in_minutes,
        )
        db.commit()
        return RecoveryAuthorizeResponse(**data)
    except MemberDomainError as exc:
        db.rollback()
        _raise_http(exc)
