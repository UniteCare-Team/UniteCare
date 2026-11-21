"""FastAPI router for NGO Governance, Ownership, and Invitations (WP6-C)."""

from dataclasses import asdict
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.governance.dependencies import (
    get_governance_service,
    require_org_admin_or_owner,
    require_org_owner_or_platform_admin,
)
from app.governance.enums import (
    ApprovalDecision,
    ApprovalMode,
)
from app.governance.exceptions import (
    BranchNotFoundError,
    DuplicateInvitationError,
    DuplicateMembershipRequestError,
    GovernanceError,
    GovernancePolicyError,
    InvalidMembershipRequestStateError,
    InvalidRoleScopeError,
    InvitationAlreadyConsumedError,
    InvitationNotFoundError,
    MembershipRequestNotFoundError,
    OrganizationNotActiveError,
    OrganizationNotFoundError,
    OwnerAlreadyExistsError,
    OwnerNotFoundError,
    RoleEscalationError,
    UnauthorizedGovernanceActionError,
)
from app.governance.schemas import (
    AcceptInvitationRequest,
    AdministratorListResponse,
    AdministratorResponse,
    AppointOwnerRequest,
    ApprovalResponse,
    ApproveMembershipRequestPayload,
    GovernancePolicyResponse,
    InitiateTransferRequest,
    InspectInvitationDetailsRequest,
    InvitationCreationResponse,
    InvitationDetailsResponse,
    InvitationListResponse,
    InvitationResponse,
    InviteAdministratorRequest,
    MembershipRequestListResponse,
    MembershipRequestResponse,
    OrganizationOwnerResponse,
    OwnerListResponse,
    OwnershipTransferListResponse,
    OwnershipTransferResponse,
    RejectInvitationRequest,
    RejectMembershipRequestPayload,
    RemoveOwnerRequest,
    RevokeAdministratorRequest,
    RevokeInvitationRequest,
    SetPrimaryRepresentativeRequest,
    TransferApprovalRequest,
    UpdateGovernancePolicyRequest,
)
from app.governance.service import GovernanceService
from app.identity import AuthenticatedPrincipal, RoleCode
from app.sessions.dependencies import require_active_account

router = APIRouter()


def _map_governance_exception(exc: Exception) -> HTTPException:
    """Map domain exceptions to appropriate HTTP response codes."""
    if isinstance(
        exc,
        (
            OrganizationNotFoundError,
            BranchNotFoundError,
            InvitationNotFoundError,
            MembershipRequestNotFoundError,
            OwnerNotFoundError,
        ),
    ):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(
        exc,
        (
            OrganizationNotActiveError,
            UnauthorizedGovernanceActionError,
            RoleEscalationError,
        ),
    ):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(
        exc,
        (
            DuplicateInvitationError,
            DuplicateMembershipRequestError,
            OwnerAlreadyExistsError,
            InvitationAlreadyConsumedError,
            InvalidMembershipRequestStateError,
        ),
    ):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, (InvalidRoleScopeError, GovernancePolicyError)):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def _admin_dto_to_response(a) -> AdministratorResponse:
    return AdministratorResponse(
        user_id=a.user_id,
        email=a.email,
        full_name=getattr(a, "full_name", None),
        role_code=a.role_code,
        scope_type=a.scope_type,
        scope_id=a.scope_id,
        branch_id=a.branch_id,
        appointed_at=a.appointed_at,
        is_owner=a.is_owner,
        is_primary_representative=a.is_primary_representative,
        status=a.status,
    )


