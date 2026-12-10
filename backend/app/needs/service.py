"""Application service for Community Needs, Independent Field Reporter Distribution,
NGO Legitimacy Verification, Atomic Exclusive Acceptance, Verified Need Pool,
Private Evidence Storage, Anti-Spam Review Flags, Audit Trail, and Collaborations.
"""

from __future__ import annotations

import base64
import hashlib
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.identity.contracts import AuthenticatedPrincipal
from app.needs.authorization import (
    NeedsActorContext,
    NeedsAuthorizationResolver,
    enforce_can_create_need,
    enforce_can_request_collaboration,
    enforce_can_review_collaboration,
    enforce_can_update_collaboration,
    enforce_can_view_needs,
)
from app.needs.enums import (
    ACTIVE_COMMITMENT_STATUSES,
    DUPLICATE_BLOCKING_STATUSES,
    CollaborationStatus,
    NeedCategory,
    NeedDistributionMode,
    NeedOccupancyStatus,
    NeedSourceType,
    NeedStatus,
    NeedUrgency,
    NeedVerificationStatus,
    NeedVisibilityScope,
    NeedWorkflowStatus,
)
from app.needs.exceptions import (
    CollaborationNotFoundError,
    DuplicateCollaborationRequestError,
    InvalidCollaborationTransitionError,
    NeedAlreadyClaimedError,
    NeedNotEligibleError,
    NeedNotFoundError,
    NeedsAuthorizationError,
    NeedsRateLimitError,
    NeedsValidationError,
)
from app.needs.models import CommunityNeed, NeedCollaboration, NeedLifecycleAuditLog
from app.needs.repository import NeedsRepository
from app.needs.schemas import (
    ActiveNeedItemResponse,
    ActiveNeedsListResponse,
    CollaborationRequestCreate,
    CollaborationReviewRequest,
    CollaborationUpdateRequest,
    ContributionSummaryResponse,
    MyReporterNeedsListResponse,
    NeedAcceptRequest,
    NeedAuditLogEntryResponse,
    NeedAuditLogListResponse,
    NeedCollaborationResponse,
    NeedCollaboratorPublicSummary,
    NeedCreateRequest,
    NeedDetailResponse,
    NeedEvidenceAttachmentSummary,
    NeedEvidenceUploadRequest,
    NeedInquiryResponseInput,
    NeedPoolItemResponse,
    NeedPoolListResponse,
    NeedReleaseRequest,
    NeedReviewFlagItem,
    NeedsCapabilitiesResponse,
    NeedVerificationRequest,
    ReporterSubmissionQueueResponse,
    ResourceCoverageSummaryItem,
    ResourceRequirementSchema,
)
from app.onboarding.dependencies import get_file_storage
from app.onboarding.storage import BaseFileStorage
from app.organizations.enums import OrganizationStatus, VerificationStatus
from app.organizations.models import Organization, OrganizationBranch

_SOURCE_TYPE_DISPLAY_LABELS: dict[str, str] = {
    NeedSourceType.NGO.value: "Partner NGO",
    NeedSourceType.VOLUNTEER.value: "Verified Volunteer",
    NeedSourceType.INDEPENDENT_SOCIAL_WORKER.value: "Independent Social Worker",
    NeedSourceType.FIELD_REPORTER.value: "Independent Field Reporter",
    NeedSourceType.PLATFORM_ADMIN.value: "UniteCare Coordination",
}

_REPORTER_SOURCES: frozenset[NeedSourceType] = frozenset(
    {
        NeedSourceType.FIELD_REPORTER,
        NeedSourceType.INDEPENDENT_SOCIAL_WORKER,
    }
)

_ALLOWED_EVIDENCE_MIME_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/jpg",
        "image/png",
        "image/webp",
        "application/pdf",
    }
)
_MAX_EVIDENCE_BYTES = 10 * 1024 * 1024  # 10 MB
_MAX_EVIDENCE_PER_NEED = 10
_REPORTER_HOURLY_RATE_LIMIT = 12
_HIGH_FREQUENCY_WINDOW_MINUTES = 15
_HIGH_FREQUENCY_THRESHOLD = 3
_STALE_GPS_AGE_MINUTES = 30
_POOR_GPS_ACCURACY_METERS = 150.0


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _normalize_tokens(text_val: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]+", (text_val or "").lower())
        if len(tok) >= 3
    }


