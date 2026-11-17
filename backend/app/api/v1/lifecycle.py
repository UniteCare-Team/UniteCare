"""FastAPI router for organization and branch lifecycle operations."""

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.identity.contracts import AuthenticatedPrincipal
from app.lifecycle.authorization import (
    assert_can_manage_closure,
    assert_can_manage_standby,
    assert_can_request_reactivation,
    assert_can_review_reactivation,
    assert_can_review_standby_extension,
    assert_can_view_lifecycle,
    has_platform_admin_role,
)
from app.lifecycle.dependencies import get_lifecycle_service
from app.lifecycle.domain.activity import ActivityEvent
from app.lifecycle.exceptions import (
    ApprovalRequiredError,
    ClosureReadinessBlockedError,
    DuplicateActivityEventError,
    InvalidLifecycleTransitionError,
    LifecycleError,
    ReactivationNotAllowedError,
    StandbyDurationExceededError,
    StandbyExtensionNotAllowedError,
    TerminalLifecycleStateError,
    UnauthorizedLifecycleActionError,
)
from app.lifecycle.schemas import (
    ActivityEventRequest,
    BranchClosureRequest,
    ClosureCheckItemResponse,
    ClosureReadinessResponse,
    EntityLifecycleResponse,
    InactivitySummaryResponse,
    LifecycleEventItemResponse,
    PlatformAdminOverviewResponse,
    ReactivationResponse,
    ReactivationReviewRequest,
    ReactivationSubmissionRequest,
    StandbyExtensionRequest,
    StandbyExtensionReviewRequest,
    StandbyRequest,
    StandbyResponse,
)
from app.lifecycle.service import LifecycleService
from app.sessions.dependencies import require_active_account

router = APIRouter()