def _transfer_dto_to_response(details) -> OwnershipTransferResponse:
    approvals = [
        ApprovalResponse(
            id=a.id,
            transfer_request_id=a.transfer_request_id,
            approval_type=a.approval_type.value
            if hasattr(a.approval_type, "value")
            else str(a.approval_type),
            approver_user_id=a.approver_user_id,
            decision=a.decision.value
            if hasattr(a.decision, "value")
            else str(a.decision),
            comments=a.comments,
            decided_at=a.decided_at,
            created_at=a.created_at,
        )
        for a in (details.approvals or ())
    ]
    return OwnershipTransferResponse(
        id=details.id,
        organization_id=details.organization_id,
        current_owner_id=details.current_owner_id,
        proposed_owner_id=details.proposed_owner_id,
        reason=details.reason,
        status=details.status.value
        if hasattr(details.status, "value")
        else str(details.status),
        policy_version=details.policy_version,
        approval_mode=details.approval_mode.value
        if hasattr(details.approval_mode, "value")
        else str(details.approval_mode),
        required_approvals=details.required_approvals,
        current_approval_count=details.current_approval_count,
        submitted_at=details.submitted_at,
        completed_at=details.completed_at,
        rejected_at=details.rejected_at,
        rejection_reason=details.rejection_reason,
        approvals=approvals,
    )


# =============================================================================
# Public Invitation Inspection & Acceptance Endpoints
# =============================================================================


@router.post(
    "/invitations/details",
    response_model=InvitationDetailsResponse,
    summary="Inspect Invitation Details (Public)",
    status_code=status.HTTP_200_OK,
)
def get_invitation_details(
    payload: InspectInvitationDetailsRequest,
    service: Annotated[GovernanceService, Depends(get_governance_service)],
) -> InvitationDetailsResponse:
    """Public landing endpoint to inspect invitation state and org details before redemption.

    Requires token in request body to prevent credential exposure in access logs and URLs.
    """
    details = service.get_invitation_details(payload.token)
    return InvitationDetailsResponse(**details)


@router.get(
    "/invitations/details",
    summary="Prohibit Query-String Token Transport",
    status_code=status.HTTP_400_BAD_REQUEST,
    include_in_schema=False,
)
def get_invitation_details_deprecated() -> None:
    """Prohibit query-string token transport for security."""
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Query-string token transport is prohibited for security. Use POST /api/v1/invitations/details with a JSON request body.",
    )


