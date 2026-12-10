"""Service layer for Stage F (Assistance Delivery, Evidence & Verification)
and Stage G (Verified Impact Aggregation & Auditable Reversals).
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.deliveries.authorization import (
    DeliveryAuthorizationResolver,
    DeliveryOrgScope,
    enforce_not_restricted,
)
from app.deliveries.enums import (
    DeliveryAuditAction,
    DeliveryEvidenceReviewStatus,
    DeliveryReportedOutcome,
    DeliveryStatus,
    DeliveryVerificationDecision,
)
from app.deliveries.exceptions import (
    DeliveryAuthorizationError,
    DeliveryConflictError,
    DeliveryNotFoundError,
    DeliveryValidationError,
    InvalidDeliveryTransitionError,
)
from app.deliveries.models import (
    AssistanceDelivery,
    DeliveryAuditLog,
    DeliveryEvidence,
    DeliveryVerification,
    NeedImpactRecord,
)
from app.deliveries.repository import DeliveryRepository
from app.deliveries.schemas import (
    AssistanceDeliveryDetailResponse,
    AssistanceDeliveryResponse,
    DeliveryAuditLogResponse,
    DeliveryCancelRequest,
    DeliveryCreateRequest,
    DeliveryDispatchRequest,
    DeliveryEvidenceReviewRequest,
    DeliveryEvidenceSummaryResponse,
    DeliveryEvidenceUploadRequest,
    DeliveryListResponse,
    DeliveryReportRequest,
    DeliveryReversalRequest,
    DeliveryVerificationResponse,
    DeliveryVerifyRequest,
    ImpactAggregateByBranch,
    ImpactAggregateByCategory,
    ImpactAggregateByContribution,
    ImpactAggregateByNeed,
    ImpactAggregateByOrg,
    ImpactAggregateByPeriod,
    NeedImpactRecordResponse,
    NeedImpactSummaryResponse,
)
from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import AccountStatus
from app.identity.models import UserAccount
from app.members.enums import MembershipStatus, VolunteerAssignmentStatus
from app.members.models import (
    OrganizationMembership,
    VolunteerAssignment,
)
from app.needs.enums import (
    CollaborationStatus,
    NeedStatus,
    NeedVerificationStatus,
    NeedWorkflowStatus,
)
from app.needs.models import CommunityNeed, NeedCollaboration
from app.onboarding.dependencies import get_file_storage
from app.onboarding.storage import BaseFileStorage
from app.organizations.models import Organization, OrganizationBranch

_ALLOWED_EVIDENCE_MIME_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
    }
)
_MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
_MAX_EVIDENCE_PER_DELIVERY = 10


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _norm_key(name: str, unit: str) -> tuple[str, str]:
    return name.strip().lower(), unit.strip().lower()


def _generate_delivery_code() -> str:
    stamp = _utcnow().strftime("%Y%m%d")
    return f"DLV-{stamp}-{uuid4().hex[:6].upper()}"


class DeliveryService:
    """Transactional coordinator for Stage F delivery operations and Stage G impact ledger."""

    def __init__(
        self,
        session: Session,
        storage: BaseFileStorage | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._repo = DeliveryRepository(session)
        self._authz = DeliveryAuthorizationResolver(session)
        self._storage = storage
        self._settings = settings or get_settings()

    def _get_storage(self) -> BaseFileStorage:
        if self._storage is None:
            self._storage = get_file_storage(settings=self._settings)
        return self._storage

    @staticmethod
    def _primary_role(principal: AuthenticatedPrincipal) -> str:
        for grant in principal.grants:
            return grant.role_code.value
        return "authenticated_user"

    @staticmethod
    def _assert_expected_version(
        delivery: AssistanceDelivery, expected_version: int | None
    ) -> None:
        if expected_version is not None and delivery.version != expected_version:
            raise DeliveryConflictError(
                "Delivery record was updated concurrently by another user. Refresh and retry."
            )

    def _load_need_and_collaboration(
        self,
        *,
        need_id: UUID,
        collaboration_id: UUID,
        lock_collaboration: bool = False,
    ) -> tuple[CommunityNeed, NeedCollaboration]:
        need = self._session.execute(
            select(CommunityNeed).where(CommunityNeed.id == need_id)
        ).scalar_one_or_none()
        if need is None:
            raise DeliveryNotFoundError(f"Community need '{need_id}' was not found.")

        collab_stmt = select(NeedCollaboration).where(
            NeedCollaboration.id == collaboration_id
        )
        if lock_collaboration:
            collab_stmt = collab_stmt.with_for_update()
        collab = self._session.execute(collab_stmt).scalar_one_or_none()
        if collab is None or collab.need_id != need.id:
            raise DeliveryNotFoundError(
                f"NGO contribution '{collaboration_id}' was not found for need '{need_id}'."
            )
        return need, collab

    @staticmethod
    def _validate_need_and_collaboration_eligible(
        need: CommunityNeed, collab: NeedCollaboration
    ) -> None:
        if need.verification_status != NeedVerificationStatus.VERIFIED.value:
            raise DeliveryValidationError(
                "Assistance deliveries require a human-verified community need."
            )
        if need.workflow_status != NeedWorkflowStatus.APPROVED.value:
            raise DeliveryValidationError(
                "Assistance deliveries require an approved community need."
            )
        if need.status in (NeedStatus.CLOSED.value, NeedStatus.CANCELLED.value):
            raise DeliveryValidationError(
                f"Community need '{need.id}' is '{need.status}' and cannot accept new deliveries."
            )
        if collab.status not in (
            CollaborationStatus.ACCEPTED.value,
            CollaborationStatus.IN_PROGRESS.value,
        ):
            raise DeliveryConflictError(
                f"Deliveries can only be created against accepted or in-progress contributions (current status: '{collab.status}')."
            )

    def _committed_quantity_limit(
        self,
        need: CommunityNeed,
        collab: NeedCollaboration,
        *,
        resource_name: str,
        unit: str,
    ) -> float | None:
        target = _norm_key(resource_name, unit)
        resources = list(collab.contributed_resources or [])
        if resources:
            for item in resources:
                key = _norm_key(str(item.get("name", "")), str(item.get("unit", "")))
                if key == target:
                    qty = float(item.get("quantity") or 0.0)
                    return qty
            raise DeliveryValidationError(
                f"Resource '{resource_name} ({unit})' does not match any accepted item on this NGO contribution."
            )

        # Fallback if legacy text-only collaboration without itemized resources: cap at need requirement if listed
        for req in need.required_resources or []:
            key = _norm_key(str(req.get("name", "")), str(req.get("unit", "")))
            if key == target:
                return float(req.get("quantity") or 0.0)
        return None

    def _validate_quantity_against_contribution(
        self,
        need: CommunityNeed,
        collab: NeedCollaboration,
        *,
        resource_name: str,
        unit: str,
        candidate_quantity: float,
        exclude_delivery_id: UUID | None = None,
    ) -> None:
        committed_limit = self._committed_quantity_limit(
            need, collab, resource_name=resource_name, unit=unit
        )
        if committed_limit is None:
            return
        already_allocated = self._repo.sum_allocated_quantity_for_resource(
            collab.id,
            resource_name=resource_name,
            unit=unit,
            exclude_delivery_id=exclude_delivery_id,
        )
        if already_allocated + candidate_quantity > committed_limit + 1e-9:
            remaining = max(0.0, committed_limit - already_allocated)
            raise DeliveryConflictError(
                f"Delivery quantity ({candidate_quantity:g} {unit}) exceeds remaining committed capacity ({remaining:g} of {committed_limit:g} {unit}) for '{resource_name}'."
            )

    def _load_assignment_if_linked(
        self,
        assignment_id: UUID | None,
    ) -> VolunteerAssignment | None:
        if assignment_id is None:
            return None
        return self._session.execute(
            select(VolunteerAssignment).where(VolunteerAssignment.id == assignment_id)
        ).scalar_one_or_none()

    def _is_assigned_volunteer(
        self,
        principal: AuthenticatedPrincipal,
        delivery: AssistanceDelivery,
        assignment: VolunteerAssignment | None = None,
    ) -> bool:
        if delivery.volunteer_assignment_id is None or principal.is_restricted:
            return False
        asgn = assignment or self._load_assignment_if_linked(
            delivery.volunteer_assignment_id
        )
        if asgn is None or asgn.assigned_user_id != principal.user_id:
            return False
        # Verify volunteer user and NGO membership are active
        user_status = self._session.execute(
            select(UserAccount.status).where(UserAccount.id == principal.user_id)
        ).scalar_one_or_none()
        if user_status is not None and user_status != AccountStatus.ACTIVE.value:
            return False
        membership = self._session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == principal.user_id,
                OrganizationMembership.organization_id == delivery.organization_id,
            )
        ).scalar_one_or_none()
        if membership is None or membership.status != MembershipStatus.ACTIVE.value:
            return False
        return asgn.status not in (
            VolunteerAssignmentStatus.DECLINED.value,
            VolunteerAssignmentStatus.CANCELLED.value,
        )

    def _record_audit(
        self,
        *,
        delivery: AssistanceDelivery,
        principal: AuthenticatedPrincipal,
        action: DeliveryAuditAction,
        from_state: str | None = None,
        to_state: str | None = None,
        reason: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        entry = DeliveryAuditLog(
            delivery_id=delivery.id,
            need_id=delivery.need_id,
            collaboration_id=delivery.collaboration_id,
            organization_id=delivery.organization_id,
            branch_id=delivery.branch_id,
            actor_user_id=principal.user_id,
            actor_role=self._primary_role(principal),
            action=action.value,
            from_state=from_state,
            to_state=to_state,
            reason=reason,
            details=details or {},
        )
        self._repo.add(entry)

    def _can_user_verify_this_delivery(
        self,
        scope: DeliveryOrgScope,
        principal: AuthenticatedPrincipal,
        delivery: AssistanceDelivery,
        assignment: VolunteerAssignment | None,
    ) -> bool:
        if principal.is_restricted or not scope.can_verify:
            return False
        if not scope.permits_branch(delivery.branch_id):
            return False
        if delivery.status != DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value:
            return False
        # Anti-self-verification guard
        blocked_actors: set[UUID] = set()
        if delivery.reported_by_user_id is not None:
            blocked_actors.add(delivery.reported_by_user_id)
        if delivery.dispatched_by_user_id is not None:
            blocked_actors.add(delivery.dispatched_by_user_id)
        if assignment is not None:
            blocked_actors.add(assignment.assigned_user_id)
        return principal.user_id not in blocked_actors

    def _serialize_delivery(
        self,
        delivery: AssistanceDelivery,
        *,
        scope: DeliveryOrgScope | None,
        principal: AuthenticatedPrincipal,
        is_assigned_volunteer: bool,
        assignment: VolunteerAssignment | None,
        need_title: str | None,
        org_name: str | None,
        branch_name: str | None,
        user_names: dict[UUID, str],
    ) -> AssistanceDeliveryResponse:
        assigned_vol_name = (
            user_names.get(assignment.assigned_user_id)
            if assignment is not None
            else None
        )
        can_coord = bool(
            scope is not None
            and not principal.is_restricted
            and scope.can_coordinate
            and scope.permits_branch(delivery.branch_id)
        )
        can_dispatch = can_coord and delivery.status == DeliveryStatus.DRAFT.value
        can_report = (
            (can_coord or is_assigned_volunteer)
            and not principal.is_restricted
            and delivery.status == DeliveryStatus.DISPATCHED.value
        )
        can_verify = scope is not None and self._can_user_verify_this_delivery(
            scope, principal, delivery, assignment
        )
        can_reverse = bool(
            scope is not None
            and not principal.is_restricted
            and scope.can_reverse
            and scope.permits_branch(delivery.branch_id)
            and delivery.status
            in (
                DeliveryStatus.VERIFIED.value,
                DeliveryStatus.PARTIALLY_DELIVERED.value,
            )
        )
        can_cancel = can_coord and delivery.status in (
            DeliveryStatus.DRAFT.value,
            DeliveryStatus.DISPATCHED.value,
            DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value,
        )
        can_upload_evidence = (
            (can_coord or is_assigned_volunteer)
            and not principal.is_restricted
            and delivery.status
            not in (
                DeliveryStatus.VERIFIED.value,
                DeliveryStatus.PARTIALLY_DELIVERED.value,
                DeliveryStatus.CANCELLED.value,
            )
        )

        ev_summaries = [
            DeliveryEvidenceSummaryResponse(
                id=ev.id,
                delivery_id=ev.delivery_id,
                uploaded_by_user_id=ev.uploaded_by_user_id,
                uploaded_by_name=user_names.get(ev.uploaded_by_user_id),
                evidence_kind=ev.evidence_kind,  # type: ignore[arg-type]
                file_name=ev.file_name,
                mime_type=ev.mime_type,
                file_size_bytes=ev.file_size_bytes,
                checksum_sha256=ev.checksum_sha256,
                caption=ev.caption,
                review_status=ev.review_status,  # type: ignore[arg-type]
                reviewed_by_user_id=ev.reviewed_by_user_id,
                reviewed_at=ev.reviewed_at,
                rejection_reason=ev.rejection_reason,
                created_at=ev.created_at,
            )
            for ev in (delivery.evidence_items or [])
        ]

        return AssistanceDeliveryResponse(
            id=delivery.id,
            delivery_code=delivery.delivery_code,
            need_id=delivery.need_id,
            need_title=need_title,
            collaboration_id=delivery.collaboration_id,
            volunteer_assignment_id=delivery.volunteer_assignment_id,
            volunteer_assignment_title=assignment.title if assignment else None,
            assigned_volunteer_name=assigned_vol_name,
            organization_id=delivery.organization_id,
            organization_name=org_name,
            branch_id=delivery.branch_id,
            branch_name=branch_name,
            category=delivery.category,
            resource_name=delivery.resource_name,
            unit=delivery.unit,
            expected_quantity=delivery.expected_quantity,
            dispatched_quantity=delivery.dispatched_quantity,
            reported_delivered_quantity=delivery.reported_delivered_quantity,
            verified_delivered_quantity=delivery.verified_delivered_quantity,
            reported_outcome=delivery.reported_outcome,  # type: ignore[arg-type]
            status=DeliveryStatus(delivery.status),
            additional_evidence_requested=delivery.additional_evidence_requested,
            evidence_request_note=delivery.evidence_request_note,
            delivery_notes=delivery.delivery_notes,
            dispatch_notes=delivery.dispatch_notes,
            report_notes=delivery.report_notes,
            cancellation_reason=delivery.cancellation_reason,
            dispute_reason=delivery.dispute_reason,
            created_by_user_id=delivery.created_by_user_id,
            dispatched_by_user_id=delivery.dispatched_by_user_id,
            reported_by_user_id=delivery.reported_by_user_id,
            verified_by_user_id=delivery.verified_by_user_id,
            cancelled_by_user_id=delivery.cancelled_by_user_id,
            dispatch_timestamp=delivery.dispatch_timestamp,
            delivery_report_timestamp=delivery.delivery_report_timestamp,
            verification_timestamp=delivery.verification_timestamp,
            cancelled_at=delivery.cancelled_at,
            version=delivery.version,
            created_at=delivery.created_at,
            updated_at=delivery.updated_at,
            evidence_count=len(ev_summaries),
            evidence_items=ev_summaries,
            can_dispatch=can_dispatch,
            can_report=can_report,
            can_verify=can_verify,
            can_reverse=can_reverse,
            can_cancel=can_cancel,
            can_upload_evidence=can_upload_evidence,
        )

    def _load_lookup_maps(
        self, deliveries: list[AssistanceDelivery]
    ) -> tuple[
        dict[UUID, str],
        dict[UUID, str],
        dict[UUID, str],
        dict[UUID, VolunteerAssignment],
        dict[UUID, str],
    ]:
        need_ids = {d.need_id for d in deliveries}
        org_ids = {d.organization_id for d in deliveries}
        branch_ids = {d.branch_id for d in deliveries if d.branch_id is not None}
        asgn_ids = {
            d.volunteer_assignment_id
            for d in deliveries
            if d.volunteer_assignment_id is not None
        }

        need_titles: dict[UUID, str] = {}
        if need_ids:
            for nid, title in self._session.execute(
                select(CommunityNeed.id, CommunityNeed.title).where(
                    CommunityNeed.id.in_(need_ids)
                )
            ).all():
                need_titles[nid] = title

        org_names: dict[UUID, str] = {}
        if org_ids:
            for oid, disp, name in self._session.execute(
                select(
                    Organization.id, Organization.display_name, Organization.name
                ).where(Organization.id.in_(org_ids))
            ).all():
                org_names[oid] = disp or name

        branch_names: dict[UUID, str] = {}
        if branch_ids:
            for bid, bname in self._session.execute(
                select(OrganizationBranch.id, OrganizationBranch.name).where(
                    OrganizationBranch.id.in_(branch_ids)
                )
            ).all():
                branch_names[bid] = bname

        assignments_map: dict[UUID, VolunteerAssignment] = {}
        user_ids: set[UUID] = set()
        if asgn_ids:
            for asgn in (
                self._session.execute(
                    select(VolunteerAssignment).where(
                        VolunteerAssignment.id.in_(asgn_ids)
                    )
                )
                .scalars()
                .all()
            ):
                assignments_map[asgn.id] = asgn
                user_ids.add(asgn.assigned_user_id)

        for d in deliveries:
            for ev in d.evidence_items or []:
                user_ids.add(ev.uploaded_by_user_id)
            for v in d.verifications or []:
                user_ids.add(v.verifier_user_id)

        user_names: dict[UUID, str] = {}
        if user_ids:
            for uid, full_name in self._session.execute(
                select(UserAccount.id, UserAccount.full_name).where(
                    UserAccount.id.in_(user_ids)
                )
            ).all():
                if full_name:
                    user_names[uid] = full_name

        return need_titles, org_names, branch_names, assignments_map, user_names

    # ------------------------------------------------------------------
    # Stage F CRUD, Transitions & Evidence
    # ------------------------------------------------------------------

    def create_delivery(
        self,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        payload: DeliveryCreateRequest,
    ) -> AssistanceDeliveryDetailResponse:
        enforce_not_restricted(principal, "create assistance deliveries")
        scope = self._authz.resolve_org_scope(principal, organization_id)
        if not scope.can_coordinate:
            raise DeliveryAuthorizationError(
                "You do not have permission to create deliveries for this organization."
            )

        need, collab = self._load_need_and_collaboration(
            need_id=payload.need_id,
            collaboration_id=payload.collaboration_id,
            lock_collaboration=True,
        )
        if collab.organization_id != organization_id and not scope.is_platform_admin:
            raise DeliveryAuthorizationError(
                "Cannot create deliveries against another organization's contribution."
            )
        target_org_id = collab.organization_id
        self._validate_need_and_collaboration_eligible(need, collab)

        effective_branch_id = payload.branch_id or collab.branch_id
        if effective_branch_id is not None:
            branch = self._session.execute(
                select(OrganizationBranch).where(
                    OrganizationBranch.id == effective_branch_id
                )
            ).scalar_one_or_none()
            if branch is None or branch.organization_id != target_org_id:
                raise DeliveryValidationError(
                    "Selected branch does not belong to the coordinating organization."
                )
        if not scope.permits_branch(effective_branch_id):
            raise DeliveryAuthorizationError(
                "Branch-scoped coordinators may only create deliveries within their branch."
            )

        assignment: VolunteerAssignment | None = None
        if payload.volunteer_assignment_id is not None:
            assignment = self._load_assignment_if_linked(
                payload.volunteer_assignment_id
            )
            if assignment is None:
                raise DeliveryNotFoundError(
                    f"Volunteer assignment '{payload.volunteer_assignment_id}' was not found."
                )
            if assignment.organization_id != target_org_id:
                raise DeliveryAuthorizationError(
                    "Volunteer assignment belongs to a different organization."
                )
            if assignment.need_id is not None and assignment.need_id != need.id:
                raise DeliveryValidationError(
                    "Volunteer assignment is linked to a different community need."
                )
            if (
                assignment.collaboration_id is not None
                and assignment.collaboration_id != collab.id
            ):
                raise DeliveryValidationError(
                    "Volunteer assignment is linked to a different NGO contribution."
                )
            if assignment.status in (
                VolunteerAssignmentStatus.DECLINED.value,
                VolunteerAssignmentStatus.CANCELLED.value,
            ):
                raise DeliveryConflictError(
                    f"Cannot attach delivery to a '{assignment.status}' volunteer assignment."
                )
            if effective_branch_id is None and assignment.branch_id is not None:
                effective_branch_id = assignment.branch_id

        self._validate_quantity_against_contribution(
            need,
            collab,
            resource_name=payload.resource_name,
            unit=payload.unit,
            candidate_quantity=payload.expected_quantity,
        )

        dispatched_qty = 0.0
        initial_status = DeliveryStatus.DRAFT.value
        dispatch_ts = None
        dispatched_by = None
        if payload.dispatch_immediately:
            dispatched_qty = (
                payload.dispatched_quantity
                if payload.dispatched_quantity is not None
                else payload.expected_quantity
            )
            if dispatched_qty > payload.expected_quantity + 1e-9:
                raise DeliveryValidationError(
                    "Dispatched quantity cannot exceed expected delivery quantity."
                )
            initial_status = DeliveryStatus.DISPATCHED.value
            dispatch_ts = _utcnow()
            dispatched_by = principal.user_id

        delivery = AssistanceDelivery(
            delivery_code=_generate_delivery_code(),
            need_id=need.id,
            collaboration_id=collab.id,
            volunteer_assignment_id=(assignment.id if assignment is not None else None),
            organization_id=target_org_id,
            branch_id=effective_branch_id,
            category=need.category,
            resource_name=payload.resource_name.strip(),
            unit=payload.unit.strip(),
            expected_quantity=float(payload.expected_quantity),
            dispatched_quantity=float(dispatched_qty),
            verified_delivered_quantity=0.0,
            status=initial_status,
            delivery_notes=payload.delivery_notes,
            created_by_user_id=principal.user_id,
            dispatched_by_user_id=dispatched_by,
            dispatch_timestamp=dispatch_ts,
        )
        self._repo.add(delivery)
        self._session.flush()

        self._record_audit(
            delivery=delivery,
            principal=principal,
            action=DeliveryAuditAction.CREATED,
            from_state=None,
            to_state=delivery.status,
            details={
                "expected_quantity": delivery.expected_quantity,
                "resource_name": delivery.resource_name,
                "unit": delivery.unit,
                "dispatch_immediately": payload.dispatch_immediately,
            },
        )
        if payload.dispatch_immediately:
            self._record_audit(
                delivery=delivery,
                principal=principal,
                action=DeliveryAuditAction.DISPATCHED,
                from_state=DeliveryStatus.DRAFT.value,
                to_state=DeliveryStatus.DISPATCHED.value,
                details={"dispatched_quantity": delivery.dispatched_quantity},
            )
        self._session.flush()
        return self.get_delivery_detail(principal, delivery.id)

    def list_organization_deliveries(
        self,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        *,
        status_filter: DeliveryStatus | None = None,
        need_id: UUID | None = None,
        collaboration_id: UUID | None = None,
        branch_id: UUID | None = None,
    ) -> DeliveryListResponse:
        scope = self._authz.resolve_org_scope(principal, organization_id)
        if not scope.can_view:
            raise DeliveryAuthorizationError(
                "You do not have permission to view deliveries for this organization."
            )
        if branch_id is not None and not scope.permits_branch(branch_id):
            raise DeliveryAuthorizationError(
                "Branch-scoped users cannot query deliveries outside their branch."
            )
        allowed_branches: frozenset[UUID] | None = None
        if not scope.org_wide_access and not scope.is_platform_admin:
            allowed_branches = scope.allowed_branch_ids

        all_scoped = self._repo.list_deliveries(
            organization_id=organization_id,
            branch_ids=allowed_branches,
            need_id=need_id,
            collaboration_id=collaboration_id,
        )
        if branch_id is not None:
            all_scoped = [d for d in all_scoped if d.branch_id == branch_id]

        counts_by_status = {s.value: 0 for s in DeliveryStatus}
        for d in all_scoped:
            counts_by_status[d.status] = counts_by_status.get(d.status, 0) + 1

        filtered = (
            [d for d in all_scoped if d.status == status_filter.value]
            if status_filter is not None
            else all_scoped
        )

        need_titles, org_names, branch_names, assignments_map, user_names = (
            self._load_lookup_maps(filtered)
        )
        items = [
            self._serialize_delivery(
                d,
                scope=scope,
                principal=principal,
                is_assigned_volunteer=False,
                assignment=assignments_map.get(d.volunteer_assignment_id)
                if d.volunteer_assignment_id
                else None,
                need_title=need_titles.get(d.need_id),
                org_name=org_names.get(d.organization_id),
                branch_name=branch_names.get(d.branch_id) if d.branch_id else None,
                user_names=user_names,
            )
            for d in filtered
        ]
        return DeliveryListResponse(
            items=items, total=len(items), counts_by_status=counts_by_status
        )

    def list_my_volunteer_deliveries(
        self,
        principal: AuthenticatedPrincipal,
        *,
        status_filter: DeliveryStatus | None = None,
    ) -> DeliveryListResponse:
        deliveries = self._repo.list_deliveries(
            assigned_volunteer_user_id=principal.user_id
        )
        counts_by_status = {s.value: 0 for s in DeliveryStatus}
        active_deliveries: list[AssistanceDelivery] = []
        need_titles, org_names, branch_names, assignments_map, user_names = (
            self._load_lookup_maps(deliveries)
        )
        for d in deliveries:
            asgn = (
                assignments_map.get(d.volunteer_assignment_id)
                if d.volunteer_assignment_id
                else None
            )
            if not self._is_assigned_volunteer(principal, d, asgn):
                continue
            counts_by_status[d.status] = counts_by_status.get(d.status, 0) + 1
            if status_filter is None or d.status == status_filter.value:
                active_deliveries.append(d)

        items = [
            self._serialize_delivery(
                d,
                scope=None,
                principal=principal,
                is_assigned_volunteer=True,
                assignment=assignments_map.get(d.volunteer_assignment_id)
                if d.volunteer_assignment_id
                else None,
                need_title=need_titles.get(d.need_id),
                org_name=org_names.get(d.organization_id),
                branch_name=branch_names.get(d.branch_id) if d.branch_id else None,
                user_names=user_names,
            )
            for d in active_deliveries
        ]
        return DeliveryListResponse(
            items=items, total=len(items), counts_by_status=counts_by_status
        )

    def _authorize_delivery_read(
        self, principal: AuthenticatedPrincipal, delivery: AssistanceDelivery
    ) -> tuple[DeliveryOrgScope | None, bool, VolunteerAssignment | None]:
        scope = self._authz.resolve_org_scope(principal, delivery.organization_id)
        asgn = self._load_assignment_if_linked(delivery.volunteer_assignment_id)
        if scope.can_view and scope.permits_branch(delivery.branch_id):
            return scope, False, asgn
        if self._is_assigned_volunteer(principal, delivery, asgn):
            return None, True, asgn
        raise DeliveryAuthorizationError(
            "You do not have permission to access this assistance delivery."
        )

    def get_delivery_detail(
        self, principal: AuthenticatedPrincipal, delivery_id: UUID
    ) -> AssistanceDeliveryDetailResponse:
        delivery = self._repo.get_by_id(delivery_id, load_details=True)
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")
        scope, is_vol, asgn = self._authorize_delivery_read(principal, delivery)

        need_titles, org_names, branch_names, assignments_map, user_names = (
            self._load_lookup_maps([delivery])
        )
        base = self._serialize_delivery(
            delivery,
            scope=scope,
            principal=principal,
            is_assigned_volunteer=is_vol,
            assignment=asgn or assignments_map.get(delivery.volunteer_assignment_id),  # type: ignore[arg-type]
            need_title=need_titles.get(delivery.need_id),
            org_name=org_names.get(delivery.organization_id),
            branch_name=branch_names.get(delivery.branch_id)
            if delivery.branch_id
            else None,
            user_names=user_names,
        )
        audits = self._repo.list_audit_logs(delivery.id)
        impacts = self._repo.list_impact_records_for_delivery(delivery.id)
        extra_uids = {a.actor_user_id for a in audits} | {
            r.verified_by_user_id for r in impacts
        }
        if extra_uids:
            for uid, full_name in self._session.execute(
                select(UserAccount.id, UserAccount.full_name).where(
                    UserAccount.id.in_(extra_uids)
                )
            ).all():
                if full_name:
                    user_names[uid] = full_name

        return AssistanceDeliveryDetailResponse(
            **base.model_dump(),
            verifications=[
                DeliveryVerificationResponse(
                    id=v.id,
                    delivery_id=v.delivery_id,
                    verifier_user_id=v.verifier_user_id,
                    verifier_name=user_names.get(v.verifier_user_id),
                    verifier_role=v.verifier_role,
                    decision=DeliveryVerificationDecision(v.decision),
                    previous_status=DeliveryStatus(v.previous_status),
                    resulting_status=DeliveryStatus(v.resulting_status),
                    verified_quantity=v.verified_quantity,
                    notes=v.notes,
                    reviewed_evidence_ids=list(v.reviewed_evidence_ids or []),
                    created_at=v.created_at,
                )
                for v in (delivery.verifications or [])
            ],
            audit_logs=[
                DeliveryAuditLogResponse(
                    id=a.id,
                    delivery_id=a.delivery_id,
                    need_id=a.need_id,
                    collaboration_id=a.collaboration_id,
                    organization_id=a.organization_id,
                    branch_id=a.branch_id,
                    actor_user_id=a.actor_user_id,
                    actor_name=user_names.get(a.actor_user_id),
                    actor_role=a.actor_role,
                    action=a.action,
                    from_state=a.from_state,
                    to_state=a.to_state,
                    reason=a.reason,
                    details=dict(a.details or {}),
                    created_at=a.created_at,
                )
                for a in audits
            ],
            impact_records=[
                NeedImpactRecordResponse(
                    id=r.id,
                    need_id=r.need_id,
                    need_title=need_titles.get(r.need_id),
                    collaboration_id=r.collaboration_id,
                    delivery_id=r.delivery_id,
                    delivery_code=delivery.delivery_code,
                    verification_id=r.verification_id,
                    organization_id=r.organization_id,
                    organization_name=org_names.get(r.organization_id),
                    branch_id=r.branch_id,
                    branch_name=branch_names.get(r.branch_id) if r.branch_id else None,
                    category=r.category,
                    resource_name=r.resource_name,
                    unit=r.unit,
                    verified_quantity=r.verified_quantity,
                    is_partial=r.is_partial,
                    delivered_at=r.delivered_at,
                    verified_at=r.verified_at,
                    verified_by_user_id=r.verified_by_user_id,
                    verified_by_name=user_names.get(r.verified_by_user_id),
                    is_reversed=r.is_reversed,
                    reversed_at=r.reversed_at,
                    reversed_by_user_id=r.reversed_by_user_id,
                    reversal_reason=r.reversal_reason,
                    supersedes_record_id=r.supersedes_record_id,
                    created_at=r.created_at,
                )
                for r in impacts
            ],
        )

    def dispatch_delivery(
        self,
        principal: AuthenticatedPrincipal,
        delivery_id: UUID,
        payload: DeliveryDispatchRequest,
    ) -> AssistanceDeliveryDetailResponse:
        enforce_not_restricted(principal, "dispatch deliveries")
        delivery = self._repo.get_by_id(
            delivery_id, for_update=True, load_details=False
        )
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")
        self._assert_expected_version(delivery, payload.expected_version)

        scope = self._authz.resolve_org_scope(principal, delivery.organization_id)
        if not scope.can_coordinate:
            raise DeliveryAuthorizationError(
                "You do not have permission to dispatch deliveries for this organization."
            )
        if not scope.permits_branch(delivery.branch_id):
            raise DeliveryAuthorizationError(
                "Branch-scoped users cannot dispatch deliveries outside their branch."
            )
        if delivery.status != DeliveryStatus.DRAFT.value:
            raise InvalidDeliveryTransitionError(
                f"Only 'draft' deliveries can be dispatched (current status: '{delivery.status}')."
            )

        need, collab = self._load_need_and_collaboration(
            need_id=delivery.need_id,
            collaboration_id=delivery.collaboration_id,
            lock_collaboration=True,
        )
        self._validate_need_and_collaboration_eligible(need, collab)

        if payload.dispatched_quantity > delivery.expected_quantity + 1e-9:
            raise DeliveryValidationError(
                "Dispatched quantity cannot exceed expected delivery quantity."
            )
        self._validate_quantity_against_contribution(
            need,
            collab,
            resource_name=delivery.resource_name,
            unit=delivery.unit,
            candidate_quantity=payload.dispatched_quantity,
            exclude_delivery_id=delivery.id,
        )

        prev_status = delivery.status
        delivery.status = DeliveryStatus.DISPATCHED.value
        delivery.dispatched_quantity = float(payload.dispatched_quantity)
        delivery.dispatch_notes = payload.dispatch_notes
        delivery.dispatch_timestamp = _utcnow()
        delivery.dispatched_by_user_id = principal.user_id
        delivery.version += 1

        self._record_audit(
            delivery=delivery,
            principal=principal,
            action=DeliveryAuditAction.DISPATCHED,
            from_state=prev_status,
            to_state=delivery.status,
            reason=payload.dispatch_notes,
            details={"dispatched_quantity": delivery.dispatched_quantity},
        )
        self._session.flush()
        return self.get_delivery_detail(principal, delivery.id)

    def report_delivery(
        self,
        principal: AuthenticatedPrincipal,
        delivery_id: UUID,
        payload: DeliveryReportRequest,
    ) -> AssistanceDeliveryDetailResponse:
        enforce_not_restricted(principal, "report delivery outcomes")
        delivery = self._repo.get_by_id(
            delivery_id, for_update=True, load_details=False
        )
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")
        self._assert_expected_version(delivery, payload.expected_version)

        scope = self._authz.resolve_org_scope(principal, delivery.organization_id)
        asgn = self._load_assignment_if_linked(delivery.volunteer_assignment_id)
        can_coord = scope.can_coordinate and scope.permits_branch(delivery.branch_id)
        is_vol = self._is_assigned_volunteer(principal, delivery, asgn)
        if not (can_coord or is_vol):
            raise DeliveryAuthorizationError(
                "Only authorized NGO coordinators or the assigned volunteer may report delivery outcomes."
            )

        if delivery.status != DeliveryStatus.DISPATCHED.value:
            raise InvalidDeliveryTransitionError(
                f"Only 'dispatched' deliveries can be reported (current status: '{delivery.status}')."
            )

        if payload.reported_delivered_quantity > delivery.dispatched_quantity + 1e-9:
            raise DeliveryValidationError(
                "Reported delivered quantity cannot exceed dispatched quantity."
            )

        if payload.outcome == DeliveryReportedOutcome.FAILED:
            if payload.reported_delivered_quantity > 0:
                raise DeliveryValidationError(
                    "Failed deliveries must report a delivered quantity of 0."
                )
            if not payload.report_notes or len(payload.report_notes.strip()) < 3:
                raise DeliveryValidationError(
                    "Provide brief failure notes when reporting a failed delivery."
                )
            next_status = DeliveryStatus.FAILED.value
        elif payload.outcome == DeliveryReportedOutcome.PARTIAL:
            if payload.reported_delivered_quantity <= 0:
                raise DeliveryValidationError(
                    "Partial deliveries must report a delivered quantity greater than 0."
                )
            next_status = DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value
        else:
            if payload.reported_delivered_quantity <= 0:
                raise DeliveryValidationError(
                    "Full deliveries must report a delivered quantity greater than 0."
                )
            next_status = DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value

        prev_status = delivery.status
        delivery.reported_outcome = payload.outcome.value
        delivery.reported_delivered_quantity = float(
            payload.reported_delivered_quantity
        )
        delivery.report_notes = payload.report_notes
        delivery.reported_by_user_id = principal.user_id
        delivery.delivery_report_timestamp = _utcnow()
        delivery.status = next_status
        delivery.verified_delivered_quantity = 0.0
        delivery.version += 1

        self._record_audit(
            delivery=delivery,
            principal=principal,
            action=DeliveryAuditAction.REPORTED,
            from_state=prev_status,
            to_state=delivery.status,
            reason=payload.report_notes,
            details={
                "reported_outcome": payload.outcome.value,
                "reported_delivered_quantity": delivery.reported_delivered_quantity,
            },
        )
        self._session.flush()
        return self.get_delivery_detail(principal, delivery.id)

    def upload_delivery_evidence(
        self,
        principal: AuthenticatedPrincipal,
        delivery_id: UUID,
        payload: DeliveryEvidenceUploadRequest,
    ) -> DeliveryEvidenceSummaryResponse:
        enforce_not_restricted(principal, "upload delivery evidence")
        delivery = self._repo.get_by_id(delivery_id, for_update=True, load_details=True)
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")

        scope = self._authz.resolve_org_scope(principal, delivery.organization_id)
        asgn = self._load_assignment_if_linked(delivery.volunteer_assignment_id)
        can_coord = scope.can_coordinate and scope.permits_branch(delivery.branch_id)
        is_vol = self._is_assigned_volunteer(principal, delivery, asgn)
        if not (can_coord or is_vol):
            raise DeliveryAuthorizationError(
                "You do not have permission to upload evidence for this delivery."
            )

        if delivery.status in (
            DeliveryStatus.VERIFIED.value,
            DeliveryStatus.PARTIALLY_DELIVERED.value,
            DeliveryStatus.CANCELLED.value,
        ):
            raise InvalidDeliveryTransitionError(
                f"Cannot upload evidence once delivery is '{delivery.status}'."
            )

        if len(delivery.evidence_items or []) >= _MAX_EVIDENCE_PER_DELIVERY:
            raise DeliveryValidationError(
                f"Maximum of {_MAX_EVIDENCE_PER_DELIVERY} evidence files permitted per delivery."
            )

        mime = payload.mime_type.strip().lower()
        if mime not in _ALLOWED_EVIDENCE_MIME_TYPES:
            raise DeliveryValidationError(
                "Unsupported evidence format. Upload JPEG, PNG, WEBP, or PDF files."
            )
        try:
            raw_bytes = base64.b64decode(payload.content_base64, validate=True)
        except Exception as exc:
            raise DeliveryValidationError(
                "Evidence content must be valid base64 data."
            ) from exc
        if not raw_bytes or len(raw_bytes) > _MAX_EVIDENCE_BYTES:
            raise DeliveryValidationError(
                "Evidence file must be non-empty and at most 10 MB."
            )

        storage = self._get_storage()
        try:
            storage_path, checksum, file_size = storage.save_file(
                file_content=raw_bytes,
                filename=payload.file_name,
                application_id=delivery.id,
                mime_type=mime,
            )
        except Exception as exc:
            raise DeliveryValidationError(str(exc)) from exc

        ev = DeliveryEvidence(
            delivery_id=delivery.id,
            organization_id=delivery.organization_id,
            uploaded_by_user_id=principal.user_id,
            evidence_kind=payload.evidence_kind.value,
            file_name=payload.file_name,
            mime_type=mime,
            file_size_bytes=file_size,
            checksum_sha256=checksum,
            storage_key=storage_path,
            caption=payload.caption,
            review_status=DeliveryEvidenceReviewStatus.PENDING.value,
        )
        self._repo.add(ev)
        # Clear any pending additional-evidence flag on new upload, without verifying delivery
        delivery.additional_evidence_requested = False
        delivery.version += 1
        self._session.flush()

        self._record_audit(
            delivery=delivery,
            principal=principal,
            action=DeliveryAuditAction.EVIDENCE_ADDED,
            details={
                "evidence_id": str(ev.id),
                "evidence_kind": ev.evidence_kind,
                "file_name": ev.file_name,
                "mime_type": ev.mime_type,
                "file_size_bytes": ev.file_size_bytes,
            },
        )
        self._session.flush()
        return DeliveryEvidenceSummaryResponse(
            id=ev.id,
            delivery_id=ev.delivery_id,
            uploaded_by_user_id=ev.uploaded_by_user_id,
            evidence_kind=ev.evidence_kind,  # type: ignore[arg-type]
            file_name=ev.file_name,
            mime_type=ev.mime_type,
            file_size_bytes=ev.file_size_bytes,
            checksum_sha256=ev.checksum_sha256,
            caption=ev.caption,
            review_status=DeliveryEvidenceReviewStatus(ev.review_status),
            reviewed_by_user_id=ev.reviewed_by_user_id,
            reviewed_at=ev.reviewed_at,
            rejection_reason=ev.rejection_reason,
            created_at=ev.created_at,
        )

    def download_delivery_evidence(
        self,
        principal: AuthenticatedPrincipal,
        delivery_id: UUID,
        evidence_id: UUID,
    ) -> tuple[bytes, str, str]:
        delivery = self._repo.get_by_id(delivery_id, load_details=False)
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")
        self._authorize_delivery_read(principal, delivery)

        ev = self._repo.get_evidence_by_id(delivery.id, evidence_id)
        if ev is None:
            raise DeliveryNotFoundError("Delivery evidence item was not found.")
        storage = self._get_storage()
        content = storage.read_file(ev.storage_key)
        return content, ev.mime_type, ev.file_name

    def review_delivery_evidence(
        self,
        principal: AuthenticatedPrincipal,
        delivery_id: UUID,
        evidence_id: UUID,
        payload: DeliveryEvidenceReviewRequest,
    ) -> DeliveryEvidenceSummaryResponse:
        enforce_not_restricted(principal, "review delivery evidence")
        delivery = self._repo.get_by_id(
            delivery_id, for_update=True, load_details=False
        )
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")

        scope = self._authz.resolve_org_scope(principal, delivery.organization_id)
        if not scope.can_verify or not scope.permits_branch(delivery.branch_id):
            raise DeliveryAuthorizationError(
                "You do not have permission to review delivery evidence for this organization/branch."
            )
        ev = self._repo.get_evidence_by_id(delivery.id, evidence_id)
        if ev is None:
            raise DeliveryNotFoundError("Delivery evidence item was not found.")
        if ev.uploaded_by_user_id == principal.user_id and not scope.is_platform_admin:
            raise DeliveryAuthorizationError(
                "You cannot review or approve evidence you uploaded yourself."
            )

        if payload.decision == "reject":
            reason = (payload.reason or "").strip()
            if len(reason) < 3:
                raise DeliveryValidationError(
                    "A rejection reason (at least 3 characters) is required when rejecting evidence."
                )
            ev.review_status = DeliveryEvidenceReviewStatus.REJECTED.value
            ev.rejection_reason = reason
            audit_action = DeliveryAuditAction.EVIDENCE_REJECTED
        else:
            ev.review_status = DeliveryEvidenceReviewStatus.ACCEPTED.value
            ev.rejection_reason = None
            audit_action = DeliveryAuditAction.EVIDENCE_ACCEPTED

        ev.reviewed_by_user_id = principal.user_id
        ev.reviewed_at = _utcnow()
        delivery.version += 1

        self._record_audit(
            delivery=delivery,
            principal=principal,
            action=audit_action,
            reason=payload.reason,
            details={"evidence_id": str(ev.id), "file_name": ev.file_name},
        )
        self._session.flush()
        return DeliveryEvidenceSummaryResponse(
            id=ev.id,
            delivery_id=ev.delivery_id,
            uploaded_by_user_id=ev.uploaded_by_user_id,
            evidence_kind=ev.evidence_kind,  # type: ignore[arg-type]
            file_name=ev.file_name,
            mime_type=ev.mime_type,
            file_size_bytes=ev.file_size_bytes,
            checksum_sha256=ev.checksum_sha256,
            caption=ev.caption,
            review_status=DeliveryEvidenceReviewStatus(ev.review_status),
            reviewed_by_user_id=ev.reviewed_by_user_id,
            reviewed_at=ev.reviewed_at,
            rejection_reason=ev.rejection_reason,
            created_at=ev.created_at,
        )

    def verify_delivery(
        self,
        principal: AuthenticatedPrincipal,
        delivery_id: UUID,
        payload: DeliveryVerifyRequest,
    ) -> AssistanceDeliveryDetailResponse:
        enforce_not_restricted(principal, "verify deliveries")
        delivery = self._repo.get_by_id(delivery_id, for_update=True, load_details=True)
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")
        self._assert_expected_version(delivery, payload.expected_version)

        scope = self._authz.resolve_org_scope(principal, delivery.organization_id)
        if not scope.can_verify:
            raise DeliveryAuthorizationError(
                "You do not hold delivery verification permission for this organization."
            )
        if not scope.permits_branch(delivery.branch_id):
            raise DeliveryAuthorizationError(
                "Branch-scoped officers may only verify deliveries within their branch."
            )

        asgn = self._load_assignment_if_linked(delivery.volunteer_assignment_id)
        if delivery.status in (
            DeliveryStatus.VERIFIED.value,
            DeliveryStatus.PARTIALLY_DELIVERED.value,
            DeliveryStatus.CANCELLED.value,
        ):
            raise DeliveryConflictError(
                f"Delivery '{delivery.delivery_code}' is already '{delivery.status}' and cannot be verified again."
            )
        if delivery.status != DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value:
            raise InvalidDeliveryTransitionError(
                f"Only deliveries awaiting verification can be reviewed (current status: '{delivery.status}')."
            )

        # Anti-self-verification guard
        if not self._can_user_verify_this_delivery(scope, principal, delivery, asgn):
            raise DeliveryAuthorizationError(
                "Independent verification required: you cannot verify a delivery you dispatched, reported, or were assigned to execute."
            )

        need, collab = self._load_need_and_collaboration(
            need_id=delivery.need_id,
            collaboration_id=delivery.collaboration_id,
            lock_collaboration=True,
        )

        # Validate reviewed_evidence_ids belong to this delivery
        valid_ev_ids = {ev.id for ev in (delivery.evidence_items or [])}
        for ev_id in payload.reviewed_evidence_ids:
            if ev_id not in valid_ev_ids:
                raise DeliveryValidationError(
                    f"Evidence item '{ev_id}' does not belong to delivery '{delivery.id}'."
                )

        prev_status = delivery.status
        now = _utcnow()
        verified_qty = 0.0
        is_impact_eligible = False

        if payload.decision == "request_evidence":
            note = (payload.notes or "").strip()
            if len(note) < 3:
                raise DeliveryValidationError(
                    "Please explain what additional delivery evidence is needed."
                )
            delivery.additional_evidence_requested = True
            delivery.evidence_request_note = note
            next_status = DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value
            audit_action = DeliveryAuditAction.EVIDENCE_REQUESTED
            verif_decision = DeliveryVerificationDecision.REQUEST_EVIDENCE
        elif payload.decision in ("reject", "mark_disputed"):
            note = (payload.notes or "").strip()
            if len(note) < 5:
                raise DeliveryValidationError(
                    "A reason of at least 5 characters is required when rejecting or disputing a delivery."
                )
            delivery.verified_delivered_quantity = 0.0
            delivery.verification_timestamp = now
            delivery.verified_by_user_id = principal.user_id
            if payload.decision == "mark_disputed":
                next_status = DeliveryStatus.DISPUTED.value
                delivery.dispute_reason = note
                audit_action = DeliveryAuditAction.DISPUTED
                verif_decision = DeliveryVerificationDecision.MARK_DISPUTED
            else:
                next_status = DeliveryStatus.FAILED.value
                audit_action = DeliveryAuditAction.REJECTED
                verif_decision = DeliveryVerificationDecision.REJECT
        else:
            reported_cap = float(delivery.reported_delivered_quantity or 0.0)
            chosen_qty = (
                float(payload.verified_quantity)
                if payload.verified_quantity is not None
                else reported_cap
            )
            if chosen_qty <= 0:
                raise DeliveryValidationError(
                    "Verified delivered quantity must be greater than 0."
                )
            if chosen_qty > reported_cap + 1e-9:
                raise DeliveryValidationError(
                    f"Verified quantity ({chosen_qty:g}) cannot exceed reported delivered quantity ({reported_cap:g})."
                )
            if chosen_qty > delivery.dispatched_quantity + 1e-9:
                raise DeliveryValidationError(
                    f"Verified quantity ({chosen_qty:g}) cannot exceed dispatched quantity ({delivery.dispatched_quantity:g})."
                )
            self._validate_quantity_against_contribution(
                need,
                collab,
                resource_name=delivery.resource_name,
                unit=delivery.unit,
                candidate_quantity=chosen_qty,
                exclude_delivery_id=delivery.id,
            )

            verified_qty = chosen_qty
            is_impact_eligible = True
            delivery.verified_delivered_quantity = verified_qty
            delivery.verification_timestamp = now
            delivery.verified_by_user_id = principal.user_id
            delivery.additional_evidence_requested = False

            if payload.decision == "approve_partial":
                if verified_qty >= delivery.expected_quantity - 1e-9:
                    raise DeliveryValidationError(
                        "Partial verification requires a verified quantity strictly less than the expected quantity."
                    )
                next_status = DeliveryStatus.PARTIALLY_DELIVERED.value
                audit_action = DeliveryAuditAction.VERIFIED_PARTIAL
                verif_decision = DeliveryVerificationDecision.APPROVE_PARTIAL
            else:
                if verified_qty + 1e-9 < delivery.expected_quantity:
                    next_status = DeliveryStatus.PARTIALLY_DELIVERED.value
                    audit_action = DeliveryAuditAction.VERIFIED_PARTIAL
                    verif_decision = DeliveryVerificationDecision.APPROVE_PARTIAL
                else:
                    next_status = DeliveryStatus.VERIFIED.value
                    audit_action = DeliveryAuditAction.VERIFIED_FULL
                    verif_decision = DeliveryVerificationDecision.APPROVE_FULL

        delivery.status = next_status
        delivery.version += 1

        verification = DeliveryVerification(
            delivery_id=delivery.id,
            organization_id=delivery.organization_id,
            verifier_user_id=principal.user_id,
            verifier_role=self._primary_role(principal),
            decision=verif_decision.value,
            previous_status=prev_status,
            resulting_status=next_status,
            verified_quantity=verified_qty,
            notes=payload.notes,
            reviewed_evidence_ids=[str(eid) for eid in payload.reviewed_evidence_ids],
        )
        self._repo.add(verification)
        self._session.flush()

        if is_impact_eligible:
            existing_active = self._repo.get_active_impact_record_for_delivery(
                delivery.id
            )
            if existing_active is not None:
                raise DeliveryConflictError(
                    "An active verified impact record already exists for this delivery."
                )
            impact = NeedImpactRecord(
                need_id=delivery.need_id,
                collaboration_id=delivery.collaboration_id,
                delivery_id=delivery.id,
                verification_id=verification.id,
                organization_id=delivery.organization_id,
                branch_id=delivery.branch_id,
                category=delivery.category,
                resource_name=delivery.resource_name,
                unit=delivery.unit,
                verified_quantity=verified_qty,
                is_partial=(next_status == DeliveryStatus.PARTIALLY_DELIVERED.value),
                delivered_at=delivery.delivery_report_timestamp or now,
                verified_at=now,
                verified_by_user_id=principal.user_id,
            )
            self._repo.add(impact)

        self._record_audit(
            delivery=delivery,
            principal=principal,
            action=audit_action,
            from_state=prev_status,
            to_state=next_status,
            reason=payload.notes,
            details={
                "verification_id": str(verification.id),
                "verified_quantity": verified_qty,
                "reviewed_evidence_count": len(payload.reviewed_evidence_ids),
            },
        )
        self._session.flush()
        return self.get_delivery_detail(principal, delivery.id)

    def cancel_delivery(
        self,
        principal: AuthenticatedPrincipal,
        delivery_id: UUID,
        payload: DeliveryCancelRequest,
    ) -> AssistanceDeliveryDetailResponse:
        enforce_not_restricted(principal, "cancel deliveries")
        delivery = self._repo.get_by_id(
            delivery_id, for_update=True, load_details=False
        )
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")
        self._assert_expected_version(delivery, payload.expected_version)

        scope = self._authz.resolve_org_scope(principal, delivery.organization_id)
        if not scope.can_coordinate:
            raise DeliveryAuthorizationError(
                "You do not have permission to cancel deliveries for this organization."
            )
        if not scope.permits_branch(delivery.branch_id):
            raise DeliveryAuthorizationError(
                "Branch-scoped users cannot cancel deliveries outside their branch."
            )
        if delivery.status not in (
            DeliveryStatus.DRAFT.value,
            DeliveryStatus.DISPATCHED.value,
            DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value,
        ):
            raise InvalidDeliveryTransitionError(
                f"Cannot cancel a delivery in '{delivery.status}' status. Verified deliveries must use auditable reversal."
            )

        prev_status = delivery.status
        delivery.status = DeliveryStatus.CANCELLED.value
        delivery.cancelled_at = _utcnow()
        delivery.cancelled_by_user_id = principal.user_id
        delivery.cancellation_reason = payload.reason.strip()
        delivery.verified_delivered_quantity = 0.0
        delivery.version += 1

        self._record_audit(
            delivery=delivery,
            principal=principal,
            action=DeliveryAuditAction.CANCELLED,
            from_state=prev_status,
            to_state=delivery.status,
            reason=delivery.cancellation_reason,
        )
        self._session.flush()
        return self.get_delivery_detail(principal, delivery.id)

    def reverse_or_correct_verification(
        self,
        principal: AuthenticatedPrincipal,
        delivery_id: UUID,
        payload: DeliveryReversalRequest,
    ) -> AssistanceDeliveryDetailResponse:
        enforce_not_restricted(principal, "reverse or correct verified deliveries")
        delivery = self._repo.get_by_id(delivery_id, for_update=True, load_details=True)
        if delivery is None:
            raise DeliveryNotFoundError(f"Delivery '{delivery_id}' was not found.")
        self._assert_expected_version(delivery, payload.expected_version)

        scope = self._authz.resolve_org_scope(principal, delivery.organization_id)
        if not scope.can_reverse or not scope.permits_branch(delivery.branch_id):
            raise DeliveryAuthorizationError(
                "You do not hold authorization to reverse or correct verified deliveries."
            )
        if delivery.status not in (
            DeliveryStatus.VERIFIED.value,
            DeliveryStatus.PARTIALLY_DELIVERED.value,
        ):
            raise InvalidDeliveryTransitionError(
                f"Only verified or partially delivered records can be reversed (current status: '{delivery.status}')."
            )
        asgn = self._load_assignment_if_linked(delivery.volunteer_assignment_id)
        if not scope.is_platform_admin and (
            principal.user_id == delivery.reported_by_user_id
            or principal.user_id == delivery.dispatched_by_user_id
            or (asgn is not None and principal.user_id == asgn.assigned_user_id)
        ):
            raise DeliveryAuthorizationError(
                "Actors who dispatched, executed, or reported the delivery cannot reverse/correct its verification."
            )

        prev_status = delivery.status
        now = _utcnow()
        active_impact = self._repo.get_active_impact_record_for_delivery(delivery.id)
        prev_impact_id = active_impact.id if active_impact is not None else None
        if active_impact is not None:
            active_impact.is_reversed = True
            active_impact.reversed_at = now
            active_impact.reversed_by_user_id = principal.user_id
            active_impact.reversal_reason = payload.reason.strip()
            # Flush reversal FIRST so partial unique index `uq_need_impact_active_delivery` allows superseding row
            self._session.flush()

        resulting_status = payload.resulting_status
        if resulting_status in (
            DeliveryStatus.VERIFIED.value,
            DeliveryStatus.PARTIALLY_DELIVERED.value,
        ):
            if (
                payload.corrected_verified_quantity is None
                or payload.corrected_verified_quantity <= 0
            ):
                raise DeliveryValidationError(
                    "Provide a positive corrected_verified_quantity when superseding with a verified status."
                )
            reported_cap = float(delivery.reported_delivered_quantity or 0.0)
            if payload.corrected_verified_quantity > reported_cap + 1e-9:
                raise DeliveryValidationError(
                    "Corrected verified quantity cannot exceed reported delivered quantity."
                )
            need, collab = self._load_need_and_collaboration(
                need_id=delivery.need_id,
                collaboration_id=delivery.collaboration_id,
                lock_collaboration=True,
            )
            self._validate_quantity_against_contribution(
                need,
                collab,
                resource_name=delivery.resource_name,
                unit=delivery.unit,
                candidate_quantity=payload.corrected_verified_quantity,
                exclude_delivery_id=delivery.id,
            )
            if (
                resulting_status == DeliveryStatus.PARTIALLY_DELIVERED.value
                and payload.corrected_verified_quantity
                >= delivery.expected_quantity - 1e-9
            ):
                raise DeliveryValidationError(
                    "Partially delivered correction must be strictly less than expected_quantity."
                )

            verif_decision = DeliveryVerificationDecision.CORRECTED
            audit_action = DeliveryAuditAction.VERIFICATION_CORRECTED
            new_verified_qty = float(payload.corrected_verified_quantity)
            delivery.verified_delivered_quantity = new_verified_qty
            delivery.verified_by_user_id = principal.user_id
            delivery.verification_timestamp = now
        else:
            verif_decision = DeliveryVerificationDecision.REVERSED
            audit_action = DeliveryAuditAction.VERIFICATION_REVERSED
            new_verified_qty = 0.0
            delivery.verified_delivered_quantity = 0.0
            if resulting_status == DeliveryStatus.DISPUTED.value:
                delivery.dispute_reason = payload.reason.strip()

        delivery.status = resulting_status
        delivery.version += 1

        verif = DeliveryVerification(
            delivery_id=delivery.id,
            organization_id=delivery.organization_id,
            verifier_user_id=principal.user_id,
            verifier_role=self._primary_role(principal),
            decision=verif_decision.value,
            previous_status=prev_status,
            resulting_status=resulting_status,
            verified_quantity=new_verified_qty,
            notes=payload.reason.strip(),
            reviewed_evidence_ids=[],
        )
        self._repo.add(verif)
        self._session.flush()

        if new_verified_qty > 0:
            superseding = NeedImpactRecord(
                need_id=delivery.need_id,
                collaboration_id=delivery.collaboration_id,
                delivery_id=delivery.id,
                verification_id=verif.id,
                organization_id=delivery.organization_id,
                branch_id=delivery.branch_id,
                category=delivery.category,
                resource_name=delivery.resource_name,
                unit=delivery.unit,
                verified_quantity=new_verified_qty,
                is_partial=(
                    resulting_status == DeliveryStatus.PARTIALLY_DELIVERED.value
                ),
                delivered_at=delivery.delivery_report_timestamp or now,
                verified_at=now,
                verified_by_user_id=principal.user_id,
                supersedes_record_id=prev_impact_id,
            )
            self._repo.add(superseding)

        self._record_audit(
            delivery=delivery,
            principal=principal,
            action=audit_action,
            from_state=prev_status,
            to_state=resulting_status,
            reason=payload.reason.strip(),
            details={
                "verification_id": str(verif.id),
                "previous_impact_record_id": str(prev_impact_id)
                if prev_impact_id
                else None,
                "corrected_verified_quantity": new_verified_qty,
            },
        )
        self._session.flush()
        return self.get_delivery_detail(principal, delivery.id)

    # ------------------------------------------------------------------
    # Stage G: Impact Aggregation
    # ------------------------------------------------------------------

    def get_impact_summary(
        self,
        principal: AuthenticatedPrincipal,
        *,
        organization_id: UUID | None = None,
        branch_id: UUID | None = None,
        need_id: UUID | None = None,
        collaboration_id: UUID | None = None,
        category: str | None = None,
        date_from: Any | None = None,
        date_to: Any | None = None,
    ) -> NeedImpactSummaryResponse:
        is_platform_admin = self._authz.resolve_org_scope(
            principal, organization_id or UUID(int=0)
        ).is_platform_admin

        scoped_org_id: UUID | None = organization_id
        allowed_branches: frozenset[UUID] | None = None

        if not is_platform_admin:
            resolved_org = organization_id or self._authz.resolve_primary_org_id(
                principal
            )
            if resolved_org is None:
                raise DeliveryAuthorizationError(
                    "An active organization role is required to view verified impact summaries."
                )
            scope = self._authz.resolve_org_scope(principal, resolved_org)
            if not scope.can_view_impact:
                raise DeliveryAuthorizationError(
                    "You do not have permission to access impact summaries for this organization."
                )
            if branch_id is not None and not scope.permits_branch(branch_id):
                raise DeliveryAuthorizationError(
                    "Branch-scoped users cannot access impact records outside their branch."
                )
            scoped_org_id = resolved_org
            if not scope.org_wide_access:
                allowed_branches = scope.allowed_branch_ids

        dt_from = (
            datetime.combine(date_from, time.min, tzinfo=UTC)
            if date_from is not None and not isinstance(date_from, datetime)
            else date_from
        )
        dt_to = (
            datetime.combine(date_to, time.max, tzinfo=UTC)
            if date_to is not None and not isinstance(date_to, datetime)
            else date_to
        )

        records = self._repo.list_active_impact_records(
            organization_id=scoped_org_id,
            branch_ids=allowed_branches,
            branch_id=branch_id,
            need_id=need_id,
            collaboration_id=collaboration_id,
            category=category,
            date_from=dt_from,
            date_to=dt_to,
        )

        # Compute explicit counts of non-impact / excluded delivery & reversed records in scope
        all_deliveries = self._repo.list_deliveries(
            organization_id=scoped_org_id,
            branch_ids=allowed_branches,
            need_id=need_id,
            collaboration_id=collaboration_id,
        )
        if branch_id is not None:
            all_deliveries = [d for d in all_deliveries if d.branch_id == branch_id]
        if category is not None:
            all_deliveries = [d for d in all_deliveries if d.category == category]

        excluded_counts = {
            "draft": 0,
            "dispatched": 0,
            "delivered_awaiting_verification": 0,
            "failed": 0,
            "disputed": 0,
            "cancelled": 0,
            "reversed": 0,
        }
        delivery_codes: dict[UUID, str] = {}
        for d in all_deliveries:
            delivery_codes[d.id] = d.delivery_code
            if d.status in excluded_counts:
                excluded_counts[d.status] += 1

        rev_stmt = select(NeedImpactRecord.id).where(
            NeedImpactRecord.is_reversed.is_(True)
        )
        if scoped_org_id is not None:
            rev_stmt = rev_stmt.where(NeedImpactRecord.organization_id == scoped_org_id)
        if branch_id is not None:
            rev_stmt = rev_stmt.where(NeedImpactRecord.branch_id == branch_id)
        if need_id is not None:
            rev_stmt = rev_stmt.where(NeedImpactRecord.need_id == need_id)
        if collaboration_id is not None:
            rev_stmt = rev_stmt.where(
                NeedImpactRecord.collaboration_id == collaboration_id
            )
        excluded_counts["reversed"] = len(self._session.execute(rev_stmt).all())

        # Lookup metadata for aggregations
        r_need_ids = {r.need_id for r in records}
        r_org_ids = {r.organization_id for r in records}
        r_branch_ids = {r.branch_id for r in records if r.branch_id is not None}
        r_collab_ids = {r.collaboration_id for r in records}
        r_user_ids = {r.verified_by_user_id for r in records}
        r_deliv_ids = {
            r.delivery_id for r in records if r.delivery_id not in delivery_codes
        }

        if r_deliv_ids:
            for did, code in self._session.execute(
                select(AssistanceDelivery.id, AssistanceDelivery.delivery_code).where(
                    AssistanceDelivery.id.in_(r_deliv_ids)
                )
            ).all():
                delivery_codes[did] = code

        needs_map: dict[UUID, CommunityNeed] = {}
        if r_need_ids:
            for n in (
                self._session.execute(
                    select(CommunityNeed).where(CommunityNeed.id.in_(r_need_ids))
                )
                .scalars()
                .all()
            ):
                needs_map[n.id] = n

        org_names: dict[UUID, str] = {}
        if r_org_ids:
            for oid, disp, name in self._session.execute(
                select(
                    Organization.id, Organization.display_name, Organization.name
                ).where(Organization.id.in_(r_org_ids))
            ).all():
                org_names[oid] = disp or name

        branch_names: dict[UUID, str] = {}
        if r_branch_ids:
            for bid, bname in self._session.execute(
                select(OrganizationBranch.id, OrganizationBranch.name).where(
                    OrganizationBranch.id.in_(r_branch_ids)
                )
            ).all():
                branch_names[bid] = bname

        collabs_map: dict[UUID, NeedCollaboration] = {}
        if r_collab_ids:
            for c in (
                self._session.execute(
                    select(NeedCollaboration).where(
                        NeedCollaboration.id.in_(r_collab_ids)
                    )
                )
                .scalars()
                .all()
            ):
                collabs_map[c.id] = c

        user_names: dict[UUID, str] = {}
        if r_user_ids:
            for uid, full_name in self._session.execute(
                select(UserAccount.id, UserAccount.full_name).where(
                    UserAccount.id.in_(r_user_ids)
                )
            ).all():
                if full_name:
                    user_names[uid] = full_name

        # Aggregations
        need_agg: dict[UUID, ImpactAggregateByNeed] = {}
        org_agg: dict[UUID, ImpactAggregateByOrg] = {}
        branch_agg: dict[tuple[UUID, UUID | None], ImpactAggregateByBranch] = {}
        collab_agg: dict[UUID, ImpactAggregateByContribution] = {}
        cat_agg: dict[tuple[str, str, str], ImpactAggregateByCategory] = {}
        period_agg: dict[str, ImpactAggregateByPeriod] = {}

        total_qty = 0.0
        partial_count = 0
        record_dtos: list[NeedImpactRecordResponse] = []

        for r in records:
            qty = float(r.verified_quantity)
            total_qty += qty
            if r.is_partial:
                partial_count += 1

            need_obj = needs_map.get(r.need_id)
            need_title = need_obj.title if need_obj else str(r.need_id)
            org_name = org_names.get(r.organization_id, str(r.organization_id))
            b_name = (
                branch_names.get(r.branch_id, "Branch")
                if r.branch_id
                else "Organization HQ / Unscoped"
            )

            record_dtos.append(
                NeedImpactRecordResponse(
                    id=r.id,
                    need_id=r.need_id,
                    need_title=need_title,
                    collaboration_id=r.collaboration_id,
                    delivery_id=r.delivery_id,
                    delivery_code=delivery_codes.get(r.delivery_id),
                    verification_id=r.verification_id,
                    organization_id=r.organization_id,
                    organization_name=org_name,
                    branch_id=r.branch_id,
                    branch_name=branch_names.get(r.branch_id) if r.branch_id else None,
                    category=r.category,
                    resource_name=r.resource_name,
                    unit=r.unit,
                    verified_quantity=qty,
                    is_partial=r.is_partial,
                    delivered_at=r.delivered_at,
                    verified_at=r.verified_at,
                    verified_by_user_id=r.verified_by_user_id,
                    verified_by_name=user_names.get(r.verified_by_user_id),
                    is_reversed=r.is_reversed,
                    reversed_at=r.reversed_at,
                    reversed_by_user_id=r.reversed_by_user_id,
                    reversal_reason=r.reversal_reason,
                    supersedes_record_id=r.supersedes_record_id,
                    created_at=r.created_at,
                )
            )

            # By need
            na = need_agg.get(r.need_id)
            if na is None:
                na = ImpactAggregateByNeed(
                    need_id=r.need_id,
                    need_title=need_title,
                    category=r.category,
                    verified_deliveries_count=0,
                    total_verified_quantity=0.0,
                    reported_affected_people_estimate=(
                        need_obj.affected_people_count if need_obj else None
                    ),
                    reported_affected_families_estimate=(
                        need_obj.affected_families_count if need_obj else None
                    ),
                )
                need_agg[r.need_id] = na
            na.verified_deliveries_count += 1
            na.total_verified_quantity = round(na.total_verified_quantity + qty, 4)

            # By org
            oa = org_agg.get(r.organization_id)
            if oa is None:
                oa = ImpactAggregateByOrg(
                    organization_id=r.organization_id,
                    organization_name=org_name,
                    verified_deliveries_count=0,
                    total_verified_quantity=0.0,
                )
                org_agg[r.organization_id] = oa
            oa.verified_deliveries_count += 1
            oa.total_verified_quantity = round(oa.total_verified_quantity + qty, 4)

            # By branch
            bkey = (r.organization_id, r.branch_id)
            ba = branch_agg.get(bkey)
            if ba is None:
                ba = ImpactAggregateByBranch(
                    branch_id=r.branch_id,
                    branch_name=b_name,
                    organization_id=r.organization_id,
                    verified_deliveries_count=0,
                    total_verified_quantity=0.0,
                )
                branch_agg[bkey] = ba
            ba.verified_deliveries_count += 1
            ba.total_verified_quantity = round(ba.total_verified_quantity + qty, 4)

            # By contribution
            ca = collab_agg.get(r.collaboration_id)
            if ca is None:
                collab_obj = collabs_map.get(r.collaboration_id)
                committed: dict[str, float] = {}
                if collab_obj:
                    for res in collab_obj.contributed_resources or []:
                        r_label = f"{res.get('name', '').strip()} ({res.get('unit', '').strip()})"
                        committed[r_label] = committed.get(r_label, 0.0) + float(
                            res.get("quantity") or 0.0
                        )
                ca = ImpactAggregateByContribution(
                    collaboration_id=r.collaboration_id,
                    need_id=r.need_id,
                    organization_id=r.organization_id,
                    organization_name=org_name,
                    committed_quantities=committed,
                    verified_quantities={},
                    verified_deliveries_count=0,
                )
                collab_agg[r.collaboration_id] = ca
            res_key_label = f"{r.resource_name} ({r.unit})"
            ca.verified_quantities[res_key_label] = round(
                ca.verified_quantities.get(res_key_label, 0.0) + qty, 4
            )
            ca.verified_deliveries_count += 1

            # By category/resource/unit
            ckey = (r.category, r.resource_name, r.unit)
            cat_item = cat_agg.get(ckey)
            if cat_item is None:
                cat_item = ImpactAggregateByCategory(
                    category=r.category,
                    resource_name=r.resource_name,
                    unit=r.unit,
                    verified_deliveries_count=0,
                    total_verified_quantity=0.0,
                )
                cat_agg[ckey] = cat_item
            cat_item.verified_deliveries_count += 1
            cat_item.total_verified_quantity = round(
                cat_item.total_verified_quantity + qty, 4
            )

            # By period (YYYY-MM)
            period_label = r.delivered_at.astimezone(UTC).strftime("%Y-%m")
            pa = period_agg.get(period_label)
            if pa is None:
                pa = ImpactAggregateByPeriod(
                    period=period_label,
                    verified_deliveries_count=0,
                    total_verified_quantity=0.0,
                )
                period_agg[period_label] = pa
            pa.verified_deliveries_count += 1
            pa.total_verified_quantity = round(pa.total_verified_quantity + qty, 4)

        return NeedImpactSummaryResponse(
            total_verified_deliveries_count=len(records),
            partial_verified_deliveries_count=partial_count,
            total_verified_quantity=round(total_qty, 4),
            excluded_counts=excluded_counts,
            need_affected_counts_note=(
                "Verified impact reflects only human-verified resource deliveries and excludes dispatched, "
                "unverified reported, failed, disputed, cancelled, and reversed deliveries. Reported "
                "affected_people_count and affected_families_count remain separate initial need estimates."
            ),
            by_need=list(need_agg.values()),
            by_organization=list(org_agg.values()),
            by_branch=list(branch_agg.values()),
            by_contribution=list(collab_agg.values()),
            by_category=list(cat_agg.values()),
            by_period=sorted(period_agg.values(), key=lambda x: x.period),
            records=record_dtos,
        )