def _map_lifecycle_error_to_http(exc: LifecycleError) -> HTTPException:
    """Map domain lifecycle exceptions to appropriate HTTP status codes."""
    if isinstance(exc, UnauthorizedLifecycleActionError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, (TerminalLifecycleStateError, InvalidLifecycleTransitionError)):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, ClosureReadinessBlockedError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": str(exc), "blocking_reasons": exc.blocking_reasons},
        )
    if isinstance(
        exc,
        (
            StandbyDurationExceededError,
            ReactivationNotAllowedError,
            StandbyExtensionNotAllowedError,
            ApprovalRequiredError,
        ),
    ):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if isinstance(exc, DuplicateActivityEventError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# ==============================================================================
# Inactivity and Lifecycle Standing
# ==============================================================================


@router.get("/organizations/{organization_id}", response_model=EntityLifecycleResponse)
def get_organization_lifecycle(
    organization_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> EntityLifecycleResponse:
    """Retrieve organization lifecycle status, inactivity metrics, and active standby."""
    try:
        assert_can_view_lifecycle(principal, org_id=organization_id)
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc

    rec = service.ensure_organization_initialized(organization_id)
    inactivity = service.evaluate_inactivity(organization_id)
    active_sb = service.repository.get_active_standby(organization_id)

    active_sb_resp = None
    if active_sb is not None:
        active_sb_resp = StandbyResponse(
            standby_id=active_sb.standby_id,
            entity_id=active_sb.entity_id,
            is_branch=active_sb.is_branch,
            status=active_sb.status,
            approved_duration_days=active_sb.approved_duration_days,
            started_at=active_sb.started_at,
            expires_at=active_sb.expires_at,
            reason=active_sb.reason,
            resumed_at=active_sb.resumed_at,
            extension_requested_days=active_sb.extension_requested_days,
            extension_approved=active_sb.extension_approved,
        )

    latest_react = service.repository.get_latest_reactivation_request(organization_id)
    latest_react_resp = None
    if latest_react is not None:
        latest_react_resp = ReactivationResponse(
            request_id=latest_react.request_id,
            entity_id=latest_react.entity_id,
            is_branch=latest_react.is_branch,
            status=latest_react.status,
            requested_at=latest_react.requested_at,
            reverification_completed=latest_react.reverification_completed,
            reverification_notes=latest_react.reverification_notes,
            reviewed_at=latest_react.reviewed_at,
            decision_reason=latest_react.decision_reason,
        )

    return EntityLifecycleResponse(
        entity_id=rec.entity_id,
        is_branch=False,
        organization_id=rec.organization_id,
        current_state=rec.current_state,
        last_meaningful_activity_at=rec.last_meaningful_activity_at,
        updated_at=rec.updated_at,
        active_standby=active_sb_resp,
        latest_reactivation=latest_react_resp,
        inactivity_summary=InactivitySummaryResponse(
            effective_elapsed_days=inactivity.effective_elapsed_days,
            remaining_days=inactivity.remaining_days,
            due_milestone=inactivity.due_milestone,
            is_threshold_reached=inactivity.is_threshold_reached,
            eligible_for_inactive_transition=inactivity.eligible_for_inactive_transition,
        ),
    )


@router.get("/branches/{branch_id}", response_model=EntityLifecycleResponse)
def get_branch_lifecycle(
    branch_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> EntityLifecycleResponse:
    """Retrieve branch lifecycle standing and inactivity metrics."""
    rec = service.repository.get_lifecycle_record(branch_id)
    if rec is None or not rec.is_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch '{branch_id}' not found.",
        )

    try:
        assert_can_view_lifecycle(
            principal, org_id=rec.organization_id, branch_id=branch_id
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc

    inactivity = service.evaluate_inactivity(branch_id)
    active_sb = service.repository.get_active_standby(branch_id)

    active_sb_resp = None
    if active_sb is not None:
        active_sb_resp = StandbyResponse(
            standby_id=active_sb.standby_id,
            entity_id=active_sb.entity_id,
            is_branch=active_sb.is_branch,
            status=active_sb.status,
            approved_duration_days=active_sb.approved_duration_days,
            started_at=active_sb.started_at,
            expires_at=active_sb.expires_at,
            reason=active_sb.reason,
            resumed_at=active_sb.resumed_at,
            extension_requested_days=active_sb.extension_requested_days,
            extension_approved=active_sb.extension_approved,
        )

    latest_react = service.repository.get_latest_reactivation_request(branch_id)
    latest_react_resp = None
    if latest_react is not None:
        latest_react_resp = ReactivationResponse(
            request_id=latest_react.request_id,
            entity_id=latest_react.entity_id,
            is_branch=latest_react.is_branch,
            status=latest_react.status,
            requested_at=latest_react.requested_at,
            reverification_completed=latest_react.reverification_completed,
            reverification_notes=latest_react.reverification_notes,
            reviewed_at=latest_react.reviewed_at,
            decision_reason=latest_react.decision_reason,
        )

    return EntityLifecycleResponse(
        entity_id=rec.entity_id,
        is_branch=True,
        organization_id=rec.organization_id,
        current_state=rec.current_state,
        last_meaningful_activity_at=rec.last_meaningful_activity_at,
        updated_at=rec.updated_at,
        active_standby=active_sb_resp,
        latest_reactivation=latest_react_resp,
        inactivity_summary=InactivitySummaryResponse(
            effective_elapsed_days=inactivity.effective_elapsed_days,
            remaining_days=inactivity.remaining_days,
            due_milestone=inactivity.due_milestone,
            is_threshold_reached=inactivity.is_threshold_reached,
            eligible_for_inactive_transition=inactivity.eligible_for_inactive_transition,
        ),
    )


# ==============================================================================
# Operational Activity Ingestion
# ==============================================================================


@router.post("/activity", status_code=status.HTTP_202_ACCEPTED)
def ingest_activity(
    payload: ActivityEventRequest,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> dict[str, str]:
    """Ingest operational or administrative activity event.

    Resets the inactivity clock if the activity type is qualifying.
    """
    event = ActivityEvent(
        event_id=payload.event_id,
        organization_id=payload.organization_id,
        branch_id=payload.branch_id,
        activity_type=payload.activity_type,
        occurred_at=payload.occurred_at,
        actor_id=payload.actor_id or principal.user_id,
        source=payload.source,
        metadata=payload.metadata,
    )

    try:
        updated = service.record_activity(event)
        return {
            "status": "recorded",
            "clock_updated": str(updated).lower(),
            "target": event.target_scope,
        }
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


# ==============================================================================
# Standby Management
# ==============================================================================


@router.post("/organizations/{organization_id}/standby", response_model=StandbyResponse)
def place_organization_standby(
    organization_id: UUID,
    payload: StandbyRequest,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> StandbyResponse:
    """Place organization into standby."""
    try:
        assert_can_manage_standby(principal, org_id=organization_id)
        standby = service.place_standby(
            entity_id=organization_id,
            is_branch=False,
            duration_days=payload.duration_days,
            reason=payload.reason,
            actor_id=principal.user_id,
        )
        return StandbyResponse(
            standby_id=standby.standby_id,
            entity_id=standby.entity_id,
            is_branch=standby.is_branch,
            status=standby.status,
            approved_duration_days=standby.approved_duration_days,
            started_at=standby.started_at,
            expires_at=standby.expires_at,
            reason=standby.reason,
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


@router.post("/organizations/{organization_id}/standby/resume")
def resume_organization_standby(
    organization_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> dict[str, str]:
    """Resume organization from standby."""
    try:
        assert_can_manage_standby(principal, org_id=organization_id)
        service.resume_standby(
            entity_id=organization_id,
            actor_id=principal.user_id,
            reason="Resumed by authorized administrator",
        )
        return {"status": "resumed", "current_state": "active"}
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


@router.post("/branches/{branch_id}/standby", response_model=StandbyResponse)
def place_branch_standby(
    branch_id: UUID,
    payload: StandbyRequest,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> StandbyResponse:
    """Place branch into standby."""
    rec = service.repository.get_lifecycle_record(branch_id)
    if rec is None or not rec.is_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch '{branch_id}' not found.",
        )

    try:
        assert_can_manage_standby(
            principal, org_id=rec.organization_id, branch_id=branch_id
        )
        standby = service.place_standby(
            entity_id=branch_id,
            is_branch=True,
            duration_days=payload.duration_days,
            reason=payload.reason,
            actor_id=principal.user_id,
        )
        return StandbyResponse(
            standby_id=standby.standby_id,
            entity_id=standby.entity_id,
            is_branch=standby.is_branch,
            status=standby.status,
            approved_duration_days=standby.approved_duration_days,
            started_at=standby.started_at,
            expires_at=standby.expires_at,
            reason=standby.reason,
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


@router.post("/branches/{branch_id}/standby/resume")
def resume_branch_standby(
    branch_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> dict[str, str]:
    """Resume branch from standby."""
    rec = service.repository.get_lifecycle_record(branch_id)
    if rec is None or not rec.is_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch '{branch_id}' not found.",
        )

    try:
        assert_can_manage_standby(
            principal, org_id=rec.organization_id, branch_id=branch_id
        )
        service.resume_standby(
            entity_id=branch_id,
            actor_id=principal.user_id,
            reason="Resumed by branch administrator",
        )
        return {"status": "resumed", "current_state": "active"}
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


@router.post("/standby/{entity_id}/extension", response_model=StandbyResponse)
def request_standby_extension(
    entity_id: UUID,
    payload: StandbyExtensionRequest,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> StandbyResponse:
    """Request standby duration extension (requires Platform Admin review)."""
    rec = service.repository.get_lifecycle_record(entity_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity '{entity_id}' not found.",
        )

    try:
        assert_can_manage_standby(
            principal,
            org_id=rec.organization_id,
            branch_id=entity_id if rec.is_branch else None,
        )
        standby = service.request_standby_extension(
            entity_id=entity_id,
            days=payload.extension_days,
            reason=payload.reason,
            actor_id=principal.user_id,
        )
        return StandbyResponse(
            standby_id=standby.standby_id,
            entity_id=standby.entity_id,
            is_branch=standby.is_branch,
            status=standby.status,
            approved_duration_days=standby.approved_duration_days,
            started_at=standby.started_at,
            expires_at=standby.expires_at,
            reason=standby.reason,
            extension_requested_days=standby.extension_requested_days,
            extension_approved=standby.extension_approved,
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


@router.post("/standby/{entity_id}/review-extension", response_model=StandbyResponse)
def review_standby_extension(
    entity_id: UUID,
    payload: StandbyExtensionReviewRequest,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> StandbyResponse:
    """Platform Admin review of a standby extension request."""
    try:
        assert_can_review_standby_extension(principal)
        standby = service.review_standby_extension(
            entity_id=entity_id,
            approved=payload.approved,
            reviewer_id=principal.user_id,
            notes=payload.review_notes,
        )
        return StandbyResponse(
            standby_id=standby.standby_id,
            entity_id=standby.entity_id,
            is_branch=standby.is_branch,
            status=standby.status,
            approved_duration_days=standby.approved_duration_days,
            started_at=standby.started_at,
            expires_at=standby.expires_at,
            reason=standby.reason,
            extension_requested_days=standby.extension_requested_days,
            extension_approved=standby.extension_approved,
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


# ==============================================================================
# Reactivation Operations
# ==============================================================================


@router.get("/reactivations", response_model=list[ReactivationResponse])
def list_pending_reactivations(
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> list[ReactivationResponse]:
    """List pending reactivation requests (Platform Admin)."""
    try:
        assert_can_review_reactivation(principal)
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc

    requests = service.repository.list_pending_reactivations()
    return [
        ReactivationResponse(
            request_id=r.request_id,
            entity_id=r.entity_id,
            is_branch=r.is_branch,
            status=r.status,
            requested_at=r.requested_at,
            reverification_completed=r.reverification_completed,
            reverification_notes=r.reverification_notes,
            reviewed_at=r.reviewed_at,
            decision_reason=r.decision_reason,
        )
        for r in requests
    ]


@router.post(
    "/reactivations",
    response_model=ReactivationResponse,
    status_code=status.HTTP_201_CREATED,
)
@router.post(
    "/reactivations/submit",
    response_model=ReactivationResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def submit_reactivation(
    payload: ReactivationSubmissionRequest,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> ReactivationResponse:
    """Submit a reactivation request for an inactive organization or branch."""
    rec = service.repository.get_lifecycle_record(payload.entity_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity '{payload.entity_id}' not found.",
        )

    try:
        assert_can_request_reactivation(
            principal,
            org_id=rec.organization_id,
            branch_id=payload.entity_id if payload.is_branch else None,
        )
        req = service.submit_reactivation_request(
            entity_id=payload.entity_id,
            is_branch=payload.is_branch,
            requested_by=principal.user_id,
            updated_information=payload.updated_information,
            document_reference_ids=payload.document_reference_ids,
        )
        return ReactivationResponse(
            request_id=req.request_id,
            entity_id=req.entity_id,
            is_branch=req.is_branch,
            status=req.status,
            requested_at=req.requested_at,
            reverification_completed=req.reverification_completed,
            reverification_notes=req.reverification_notes,
            reviewed_at=req.reviewed_at,
            decision_reason=req.decision_reason,
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


@router.post(
    "/reactivations/{request_id}/reverify", response_model=ReactivationResponse
)
def complete_reverification(
    request_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> ReactivationResponse:
    """WP6-B reverification completion callback."""
    try:
        assert_can_review_reactivation(principal)
        req = service.complete_reverification(request_id, reviewer_id=principal.user_id)
        return ReactivationResponse(
            request_id=req.request_id,
            entity_id=req.entity_id,
            is_branch=req.is_branch,
            status=req.status,
            requested_at=req.requested_at,
            reverification_completed=req.reverification_completed,
            reverification_notes=req.reverification_notes,
            reviewed_at=req.reviewed_at,
            decision_reason=req.decision_reason,
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post("/reactivations/{request_id}/review", response_model=ReactivationResponse)
def review_reactivation(
    request_id: UUID,
    payload: ReactivationReviewRequest,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> ReactivationResponse:
    """Platform Admin review decision for reactivation."""
    try:
        assert_can_review_reactivation(principal)
        req = service.review_reactivation(
            request_id=request_id,
            approved=payload.approved,
            reviewer_id=principal.user_id,
            reason=payload.reason,
        )
        return ReactivationResponse(
            request_id=req.request_id,
            entity_id=req.entity_id,
            is_branch=req.is_branch,
            status=req.status,
            requested_at=req.requested_at,
            reverification_completed=req.reverification_completed,
            reverification_notes=req.reverification_notes,
            reviewed_at=req.reviewed_at,
            decision_reason=req.decision_reason,
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


# ==============================================================================
# Branch Closure Operations
# ==============================================================================


@router.post("/branches/{branch_id}/closure-request")
def request_branch_closure(
    branch_id: UUID,
    payload: BranchClosureRequest,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> dict[str, str]:
    """Place branch into CLOSURE_PENDING."""
    rec = service.repository.get_lifecycle_record(branch_id)
    if rec is None or not rec.is_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch '{branch_id}' not found.",
        )

    try:
        assert_can_manage_closure(
            principal, org_id=rec.organization_id, branch_id=branch_id
        )
        service.request_branch_closure(
            branch_id=branch_id,
            actor_id=principal.user_id,
            reason=payload.reason,
        )
        return {"status": "closure_pending", "branch_id": str(branch_id)}
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


@router.get(
    "/branches/{branch_id}/closure-readiness", response_model=ClosureReadinessResponse
)
def get_branch_closure_readiness(
    branch_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> ClosureReadinessResponse:
    """Evaluate fail-closed closure readiness across volunteers, inventory, and assistance."""
    rec = service.repository.get_lifecycle_record(branch_id)
    if rec is None or not rec.is_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch '{branch_id}' not found.",
        )

    try:
        assert_can_view_lifecycle(
            principal, org_id=rec.organization_id, branch_id=branch_id
        )
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc

    assessment = service.evaluate_branch_closure_readiness(branch_id)

    items = [
        ClosureCheckItemResponse(
            check_type=res.check_type,
            status=res.status,
            outstanding_count=res.outstanding_count,
            details=res.details,
            error_message=res.error_message,
        )
        for res in assessment.results.values()
    ]

    return ClosureReadinessResponse(
        entity_id=assessment.entity_id,
        is_branch=assessment.is_branch,
        evaluated_at=assessment.evaluated_at,
        is_closure_ready=assessment.is_closure_ready,
        checks=items,
        blocking_reasons=assessment.blocking_reasons,
    )


@router.post("/branches/{branch_id}/closure-complete")
def complete_branch_closure(
    branch_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> dict[str, str]:
    """Complete branch closure after readiness verification."""
    rec = service.repository.get_lifecycle_record(branch_id)
    if rec is None or not rec.is_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch '{branch_id}' not found.",
        )

    try:
        assert_can_manage_closure(
            principal, org_id=rec.organization_id, branch_id=branch_id
        )
        service.complete_branch_closure(
            branch_id=branch_id,
            actor_id=principal.user_id,
            reason="Branch closure verified and completed",
        )
        return {"status": "closed", "branch_id": str(branch_id)}
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


@router.post("/branches/{branch_id}/closure-cancel")
def cancel_branch_closure(
    branch_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> dict[str, str]:
    """Cancel closure and return branch to active."""
    rec = service.repository.get_lifecycle_record(branch_id)
    if rec is None or not rec.is_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Branch '{branch_id}' not found.",
        )

    try:
        assert_can_manage_closure(
            principal, org_id=rec.organization_id, branch_id=branch_id
        )
        service.cancel_branch_closure(
            branch_id=branch_id,
            actor_id=principal.user_id,
            reason="Closure cancelled by administrator",
        )
        return {"status": "active", "branch_id": str(branch_id)}
    except LifecycleError as exc:
        raise _map_lifecycle_error_to_http(exc) from exc


# ==============================================================================
# Audit History & Platform Admin Overview
# ==============================================================================


@router.get("/history/{entity_id}", response_model=list[LifecycleEventItemResponse])
def get_lifecycle_history(
    entity_id: UUID,
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> list[LifecycleEventItemResponse]:
    """Retrieve immutable lifecycle audit event history for an organization or branch."""
    rec = service.repository.get_lifecycle_record(entity_id)
    if rec is not None:
        assert_can_view_lifecycle(
            principal,
            org_id=rec.organization_id,
            branch_id=entity_id if rec.is_branch else None,
        )
    elif not has_platform_admin_role(principal):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied.",
        )

    events = service.repository.get_lifecycle_events(entity_id)
    return [
        LifecycleEventItemResponse(
            event_name=evt.event_name,
            organization_id=evt.organization_id,
            branch_id=evt.branch_id,
            actor_id=evt.actor_id,
            previous_state=evt.previous_state,
            new_state=evt.new_state,
            timestamp=evt.timestamp,
            reason=evt.reason,
            approval_reference=evt.approval_reference,
        )
        for evt in events
    ]


@router.get("/admin/overview", response_model=PlatformAdminOverviewResponse)
def get_platform_admin_overview(
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> PlatformAdminOverviewResponse:
    """Platform-wide lifecycle statistics for Platform Admin dashboard."""
    if not has_platform_admin_role(principal):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Admin privileges required.",
        )

    records = service.repository.list_all_lifecycle_records()
    now_time = datetime.now(UTC)

    active_orgs = 0
    standby_orgs = 0
    inactive_orgs = 0
    suspended_orgs = 0
    total_branches = 0
    standby_branches = 0
    closure_pending_branches = 0
    upcoming_warnings = 0

    for r in records:
        if r.is_branch:
            total_branches += 1
            if r.current_state == "standby":
                standby_branches += 1
            elif r.current_state == "closure_pending":
                closure_pending_branches += 1
        else:
            if r.current_state == "active":
                active_orgs += 1
            elif r.current_state == "standby":
                standby_orgs += 1
            elif r.current_state == "inactive":
                inactive_orgs += 1
            elif r.current_state == "suspended":
                suspended_orgs += 1

        if r.current_state != "closed":
            inactivity = service.evaluate_inactivity(r.entity_id, as_of=now_time)
            if inactivity.due_milestone is not None:
                upcoming_warnings += 1

    pending_reactivations = service.repository.list_pending_reactivations()

    return PlatformAdminOverviewResponse(
        total_active_organizations=active_orgs,
        total_standby_organizations=standby_orgs,
        total_inactive_organizations=inactive_orgs,
        total_suspended_organizations=suspended_orgs,
        total_branches=total_branches,
        total_standby_branches=standby_branches,
        total_closure_pending_branches=closure_pending_branches,
        pending_reactivations_count=len(pending_reactivations),
        upcoming_warnings_count=upcoming_warnings,
    )


@router.post("/admin/scheduler/run")
def trigger_inactivity_scheduler(
    service: Annotated[LifecycleService, Depends(get_lifecycle_service)],
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> dict[str, Any]:
    """Manually trigger background inactivity evaluation and auto-resumptions (Platform Admin)."""
    if not has_platform_admin_role(principal):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Admin privileges required.",
        )

    resumed_count = service.process_expired_standbys()
    evaluations = service.process_inactivity_cycle()

    return {
        "status": "completed",
        "triggered": True,
        "standbys_resumed": resumed_count,
        "entities_evaluated": len(evaluations),
        "message": (
            f"Scheduler run completed: {len(evaluations)} entities evaluated, "
            f"{resumed_count} standbys resumed."
        ),
    }
