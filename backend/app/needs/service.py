"""Application service for Community Needs, Need Pool, and Multi-NGO Collaboration."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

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
    NeedSourceType,
    NeedStatus,
    NeedUrgency,
    NeedVisibilityScope,
    NeedWorkflowStatus,
)
from app.needs.exceptions import (
    CollaborationNotFoundError,
    DuplicateCollaborationRequestError,
    InvalidCollaborationTransitionError,
    NeedNotEligibleError,
    NeedNotFoundError,
    NeedsAuthorizationError,
    NeedsValidationError,
)
from app.needs.models import CommunityNeed, NeedCollaboration
from app.needs.repository import NeedsRepository
from app.needs.schemas import (
    ActiveNeedItemResponse,
    ActiveNeedsListResponse,
    CollaborationRequestCreate,
    CollaborationReviewRequest,
    CollaborationUpdateRequest,
    NeedCollaborationResponse,
    NeedCollaboratorPublicSummary,
    NeedCreateRequest,
    NeedDetailResponse,
    NeedPoolItemResponse,
    NeedPoolListResponse,
    NeedsCapabilitiesResponse,
    ResourceRequirementSchema,
)
from app.organizations.models import Organization, OrganizationBranch

_SOURCE_TYPE_DISPLAY_LABELS: dict[str, str] = {
    NeedSourceType.NGO.value: "Partner NGO",
    NeedSourceType.VOLUNTEER.value: "Verified Volunteer",
    NeedSourceType.INDEPENDENT_SOCIAL_WORKER.value: "Independent Social Worker",
    NeedSourceType.FIELD_REPORTER.value: "Field Reporter",
    NeedSourceType.PLATFORM_ADMIN.value: "UniteCare Coordination",
}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class NeedsService:
    """Orchestrates privacy-safe Need Pool discovery and multi-NGO collaboration."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = NeedsRepository(session)
        self._authz = NeedsAuthorizationResolver(session)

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
            created_at=_ensure_utc(collab.created_at) or _utcnow(),
            updated_at=_ensure_utc(collab.updated_at) or _utcnow(),
        )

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
        # Prefer active/pending collaboration first, then newest updated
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

    def _serialize_need(
        self,
        need: CommunityNeed,
        ctx: NeedsActorContext,
        org_names: dict[UUID, str],
        branch_names: dict[UUID, str],
        *,
        include_review_details: bool = False,
    ) -> NeedPoolItemResponse | NeedDetailResponse:
        # Source disclosure control: only expose source details when explicitly permitted
        # (or to Platform Admin / the submitting organization itself)
        caller_is_submitting_org = bool(
            need.submitting_organization_id is not None
            and ctx.organization_id == need.submitting_organization_id
        )
        caller_is_submitter = need.submitted_by_user_id == ctx.principal.user_id
        allow_source_disclosure = bool(
            need.disclose_source
            or ctx.is_platform_admin
            or caller_is_submitting_org
            or caller_is_submitter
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

        # Only expose accepted/active/completed participating NGOs (never other NGOs' pending/declined requests)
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
        is_public_pool_approved = (
            need.visibility_scope == NeedVisibilityScope.PUBLIC_POOL.value
            and need.workflow_status == NeedWorkflowStatus.APPROVED.value
        )
        can_request_this_need = bool(
            ctx.can_request_collaboration
            and is_public_pool_approved
            and need_status.is_pool_eligible
            and not has_blocking_collab
        )

        base_kwargs = {
            "id": need.id,
            "title": need.title,
            "description": need.description,
            "category": NeedCategory(need.category),
            "urgency": NeedUrgency(need.urgency),
            "locality": need.locality,
            "city": need.city,
            "district": need.district,
            "state_province": need.state_province,
            "country_code": need.country_code,
            "required_resources": [
                ResourceRequirementSchema(**item)
                for item in (need.required_resources or [])
            ],
            "status": need_status,
            "source_disclosed": allow_source_disclosure,
            "source_type": source_type,
            "source_label": source_label,
            "submitting_organization_name": submitting_org_name,
            "target_date": need.target_date,
            "timeframe_label": need.timeframe_label,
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
                # Enforce anti-self-approval visibility: non-platform-admin submitting NGO
                # sees requests from collaborating NGOs (excluding its own)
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
            return [CollaborationStatus.IN_PROGRESS, CollaborationStatus.COMPLETED]
        if current_status == CollaborationStatus.IN_PROGRESS:
            return [CollaborationStatus.COMPLETED]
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

    def create_need(
        self,
        principal: AuthenticatedPrincipal,
        payload: NeedCreateRequest,
    ) -> NeedDetailResponse:
        """Create a privacy-safe community need from an authorized UniteCare source."""
        ctx = self._authz.resolve(principal)
        enforce_can_create_need(ctx)
        assert ctx.source_type_for_creation is not None

        submitting_org_id = (
            ctx.organization_id
            if ctx.source_type_for_creation == NeedSourceType.NGO
            else None
        )

        need = CommunityNeed(
            title=payload.title,
            description=payload.description,
            category=payload.category.value,
            urgency=payload.urgency.value,
            locality=payload.locality,
            city=payload.city,
            district=payload.district,
            state_province=payload.state_province,
            country_code=payload.country_code,
            required_resources=[r.model_dump() for r in payload.required_resources],
            status=NeedStatus.OPEN.value,
            source_type=ctx.source_type_for_creation.value,
            submitted_by_user_id=principal.user_id,
            submitting_organization_id=submitting_org_id,
            disclose_source=payload.disclose_source,
            target_date=payload.target_date,
            timeframe_label=payload.timeframe_label,
        )
        self._repo.add_need(need)
        loaded = self._repo.get_need_by_id(need.id, load_collaborations=True)
        assert loaded is not None

        org_ids = (
            {loaded.submitting_organization_id}
            if loaded.submitting_organization_id
            else set()
        )
        org_names = self._load_org_names(org_ids)
        resp = self._serialize_need(
            loaded, ctx, org_names, {}, include_review_details=True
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
        skip: int = 0,
        limit: int = 50,
    ) -> NeedPoolListResponse:
        """List eligible needs in the Need Pool for an authorized NGO or Platform Admin."""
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
            skip=skip,
            limit=limit,
        )

        org_ids: set[UUID] = set()
        branch_ids: set[UUID] = set()
        for n in needs:
            if n.submitting_organization_id:
                org_ids.add(n.submitting_organization_id)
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
        enforce_can_view_needs(ctx)

        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        # Enforce strict isolation for NGO-internal or unapproved needs
        if (
            need.visibility_scope != NeedVisibilityScope.PUBLIC_POOL.value
            or need.workflow_status != NeedWorkflowStatus.APPROVED.value
        ) and not ctx.is_platform_admin:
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
        if need.submitting_organization_id:
            org_ids.add(need.submitting_organization_id)
        for c in need.collaborations or []:
            org_ids.add(c.organization_id)
            if c.branch_id:
                branch_ids.add(c.branch_id)

        org_names = self._load_org_names(org_ids)
        branch_names = self._load_branch_names(branch_ids)

        resp = self._serialize_need(
            need, ctx, org_names, branch_names, include_review_details=True
        )
        assert isinstance(resp, NeedDetailResponse)
        return resp

    def request_collaboration(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: CollaborationRequestCreate,
    ) -> NeedCollaborationResponse:
        """Submit a non-exclusive collaboration request for the caller's verified NGO.

        Never auto-approves or auto-commits; always initializes status as 'requested'.
        Prevents duplicate pending/active requests for the same organization and need.
        """
        ctx = self._authz.resolve(principal)
        enforce_can_request_collaboration(ctx)
        assert ctx.organization is not None

        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
        if need is None:
            raise NeedNotFoundError(f"Community need '{need_id}' was not found.")

        if (
            need.visibility_scope != NeedVisibilityScope.PUBLIC_POOL.value
            or need.workflow_status != NeedWorkflowStatus.APPROVED.value
        ):
            raise NeedNotEligibleError(
                "Collaboration requests may only be submitted for approved public Need Pool items."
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

        # Validate branch scoping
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

        collab = NeedCollaboration(
            need_id=need.id,
            organization_id=ctx.organization.id,
            branch_id=resolved_branch_id,
            requested_by_user_id=principal.user_id,
            status=CollaborationStatus.REQUESTED.value,
            proposed_contribution=payload.proposed_contribution,
            contributed_resources=[
                r.model_dump() for r in payload.contributed_resources
            ],
            progress_percent=None,
            progress_notes=None,
        )

        try:
            self._repo.add_collaboration(collab)
        except IntegrityError as exc:
            raise DuplicateCollaborationRequestError(
                "Your organization already has an active collaboration request for this need."
            ) from exc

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

        need = self._repo.get_need_by_id(need_id, load_collaborations=True)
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
            collab.status = CollaborationStatus.ACCEPTED.value
            collab.committed_at = now
            collab.progress_percent = 0
            collab.reviewed_by_user_id = principal.user_id
            collab.reviewed_at = now
            collab.decision_reason = payload.decision_reason
            if need.status == NeedStatus.OPEN.value:
                need.status = NeedStatus.PARTIALLY_COMMITTED.value
        else:
            if not payload.decision_reason or len(payload.decision_reason.strip()) < 3:
                raise NeedsValidationError(
                    "A brief reason (at least 3 characters) is required when declining a collaboration request."
                )
            collab.status = CollaborationStatus.DECLINED.value
            collab.reviewed_by_user_id = principal.user_id
            collab.reviewed_at = now
            collab.decision_reason = payload.decision_reason.strip()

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
        """Update the calling NGO's own collaboration status, progress, or withdraw a pending request."""
        ctx = self._authz.resolve(principal)

        collab = self._repo.get_collaboration_by_id(collaboration_id)
        if collab is None or collab.need_id != need_id:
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

        if target_status != current_status:
            allowed = self._allowed_next_statuses_for_owner(
                current_status, can_update=True
            )
            if target_status not in allowed:
                raise InvalidCollaborationTransitionError(
                    f"Cannot transition collaboration from '{current_status.value}' to '{target_status.value}'."
                )
            collab.status = target_status.value

            if target_status == CollaborationStatus.IN_PROGRESS:
                if collab.progress_percent is None:
                    collab.progress_percent = 10
                if collab.need.status in (
                    NeedStatus.OPEN.value,
                    NeedStatus.PARTIALLY_COMMITTED.value,
                ):
                    collab.need.status = NeedStatus.IN_PROGRESS.value
            elif target_status == CollaborationStatus.COMPLETED:
                collab.completed_at = _utcnow()
                collab.progress_percent = 100
        elif current_status not in (
            CollaborationStatus.ACCEPTED,
            CollaborationStatus.IN_PROGRESS,
        ):
            raise InvalidCollaborationTransitionError(
                f"Progress updates are only permitted on accepted or in-progress commitments (current status: '{current_status.value}')."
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
                if collab.need.status in (
                    NeedStatus.OPEN.value,
                    NeedStatus.PARTIALLY_COMMITTED.value,
                ):
                    collab.need.status = NeedStatus.IN_PROGRESS.value

        if payload.progress_notes is not None:
            collab.progress_notes = payload.progress_notes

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
        """Return only accepted, in-progress, or completed commitments for the caller's NGO.

        Strictly excludes unapproved collaboration requests ('requested', 'declined', 'withdrawn').
        """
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
            if need.submitting_organization_id:
                org_ids.add(need.submitting_organization_id)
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