@router.post(
    "/invitations/accept",
    response_model=AdministratorResponse,
    summary="Accept Invitation for Authenticated Existing Account",
    status_code=status.HTTP_200_OK,
)
def accept_invitation(
    payload: AcceptInvitationRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> AdministratorResponse:
    """Accept an invitation using an existing authenticated user account."""
    try:
        admin_dto = service.accept_invitation_for_existing_account(
            raw_token=payload.token,
            authenticated_user_id=principal.user_id,
        )
        db_session.commit()
        return AdministratorResponse(**asdict(admin_dto))
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.post(
    "/invitations/reject",
    response_model=InvitationResponse,
    summary="Reject / Decline Invitation Token",
    status_code=status.HTTP_200_OK,
)
def reject_invitation_by_token(
    payload: RejectInvitationRequest,
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> InvitationResponse:
    """Decline a pending invitation using its cryptographic token."""
    try:
        rejected = service.reject_invitation_by_token(raw_token=payload.token)
        db_session.commit()
        return InvitationResponse(
            id=rejected.id,
            organization_id=rejected.organization_id,
            branch_id=rejected.branch_id,
            recipient_name=rejected.recipient_name,
            recipient_email=rejected.recipient_email,
            intended_role=rejected.intended_role,
            scope_type=rejected.scope_type,
            scope_id=rejected.scope_id,
            invited_by_user_id=rejected.invited_by_user_id,
            status=rejected.status,
            expires_at=rejected.expires_at,
            accepted_at=rejected.accepted_at,
            rejected_at=rejected.rejected_at,
            revoked_at=rejected.revoked_at,
            created_at=rejected.created_at,
            resend_count=rejected.resend_count,
            personal_message=rejected.personal_message,
        )
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


# =============================================================================
# Administrator Management Endpoints
# =============================================================================


@router.get(
    "/organizations/{organization_id}/administrators",
    response_model=AdministratorListResponse,
    summary="List Organization Administrators",
    status_code=status.HTTP_200_OK,
)
def list_administrators(
    organization_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    branch_id: Annotated[UUID | None, Query()] = None,
) -> AdministratorListResponse:
    """List all active administrators and their roles in the organization/branch."""
    try:
        admins = service.list_administrators(
            organization_id=organization_id,
            branch_id=branch_id,
        )
        return AdministratorListResponse(
            administrators=[AdministratorResponse(**asdict(a)) for a in admins],
            total=len(admins),
        )
    except GovernanceError as exc:
        raise _map_governance_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/administrators/{user_id}/revoke",
    summary="Revoke Administrator Capabilities",
    status_code=status.HTTP_200_OK,
)
def revoke_administrator(
    organization_id: UUID,
    user_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
    payload: RevokeAdministratorRequest | None = None,
) -> dict[str, object]:
    """Revoke administrative privileges for a user."""
    branch_id = payload.branch_id if payload else None
    if (
        branch_id is None
        and payload is not None
        and payload.scope_type == "branch"
        and payload.scope_id is not None
    ):
        branch_id = payload.scope_id
    reason = payload.reason if payload else None

    try:
        service.revoke_administrator(
            organization_id=organization_id,
            user_id=user_id,
            revoked_by_user_id=principal.user_id,
            branch_id=branch_id,
            reason=reason,
        )
        db_session.commit()
        return {
            "success": True,
            "message": f"Administrative access for user '{user_id}' has been revoked.",
        }
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


# =============================================================================
# Invitation Management Endpoints
# =============================================================================


@router.post(
    "/organizations/{organization_id}/invitations",
    response_model=InvitationCreationResponse,
    summary="Issue Administrator Invitation",
    status_code=status.HTTP_201_CREATED,
)
def issue_invitation(
    organization_id: UUID,
    payload: InviteAdministratorRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InvitationCreationResponse:
    """Issue a cryptographically secured administrator invitation."""
    try:
        invitation, _raw_token, delivery_ok = service.issue_invitation(
            organization_id=organization_id,
            recipient_email=str(payload.email),
            recipient_name=payload.recipient_name,
            intended_role=payload.role_code,
            scope_type=payload.scope_type,
            scope_id=organization_id
            if payload.scope_type == "organization"
            else payload.branch_id,
            branch_id=payload.branch_id,
            invited_by_user_id=principal.user_id,
            personal_message=payload.personal_message,
            expiration_hours=payload.expiration_hours,
        )
        db_session.commit()

        inv_resp = InvitationResponse(
            id=invitation.id,
            organization_id=invitation.organization_id,
            branch_id=invitation.branch_id,
            recipient_name=invitation.recipient_name,
            recipient_email=invitation.recipient_email,
            intended_role=invitation.intended_role,
            scope_type=invitation.scope_type,
            scope_id=invitation.scope_id,
            invited_by_user_id=invitation.invited_by_user_id,
            status=invitation.status,
            expires_at=invitation.expires_at,
            accepted_at=invitation.accepted_at,
            rejected_at=invitation.rejected_at,
            revoked_at=invitation.revoked_at,
            created_at=invitation.created_at,
            resend_count=invitation.resend_count,
            personal_message=invitation.personal_message,
        )

        return InvitationCreationResponse(
            invitation=inv_resp,
            delivery_success=delivery_ok,
            message="Invitation issued successfully.",
            debug_raw_token=_raw_token if settings.can_expose_test_tokens else None,
        )
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.get(
    "/organizations/{organization_id}/invitations",
    response_model=InvitationListResponse,
    summary="List Organization Invitations",
    status_code=status.HTTP_200_OK,
)
def list_invitations(
    organization_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
) -> InvitationListResponse:
    """List invitations issued by this organization."""
    try:
        service._ensure_org_active(organization_id)
        invites = service.repository.list_invitations(
            organization_id=organization_id,
            status=status_filter,
            branch_id=branch_id,
        )
        inv_responses = [
            InvitationResponse(
                id=i.id,
                organization_id=i.organization_id,
                branch_id=i.branch_id,
                recipient_name=i.recipient_name,
                recipient_email=i.recipient_email,
                intended_role=i.intended_role,
                scope_type=i.scope_type,
                scope_id=i.scope_id,
                invited_by_user_id=i.invited_by_user_id,
                status=i.status,
                expires_at=i.expires_at,
                accepted_at=i.accepted_at,
                rejected_at=i.rejected_at,
                revoked_at=i.revoked_at,
                created_at=i.created_at,
                resend_count=i.resend_count,
                personal_message=i.personal_message,
            )
            for i in invites
        ]
        return InvitationListResponse(
            invitations=inv_responses, total=len(inv_responses)
        )
    except GovernanceError as exc:
        raise _map_governance_exception(exc) from exc


# =============================================================================
# Organization Membership Request Review Endpoints (NGO Administrator)
# =============================================================================


@router.get(
    "/organizations/{organization_id}/membership-requests",
    response_model=MembershipRequestListResponse,
    summary="List NGO Membership Requests",
    status_code=status.HTTP_200_OK,
)
def list_organization_membership_requests(
    organization_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> MembershipRequestListResponse:
    """List self-service membership requests submitted for this organization."""
    try:
        items = service.list_organization_membership_requests(
            organization_id=organization_id,
            status=status_filter,
        )
        return MembershipRequestListResponse(
            items=[MembershipRequestResponse(**asdict(r)) for r in items],
            total=len(items),
        )
    except GovernanceError as exc:
        raise _map_governance_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/membership-requests/{request_id}/approve",
    response_model=MembershipRequestResponse,
    summary="Approve NGO Membership Request",
    status_code=status.HTTP_200_OK,
)
def approve_membership_request(
    organization_id: UUID,
    request_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
    payload: ApproveMembershipRequestPayload | None = None,
) -> MembershipRequestResponse:
    """Approve a pending membership request and assign permitted role and scope."""
    try:
        dto = service.approve_membership_request(
            organization_id=organization_id,
            request_id=request_id,
            reviewer_principal=principal,
            assigned_role=payload.assigned_role if payload else None,
            branch_id=payload.branch_id if payload else None,
            scope_type=payload.scope_type if payload else None,
            decision_reason=payload.decision_reason if payload else None,
        )
        db_session.commit()
        return MembershipRequestResponse(**asdict(dto))
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/membership-requests/{request_id}/reject",
    response_model=MembershipRequestResponse,
    summary="Reject NGO Membership Request",
    status_code=status.HTTP_200_OK,
)
def reject_membership_request(
    organization_id: UUID,
    request_id: UUID,
    payload: RejectMembershipRequestPayload,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> MembershipRequestResponse:
    """Reject a pending membership request with a reason without deleting the user account."""
    try:
        dto = service.reject_membership_request(
            organization_id=organization_id,
            request_id=request_id,
            reviewer_user_id=principal.user_id,
            decision_reason=payload.decision_reason,
        )
        db_session.commit()
        return MembershipRequestResponse(**asdict(dto))
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.get(
    "/organizations/{organization_id}/invitations/{invitation_id}",
    response_model=InvitationResponse,
    summary="Get Invitation Details",
    status_code=status.HTTP_200_OK,
)
def get_invitation(
    organization_id: UUID,
    invitation_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
) -> InvitationResponse:
    """Get single invitation record."""
    invitation = service.repository.get_invitation_by_id(invitation_id)
    if invitation is None or invitation.organization_id != organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invitation '{invitation_id}' not found.",
        )
    return InvitationResponse(
        id=invitation.id,
        organization_id=invitation.organization_id,
        branch_id=invitation.branch_id,
        recipient_name=invitation.recipient_name,
        recipient_email=invitation.recipient_email,
        intended_role=invitation.intended_role,
        scope_type=invitation.scope_type,
        scope_id=invitation.scope_id,
        invited_by_user_id=invitation.invited_by_user_id,
        status=invitation.status,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        rejected_at=invitation.rejected_at,
        revoked_at=invitation.revoked_at,
        created_at=invitation.created_at,
        resend_count=invitation.resend_count,
        personal_message=invitation.personal_message,
    )


@router.post(
    "/organizations/{organization_id}/invitations/{invitation_id}/resend",
    response_model=InvitationCreationResponse,
    summary="Resend Invitation with Token Rotation",
    status_code=status.HTTP_200_OK,
)
def resend_invitation(
    organization_id: UUID,
    invitation_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> InvitationCreationResponse:
    """Rotate token, extend expiration, and dispatch new invitation notification."""
    try:
        invitation, _raw_token, delivery_ok = service.resend_invitation(
            invitation_id=invitation_id,
            actor_user_id=principal.user_id,
        )
        db_session.commit()

        inv_resp = InvitationResponse(
            id=invitation.id,
            organization_id=invitation.organization_id,
            branch_id=invitation.branch_id,
            recipient_name=invitation.recipient_name,
            recipient_email=invitation.recipient_email,
            intended_role=invitation.intended_role,
            scope_type=invitation.scope_type,
            scope_id=invitation.scope_id,
            invited_by_user_id=invitation.invited_by_user_id,
            status=invitation.status,
            expires_at=invitation.expires_at,
            accepted_at=invitation.accepted_at,
            rejected_at=invitation.rejected_at,
            revoked_at=invitation.revoked_at,
            created_at=invitation.created_at,
            resend_count=invitation.resend_count,
            personal_message=invitation.personal_message,
        )

        return InvitationCreationResponse(
            invitation=inv_resp,
            delivery_success=delivery_ok,
            message="Invitation resent successfully.",
        )
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/invitations/{invitation_id}/revoke",
    response_model=InvitationResponse,
    summary="Revoke Invitation",
    status_code=status.HTTP_200_OK,
)
def revoke_invitation(
    organization_id: UUID,
    invitation_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
    payload: RevokeInvitationRequest | None = None,
) -> InvitationResponse:
    """Revoke an active invitation."""
    reason = payload.reason if payload else None
    try:
        revoked = service.revoke_invitation(
            invitation_id=invitation_id,
            revoked_by_user_id=principal.user_id,
            reason=reason,
        )
        db_session.commit()
        return InvitationResponse(
            id=revoked.id,
            organization_id=revoked.organization_id,
            branch_id=revoked.branch_id,
            recipient_name=revoked.recipient_name,
            recipient_email=revoked.recipient_email,
            intended_role=revoked.intended_role,
            scope_type=revoked.scope_type,
            scope_id=revoked.scope_id,
            invited_by_user_id=revoked.invited_by_user_id,
            status=revoked.status,
            expires_at=revoked.expires_at,
            accepted_at=revoked.accepted_at,
            rejected_at=revoked.rejected_at,
            revoked_at=revoked.revoked_at,
            created_at=revoked.created_at,
            resend_count=revoked.resend_count,
            personal_message=revoked.personal_message,
        )
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


# =============================================================================
# Ownership Management Endpoints
# =============================================================================


@router.get(
    "/organizations/{organization_id}/owners",
    response_model=OwnerListResponse,
    summary="List Organization Owners",
    status_code=status.HTTP_200_OK,
)
def list_owners(
    organization_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    include_historical: Annotated[bool, Query()] = False,
) -> OwnerListResponse:
    """List active or all organization owners."""
    try:
        owners = service.list_owners(
            organization_id=organization_id,
            include_historical=include_historical,
        )
        return OwnerListResponse(
            owners=[
                OrganizationOwnerResponse(
                    id=o.id,
                    organization_id=o.organization_id,
                    user_id=o.user_id,
                    email=o.email,
                    is_primary_representative=o.is_primary_representative,
                    status=o.status.value,
                    appointed_at=o.appointed_at,
                    appointed_by_user_id=o.appointed_by_user_id,
                    removed_at=o.removed_at,
                    removal_reason=o.removal_reason,
                )
                for o in owners
            ],
            total=len(owners),
        )
    except GovernanceError as exc:
        raise _map_governance_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/owners",
    response_model=OrganizationOwnerResponse,
    summary="Appoint Organization Owner",
    status_code=status.HTTP_201_CREATED,
)
def appoint_owner(
    organization_id: UUID,
    payload: AppointOwnerRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_org_owner_or_platform_admin)
    ],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> OrganizationOwnerResponse:
    """Appoint a new owner to the organization."""
    try:
        owner = service.appoint_owner(
            organization_id=organization_id,
            target_user_id=payload.user_id,
            appointed_by_user_id=principal.user_id,
            is_primary_representative=payload.is_primary_representative,
        )
        db_session.commit()
        return OrganizationOwnerResponse(
            id=owner.id,
            organization_id=owner.organization_id,
            user_id=owner.user_id,
            is_primary_representative=owner.is_primary_representative,
            status=owner.status,
            appointed_at=owner.appointed_at,
            appointed_by_user_id=owner.appointed_by_user_id,
        )
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.delete(
    "/organizations/{organization_id}/owners/{user_id}",
    summary="Remove Organization Owner",
    status_code=status.HTTP_200_OK,
)
def remove_owner(
    organization_id: UUID,
    user_id: UUID,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_org_owner_or_platform_admin)
    ],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
    payload: RemoveOwnerRequest | None = None,
) -> dict[str, object]:
    """Remove an organization owner, enforcing that at least one owner remains."""
    reason = payload.reason if payload else None
    try:
        service.remove_owner(
            organization_id=organization_id,
            target_user_id=user_id,
            removed_by_user_id=principal.user_id,
            reason=reason,
        )
        db_session.commit()
        return {
            "success": True,
            "message": f"Owner '{user_id}' has been removed from organization '{organization_id}'.",
        }
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/owners/remove",
    summary="Remove Organization Owner (Body Payload Alias)",
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def remove_owner_by_body(
    organization_id: UUID,
    payload: RemoveOwnerRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_org_owner_or_platform_admin)
    ],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    """Remove an organization owner using body payload."""
    if payload.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Field 'user_id' is required.",
        )
    return remove_owner(
        organization_id=organization_id,
        user_id=payload.user_id,
        principal=principal,
        service=service,
        db_session=db_session,
        payload=payload,
    )