def _compute_content_fingerprint(
    *,
    title: str,
    city: str,
    locality: str | None,
    category: str,
) -> str:
    normalized = "|".join(
        [
            re.sub(r"\s+", " ", title.strip().lower()),
            re.sub(r"\s+", " ", city.strip().lower()),
            re.sub(r"\s+", " ", (locality or "").strip().lower()),
            category.strip().lower(),
        ]
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _sanitize_ai_provenance(
    raw: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or not raw:
        return None
    allowed_keys = {
        "source",
        "model",
        "used_ai",
        "prefilled_fields",
        "uncertain_fields",
        "extracted_at",
    }
    cleaned = {k: v for k, v in raw.items() if k in allowed_keys}
    return cleaned or {"used_ai": True}


class NeedsService:
    """Orchestrates Verified Need Pool, Independent Reporter Distribution, Verification,
    Atomic Exclusive Acceptance, Private Evidence, Audit Trail, and Multi-NGO Collaboration.
    """

    def __init__(
        self,
        session: Session,
        storage: BaseFileStorage | None = None,
    ) -> None:
        self._session = session
        self._repo = NeedsRepository(session)
        self._authz = NeedsAuthorizationResolver(session)
        self._storage = storage

    def _get_storage(self) -> BaseFileStorage:
        if self._storage is None:
            self._storage = get_file_storage()
        return self._storage

    def _build_capabilities(self, ctx: NeedsActorContext) -> NeedsCapabilitiesResponse:
        return NeedsCapabilitiesResponse(
            can_view_needs=ctx.can_view_needs,
            can_create_need=ctx.can_create_need,
            can_request_collaboration=ctx.can_request_collaboration,
            can_update_collaboration=ctx.can_update_collaboration,
            organization_id=ctx.organization_id,
            organization_name=(
                ctx.organization.display_name or ctx.organization.name
                if ctx.organization is not None
                else None
            ),
        )

    def _load_org_names(self, org_ids: set[UUID]) -> dict[UUID, str]:
        if not org_ids:
            return {}
        rows = self._session.execute(
            select(Organization.id, Organization.display_name, Organization.name).where(
                Organization.id.in_(org_ids)
            )
        ).all()
        return {oid: (disp or name) for oid, disp, name in rows}

    def _load_branch_names(self, branch_ids: set[UUID]) -> dict[UUID, str]:
        if not branch_ids:
            return {}
        rows = self._session.execute(
            select(OrganizationBranch.id, OrganizationBranch.name).where(
                OrganizationBranch.id.in_(branch_ids)
            )
        ).all()
        return {bid: name for bid, name in rows}

    def _primary_actor_role(self, ctx: NeedsActorContext) -> str:
        if ctx.is_platform_admin:
            return "platform_admin"
        if ctx.source_type_for_creation is not None:
            return ctx.source_type_for_creation.value
        roles = sorted(g.role_code.value for g in ctx.principal.grants)
        return roles[0] if roles else "authenticated_user"

    def _record_audit(
        self,
        *,
        need_id: UUID,
        actor_user_id: UUID,
        actor_role: str,
        action: str,
        organization_id: UUID | None = None,
        from_state: str | None = None,
        to_state: str | None = None,
        reason: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> NeedLifecycleAuditLog:
        entry = NeedLifecycleAuditLog(
            need_id=need_id,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            from_state=from_state,
            to_state=to_state,
            reason=reason,
            details=details or {},
        )
        return self._repo.add_audit_log(entry)

    def _serialize_collaboration(
        self,
        collab: NeedCollaboration,
        org_names: dict[UUID, str],
        branch_names: dict[UUID, str],
    ) -> NeedCollaborationResponse:
        return NeedCollaborationResponse(
            id=collab.id,
            need_id=collab.need_id,
            organization_id=collab.organization_id,
            organization_name=org_names.get(collab.organization_id),
            branch_id=collab.branch_id,
            branch_name=branch_names.get(collab.branch_id)
            if collab.branch_id
            else None,
            status=CollaborationStatus(collab.status),
            proposed_contribution=collab.proposed_contribution,
            contributed_resources=[
                ResourceRequirementSchema(**item)
                for item in (collab.contributed_resources or [])
            ],
            progress_percent=collab.progress_percent,
            progress_notes=collab.progress_notes,
            decision_reason=collab.decision_reason,
            reviewed_at=_ensure_utc(collab.reviewed_at),
            committed_at=_ensure_utc(collab.committed_at),
            completed_at=_ensure_utc(collab.completed_at),
            cancelled_at=_ensure_utc(collab.cancelled_at),
            cancellation_reason=collab.cancellation_reason,
            created_at=_ensure_utc(collab.created_at) or _utcnow(),
            updated_at=_ensure_utc(collab.updated_at) or _utcnow(),
        )

    @staticmethod
    def _resource_key(name: str, unit: str) -> tuple[str, str]:
        return (name.strip().lower(), unit.strip().lower())

    def _normalize_resource_items(
        self, items: list[ResourceRequirementSchema]
    ) -> list[dict[str, Any]]:
        seen: set[tuple[str, str]] = set()
        normalized: list[dict[str, Any]] = []
        for item in items:
            key = self._resource_key(item.name, item.unit)
            if key in seen:
                raise NeedsValidationError(
                    f"Duplicate resource entry '{item.name} ({item.unit})' in a single contribution."
                )
            seen.add(key)
            normalized.append(item.model_dump())
        return normalized

    def _build_contribution_summary(
        self, need: CommunityNeed
    ) -> ContributionSummaryResponse:
        requested_count = 0
        accepted_count = 0
        in_progress_count = 0
        completed_count = 0
        cancelled_or_declined_count = 0

        committed_map: dict[tuple[str, str], float] = {}
        completed_map: dict[tuple[str, str], float] = {}
        pending_map: dict[tuple[str, str], float] = {}
        display_labels: dict[tuple[str, str], tuple[str, str]] = {}

        for req in need.required_resources or []:
            r_name = str(req.get("name", "")).strip()
            r_unit = str(req.get("unit", "")).strip()
            if r_name and r_unit:
                display_labels.setdefault(
                    self._resource_key(r_name, r_unit), (r_name, r_unit)
                )

        for c in need.collaborations or []:
            if c.status == CollaborationStatus.REQUESTED.value:
                requested_count += 1
            elif c.status == CollaborationStatus.ACCEPTED.value:
                accepted_count += 1
            elif c.status == CollaborationStatus.IN_PROGRESS.value:
                in_progress_count += 1
            elif c.status == CollaborationStatus.COMPLETED.value:
                completed_count += 1
            elif c.status in (
                CollaborationStatus.DECLINED.value,
                CollaborationStatus.WITHDRAWN.value,
                CollaborationStatus.CANCELLED.value,
            ):
                cancelled_or_declined_count += 1

            for res in c.contributed_resources or []:
                res_name = str(res.get("name", "")).strip()
                res_unit = str(res.get("unit", "")).strip()
                qty = float(res.get("quantity") or 0.0)
                if not res_name or not res_unit or qty <= 0:
                    continue
                key = self._resource_key(res_name, res_unit)
                display_labels.setdefault(key, (res_name, res_unit))
                if c.status in (
                    CollaborationStatus.ACCEPTED.value,
                    CollaborationStatus.IN_PROGRESS.value,
                    CollaborationStatus.COMPLETED.value,
                ):
                    committed_map[key] = committed_map.get(key, 0.0) + qty
                if c.status == CollaborationStatus.COMPLETED.value:
                    completed_map[key] = completed_map.get(key, 0.0) + qty
                if c.status == CollaborationStatus.REQUESTED.value:
                    pending_map[key] = pending_map.get(key, 0.0) + qty

        coverage: list[ResourceCoverageSummaryItem] = []
        handled_keys: set[tuple[str, str]] = set()
        for req in need.required_resources or []:
            r_name = str(req.get("name", "")).strip()
            r_unit = str(req.get("unit", "")).strip()
            req_qty = float(req.get("quantity") or 0.0)
            key = self._resource_key(r_name, r_unit)
            handled_keys.add(key)
            committed = round(committed_map.get(key, 0.0), 4)
            completed = round(completed_map.get(key, 0.0), 4)
            pending = round(pending_map.get(key, 0.0), 4)
            coverage.append(
                ResourceCoverageSummaryItem(
                    name=r_name,
                    unit=r_unit,
                    required_quantity=req_qty,
                    committed_quantity=committed,
                    completed_quantity=completed,
                    pending_requested_quantity=pending,
                    remaining_quantity=round(max(0.0, req_qty - committed), 4),
                )
            )

        for key, (label_name, label_unit) in display_labels.items():
            if key in handled_keys:
                continue
            committed = round(committed_map.get(key, 0.0), 4)
            completed = round(completed_map.get(key, 0.0), 4)
            pending = round(pending_map.get(key, 0.0), 4)
            if committed <= 0 and completed <= 0 and pending <= 0:
                continue
            coverage.append(
                ResourceCoverageSummaryItem(
                    name=label_name,
                    unit=label_unit,
                    required_quantity=None,
                    committed_quantity=committed,
                    completed_quantity=completed,
                    pending_requested_quantity=pending,
                    remaining_quantity=None,
                )
            )

        return ContributionSummaryResponse(
            requested_count=requested_count,
            accepted_count=accepted_count,
            in_progress_count=in_progress_count,
            completed_count=completed_count,
            cancelled_or_declined_count=cancelled_or_declined_count,
            resource_coverage=coverage,
        )

    def _assert_no_resource_overallocation(
        self,
        need: CommunityNeed,
        candidate_resources: list[dict[str, Any]],
        *,
        exclude_collaboration_id: UUID | None = None,
    ) -> None:
        required_map: dict[tuple[str, str], tuple[str, float]] = {}
        for req in need.required_resources or []:
            r_name = str(req.get("name", "")).strip()
            r_unit = str(req.get("unit", "")).strip()
            req_qty = float(req.get("quantity") or 0.0)
            if r_name and r_unit and req_qty > 0:
                required_map[self._resource_key(r_name, r_unit)] = (r_name, req_qty)
        if not required_map or not candidate_resources:
            return

        committed_map: dict[tuple[str, str], float] = {}
        for c in need.collaborations or []:
            if (
                exclude_collaboration_id is not None
                and c.id == exclude_collaboration_id
            ):
                continue
            if c.status not in (
                CollaborationStatus.ACCEPTED.value,
                CollaborationStatus.IN_PROGRESS.value,
                CollaborationStatus.COMPLETED.value,
            ):
                continue
            for res in c.contributed_resources or []:
                key = self._resource_key(
                    str(res.get("name", "")), str(res.get("unit", ""))
                )
                committed_map[key] = committed_map.get(key, 0.0) + float(
                    res.get("quantity") or 0.0
                )

        for item in candidate_resources:
            item_name = str(item.get("name", "")).strip()
            item_unit = str(item.get("unit", "")).strip()
            item_qty = float(item.get("quantity") or 0.0)
            key = self._resource_key(item_name, item_unit)
            if key not in required_map:
                continue
            req_label, req_qty = required_map[key]
            already_committed = committed_map.get(key, 0.0)
            remaining = max(0.0, req_qty - already_committed)
            if already_committed + item_qty > req_qty + 1e-9:
                raise NeedNotEligibleError(
                    f"Contribution for '{req_label}' ({item_qty:g} {item_unit}) exceeds remaining uncovered requirement ({remaining:g} {item_unit} of {req_qty:g} {item_unit})."
                )

    def _recalculate_need_status(self, need: CommunityNeed) -> None:
        if need.status in (NeedStatus.CLOSED.value, NeedStatus.CANCELLED.value):
            return
        collabs = list(need.collaborations or [])
        has_in_progress = any(
            c.status == CollaborationStatus.IN_PROGRESS.value for c in collabs
        )
        has_accepted = any(
            c.status == CollaborationStatus.ACCEPTED.value for c in collabs
        )
        has_completed = any(
            c.status == CollaborationStatus.COMPLETED.value for c in collabs
        )

        if has_in_progress or (has_accepted and has_completed):
            need.status = NeedStatus.IN_PROGRESS.value
            return
        if has_accepted:
            need.status = NeedStatus.PARTIALLY_COMMITTED.value
            return
        if has_completed:
            summary = self._build_contribution_summary(need)
            has_unmet_required = any(
                item.required_quantity is not None
                and item.completed_quantity + 1e-9 < item.required_quantity
                for item in summary.resource_coverage
            )
            need.status = (
                NeedStatus.PARTIALLY_COMMITTED.value
                if has_unmet_required
                else NeedStatus.FULFILLED.value
            )
            return
        need.status = NeedStatus.OPEN.value

    def _select_my_collaboration(
        self,
        need: CommunityNeed,
        caller_org_id: UUID | None,
    ) -> NeedCollaboration | None:
        if caller_org_id is None:
            return None
        org_collabs = [
            c for c in (need.collaborations or []) if c.organization_id == caller_org_id
        ]
        if not org_collabs:
            return None
        blocking_vals = {s.value for s in DUPLICATE_BLOCKING_STATUSES}
        org_collabs.sort(
            key=lambda c: (
                0 if c.status in blocking_vals else 1,
                -(
                    _ensure_utc(c.updated_at) or datetime.min.replace(tzinfo=UTC)
                ).timestamp(),
            )
        )
        return org_collabs[0]

    def _can_caller_review_need(
        self, ctx: NeedsActorContext, need: CommunityNeed
    ) -> bool:
        if ctx.principal.is_restricted:
            return False
        if ctx.is_platform_admin:
            return True
        return bool(
            need.submitting_organization_id is not None
            and need.submitting_organization_id in ctx.authorized_org_admin_ids
        )

    def _is_ngo_eligible_for_reporter_need(
        self, ctx: NeedsActorContext, need: CommunityNeed
    ) -> bool:
        """Check whether the caller's verified active NGO is routed/eligible to review or act on a reporter need."""
        if ctx.is_platform_admin:
            return True
        if ctx.organization is None:
            return False
        if (
            need.visibility_scope == NeedVisibilityScope.PUBLIC_POOL.value
            and need.workflow_status == NeedWorkflowStatus.APPROVED.value
            and need.verification_status == NeedVerificationStatus.VERIFIED.value
        ):
            return True
        if need.distribution_mode == NeedDistributionMode.ALL_ELIGIBLE_NGOS.value:
            return True
        if (
            need.distribution_mode == NeedDistributionMode.SPECIFIC_NGO.value
            and need.target_organization_id == ctx.organization.id
        ):
            return True
        return need.claimed_by_organization_id == ctx.organization.id

    def _resolve_occupancy_display(
        self,
        need: CommunityNeed,
        caller_org_id: UUID | None,
    ) -> tuple[str, bool, bool]:
        claimed_by_me = bool(
            caller_org_id is not None
            and need.claimed_by_organization_id == caller_org_id
        )
        occupied_by_other = bool(
            need.claimed_by_organization_id is not None
            and need.claimed_by_organization_id != caller_org_id
        )

        ver = need.verification_status
        if ver == NeedVerificationStatus.UNVERIFIED.value:
            return ("Pending NGO Verification", claimed_by_me, occupied_by_other)
        if ver == NeedVerificationStatus.UNDER_VERIFICATION.value:
            return ("Under NGO Verification", claimed_by_me, occupied_by_other)
        if ver == NeedVerificationStatus.REJECTED.value:
            return ("Rejected", claimed_by_me, occupied_by_other)

        occ = need.occupancy_status
        if occ == NeedOccupancyStatus.COMPLETED.value or need.status in (
            NeedStatus.FULFILLED.value,
            NeedStatus.CLOSED.value,
        ):
            return ("Completed", claimed_by_me, occupied_by_other)
        if claimed_by_me:
            if occ == NeedOccupancyStatus.IN_PROGRESS.value:
                return ("In Progress by Your NGO", True, False)
            return ("Accepted by Your NGO", True, False)
        if occupied_by_other:
            if occ == NeedOccupancyStatus.IN_PROGRESS.value:
                return ("Currently Being Handled by Another NGO", False, True)
            return ("Accepted by Another NGO", False, True)
        if occ == NeedOccupancyStatus.RELEASED_TO_POOL.value:
            return ("Released to Verified Pool — Available", False, False)
        return ("Available — Verified", False, False)

    def _serialize_need(
        self,
        need: CommunityNeed,
        ctx: NeedsActorContext,
        org_names: dict[UUID, str],
        branch_names: dict[UUID, str],
        *,
        include_review_details: bool = False,
        force_reviewer_provenance: bool = False,
    ) -> NeedPoolItemResponse | NeedDetailResponse:
        caller_is_submitting_org = bool(
            need.submitting_organization_id is not None
            and ctx.organization_id == need.submitting_organization_id
        )
        caller_is_submitter = need.submitted_by_user_id == ctx.principal.user_id
        is_reporter_need = need.source_type in {s.value for s in _REPORTER_SOURCES}
        allow_source_disclosure = bool(
            need.disclose_source
            or ctx.is_platform_admin
            or caller_is_submitting_org
            or caller_is_submitter
            or (force_reviewer_provenance and is_reporter_need)
        )

        submitting_org_name = (
            org_names.get(need.submitting_organization_id)
            if (allow_source_disclosure and need.submitting_organization_id)
            else None
        )
        if allow_source_disclosure:
            source_type: NeedSourceType | None = NeedSourceType(need.source_type)
            source_label: str | None = (
                submitting_org_name
                or _SOURCE_TYPE_DISPLAY_LABELS.get(
                    need.source_type, "Authorized Source"
                )
            )
        else:
            source_type = None
            source_label = None

        active_vals = {s.value for s in ACTIVE_COMMITMENT_STATUSES}
        active_collabs = [
            c for c in (need.collaborations or []) if c.status in active_vals
        ]
        active_collabs.sort(
            key=lambda c: (
                _ensure_utc(c.committed_at)
                or _ensure_utc(c.created_at)
                or datetime.min.replace(tzinfo=UTC)
            )
        )
        public_collaborators = [
            NeedCollaboratorPublicSummary(
                organization_id=c.organization_id,
                organization_name=org_names.get(c.organization_id, "Partner NGO"),
                status=CollaborationStatus(c.status),
                committed_at=_ensure_utc(c.committed_at),
            )
            for c in active_collabs
        ]

        my_collab_model = self._select_my_collaboration(need, ctx.organization_id)
        my_collab_resp = (
            self._serialize_collaboration(my_collab_model, org_names, branch_names)
            if my_collab_model is not None
            else None
        )

        blocking_vals = {s.value for s in DUPLICATE_BLOCKING_STATUSES}
        has_blocking_collab = bool(
            my_collab_model is not None and my_collab_model.status in blocking_vals
        )
        need_status = NeedStatus(need.status)
        verification_status = NeedVerificationStatus(need.verification_status)
        occupancy_status = NeedOccupancyStatus(need.occupancy_status)
        distribution_mode = NeedDistributionMode(need.distribution_mode)

        occupancy_label, claimed_by_my_org, is_occupied_by_other_ngo = (
            self._resolve_occupancy_display(need, ctx.organization_id)
        )

        is_public_pool_approved = (
            need.visibility_scope == NeedVisibilityScope.PUBLIC_POOL.value
            and need.workflow_status == NeedWorkflowStatus.APPROVED.value
            and verification_status == NeedVerificationStatus.VERIFIED
        )
        # Multi-NGO collaboration is allowed on verified public pool needs that are not exclusively occupied by another NGO
        can_request_this_need = bool(
            ctx.can_request_collaboration
            and is_public_pool_approved
            and need_status.is_pool_eligible
            and not has_blocking_collab
            and not is_occupied_by_other_ngo
            and not claimed_by_my_org
        )

        eligible_for_reporter = self._is_ngo_eligible_for_reporter_need(ctx, need)
        can_verify = bool(
            is_reporter_need
            and (ctx.can_request_collaboration or ctx.is_platform_admin)
            and eligible_for_reporter
            and verification_status
            in (
                NeedVerificationStatus.UNVERIFIED,
                NeedVerificationStatus.UNDER_VERIFICATION,
            )
            and need_status not in (NeedStatus.CLOSED, NeedStatus.CANCELLED)
        )
        can_accept_responsibility = bool(
            is_reporter_need
            and ctx.can_request_collaboration
            and ctx.organization is not None
            and eligible_for_reporter
            and verification_status == NeedVerificationStatus.VERIFIED
            and need.claimed_by_organization_id is None
            and need_status in (NeedStatus.OPEN, NeedStatus.PARTIALLY_COMMITTED)
        )
        can_release_to_pool = bool(
            is_reporter_need
            and ctx.can_request_collaboration
            and ctx.organization is not None
            and verification_status == NeedVerificationStatus.VERIFIED
            and (
                claimed_by_my_org
                or (
                    need.claimed_by_organization_id is None
                    and eligible_for_reporter
                    and (
                        need.visibility_scope != NeedVisibilityScope.PUBLIC_POOL.value
                        or occupancy_status != NeedOccupancyStatus.RELEASED_TO_POOL
                    )
                )
            )
            and need_status
            not in (NeedStatus.FULFILLED, NeedStatus.CLOSED, NeedStatus.CANCELLED)
        )

        # Evidence summaries (strictly strip storage_key / internal metadata)
        raw_evidence = need.evidence_attachments or []
        evidence_summaries: list[NeedEvidenceAttachmentSummary] = []
        for item in raw_evidence:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            uploaded_raw = item.get("uploaded_at")
            uploaded_dt = (
                datetime.fromisoformat(uploaded_raw)
                if isinstance(uploaded_raw, str)
                else _utcnow()
            )
            evidence_summaries.append(
                NeedEvidenceAttachmentSummary(
                    id=str(item["id"]),
                    file_name=str(item.get("file_name", "attachment")),
                    mime_type=str(item.get("mime_type", "application/octet-stream")),
                    file_size_bytes=int(item.get("file_size_bytes", 0)),
                    attachment_kind=str(
                        item.get("attachment_kind", "supporting_document")
                    ),
                    caption=item.get("caption"),
                    uploaded_at=_ensure_utc(uploaded_dt) or _utcnow(),
                )
            )

        # Advisory review flags visible to NGO reviewers & Platform Admins (not exposed as accusations)
        review_flags: list[NeedReviewFlagItem] = []
        if ctx.can_view_needs or ctx.is_platform_admin:
            for rf in need.review_flags or []:
                if isinstance(rf, dict) and rf.get("code") and rf.get("label"):
                    sev = rf.get("severity", "warning")
                    review_flags.append(
                        NeedReviewFlagItem(
                            code=str(rf["code"]),
                            severity="info" if sev == "info" else "warning",
                            label=str(rf["label"]),
                            detail=str(rf.get("detail", "")),
                        )
                    )

        inquiry_org_name = (
            org_names.get(need.inquiry_requested_by_organization_id)
            if need.inquiry_requested_by_organization_id
            and (
                ctx.is_platform_admin
                or caller_is_submitter
                or ctx.organization_id == need.inquiry_requested_by_organization_id
            )
            else None
        )
        expose_inquiry = bool(
            ctx.is_platform_admin
            or caller_is_submitter
            or (
                ctx.organization_id is not None
                and ctx.organization_id
                in (
                    need.inquiry_requested_by_organization_id,
                    need.target_organization_id,
                    need.claimed_by_organization_id,
                )
            )
            or need.distribution_mode == NeedDistributionMode.ALL_ELIGIBLE_NGOS.value
        )
        target_org_name = (
            org_names.get(need.target_organization_id)
            if need.target_organization_id
            and (
                ctx.is_platform_admin
                or caller_is_submitter
                or ctx.organization_id == need.target_organization_id
            )
            else None
        )
        verified_by_org_name = (
            org_names.get(need.verified_by_organization_id)
            if need.verified_by_organization_id
            else None
        )

        # Only expose internal verification notes to verifying NGO, claiming NGO, or Platform Admin
        safe_verification_notes = (
            need.verification_notes
            if (
                ctx.is_platform_admin
                or (
                    ctx.organization_id is not None
                    and ctx.organization_id
                    in (
                        need.verified_by_organization_id,
                        need.claimed_by_organization_id,
                    )
                )
            )
            else None
        )

        additional_cats: list[NeedCategory] = []
        for c in need.additional_categories or []:
            try:
                additional_cats.append(NeedCategory(c))
            except ValueError:
                continue

        base_kwargs = {
            "id": need.id,
            "title": need.title,
            "description": need.description,
            "category": NeedCategory(need.category),
            "additional_categories": additional_cats,
            "urgency": NeedUrgency(need.urgency),
            "locality": need.locality,
            "pin_code": need.pin_code,
            "ward_or_gp": need.ward_or_gp,
            "landmark": need.landmark,
            "city": need.city,
            "district": need.district,
            "state_province": need.state_province,
            "country_code": need.country_code,
            "affected_people_count": need.affected_people_count,
            "affected_families_count": need.affected_families_count,
            "required_resources": [
                ResourceRequirementSchema(**item)
                for item in (need.required_resources or [])
            ],
            "required_skills": list(need.required_skills or []),
            "manpower_required": bool(need.manpower_required),
            "min_manpower_required": need.min_manpower_required,
            "status": need_status,
            "source_disclosed": allow_source_disclosure,
            "source_type": source_type,
            "source_label": source_label,
            "submitting_organization_name": submitting_org_name,
            "target_date": need.target_date,
            "timeframe_label": need.timeframe_label,
            "distribution_mode": distribution_mode,
            "target_organization_id": (
                need.target_organization_id
                if (
                    ctx.is_platform_admin
                    or caller_is_submitter
                    or ctx.organization_id == need.target_organization_id
                )
                else None
            ),
            "target_organization_name": target_org_name,
            "verification_status": verification_status,
            "verified_at": _ensure_utc(need.verified_at),
            "verified_by_organization_name": verified_by_org_name,
            "verification_notes": safe_verification_notes,
            "rejection_reason": need.rejection_or_return_reason
            if verification_status == NeedVerificationStatus.REJECTED
            else None,
            "inquiry_message": need.inquiry_message if expose_inquiry else None,
            "inquiry_requested_at": _ensure_utc(need.inquiry_requested_at)
            if expose_inquiry
            else None,
            "inquiry_requested_by_organization_name": inquiry_org_name
            if expose_inquiry
            else None,
            "inquiry_response": need.inquiry_response if expose_inquiry else None,
            "inquiry_responded_at": _ensure_utc(need.inquiry_responded_at)
            if expose_inquiry
            else None,
            "invalid_category": need.invalid_category
            if verification_status == NeedVerificationStatus.REJECTED
            else None,
            "accepted_field_submission_id": need.accepted_field_submission_id
            if (claimed_by_my_org or ctx.is_platform_admin)
            else None,
            "occupancy_status": occupancy_status,
            "occupancy_label": occupancy_label,
            "claimed_by_my_organization": claimed_by_my_org,
            "is_occupied_by_other_ngo": is_occupied_by_other_ngo,
            "claimed_at": _ensure_utc(need.claimed_at),
            "released_to_pool_at": _ensure_utc(need.released_to_pool_at),
            "release_reason": need.release_reason,
            "geo_latitude": need.geo_latitude,
            "geo_longitude": need.geo_longitude,
            "geo_accuracy_meters": need.geo_accuracy_meters,
            "geo_captured_at": _ensure_utc(need.geo_captured_at),
            "observed_at": _ensure_utc(need.observed_at),
            "ai_assisted": bool(need.ai_provenance),
            "evidence_count": len(evidence_summaries),
            "evidence_attachments": evidence_summaries,
            "review_flags": review_flags,
            "can_verify": can_verify,
            "can_accept_responsibility": can_accept_responsibility,
            "can_release_to_pool": can_release_to_pool,
            "active_collaborators_count": len(public_collaborators),
            "active_collaborators": public_collaborators,
            "my_collaboration": my_collab_resp,
            "can_request_collaboration": can_request_this_need,
            "created_at": _ensure_utc(need.created_at) or _utcnow(),
            "updated_at": _ensure_utc(need.updated_at) or _utcnow(),
        }

        if not include_review_details:
            return NeedPoolItemResponse(**base_kwargs)

        can_review = self._can_caller_review_need(ctx, need)
        incoming_requests: list[NeedCollaborationResponse] = []
        if can_review:
            for c in sorted(
                need.collaborations or [],
                key=lambda x: (
                    0 if x.status == CollaborationStatus.REQUESTED.value else 1,
                    -(
                        _ensure_utc(x.created_at) or datetime.min.replace(tzinfo=UTC)
                    ).timestamp(),
                ),
            ):
                if (
                    not ctx.is_platform_admin
                    and c.organization_id == need.submitting_organization_id
                ):
                    continue
                incoming_requests.append(
                    self._serialize_collaboration(c, org_names, branch_names)
                )

        return NeedDetailResponse(
            **base_kwargs,
            can_review_collaborations=can_review,
            incoming_collaboration_requests=incoming_requests,
            contribution_summary=self._build_contribution_summary(need),
        )

    def _allowed_next_statuses_for_owner(
        self,
        current_status: CollaborationStatus,
        *,
        can_update: bool,
    ) -> list[CollaborationStatus]:
        if not can_update:
            return []
        if current_status == CollaborationStatus.REQUESTED:
            return [CollaborationStatus.WITHDRAWN]
        if current_status == CollaborationStatus.ACCEPTED:
            return [
                CollaborationStatus.IN_PROGRESS,
                CollaborationStatus.COMPLETED,
                CollaborationStatus.CANCELLED,
            ]
        if current_status == CollaborationStatus.IN_PROGRESS:
            return [
                CollaborationStatus.COMPLETED,
                CollaborationStatus.CANCELLED,
            ]
        return []

    def _can_mutate_this_collaboration(
        self, ctx: NeedsActorContext, collab: NeedCollaboration
    ) -> bool:
        if (
            not ctx.can_update_collaboration
            or ctx.organization_id is None
            or ctx.organization_id != collab.organization_id
        ):
            return False
        if ctx.allowed_branch_ids is not None:
            return bool(
                collab.branch_id is not None
                and collab.branch_id in ctx.allowed_branch_ids
            )
        return True

    def _compute_advisory_review_flags(
        self,
        *,
        user_id: UUID,
        payload: NeedCreateRequest,
        fingerprint: str,
        submitted_at: datetime,
    ) -> list[dict[str, Any]]:
        flags: list[dict[str, Any]] = []

        # 1. Duplicate / similar recent report signal (72h window)
        candidates = self._repo.find_recent_duplicate_candidates(
            content_fingerprint=fingerprint,
            city=payload.city,
            category=payload.category.value,
            since=submitted_at - timedelta(hours=72),
        )
        new_tokens = _normalize_tokens(f"{payload.title} {payload.locality or ''}")
        matched_similar_ids: list[str] = []
        for cand in candidates:
            if cand.content_fingerprint == fingerprint:
                matched_similar_ids.append(str(cand.id)[:8].upper())
                continue
            cand_tokens = _normalize_tokens(f"{cand.title} {cand.locality or ''}")
            if new_tokens and cand_tokens:
                overlap = len(new_tokens & cand_tokens) / len(new_tokens | cand_tokens)
                if overlap >= 0.6:
                    matched_similar_ids.append(str(cand.id)[:8].upper())
        if matched_similar_ids:
            flags.append(
                {
                    "code": "possible_duplicate",
                    "severity": "warning",
                    "label": "Similar Recent Report Detected",
                    "detail": (
                        f"Shares location/category/content similarity with recent report(s): "
                        f"{', '.join(matched_similar_ids[:3])}. Please review before verification."
                    ),
                }
            )

        # 2. High submission frequency within short window
        recent_short = self._repo.count_recent_submissions_by_user(
            user_id,
            since=submitted_at - timedelta(minutes=_HIGH_FREQUENCY_WINDOW_MINUTES),
        )
        if recent_short >= _HIGH_FREQUENCY_THRESHOLD:
            flags.append(
                {
                    "code": "high_submission_frequency",
                    "severity": "info",
                    "label": "Multiple Recent Reports",
                    "detail": (
                        f"Account submitted {recent_short + 1} reports within the last "
                        f"{_HIGH_FREQUENCY_WINDOW_MINUTES} minutes. Confirm whether these represent distinct incidents."
                    ),
                }
            )

        # 3. Stale GPS timestamp relative to submission
        if payload.geo_captured_at is not None:
            geo_ts = _ensure_utc(payload.geo_captured_at)
            assert geo_ts is not None
            age_minutes = (submitted_at - geo_ts).total_seconds() / 60.0
            if age_minutes > _STALE_GPS_AGE_MINUTES:
                flags.append(
                    {
                        "code": "stale_gps_fix",
                        "severity": "info",
                        "label": "Stale GPS Capture",
                        "detail": (
                            f"GPS coordinates were captured {int(age_minutes)} minutes before submission. "
                            "Verify field location during review."
                        ),
                    }
                )

        # 4. Low GPS accuracy signal
        if (
            payload.geo_accuracy_meters is not None
            and payload.geo_accuracy_meters > _POOR_GPS_ACCURACY_METERS
        ):
            flags.append(
                {
                    "code": "low_gps_accuracy",
                    "severity": "info",
                    "label": "Low GPS Accuracy",
                    "detail": (
                        f"Reported GPS accuracy is ±{int(payload.geo_accuracy_meters)}m. "
                        "Confirm locality and landmark details with the reporter."
                    ),
                }
            )

        # 5. Prior rejected claims on account (advisory only — never an accusation)
        rejected_count = self._repo.count_rejected_needs_by_user(user_id)
        if rejected_count >= 2:
            flags.append(
                {
                    "code": "prior_rejected_claims",
                    "severity": "warning",
                    "label": "Additional Verification Recommended",
                    "detail": (
                        f"This account has {rejected_count} previously rejected submissions. "
                        "Human verification of supporting evidence is recommended."
                    ),
                }
            )

        return flags

    def create_need(
        self,
        principal: AuthenticatedPrincipal,
        payload: NeedCreateRequest,
    ) -> NeedDetailResponse:
        """Create a privacy-safe community need from an authorized UniteCare source.

        Independent Field Reporter / Social Worker submissions NEVER enter the Verified
        Need Pool directly: they are routed to either a validated eligible target NGO
        (`specific_ngo`) or all eligible verified NGOs (`all_eligible_ngos`) with
        `verification_status = 'unverified'` for NGO legitimacy review.
        """
        ctx = self._authz.resolve(principal)
        enforce_can_create_need(ctx)
        assert ctx.source_type_for_creation is not None

        now = _utcnow()
        is_reporter = ctx.source_type_for_creation in _REPORTER_SOURCES

        if is_reporter:
            recent_hourly = self._repo.count_recent_submissions_by_user(
                principal.user_id,
                since=now - timedelta(hours=1),
            )
            if recent_hourly >= _REPORTER_HOURLY_RATE_LIMIT:
                raise NeedsRateLimitError(
                    "Submission rate limit reached for this hour. Please wait a few minutes before submitting another report."
                )

        # Resolve distribution mode and validate target NGO eligibility on backend
        target_org_id: UUID | None = None
        if is_reporter:
            if (
                payload.distribution_mode == NeedDistributionMode.SPECIFIC_NGO
                or payload.target_organization_id is not None
            ):
                distribution_mode = NeedDistributionMode.SPECIFIC_NGO
                if payload.target_organization_id is None:
                    raise NeedsValidationError(
                        "Please select a verified NGO when submitting to a specific NGO."
                    )
                target_org = self._session.get(
                    Organization, payload.target_organization_id
                )
                if (
                    target_org is None
                    or target_org.status != OrganizationStatus.ACTIVE.value
                    or target_org.verification_status
                    != VerificationStatus.VERIFIED.value
                ):
                    raise NeedsValidationError(
                        "The selected NGO is not active and verified for field submissions."
                    )
                target_org_id = target_org.id
            else:
                distribution_mode = NeedDistributionMode.ALL_ELIGIBLE_NGOS
        else:
            distribution_mode = NeedDistributionMode.NGO_DIRECT

        submitting_org_id = (
            ctx.organization_id
            if ctx.source_type_for_creation == NeedSourceType.NGO
            else None
        )

        additional_cats = list(
            dict.fromkeys(
                c.value
                for c in (payload.additional_categories or [])
                if c.value != payload.category.value
            )
        )
        fingerprint = _compute_content_fingerprint(
            title=payload.title,
            city=payload.city,
            locality=payload.locality,
            category=payload.category.value,
        )
        review_flags = (
            self._compute_advisory_review_flags(
                user_id=principal.user_id,
                payload=payload,
                fingerprint=fingerprint,
                submitted_at=now,
            )
            if is_reporter
            else []
        )

        need = CommunityNeed(
            title=payload.title,
            description=payload.description,
            category=payload.category.value,
            additional_categories=additional_cats or None,
            urgency=payload.urgency.value,
            locality=payload.locality,
            pin_code=payload.pin_code,
            ward_or_gp=payload.ward_or_gp,
            landmark=payload.landmark,
            city=payload.city,
            district=payload.district,
            state_province=payload.state_province,
            country_code=payload.country_code,
            affected_people_count=payload.affected_people_count,
            affected_families_count=payload.affected_families_count,
            required_resources=[r.model_dump() for r in payload.required_resources],
            required_skills=list(payload.required_skills or []),
            manpower_required=bool(payload.manpower_required),
            min_manpower_required=payload.min_manpower_required,
            status=NeedStatus.OPEN.value,
            source_type=ctx.source_type_for_creation.value,
            submitted_by_user_id=principal.user_id,
            submitting_organization_id=submitting_org_id,
            disclose_source=payload.disclose_source,
            target_date=payload.target_date,
            timeframe_label=payload.timeframe_label,
            visibility_scope=(
                NeedVisibilityScope.NGO_INTERNAL.value
                if is_reporter
                else NeedVisibilityScope.PUBLIC_POOL.value
            ),
            workflow_status=(
                NeedWorkflowStatus.PENDING_APPROVAL.value
                if is_reporter
                else NeedWorkflowStatus.APPROVED.value
            ),
            distribution_mode=distribution_mode.value,
            target_organization_id=target_org_id,
            verification_status=(
                NeedVerificationStatus.UNVERIFIED.value
                if is_reporter
                else NeedVerificationStatus.VERIFIED.value
            ),
            verified_by_organization_id=None if is_reporter else submitting_org_id,
            verified_by_user_id=None if is_reporter else principal.user_id,
            verified_at=None if is_reporter else now,
            occupancy_status=NeedOccupancyStatus.UNCLAIMED.value,
            geo_latitude=payload.geo_latitude,
            geo_longitude=payload.geo_longitude,
            geo_accuracy_meters=payload.geo_accuracy_meters,
            geo_captured_at=_ensure_utc(payload.geo_captured_at),
            observed_at=_ensure_utc(payload.observed_at),
            ai_provenance=_sanitize_ai_provenance(payload.ai_provenance),
            evidence_attachments=[],
            review_flags=review_flags,
            content_fingerprint=fingerprint,
        )
        self._repo.add_need(need)

        self._record_audit(
            need_id=need.id,
            organization_id=target_org_id or submitting_org_id,
            actor_user_id=principal.user_id,
            actor_role=ctx.source_type_for_creation.value,
            action="need.submitted",
            from_state=None,
            to_state=need.verification_status,
            details={
                "source_type": need.source_type,
                "distribution_mode": need.distribution_mode,
                "target_organization_id": str(target_org_id) if target_org_id else None,
                "ai_assisted": bool(need.ai_provenance),
                "has_gps": need.geo_latitude is not None,
                "review_flag_codes": [f["code"] for f in review_flags],
            },
        )

        loaded = self._repo.get_need_by_id(need.id, load_collaborations=True)
        assert loaded is not None

        org_ids: set[UUID] = set()
        if loaded.submitting_organization_id:
            org_ids.add(loaded.submitting_organization_id)
        if loaded.target_organization_id:
            org_ids.add(loaded.target_organization_id)
        if loaded.verified_by_organization_id:
            org_ids.add(loaded.verified_by_organization_id)
        org_names = self._load_org_names(org_ids)
        resp = self._serialize_need(
            loaded, ctx, org_names, {}, include_review_details=True
        )
        assert isinstance(resp, NeedDetailResponse)
        return resp

    def upload_need_evidence(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedEvidenceUploadRequest,
    ) -> NeedEvidenceAttachmentSummary:
        """Store private evidence for a submitted community need (submitter or Platform Admin only)."""
        ctx = self._authz.resolve(principal)
        if principal.is_restricted:
            raise NeedsAuthorizationError(
                "Restricted accounts cannot upload evidence attachments."
            )
        need = self._repo.get_need_by_id(need_id, load_collaborations=False)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")
        if need.submitted_by_user_id != principal.user_id and not ctx.is_platform_admin:
            raise NeedsAuthorizationError(
                "Only the submitting reporter may attach evidence to this report."
            )
        existing_atts = list(need.evidence_attachments or [])
        if len(existing_atts) >= _MAX_EVIDENCE_PER_NEED:
            raise NeedsValidationError(
                f"A maximum of {_MAX_EVIDENCE_PER_NEED} supporting evidence files can be attached per report."
            )

        mime = payload.mime_type.strip().lower()
        if mime not in _ALLOWED_EVIDENCE_MIME_TYPES:
            raise NeedsValidationError(
                "Unsupported attachment format. Upload JPEG, PNG, WEBP, or PDF files."
            )
        try:
            raw_bytes = base64.b64decode(payload.content_base64, validate=True)
        except Exception as exc:
            raise NeedsValidationError(
                "Attachment content must be valid base64 data."
            ) from exc
        if not raw_bytes or len(raw_bytes) > _MAX_EVIDENCE_BYTES:
            raise NeedsValidationError(
                "Attachment file must be non-empty and at most 10 MB."
            )

        storage = self._get_storage()
        storage_path, checksum, file_size = storage.save_file(
            file_content=raw_bytes,
            filename=payload.file_name,
            application_id=need.id,
            mime_type=mime,
        )
        now = _utcnow()
        attachment_id = str(uuid4())
        record = {
            "id": attachment_id,
            "file_name": payload.file_name,
            "mime_type": mime,
            "file_size_bytes": file_size,
            "attachment_kind": payload.attachment_kind,
            "caption": payload.caption,
            "checksum_sha256": checksum,
            "storage_key": storage_path,
            "uploaded_at": now.isoformat(),
        }
        existing_atts.append(record)
        need.evidence_attachments = existing_atts

        # Advisory reused-evidence flag (never overwrites evidence or auto-rejects)
        if self._repo.has_reused_evidence_checksum(
            checksum_sha256=checksum, exclude_need_id=need.id
        ):
            flags = list(need.review_flags or [])
            if not any(f.get("code") == "reused_evidence" for f in flags):
                flags.append(
                    {
                        "code": "reused_evidence",
                        "severity": "warning",
                        "label": "Matching Evidence File Seen Previously",
                        "detail": (
                            f"Attachment '{payload.file_name}' matches a file checksum previously "
                            "submitted on another report. Please confirm context during verification."
                        ),
                    }
                )
                need.review_flags = flags

        self._session.flush()
        self._record_audit(
            need_id=need.id,
            organization_id=need.target_organization_id,
            actor_user_id=principal.user_id,
            actor_role=self._primary_actor_role(ctx),
            action="need.evidence_uploaded",
            details={
                "attachment_id": attachment_id,
                "file_name": payload.file_name,
                "mime_type": mime,
                "file_size_bytes": len(raw_bytes),
            },
        )
        return NeedEvidenceAttachmentSummary(
            id=attachment_id,
            file_name=payload.file_name,
            mime_type=mime,
            file_size_bytes=len(raw_bytes),
            attachment_kind=payload.attachment_kind,
            caption=payload.caption,
            uploaded_at=now,
        )

    def download_need_evidence(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        attachment_id: str,
    ) -> tuple[bytes, str, str]:
        """Retrieve private evidence bytes strictly for authorized reviewers or the submitter."""
        ctx = self._authz.resolve(principal)
        need = self._repo.get_need_by_id(need_id, load_collaborations=False)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        is_submitter = need.submitted_by_user_id == principal.user_id
        if not (
            is_submitter
            or ctx.is_platform_admin
            or (
                ctx.can_view_needs
                and self._is_ngo_eligible_for_reporter_need(ctx, need)
            )
        ):
            raise NeedsAuthorizationError(
                "You do not have permission to access private evidence for this need."
            )

        target = next(
            (
                item
                for item in (need.evidence_attachments or [])
                if isinstance(item, dict) and str(item.get("id")) == attachment_id
            ),
            None,
        )
        if target is None or not target.get("storage_key"):
            raise NeedNotFoundError("Evidence attachment was not found.")

        storage = self._get_storage()
        content = storage.read_file(str(target["storage_key"]))
        return (
            content,
            str(target.get("mime_type", "application/octet-stream")),
            str(target.get("file_name", "evidence")),
        )

    def list_reporter_submissions(
        self,
        principal: AuthenticatedPrincipal,
        *,
        verification_status: NeedVerificationStatus | None = None,
        distribution_mode: NeedDistributionMode | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> ReporterSubmissionQueueResponse:
        """List Independent Field Reporter submissions routed to the caller's verified active NGO."""
        ctx = self._authz.resolve(principal)
        enforce_can_view_needs(ctx)

        items, total, pending_count, verified_unclaimed_count = (
            self._repo.list_reporter_submissions_for_org(
                organization_id=ctx.organization_id,
                is_platform_admin=ctx.is_platform_admin,
                verification_status=(
                    verification_status.value if verification_status else None
                ),
                distribution_mode=(
                    distribution_mode.value if distribution_mode else None
                ),
                search=search,
                skip=skip,
                limit=limit,
            )
        )

        org_ids: set[UUID] = set()
        branch_ids: set[UUID] = set()
        for n in items:
            for oid in (
                n.submitting_organization_id,
                n.target_organization_id,
                n.verified_by_organization_id,
                n.claimed_by_organization_id,
                n.inquiry_requested_by_organization_id,
            ):
                if oid:
                    org_ids.add(oid)
            for c in n.collaborations or []:
                org_ids.add(c.organization_id)
                if c.branch_id:
                    branch_ids.add(c.branch_id)

        org_names = self._load_org_names(org_ids)
        branch_names = self._load_branch_names(branch_ids)

        serialized = [
            self._serialize_need(
                n,
                ctx,
                org_names,
                branch_names,
                include_review_details=False,
                force_reviewer_provenance=True,
            )
            for n in items
        ]
        return ReporterSubmissionQueueResponse(
            items=serialized,
            total=total,
            pending_verification_count=pending_count,
            verified_unclaimed_count=verified_unclaimed_count,
            skip=skip,
            limit=limit,
            capabilities=self._build_capabilities(ctx),
        )

    def list_my_reporter_needs(
        self,
        principal: AuthenticatedPrincipal,
    ) -> MyReporterNeedsListResponse:
        """Return needs submitted by the authenticated reporter/user with live verification & occupancy status."""
        ctx = self._authz.resolve(principal)
        needs = self._repo.list_needs_submitted_by_user(principal.user_id)
        org_ids: set[UUID] = set()
        branch_ids: set[UUID] = set()
        for n in needs:
            for oid in (
                n.submitting_organization_id,
                n.target_organization_id,
                n.verified_by_organization_id,
                n.inquiry_requested_by_organization_id,
            ):
                if oid:
                    org_ids.add(oid)
            for c in n.collaborations or []:
                org_ids.add(c.organization_id)
                if c.branch_id:
                    branch_ids.add(c.branch_id)
        org_names = self._load_org_names(org_ids)
        branch_names = self._load_branch_names(branch_ids)
        serialized = [
            self._serialize_need(n, ctx, org_names, branch_names) for n in needs
        ]
        return MyReporterNeedsListResponse(items=serialized, total=len(serialized))

    def respond_to_inquiry(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedInquiryResponseInput,
    ) -> NeedDetailResponse:
        """Allow the submitting Independent Field Reporter / Social Worker to answer an officer inquiry."""
        ctx = self._authz.resolve(principal)
        if principal.is_restricted:
            raise NeedsAuthorizationError(
                "Restricted accounts cannot submit inquiry responses."
            )

        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        if need.submitted_by_user_id != principal.user_id:
            raise NeedsAuthorizationError(
                "Only the original reporter may respond to an inquiry on this request."
            )

        if need.verification_status != NeedVerificationStatus.INQUIRY_REQUESTED.value:
            raise NeedNotEligibleError(
                "No clarification inquiry is currently open for this submission."
            )

        now = _utcnow()
        msg = payload.response_message.strip()
        if payload.additional_context and payload.additional_context.strip():
            msg = f"{msg}\n\nAdditional context: {payload.additional_context.strip()}"

        prev_status = need.verification_status
        need.inquiry_response = msg
        need.inquiry_responded_at = now
        need.verification_status = NeedVerificationStatus.UNDER_VERIFICATION.value
        self._session.flush()

        self._record_audit(
            need_id=need.id,
            organization_id=need.inquiry_requested_by_organization_id
            or need.target_organization_id,
            actor_user_id=principal.user_id,
            actor_role=self._primary_actor_role(ctx),
            action="need.inquiry_responded",
            from_state=prev_status,
            to_state=need.verification_status,
            reason=msg,
        )
        return self._reload_and_serialize_detail(
            need.id, ctx, force_reviewer_provenance=True
        )

    def verify_reporter_need(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedVerificationRequest,
    ) -> NeedDetailResponse:
        """Start review, verify legitimacy, or reject an Independent Reporter submission.

        Strictly separates verification from operational acceptance: verifying a need
        confirms legitimacy without automatically claiming operational responsibility.
        """
        ctx = self._authz.resolve(principal)
        if not ctx.is_platform_admin:
            enforce_can_request_collaboration(ctx)
        elif principal.is_restricted:
            raise NeedsAuthorizationError("Restricted accounts cannot verify needs.")

        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        if not self._is_ngo_eligible_for_reporter_need(ctx, need):
            raise NeedsAuthorizationError(
                "Your organization is not authorized to review this field submission."
            )

        current_ver = NeedVerificationStatus(need.verification_status)
        if current_ver in (
            NeedVerificationStatus.VERIFIED,
            NeedVerificationStatus.REJECTED,
        ):
            raise NeedNotEligibleError(
                f"This submission has already been marked '{current_ver.value}'."
            )

        now = _utcnow()
        actor_role = self._primary_actor_role(ctx)
        if payload.decision == "start_review":
            need.verification_status = NeedVerificationStatus.UNDER_VERIFICATION.value
            if payload.notes:
                need.verification_notes = payload.notes
            action = "need.verification_started"
            reason = payload.notes
        elif payload.decision == "verify":
            need.verification_status = NeedVerificationStatus.VERIFIED.value
            need.verified_by_organization_id = ctx.organization_id
            need.verified_by_user_id = principal.user_id
            need.verified_at = now
            need.verification_notes = payload.notes
            need.workflow_status = NeedWorkflowStatus.APPROVED.value
            action = "need.verified"
            reason = payload.notes
        else:
            rejection_reason = (payload.reason or payload.notes or "").strip()
            need.verification_status = NeedVerificationStatus.REJECTED.value
            need.workflow_status = NeedWorkflowStatus.REJECTED.value
            need.visibility_scope = NeedVisibilityScope.NGO_INTERNAL.value
            need.status = NeedStatus.CANCELLED.value
            need.rejection_or_return_reason = rejection_reason
            need.verified_by_organization_id = ctx.organization_id
            need.verified_by_user_id = principal.user_id
            need.verified_at = now
            action = "need.rejected"
            reason = rejection_reason

        self._session.flush()
        self._record_audit(
            need_id=need.id,
            organization_id=ctx.organization_id,
            actor_user_id=principal.user_id,
            actor_role=actor_role,
            action=action,
            from_state=current_ver.value,
            to_state=need.verification_status,
            reason=reason,
        )
        return self._reload_and_serialize_detail(
            need.id, ctx, force_reviewer_provenance=True
        )

    def accept_verified_need(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedAcceptRequest,
    ) -> NeedDetailResponse:
        """Atomically assign exclusive operational responsibility to the first accepting NGO."""
        ctx = self._authz.resolve(principal)
        enforce_can_request_collaboration(ctx)
        assert ctx.organization is not None

        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        if not self._is_ngo_eligible_for_reporter_need(ctx, need):
            raise NeedsAuthorizationError(
                "Your organization is not authorized to accept this need."
            )

        if need.verification_status != NeedVerificationStatus.VERIFIED.value:
            raise NeedNotEligibleError(
                "Only verified needs can be accepted for operational delivery. Verify legitimacy first."
            )

        if need.claimed_by_organization_id is not None:
            if need.claimed_by_organization_id == ctx.organization.id:
                raise NeedAlreadyClaimedError(
                    "Your organization has already accepted operational responsibility for this need."
                )
            raise NeedAlreadyClaimedError(
                "This verified need has already been accepted by another NGO."
            )

        # Validate branch scope if branch-scoped actor or explicit branch_id provided
        resolved_branch_id = payload.branch_id
        if ctx.allowed_branch_ids is not None:
            if resolved_branch_id is None:
                if len(ctx.allowed_branch_ids) == 1:
                    resolved_branch_id = next(iter(ctx.allowed_branch_ids))
                else:
                    raise NeedsValidationError(
                        "Branch-scoped administrators must specify one of their assigned branches."
                    )
            elif resolved_branch_id not in ctx.allowed_branch_ids:
                raise NeedsAuthorizationError(
                    "Branch-scoped administrators may only accept needs for their assigned branch."
                )
        if resolved_branch_id is not None:
            branch = self._session.get(OrganizationBranch, resolved_branch_id)
            if branch is None or branch.organization_id != ctx.organization.id:
                raise NeedsAuthorizationError(
                    "The specified branch does not belong to your authorized organization."
                )

        now = _utcnow()
        prev_occupancy = need.occupancy_status
        won = self._repo.atomic_claim_need(
            need_id=need.id,
            organization_id=ctx.organization.id,
            user_id=principal.user_id,
            claimed_at=now,
        )
        if not won:
            # Another transaction claimed or closed this need concurrently
            self._session.expire(need)
            reloaded = self._repo.get_need_by_id(need_id, load_collaborations=False)
            if reloaded is not None and reloaded.claimed_by_organization_id is not None:
                raise NeedAlreadyClaimedError(
                    "This verified need has already been accepted by another NGO."
                )
            raise NeedNotEligibleError(
                "This need is no longer available for exclusive acceptance."
            )

        # Create or activate an ACCEPTED commitment so it appears in My Active Needs
        existing_collab = self._repo.find_blocking_collaboration(
            need_id=need.id, organization_id=ctx.organization.id
        )
        if existing_collab is None:
            collab = NeedCollaboration(
                need_id=need.id,
                organization_id=ctx.organization.id,
                branch_id=resolved_branch_id,
                requested_by_user_id=principal.user_id,
                status=CollaborationStatus.ACCEPTED.value,
                proposed_contribution=(
                    payload.notes.strip()
                    if payload.notes and payload.notes.strip()
                    else "Accepted exclusive operational responsibility for verified field report."
                ),
                contributed_resources=[],
                progress_percent=0,
                reviewed_by_user_id=principal.user_id,
                reviewed_at=now,
                committed_at=now,
            )
            self._repo.add_collaboration(collab)
        else:
            existing_collab.status = CollaborationStatus.ACCEPTED.value
            existing_collab.committed_at = existing_collab.committed_at or now
            existing_collab.reviewed_by_user_id = principal.user_id
            existing_collab.reviewed_at = now
            if existing_collab.progress_percent is None:
                existing_collab.progress_percent = 0
            self._session.flush()

        self._record_audit(
            need_id=need.id,
            organization_id=ctx.organization.id,
            actor_user_id=principal.user_id,
            actor_role=self._primary_actor_role(ctx),
            action="need.accepted_exclusive",
            from_state=prev_occupancy,
            to_state=NeedOccupancyStatus.CLAIMED.value,
            reason=payload.notes,
            details={
                "branch_id": str(resolved_branch_id) if resolved_branch_id else None
            },
        )
        self._session.expire(need)
        return self._reload_and_serialize_detail(
            need.id, ctx, force_reviewer_provenance=True
        )

    def release_verified_need(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedReleaseRequest,
    ) -> NeedDetailResponse:
        """Decline or release operational responsibility and publish a verified need into the Verified Need Pool."""
        ctx = self._authz.resolve(principal)
        enforce_can_request_collaboration(ctx)
        assert ctx.organization is not None

        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        if need.verification_status != NeedVerificationStatus.VERIFIED.value:
            raise NeedNotEligibleError(
                "Only verified legitimate needs can be released into the Verified Need Pool."
            )

        if need.status in (
            NeedStatus.FULFILLED.value,
            NeedStatus.CLOSED.value,
            NeedStatus.CANCELLED.value,
        ):
            raise NeedNotEligibleError(
                f"Cannot release a need whose status is '{need.status}'."
            )

        # Authorization: if currently claimed, ONLY the owning NGO can release it!
        if need.claimed_by_organization_id is not None:
            if need.claimed_by_organization_id != ctx.organization.id:
                raise NeedsAuthorizationError(
                    "Only the NGO currently holding operational responsibility may release this need."
                )
        elif not self._is_ngo_eligible_for_reporter_need(ctx, need):
            raise NeedsAuthorizationError(
                "Your organization is not authorized to release this need."
            )

        now = _utcnow()
        prev_occupancy = need.occupancy_status
        was_claimed = need.claimed_by_organization_id == ctx.organization.id

        # Withdraw active collaboration commitment for the releasing NGO if present
        if was_claimed:
            for c in need.collaborations or []:
                if c.organization_id == ctx.organization.id and c.status in (
                    CollaborationStatus.REQUESTED.value,
                    CollaborationStatus.ACCEPTED.value,
                    CollaborationStatus.IN_PROGRESS.value,
                ):
                    c.status = CollaborationStatus.WITHDRAWN.value
                    c.decision_reason = payload.reason.strip()

        need.claimed_by_organization_id = None
        need.claimed_by_user_id = None
        need.claimed_at = None
        need.occupancy_status = NeedOccupancyStatus.RELEASED_TO_POOL.value
        need.visibility_scope = NeedVisibilityScope.PUBLIC_POOL.value
        need.workflow_status = NeedWorkflowStatus.APPROVED.value
        need.status = NeedStatus.OPEN.value
        need.released_to_pool_at = now
        need.release_reason = payload.reason.strip()
        self._session.flush()

        self._record_audit(
            need_id=need.id,
            organization_id=ctx.organization.id,
            actor_user_id=principal.user_id,
            actor_role=self._primary_actor_role(ctx),
            action=(
                "need.released_to_pool"
                if was_claimed
                else "need.declined_and_released_to_pool"
            ),
            from_state=prev_occupancy,
            to_state=NeedOccupancyStatus.RELEASED_TO_POOL.value,
            reason=payload.reason.strip(),
            details={"published_to_verified_pool": True},
        )
        return self._reload_and_serialize_detail(
            need.id, ctx, force_reviewer_provenance=True
        )

    def list_need_audit_logs(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
    ) -> NeedAuditLogListResponse:
        """Return chronological read-only audit history for authorized reviewers."""
        ctx = self._authz.resolve(principal)
        need = self._repo.get_need_by_id(need_id, load_collaborations=False)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        is_submitter = need.submitted_by_user_id == principal.user_id
        if not (
            ctx.is_platform_admin
            or is_submitter
            or (
                ctx.can_view_needs
                and self._is_ngo_eligible_for_reporter_need(ctx, need)
            )
            or (
                ctx.organization_id is not None
                and need.submitting_organization_id == ctx.organization_id
            )
        ):
            raise NeedsAuthorizationError(
                "You do not have permission to view audit history for this need."
            )

        logs = self._repo.list_audit_logs_for_need(need_id)
        org_ids = {entry.organization_id for entry in logs if entry.organization_id}
        org_names = self._load_org_names(org_ids)
        items = [
            NeedAuditLogEntryResponse(
                id=entry.id,
                need_id=entry.need_id,
                organization_id=entry.organization_id,
                organization_name=(
                    org_names.get(entry.organization_id)
                    if entry.organization_id
                    else None
                ),
                actor_user_id=entry.actor_user_id,
                actor_role=entry.actor_role,
                action=entry.action,
                from_state=entry.from_state,
                to_state=entry.to_state,
                reason=entry.reason,
                details=entry.details or {},
                created_at=_ensure_utc(entry.created_at) or _utcnow(),
            )
            for entry in logs
        ]
        return NeedAuditLogListResponse(items=items, total=len(items))

    def _reload_and_serialize_detail(
        self,
        need_id: UUID,
        ctx: NeedsActorContext,
        *,
        force_reviewer_provenance: bool = False,
    ) -> NeedDetailResponse:
        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
        assert need is not None
        org_ids: set[UUID] = set()
        branch_ids: set[UUID] = set()
        for oid in (
            need.submitting_organization_id,
            need.target_organization_id,
            need.verified_by_organization_id,
            need.claimed_by_organization_id,
            need.inquiry_requested_by_organization_id,
        ):
            if oid:
                org_ids.add(oid)
        for c in need.collaborations or []:
            org_ids.add(c.organization_id)
            if c.branch_id:
                branch_ids.add(c.branch_id)
        org_names = self._load_org_names(org_ids)
        branch_names = self._load_branch_names(branch_ids)
        resp = self._serialize_need(
            need,
            ctx,
            org_names,
            branch_names,
            include_review_details=True,
            force_reviewer_provenance=force_reviewer_provenance,
        )
        assert isinstance(resp, NeedDetailResponse)
        return resp

    def list_need_pool(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        category: NeedCategory | None = None,
        urgency: NeedUrgency | None = None,
        status: NeedStatus | None = None,
        city: str | None = None,
        available_only: bool = False,
        skip: int = 0,
        limit: int = 50,
    ) -> NeedPoolListResponse:
        """List strictly verified eligible needs in the Verified Need Pool."""
        ctx = self._authz.resolve(principal)
        enforce_can_view_needs(ctx)

        if status is not None and not status.is_pool_eligible:
            return NeedPoolListResponse(
                items=[],
                total=0,
                skip=skip,
                limit=limit,
                capabilities=self._build_capabilities(ctx),
            )

        needs, total = self._repo.list_pool_needs(
            search=search,
            category=category.value if category else None,
            urgency=urgency.value if urgency else None,
            status=status.value if status else None,
            city=city,
            available_only=available_only,
            skip=skip,
            limit=limit,
        )

        org_ids: set[UUID] = set()
        branch_ids: set[UUID] = set()
        for n in needs:
            for oid in (
                n.submitting_organization_id,
                n.verified_by_organization_id,
                n.claimed_by_organization_id,
            ):
                if oid:
                    org_ids.add(oid)
            for c in n.collaborations or []:
                org_ids.add(c.organization_id)
                if c.branch_id:
                    branch_ids.add(c.branch_id)

        org_names = self._load_org_names(org_ids)
        branch_names = self._load_branch_names(branch_ids)

        serialized = [
            self._serialize_need(
                n, ctx, org_names, branch_names, include_review_details=False
            )
            for n in needs
        ]
        return NeedPoolListResponse(
            items=serialized,
            total=total,
            skip=skip,
            limit=limit,
            capabilities=self._build_capabilities(ctx),
        )

    def get_need_detail(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
    ) -> NeedDetailResponse:
        """Return privacy-safe details for a specific community need."""
        ctx = self._authz.resolve(principal)
        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        caller_is_submitter = need.submitted_by_user_id == principal.user_id
        if not caller_is_submitter:
            enforce_can_view_needs(ctx)

        is_public_verified = (
            need.visibility_scope == NeedVisibilityScope.PUBLIC_POOL.value
            and need.workflow_status == NeedWorkflowStatus.APPROVED.value
            and need.verification_status == NeedVerificationStatus.VERIFIED.value
        )
        is_reporter_need = need.source_type in {s.value for s in _REPORTER_SOURCES}

        if (
            not is_public_verified
            and not ctx.is_platform_admin
            and not caller_is_submitter
        ):
            if is_reporter_need:
                if not self._is_ngo_eligible_for_reporter_need(ctx, need):
                    raise NeedsAuthorizationError(
                        "You do not have permission to view this field submission."
                    )
            else:
                if (
                    ctx.organization_id is None
                    or need.submitting_organization_id != ctx.organization_id
                ):
                    raise NeedsAuthorizationError(
                        "You do not have permission to view this internal organization need."
                    )
                if (
                    ctx.allowed_branch_ids is not None
                    and need.branch_id is not None
                    and need.branch_id not in ctx.allowed_branch_ids
                ):
                    raise NeedsAuthorizationError(
                        "You do not have permission to view a need assigned to another branch."
                    )

        org_ids: set[UUID] = set()
        branch_ids: set[UUID] = set()
        for oid in (
            need.submitting_organization_id,
            need.target_organization_id,
            need.verified_by_organization_id,
            need.claimed_by_organization_id,
            need.inquiry_requested_by_organization_id,
        ):
            if oid:
                org_ids.add(oid)
        for c in need.collaborations or []:
            org_ids.add(c.organization_id)
            if c.branch_id:
                branch_ids.add(c.branch_id)

        org_names = self._load_org_names(org_ids)
        branch_names = self._load_branch_names(branch_ids)

        resp = self._serialize_need(
            need,
            ctx,
            org_names,
            branch_names,
            include_review_details=True,
            force_reviewer_provenance=(
                is_reporter_need
                and not is_public_verified
                and (ctx.can_view_needs or ctx.is_platform_admin)
            ),
        )
        assert isinstance(resp, NeedDetailResponse)
        return resp

    def request_collaboration(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: CollaborationRequestCreate,
    ) -> NeedCollaborationResponse:
        """Submit a non-exclusive collaboration request for the caller's verified NGO."""
        ctx = self._authz.resolve(principal)
        enforce_can_request_collaboration(ctx)
        assert ctx.organization is not None

        need = self._repo.get_need_by_id(
            need_id, load_collaborations=True, for_update=True
        )
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        if (
            need.visibility_scope != NeedVisibilityScope.PUBLIC_POOL.value
            or need.workflow_status != NeedWorkflowStatus.APPROVED.value
            or need.verification_status != NeedVerificationStatus.VERIFIED.value
        ):
            raise NeedNotEligibleError(
                "Collaboration requests may only be submitted for verified public Need Pool items."
            )

        if (
            need.claimed_by_organization_id is not None
            and need.claimed_by_organization_id != ctx.organization.id
        ):
            raise NeedAlreadyClaimedError(
                "This verified need has already been accepted by another NGO."
            )

        if not NeedStatus(need.status).is_pool_eligible:
            raise NeedNotEligibleError(
                f"Community need is currently '{need.status}' and is no longer accepting collaboration requests."
            )

        existing = self._repo.find_blocking_collaboration(
            need_id=need.id,
            organization_id=ctx.organization.id,
        )
        if existing is not None:
            raise DuplicateCollaborationRequestError(
                f"Your organization already has an active collaboration record (status: '{existing.status}') for this need."
            )

        resolved_branch_id = payload.branch_id
        if ctx.allowed_branch_ids is not None:
            if resolved_branch_id is None:
                if len(ctx.allowed_branch_ids) == 1:
                    resolved_branch_id = next(iter(ctx.allowed_branch_ids))
                else:
                    raise NeedsValidationError(
                        "Branch-scoped administrators must specify one of their assigned branches."
                    )
            elif resolved_branch_id not in ctx.allowed_branch_ids:
                raise NeedsAuthorizationError(
                    "Branch-scoped administrators may only request collaboration for their assigned branch."
                )

        if resolved_branch_id is not None:
            branch = self._session.get(OrganizationBranch, resolved_branch_id)
            if branch is None or branch.organization_id != ctx.organization.id:
                raise NeedsAuthorizationError(
                    "The specified branch does not belong to your authorized organization."
                )

        normalized_resources = self._normalize_resource_items(
            payload.contributed_resources
        )
        self._assert_no_resource_overallocation(need, normalized_resources)

        collab = NeedCollaboration(
            need_id=need.id,
            organization_id=ctx.organization.id,
            branch_id=resolved_branch_id,
            requested_by_user_id=principal.user_id,
            status=CollaborationStatus.REQUESTED.value,
            proposed_contribution=payload.proposed_contribution,
            contributed_resources=normalized_resources,
            progress_percent=None,
            progress_notes=None,
        )

        try:
            self._repo.add_collaboration(collab)
        except IntegrityError as exc:
            raise DuplicateCollaborationRequestError(
                "Your organization already has an active collaboration request for this need."
            ) from exc

        self._record_audit(
            need_id=need.id,
            organization_id=ctx.organization.id,
            actor_user_id=principal.user_id,
            actor_role=self._primary_actor_role(ctx),
            action="collaboration.requested",
            from_state=None,
            to_state=CollaborationStatus.REQUESTED.value,
            details={
                "collaboration_id": str(collab.id),
                "branch_id": str(resolved_branch_id) if resolved_branch_id else None,
                "resources_count": len(normalized_resources),
            },
        )

        org_names = self._load_org_names({collab.organization_id})
        branch_names = (
            self._load_branch_names({collab.branch_id}) if collab.branch_id else {}
        )
        return self._serialize_collaboration(collab, org_names, branch_names)

    def review_collaboration_request(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        collaboration_id: UUID,
        payload: CollaborationReviewRequest,
    ) -> NeedCollaborationResponse:
        """Approve or decline a pending collaboration request (Platform Admin or submitting NGO)."""
        ctx = self._authz.resolve(principal)

        need = self._repo.get_need_by_id(
            need_id, load_collaborations=True, for_update=True
        )
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        collab = self._repo.get_collaboration_by_id(collaboration_id)
        if collab is None or collab.need_id != need.id:
            raise CollaborationNotFoundError(
                f"Collaboration '{collaboration_id}' was not found for need '{need_id}'."
            )

        enforce_can_review_collaboration(
            ctx,
            need_submitting_org_id=need.submitting_organization_id,
            collaboration_org_id=collab.organization_id,
        )

        if collab.status != CollaborationStatus.REQUESTED.value:
            raise InvalidCollaborationTransitionError(
                f"Only 'requested' collaborations can be reviewed (current status: '{collab.status}')."
            )

        now = _utcnow()
        if payload.decision == "approve":
            if not NeedStatus(need.status).is_pool_eligible:
                raise NeedNotEligibleError(
                    f"Cannot approve collaboration because need is '{need.status}'."
                )
            self._assert_no_resource_overallocation(
                need,
                list(collab.contributed_resources or []),
                exclude_collaboration_id=collab.id,
            )
            collab.status = CollaborationStatus.ACCEPTED.value
            collab.committed_at = now
            collab.progress_percent = 0
            collab.reviewed_by_user_id = principal.user_id
            collab.reviewed_at = now
            collab.decision_reason = payload.decision_reason
            self._recalculate_need_status(need)
            self._record_audit(
                need_id=need.id,
                organization_id=collab.organization_id,
                actor_user_id=principal.user_id,
                actor_role=self._primary_actor_role(ctx),
                action="collaboration.approved",
                from_state=CollaborationStatus.REQUESTED.value,
                to_state=CollaborationStatus.ACCEPTED.value,
                reason=payload.decision_reason,
                details={"collaboration_id": str(collab.id)},
            )
        else:
            if not payload.decision_reason or len(payload.decision_reason.strip()) < 3:
                raise NeedsValidationError(
                    "A brief reason (at least 3 characters) is required when declining a collaboration request."
                )
            collab.status = CollaborationStatus.DECLINED.value
            collab.reviewed_by_user_id = principal.user_id
            collab.reviewed_at = now
            collab.decision_reason = payload.decision_reason.strip()
            self._record_audit(
                need_id=need.id,
                organization_id=collab.organization_id,
                actor_user_id=principal.user_id,
                actor_role=self._primary_actor_role(ctx),
                action="collaboration.declined",
                from_state=CollaborationStatus.REQUESTED.value,
                to_state=CollaborationStatus.DECLINED.value,
                reason=collab.decision_reason,
                details={"collaboration_id": str(collab.id)},
            )

        self._session.flush()
        org_names = self._load_org_names({collab.organization_id})
        branch_names = (
            self._load_branch_names({collab.branch_id}) if collab.branch_id else {}
        )
        return self._serialize_collaboration(collab, org_names, branch_names)

    def update_own_collaboration(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        collaboration_id: UUID,
        payload: CollaborationUpdateRequest,
    ) -> NeedCollaborationResponse:
        """Update, modify, or cancel the calling NGO's own collaboration."""
        ctx = self._authz.resolve(principal)

        need = self._repo.get_need_by_id(
            need_id, load_collaborations=True, for_update=True
        )
        collab = self._repo.get_collaboration_by_id(collaboration_id)
        if need is None or collab is None or collab.need_id != need_id:
            raise CollaborationNotFoundError(
                f"Collaboration '{collaboration_id}' was not found for need '{need_id}'."
            )

        enforce_can_update_collaboration(
            ctx,
            collaboration_org_id=collab.organization_id,
            collaboration_branch_id=collab.branch_id,
        )

        current_status = CollaborationStatus(collab.status)
        target_status = payload.status or current_status
        is_modifying_details = (
            payload.proposed_contribution is not None
            or payload.contributed_resources is not None
        )

        if target_status != current_status:
            allowed = self._allowed_next_statuses_for_owner(
                current_status, can_update=True
            )
            if target_status not in allowed:
                raise InvalidCollaborationTransitionError(
                    f"Cannot transition collaboration from '{current_status.value}' to '{target_status.value}'."
                )
            if target_status == CollaborationStatus.CANCELLED:
                reason_text = (payload.reason or payload.progress_notes or "").strip()
                if len(reason_text) < 5:
                    raise NeedsValidationError(
                        "A cancellation reason of at least 5 characters is required."
                    )
                if is_modifying_details:
                    raise NeedsValidationError(
                        "Cannot modify contribution details while cancelling a collaboration."
                    )
                now = _utcnow()
                collab.status = CollaborationStatus.CANCELLED.value
                collab.cancelled_at = now
                collab.cancelled_by_user_id = principal.user_id
                collab.cancellation_reason = reason_text
                if need.claimed_by_organization_id == collab.organization_id:
                    need.claimed_by_organization_id = None
                    need.claimed_by_user_id = None
                    need.claimed_at = None
                    need.occupancy_status = NeedOccupancyStatus.RELEASED_TO_POOL.value
                    need.released_to_pool_at = now
                    need.release_reason = reason_text
                self._recalculate_need_status(need)
                self._record_audit(
                    need_id=need.id,
                    organization_id=collab.organization_id,
                    actor_user_id=principal.user_id,
                    actor_role=self._primary_actor_role(ctx),
                    action="collaboration.cancelled",
                    from_state=current_status.value,
                    to_state=CollaborationStatus.CANCELLED.value,
                    reason=reason_text,
                    details={"collaboration_id": str(collab.id)},
                )
                self._session.flush()
                org_names = self._load_org_names({collab.organization_id})
                branch_names = (
                    self._load_branch_names({collab.branch_id})
                    if collab.branch_id
                    else {}
                )
                return self._serialize_collaboration(collab, org_names, branch_names)

            if target_status == CollaborationStatus.WITHDRAWN and is_modifying_details:
                raise NeedsValidationError(
                    "Cannot modify contribution details while withdrawing a request."
                )

            collab.status = target_status.value

            if target_status == CollaborationStatus.WITHDRAWN:
                self._record_audit(
                    need_id=need.id,
                    organization_id=collab.organization_id,
                    actor_user_id=principal.user_id,
                    actor_role=self._primary_actor_role(ctx),
                    action="collaboration.withdrawn",
                    from_state=current_status.value,
                    to_state=CollaborationStatus.WITHDRAWN.value,
                    reason=payload.reason,
                    details={"collaboration_id": str(collab.id)},
                )
            elif target_status == CollaborationStatus.IN_PROGRESS:
                if collab.progress_percent is None:
                    collab.progress_percent = 10
                if need.claimed_by_organization_id == collab.organization_id:
                    need.occupancy_status = NeedOccupancyStatus.IN_PROGRESS.value
                self._record_audit(
                    need_id=need.id,
                    organization_id=collab.organization_id,
                    actor_user_id=principal.user_id,
                    actor_role=self._primary_actor_role(ctx),
                    action="collaboration.started",
                    from_state=current_status.value,
                    to_state=CollaborationStatus.IN_PROGRESS.value,
                    reason=payload.progress_notes,
                    details={"collaboration_id": str(collab.id)},
                )
            elif target_status == CollaborationStatus.COMPLETED:
                collab.completed_at = _utcnow()
                collab.progress_percent = 100
                if need.claimed_by_organization_id == collab.organization_id:
                    need.occupancy_status = NeedOccupancyStatus.COMPLETED.value
                self._record_audit(
                    need_id=need.id,
                    organization_id=collab.organization_id,
                    actor_user_id=principal.user_id,
                    actor_role=self._primary_actor_role(ctx),
                    action="collaboration.completed",
                    from_state=current_status.value,
                    to_state=CollaborationStatus.COMPLETED.value,
                    reason=payload.progress_notes,
                    details={"collaboration_id": str(collab.id)},
                )
        elif is_modifying_details:
            if current_status not in (
                CollaborationStatus.REQUESTED,
                CollaborationStatus.ACCEPTED,
                CollaborationStatus.IN_PROGRESS,
            ):
                raise InvalidCollaborationTransitionError(
                    f"Contribution details cannot be modified in status '{current_status.value}'."
                )
        elif current_status not in (
            CollaborationStatus.ACCEPTED,
            CollaborationStatus.IN_PROGRESS,
        ):
            raise InvalidCollaborationTransitionError(
                f"Progress updates are only permitted on accepted or in-progress commitments (current status: '{current_status.value}')."
            )

        if is_modifying_details:
            prev_desc = collab.proposed_contribution
            prev_res = list(collab.contributed_resources or [])
            if payload.contributed_resources is not None:
                normalized_res = self._normalize_resource_items(
                    payload.contributed_resources
                )
                self._assert_no_resource_overallocation(
                    need,
                    normalized_res,
                    exclude_collaboration_id=collab.id,
                )
                collab.contributed_resources = normalized_res
            if payload.proposed_contribution is not None:
                collab.proposed_contribution = payload.proposed_contribution
            self._record_audit(
                need_id=need.id,
                organization_id=collab.organization_id,
                actor_user_id=principal.user_id,
                actor_role=self._primary_actor_role(ctx),
                action="collaboration.modified",
                from_state=current_status.value,
                to_state=collab.status,
                reason=payload.reason,
                details={
                    "collaboration_id": str(collab.id),
                    "previous_resources_count": len(prev_res),
                    "updated_resources_count": len(collab.contributed_resources or []),
                    "description_changed": prev_desc != collab.proposed_contribution,
                },
            )

        if payload.progress_percent is not None:
            if CollaborationStatus(collab.status) not in (
                CollaborationStatus.ACCEPTED,
                CollaborationStatus.IN_PROGRESS,
                CollaborationStatus.COMPLETED,
            ):
                raise InvalidCollaborationTransitionError(
                    "Progress percentage can only be updated on accepted or active commitments."
                )
            if collab.status == CollaborationStatus.COMPLETED.value:
                collab.progress_percent = 100
            else:
                collab.progress_percent = payload.progress_percent
            if (
                collab.status == CollaborationStatus.ACCEPTED.value
                and payload.progress_percent > 0
                and payload.status is None
            ):
                collab.status = CollaborationStatus.IN_PROGRESS.value
                if need.claimed_by_organization_id == collab.organization_id:
                    need.occupancy_status = NeedOccupancyStatus.IN_PROGRESS.value
                self._record_audit(
                    need_id=need.id,
                    organization_id=collab.organization_id,
                    actor_user_id=principal.user_id,
                    actor_role=self._primary_actor_role(ctx),
                    action="collaboration.started",
                    from_state=CollaborationStatus.ACCEPTED.value,
                    to_state=CollaborationStatus.IN_PROGRESS.value,
                    reason=payload.progress_notes,
                    details={"collaboration_id": str(collab.id)},
                )

        if payload.progress_notes is not None:
            collab.progress_notes = payload.progress_notes

        prev_need_status = need.status
        self._recalculate_need_status(need)
        if (
            prev_need_status != need.status
            and need.status == NeedStatus.FULFILLED.value
        ):
            self._record_audit(
                need_id=need.id,
                organization_id=collab.organization_id,
                actor_user_id=principal.user_id,
                actor_role=self._primary_actor_role(ctx),
                action="need.completed",
                from_state=prev_need_status,
                to_state=NeedStatus.FULFILLED.value,
                reason=payload.progress_notes,
                details={"collaboration_id": str(collab.id)},
            )

        self._session.flush()
        org_names = self._load_org_names({collab.organization_id})
        branch_names = (
            self._load_branch_names({collab.branch_id}) if collab.branch_id else {}
        )
        return self._serialize_collaboration(collab, org_names, branch_names)

    def list_my_active_needs(
        self,
        principal: AuthenticatedPrincipal,
        *,
        status_filter: CollaborationStatus | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> ActiveNeedsListResponse:
        """Return only accepted, in-progress, or completed commitments for the caller's NGO."""
        ctx = self._authz.resolve(principal)
        enforce_can_view_needs(ctx)

        if ctx.organization is None:
            return ActiveNeedsListResponse(
                items=[],
                total=0,
                skip=skip,
                limit=limit,
                counts_by_status={
                    CollaborationStatus.ACCEPTED.value: 0,
                    CollaborationStatus.IN_PROGRESS.value: 0,
                    CollaborationStatus.COMPLETED.value: 0,
                },
                capabilities=self._build_capabilities(ctx),
            )

        if (
            status_filter is not None
            and status_filter not in ACTIVE_COMMITMENT_STATUSES
        ):
            raise NeedsValidationError(
                "My Active Needs only supports commitment statuses: accepted, in_progress, completed."
            )

        collabs, total, counts_by_status = (
            self._repo.list_active_collaborations_for_org(
                organization_id=ctx.organization.id,
                allowed_branch_ids=ctx.allowed_branch_ids,
                status_filter=status_filter.value if status_filter else None,
                search=search,
                skip=skip,
                limit=limit,
            )
        )

        org_ids: set[UUID] = {ctx.organization.id}
        branch_ids: set[UUID] = set()
        for collab in collabs:
            need = collab.need
            for oid in (
                need.submitting_organization_id,
                need.verified_by_organization_id,
                need.claimed_by_organization_id,
            ):
                if oid:
                    org_ids.add(oid)
            for sibling in need.collaborations or []:
                org_ids.add(sibling.organization_id)
                if sibling.branch_id:
                    branch_ids.add(sibling.branch_id)

        org_names = self._load_org_names(org_ids)
        branch_names = self._load_branch_names(branch_ids)

        items: list[ActiveNeedItemResponse] = []
        for collab in collabs:
            need_resp = self._serialize_need(
                collab.need,
                ctx,
                org_names,
                branch_names,
                include_review_details=False,
            )
            collab_resp = self._serialize_collaboration(collab, org_names, branch_names)
            can_update = self._can_mutate_this_collaboration(ctx, collab)
            items.append(
                ActiveNeedItemResponse(
                    need=need_resp,
                    collaboration=collab_resp,
                    is_shared_need=need_resp.active_collaborators_count > 1,
                    can_update_collaboration=can_update,
                    allowed_next_statuses=self._allowed_next_statuses_for_owner(
                        collab_resp.status,
                        can_update=can_update,
                    ),
                )
            )

        return ActiveNeedsListResponse(
            items=items,
            total=total,
            skip=skip,
            limit=limit,
            counts_by_status=counts_by_status,
            capabilities=self._build_capabilities(ctx),
        )
