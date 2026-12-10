"""FastAPI v1 router for Stage F Assistance Delivery & Verification and Stage G Verified Impact Records."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.deliveries.dependencies import (
    get_delivery_service,
    get_impact_summarization_service,
)
from app.deliveries.enums import DeliveryStatus
from app.deliveries.exceptions import (
    DeliveryAuthorizationError,
    DeliveryConflictError,
    DeliveryNotFoundError,
    DeliveryValidationError,
    InvalidDeliveryTransitionError,
    RestrictedDeliveryMutationError,
)
from app.deliveries.impact_ai import ImpactSummarizationService
from app.deliveries.schemas import (
    AssistanceDeliveryDetailResponse,
    DeliveryCancelRequest,
    DeliveryCreateRequest,
    DeliveryDispatchRequest,
    DeliveryEvidenceReviewRequest,
    DeliveryEvidenceSummaryResponse,
    DeliveryEvidenceUploadRequest,
    DeliveryListResponse,
    DeliveryReportRequest,
    DeliveryReversalRequest,
    DeliveryVerifyRequest,
    ImpactAISummaryRequest,
    ImpactAISummaryResponse,
    NeedImpactSummaryResponse,
)
from app.deliveries.service import DeliveryService
from app.identity.contracts import AuthenticatedPrincipal
from app.members.service import IdempotencyService
from app.onboarding.document_validation import CANONICAL_MIME_TO_DEFAULT_EXTENSION
from app.sessions.dependencies import get_current_principal

router = APIRouter()


def _map_delivery_exception(exc: Exception) -> HTTPException:
    if isinstance(exc, (DeliveryAuthorizationError, RestrictedDeliveryMutationError)):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, DeliveryNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, (DeliveryConflictError, InvalidDeliveryTransitionError)):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, DeliveryValidationError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected error occurred while processing the delivery request.",
    )


@router.get(
    "/organizations/{organization_id}/deliveries",
    response_model=DeliveryListResponse,
    summary="List organization or branch-scoped assistance deliveries",
)
def list_organization_deliveries(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    status_filter: Annotated[DeliveryStatus | None, Query(alias="status")] = None,
    need_id: Annotated[UUID | None, Query()] = None,
    collaboration_id: Annotated[UUID | None, Query()] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
) -> DeliveryListResponse:
    try:
        return service.list_organization_deliveries(
            principal,
            organization_id,
            status_filter=status_filter,
            need_id=need_id,
            collaboration_id=collaboration_id,
            branch_id=branch_id,
        )
    except Exception as exc:
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/organizations/{organization_id}/deliveries",
    response_model=AssistanceDeliveryDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new assistance delivery (optionally dispatching immediately)",
)
def create_organization_delivery(
    organization_id: UUID,
    payload: DeliveryCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> AssistanceDeliveryDetailResponse:
    idem = IdempotencyService(db)
    req_hash_payload = {
        "organization_id": str(organization_id),
        "need_id": str(payload.need_id),
        "collaboration_id": str(payload.collaboration_id),
        "volunteer_assignment_id": str(payload.volunteer_assignment_id)
        if payload.volunteer_assignment_id
        else None,
        "resource_name": payload.resource_name,
        "unit": payload.unit,
        "expected_quantity": payload.expected_quantity,
    }
    try:
        cached = idem.check(
            idempotency_key=idempotency_key,
            scope="assistance_delivery_create",
            request_payload=req_hash_payload,
        )
        if cached is not None:
            return AssistanceDeliveryDetailResponse(**cached[1])
        result = service.create_delivery(principal, organization_id, payload)
        idem.store(
            idempotency_key=idempotency_key,
            scope="assistance_delivery_create",
            request_payload=req_hash_payload,
            response_status=status.HTTP_201_CREATED,
            response_body=result.model_dump(mode="json"),
        )
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise _map_delivery_exception(exc) from exc


@router.get(
    "/me/deliveries",
    response_model=DeliveryListResponse,
    summary="List assistance deliveries associated with the volunteer's active assignments",
)
def list_my_deliveries(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    status_filter: Annotated[DeliveryStatus | None, Query(alias="status")] = None,
) -> DeliveryListResponse:
    try:
        return service.list_my_volunteer_deliveries(
            principal, status_filter=status_filter
        )
    except Exception as exc:
        raise _map_delivery_exception(exc) from exc


@router.get(
    "/deliveries/impact/summary",
    response_model=NeedImpactSummaryResponse,
    summary="Get strictly verified impact aggregation with explicit exclusions and provenance",
)
def get_verified_impact_summary(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    organization_id: Annotated[UUID | None, Query()] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
    need_id: Annotated[UUID | None, Query()] = None,
    collaboration_id: Annotated[UUID | None, Query()] = None,
    category: Annotated[str | None, Query(max_length=64)] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> NeedImpactSummaryResponse:
    try:
        return service.get_impact_summary(
            principal,
            organization_id=organization_id,
            branch_id=branch_id,
            need_id=need_id,
            collaboration_id=collaboration_id,
            category=category,
            date_from=date_from,
            date_to=date_to,
        )
    except Exception as exc:
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/deliveries/impact/ai-summary",
    response_model=ImpactAISummaryResponse,
    summary="Generate disabled-by-default AI or deterministic summary from strictly verified impact aggregates",
)
def summarize_verified_impact(
    payload: ImpactAISummaryRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[
        ImpactSummarizationService, Depends(get_impact_summarization_service)
    ],
) -> ImpactAISummaryResponse:
    try:
        return service.summarize_verified_impact(principal, payload)
    except Exception as exc:
        raise _map_delivery_exception(exc) from exc


@router.get(
    "/deliveries/{delivery_id}",
    response_model=AssistanceDeliveryDetailResponse,
    summary="Get full delivery detail, evidence metadata, verifications, audit trail, and impact records",
)
def get_delivery_detail(
    delivery_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
) -> AssistanceDeliveryDetailResponse:
    try:
        return service.get_delivery_detail(principal, delivery_id)
    except Exception as exc:
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/deliveries/{delivery_id}/dispatch",
    response_model=AssistanceDeliveryDetailResponse,
    summary="Record dispatch for a draft delivery",
)
def dispatch_delivery(
    delivery_id: UUID,
    payload: DeliveryDispatchRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssistanceDeliveryDetailResponse:
    try:
        result = service.dispatch_delivery(principal, delivery_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/deliveries/{delivery_id}/report",
    response_model=AssistanceDeliveryDetailResponse,
    summary="Report field delivery outcome (full, partial, or failed); remains unverified until officer review",
)
def report_delivery(
    delivery_id: UUID,
    payload: DeliveryReportRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssistanceDeliveryDetailResponse:
    try:
        result = service.report_delivery(principal, delivery_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/deliveries/{delivery_id}/evidence",
    response_model=DeliveryEvidenceSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Attach private delivery proof evidence",
)
def upload_delivery_evidence(
    delivery_id: UUID,
    payload: DeliveryEvidenceUploadRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    db: Annotated[Session, Depends(get_db)],
) -> DeliveryEvidenceSummaryResponse:
    try:
        result = service.upload_delivery_evidence(principal, delivery_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise _map_delivery_exception(exc) from exc


@router.get(
    "/deliveries/{delivery_id}/evidence/{evidence_id}/file",
    summary="Stream private delivery evidence bytes strictly for authorized actors (no-store)",
)
def download_delivery_evidence_file(
    delivery_id: UUID,
    evidence_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    download: Annotated[bool, Query()] = False,
) -> Response:
    try:
        content, mime_type, filename = service.download_delivery_evidence(
            principal, delivery_id, evidence_id
        )
        disposition = "attachment" if download else "inline"
        ext = CANONICAL_MIME_TO_DEFAULT_EXTENSION.get(mime_type, "")
        safe_name = filename.replace('"', "") or f"delivery-evidence{ext}"
        return Response(
            content=content,
            media_type=mime_type,
            headers={
                "Content-Disposition": f'{disposition}; filename="{safe_name}"',
                "Cache-Control": "no-store, no-cache, must-revalidate, private",
                "Pragma": "no-cache",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox; default-src 'none'",
            },
        )
    except Exception as exc:
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/deliveries/{delivery_id}/evidence/{evidence_id}/review",
    response_model=DeliveryEvidenceSummaryResponse,
    summary="Accept or reject an uploaded delivery evidence file",
)
def review_delivery_evidence(
    delivery_id: UUID,
    evidence_id: UUID,
    payload: DeliveryEvidenceReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    db: Annotated[Session, Depends(get_db)],
) -> DeliveryEvidenceSummaryResponse:
    try:
        result = service.review_delivery_evidence(
            principal, delivery_id, evidence_id, payload
        )
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/deliveries/{delivery_id}/verify",
    response_model=AssistanceDeliveryDetailResponse,
    summary="Human officer verification of a reported delivery (approve full/partial, reject, dispute, or request evidence)",
)
def verify_delivery(
    delivery_id: UUID,
    payload: DeliveryVerifyRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssistanceDeliveryDetailResponse:
    try:
        result = service.verify_delivery(principal, delivery_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/deliveries/{delivery_id}/cancel",
    response_model=AssistanceDeliveryDetailResponse,
    summary="Cancel a non-verified delivery with mandatory audit reason",
)
def cancel_delivery(
    delivery_id: UUID,
    payload: DeliveryCancelRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssistanceDeliveryDetailResponse:
    try:
        result = service.cancel_delivery(principal, delivery_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise _map_delivery_exception(exc) from exc


@router.post(
    "/deliveries/{delivery_id}/reverse",
    response_model=AssistanceDeliveryDetailResponse,
    summary="Auditably reverse or supersede a previously verified delivery and recalculate impact",
)
def reverse_delivery_verification(
    delivery_id: UUID,
    payload: DeliveryReversalRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DeliveryService, Depends(get_delivery_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssistanceDeliveryDetailResponse:
    try:
        result = service.reverse_or_correct_verification(
            principal, delivery_id, payload
        )
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise _map_delivery_exception(exc) from exc