@router.post(
    "/organizations/{organization_id}/owners/primary",
    response_model=OrganizationOwnerResponse,
    summary="Designate Primary Representative",
    status_code=status.HTTP_200_OK,
)
def set_primary_representative(
    organization_id: UUID,
    payload: SetPrimaryRepresentativeRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_org_owner_or_platform_admin)
    ],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> OrganizationOwnerResponse:
    """Set an active owner as the organization's primary representative."""
    try:
        updated = service.set_primary_representative(
            organization_id=organization_id,
            user_id=payload.user_id,
            actor_user_id=principal.user_id,
        )
        db_session.commit()
        return OrganizationOwnerResponse(
            id=updated.id,
            organization_id=updated.organization_id,
            user_id=updated.user_id,
            is_primary_representative=updated.is_primary_representative,
            status=updated.status,
            appointed_at=updated.appointed_at,
            appointed_by_user_id=updated.appointed_by_user_id,
        )
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


# =============================================================================
# Ownership Transfer Endpoints
# =============================================================================


@router.post(
    "/organizations/{organization_id}/ownership-transfers",
    response_model=OwnershipTransferResponse,
    summary="Initiate Ownership Transfer Request",
    status_code=status.HTTP_201_CREATED,
)
@router.post(
    "/organizations/{organization_id}/governance/transfers",
    response_model=OwnershipTransferResponse,
    summary="Initiate Ownership Transfer Request (Alias)",
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def initiate_ownership_transfer(
    organization_id: UUID,
    payload: InitiateTransferRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_org_owner_or_platform_admin)
    ],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> OwnershipTransferResponse:
    """Initiate a formal ownership transfer governed by policy and platform approval."""
    try:
        assert payload.proposed_owner_id is not None
        transfer = service.initiate_ownership_transfer(
            organization_id=organization_id,
            current_owner_id=principal.user_id,
            proposed_owner_id=payload.proposed_owner_id,
            reason=payload.reason,
        )
        db_session.commit()
        details = service.get_transfer_request_details(transfer.id)
        return _transfer_dto_to_response(details)
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.get(
    "/organizations/{organization_id}/ownership-transfers",
    response_model=OwnershipTransferListResponse,
    summary="List Ownership Transfers",
    status_code=status.HTTP_200_OK,
)
@router.get(
    "/organizations/{organization_id}/governance/transfers",
    response_model=OwnershipTransferListResponse,
    summary="List Ownership Transfers (Alias)",
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_ownership_transfers(
    organization_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> OwnershipTransferListResponse:
    """List ownership transfer requests for an organization."""
    try:
        transfers = service.repository.list_transfer_requests(
            organization_id, status=status_filter
        )
        results = [
            _transfer_dto_to_response(service.get_transfer_request_details(t.id))
            for t in transfers
        ]
        return OwnershipTransferListResponse(transfers=results, total=len(results))
    except GovernanceError as exc:
        raise _map_governance_exception(exc) from exc


@router.get(
    "/organizations/{organization_id}/ownership-transfers/{transfer_id}",
    response_model=OwnershipTransferResponse,
    summary="Get Ownership Transfer Details",
    status_code=status.HTTP_200_OK,
)
@router.get(
    "/organizations/{organization_id}/governance/transfers/{transfer_id}",
    response_model=OwnershipTransferResponse,
    summary="Get Ownership Transfer Details (Alias)",
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def get_ownership_transfer(
    organization_id: UUID,
    transfer_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
) -> OwnershipTransferResponse:
    """Get full details and approval history for an ownership transfer request."""
    try:
        details = service.get_transfer_request_details(transfer_id)
        if details.organization_id != organization_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Transfer request '{transfer_id}' not found.",
            )
        return _transfer_dto_to_response(details)
    except GovernanceError as exc:
        raise _map_governance_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/ownership-transfers/{transfer_id}/approve",
    response_model=OwnershipTransferResponse,
    summary="Approve Ownership Transfer",
    status_code=status.HTTP_200_OK,
)
@router.post(
    "/organizations/{organization_id}/ownership-transfers/{transfer_id}/review",
    response_model=OwnershipTransferResponse,
    summary="Review Ownership Transfer (Alias)",
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@router.post(
    "/organizations/{organization_id}/governance/transfers/{transfer_id}/review",
    response_model=OwnershipTransferResponse,
    summary="Review Ownership Transfer (Governance Alias)",
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def approve_ownership_transfer(
    organization_id: UUID,
    transfer_id: UUID,
    payload: TransferApprovalRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> OwnershipTransferResponse:
    """Record an organizational or platform approval for an ownership transfer."""
    decision = ApprovalDecision(payload.decision)
    is_platform_admin = principal.has_role(RoleCode.PLATFORM_ADMIN)

    try:
        transfer = service.record_transfer_approval(
            transfer_id=transfer_id,
            approver_user_id=principal.user_id,
            decision=decision,
            comments=payload.comments,
            is_platform_admin=is_platform_admin,
        )
        db_session.commit()
        details = service.get_transfer_request_details(transfer.id)
        return _transfer_dto_to_response(details)
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/ownership-transfers/{transfer_id}/reject",
    response_model=OwnershipTransferResponse,
    summary="Reject Ownership Transfer",
    status_code=status.HTTP_200_OK,
)
def reject_ownership_transfer(
    organization_id: UUID,
    transfer_id: UUID,
    payload: TransferApprovalRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> OwnershipTransferResponse:
    """Reject an ownership transfer request."""
    is_platform_admin = principal.has_role(RoleCode.PLATFORM_ADMIN)
    try:
        transfer = service.record_transfer_approval(
            transfer_id=transfer_id,
            approver_user_id=principal.user_id,
            decision=ApprovalDecision.REJECTED,
            comments=payload.comments or "Rejected.",
            is_platform_admin=is_platform_admin,
        )
        db_session.commit()
        details = service.get_transfer_request_details(transfer.id)
        return _transfer_dto_to_response(details)
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


# =============================================================================
# Governance Policy & History Endpoints
# =============================================================================


@router.get(
    "/organizations/{organization_id}/governance-policy",
    response_model=GovernancePolicyResponse,
    summary="Get Governance Policy",
    status_code=status.HTTP_200_OK,
)
@router.get(
    "/organizations/{organization_id}/governance/policy",
    response_model=GovernancePolicyResponse,
    summary="Get Governance Policy (Alias)",
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def get_governance_policy(
    organization_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
) -> GovernancePolicyResponse:
    """Fetch current active governance policy."""
    policy = service.repository.get_active_policy(organization_id)
    if policy is None:
        # Return default policy
        return GovernancePolicyResponse(
            id=UUID("00000000-0000-0000-0000-000000000000"),
            organization_id=organization_id,
            policy_version=1,
            approval_mode=ApprovalMode.SINGLE_APPROVER.value,
            min_approvers=1,
            require_platform_admin_approval=True,
            is_active=True,
        )
    return GovernancePolicyResponse(
        id=policy.id,
        organization_id=policy.organization_id,
        policy_version=policy.policy_version,
        approval_mode=policy.approval_mode,
        quorum_percentage=policy.quorum_percentage,
        min_approvers=policy.min_approvers,
        require_platform_admin_approval=policy.require_platform_admin_approval,
        is_active=policy.is_active,
    )


@router.put(
    "/organizations/{organization_id}/governance-policy",
    response_model=GovernancePolicyResponse,
    summary="Update Governance Policy",
    status_code=status.HTTP_200_OK,
)
@router.put(
    "/organizations/{organization_id}/governance/policy",
    response_model=GovernancePolicyResponse,
    summary="Update Governance Policy (Alias)",
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def update_governance_policy(
    organization_id: UUID,
    payload: UpdateGovernancePolicyRequest,
    _auth: Annotated[
        AuthenticatedPrincipal, Depends(require_org_owner_or_platform_admin)
    ],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    db_session: Annotated[Session, Depends(get_db)],
) -> GovernancePolicyResponse:
    """Configure governance policy approval mode and parameters."""
    try:
        policy = service.repository.upsert_policy(
            organization_id=organization_id,
            approval_mode=ApprovalMode(payload.approval_mode),
            quorum_percentage=payload.quorum_percentage,
            min_approvers=payload.min_approvers,
            require_platform_admin_approval=payload.require_platform_admin_approval,
        )
        db_session.commit()
        return GovernancePolicyResponse(
            id=policy.id,
            organization_id=policy.organization_id,
            policy_version=policy.policy_version,
            approval_mode=policy.approval_mode,
            quorum_percentage=policy.quorum_percentage,
            min_approvers=policy.min_approvers,
            require_platform_admin_approval=policy.require_platform_admin_approval,
            is_active=policy.is_active,
        )
    except GovernanceError as exc:
        db_session.rollback()
        raise _map_governance_exception(exc) from exc


@router.get(
    "/organizations/{organization_id}/governance/history",
    summary="List Organization Governance Audit History",
    status_code=status.HTTP_200_OK,
)
def list_governance_history(
    organization_id: UUID,
    _auth: Annotated[AuthenticatedPrincipal, Depends(require_org_admin_or_owner)],
    service: Annotated[GovernanceService, Depends(get_governance_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[dict[str, object]]:
    """Retrieve immutable governance audit trail for an organization."""
    rows = service.repository.list_history(organization_id, limit=limit + offset)
    sliced = list(rows)[offset : offset + limit]
    return [
        {
            "id": str(r.id),
            "organization_id": str(r.organization_id),
            "event_type": r.event_type,
            "action": r.event_type,
            "actor_user_id": str(r.actor_user_id) if r.actor_user_id else None,
            "target_user_id": str(r.target_user_id) if r.target_user_id else None,
            "details": r.details,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in sliced
    ]
