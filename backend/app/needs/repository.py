"""SQLAlchemy persistence repository for Community Needs and Collaborations."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import case, desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.needs.enums import (
    ACTIVE_COMMITMENT_STATUSES,
    CURRENTLY_WORKING_STATUSES,
    DUPLICATE_BLOCKING_STATUSES,
    POOL_ELIGIBLE_NEED_STATUSES,
    CollaborationStatus,
    NeedUrgency,
    NeedVisibilityScope,
    NeedWorkflowStatus,
)
from app.needs.models import CommunityNeed, NeedCollaboration

_URGENCY_ORDER = case(
    (CommunityNeed.urgency == NeedUrgency.CRITICAL.value, 0),
    (CommunityNeed.urgency == NeedUrgency.HIGH.value, 1),
    (CommunityNeed.urgency == NeedUrgency.MEDIUM.value, 2),
    else_=3,
)


class NeedsRepository:
    """Data-access layer for CommunityNeed and NeedCollaboration entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add_need(self, need: CommunityNeed) -> CommunityNeed:
        self._session.add(need)
        self._session.flush()
        return need

    def get_need_by_id(
        self, need_id: UUID, *, load_collaborations: bool = True
    ) -> CommunityNeed | None:
        stmt = select(CommunityNeed).where(CommunityNeed.id == need_id)
        if load_collaborations:
            stmt = stmt.options(selectinload(CommunityNeed.collaborations))
        return self._session.execute(stmt).scalar_one_or_none()

    def list_pool_needs(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        urgency: str | None = None,
        status: str | None = None,
        city: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[CommunityNeed], int]:
        """List eligible needs in the Need Pool with filtering and pagination."""
        eligible_values = [s.value for s in POOL_ELIGIBLE_NEED_STATUSES]
        filters = [
            CommunityNeed.status.in_(eligible_values),
            CommunityNeed.visibility_scope == NeedVisibilityScope.PUBLIC_POOL.value,
            CommunityNeed.workflow_status == NeedWorkflowStatus.APPROVED.value,
        ]

        if status:
            filters.append(CommunityNeed.status == status)
        if category:
            filters.append(CommunityNeed.category == category)
        if urgency:
            filters.append(CommunityNeed.urgency == urgency)
        if city:
            city_like = f"%{city.strip()}%"
            filters.append(
                or_(
                    CommunityNeed.city.ilike(city_like),
                    CommunityNeed.locality.ilike(city_like),
                    CommunityNeed.district.ilike(city_like),
                    CommunityNeed.state_province.ilike(city_like),
                )
            )
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    CommunityNeed.title.ilike(term),
                    CommunityNeed.description.ilike(term),
                    CommunityNeed.city.ilike(term),
                    CommunityNeed.locality.ilike(term),
                    CommunityNeed.district.ilike(term),
                    CommunityNeed.state_province.ilike(term),
                )
            )

        count_stmt = select(func.count(CommunityNeed.id)).where(*filters)
        total = int(self._session.execute(count_stmt).scalar_one())

        items_stmt = (
            select(CommunityNeed)
            .where(*filters)
            .options(selectinload(CommunityNeed.collaborations))
            .order_by(_URGENCY_ORDER, desc(CommunityNeed.created_at))
            .offset(skip)
            .limit(limit)
        )
        items = list(self._session.execute(items_stmt).scalars().all())
        return items, total

    def count_pool_eligible_needs(self) -> int:
        eligible_values = [s.value for s in POOL_ELIGIBLE_NEED_STATUSES]
        stmt = select(func.count(CommunityNeed.id)).where(
            CommunityNeed.status.in_(eligible_values),
            CommunityNeed.visibility_scope == NeedVisibilityScope.PUBLIC_POOL.value,
            CommunityNeed.workflow_status == NeedWorkflowStatus.APPROVED.value,
        )
        return int(self._session.execute(stmt).scalar_one())

    def add_collaboration(self, collaboration: NeedCollaboration) -> NeedCollaboration:
        self._session.add(collaboration)
        self._session.flush()
        return collaboration

    def get_collaboration_by_id(
        self, collaboration_id: UUID
    ) -> NeedCollaboration | None:
        stmt = (
            select(NeedCollaboration)
            .where(NeedCollaboration.id == collaboration_id)
            .options(
                selectinload(NeedCollaboration.need).selectinload(
                    CommunityNeed.collaborations
                )
            )
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def find_blocking_collaboration(
        self,
        *,
        need_id: UUID,
        organization_id: UUID,
    ) -> NeedCollaboration | None:
        blocking_values = [s.value for s in DUPLICATE_BLOCKING_STATUSES]
        stmt = (
            select(NeedCollaboration)
            .where(NeedCollaboration.need_id == need_id)
            .where(NeedCollaboration.organization_id == organization_id)
            .where(NeedCollaboration.status.in_(blocking_values))
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_active_collaborations_for_org(
        self,
        *,
        organization_id: UUID,
        allowed_branch_ids: frozenset[UUID] | None = None,
        status_filter: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[NeedCollaboration], int, dict[str, int]]:
        """List accepted/in_progress/completed commitments for an NGO with real status counts."""
        commitment_values = [s.value for s in ACTIVE_COMMITMENT_STATUSES]
        base_filters = [
            NeedCollaboration.organization_id == organization_id,
            NeedCollaboration.status.in_(commitment_values),
        ]
        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return [], 0, {s.value: 0 for s in ACTIVE_COMMITMENT_STATUSES}
            base_filters.append(
                or_(
                    NeedCollaboration.branch_id.in_(allowed_branch_ids),
                    NeedCollaboration.branch_id.is_(None),
                )
            )

        # Compute real per-status counts across all commitments visible to this caller
        counts_rows = self._session.execute(
            select(NeedCollaboration.status, func.count(NeedCollaboration.id))
            .where(*base_filters)
            .group_by(NeedCollaboration.status)
        ).all()
        counts_by_status = {
            CollaborationStatus.ACCEPTED.value: 0,
            CollaborationStatus.IN_PROGRESS.value: 0,
            CollaborationStatus.COMPLETED.value: 0,
        }
        for st, cnt in counts_rows:
            counts_by_status[st] = int(cnt)

        query_filters = list(base_filters)
        if status_filter:
            query_filters.append(NeedCollaboration.status == status_filter)

        join_need = bool(search and search.strip())
        if join_need:
            assert search is not None
            term = f"%{search.strip()}%"
            search_clause = or_(
                CommunityNeed.title.ilike(term),
                CommunityNeed.description.ilike(term),
                CommunityNeed.city.ilike(term),
                CommunityNeed.locality.ilike(term),
                NeedCollaboration.proposed_contribution.ilike(term),
            )
            count_stmt = (
                select(func.count(NeedCollaboration.id))
                .join(CommunityNeed, NeedCollaboration.need_id == CommunityNeed.id)
                .where(*query_filters, search_clause)
            )
            items_stmt = (
                select(NeedCollaboration)
                .join(CommunityNeed, NeedCollaboration.need_id == CommunityNeed.id)
                .where(*query_filters, search_clause)
                .options(
                    selectinload(NeedCollaboration.need).selectinload(
                        CommunityNeed.collaborations
                    )
                )
                .order_by(desc(NeedCollaboration.updated_at))
                .offset(skip)
                .limit(limit)
            )
        else:
            count_stmt = select(func.count(NeedCollaboration.id)).where(*query_filters)
            items_stmt = (
                select(NeedCollaboration)
                .where(*query_filters)
                .options(
                    selectinload(NeedCollaboration.need).selectinload(
                        CommunityNeed.collaborations
                    )
                )
                .order_by(desc(NeedCollaboration.updated_at))
                .offset(skip)
                .limit(limit)
            )

        total = int(self._session.execute(count_stmt).scalar_one())
        items = list(self._session.execute(items_stmt).scalars().all())
        return items, total, counts_by_status

    def count_active_needs_for_org(
        self,
        organization_id: UUID,
        *,
        allowed_branch_ids: frozenset[UUID] | None = None,
    ) -> int:
        """Count needs where the NGO currently has an accepted or in-progress commitment."""
        working_values = [s.value for s in CURRENTLY_WORKING_STATUSES]
        filters = [
            NeedCollaboration.organization_id == organization_id,
            NeedCollaboration.status.in_(working_values),
        ]
        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return 0
            filters.append(
                or_(
                    NeedCollaboration.branch_id.in_(allowed_branch_ids),
                    NeedCollaboration.branch_id.is_(None),
                )
            )
        stmt = select(func.count(NeedCollaboration.id)).where(*filters)
        return int(self._session.execute(stmt).scalar_one())

    def count_pending_collaboration_requests_for_org(
        self,
        organization_id: UUID,
        *,
        allowed_branch_ids: frozenset[UUID] | None = None,
    ) -> int:
        """Count collaboration requests submitted by this NGO still awaiting review."""
        filters = [
            NeedCollaboration.organization_id == organization_id,
            NeedCollaboration.status == CollaborationStatus.REQUESTED.value,
        ]
        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return 0
            filters.append(
                or_(
                    NeedCollaboration.branch_id.in_(allowed_branch_ids),
                    NeedCollaboration.branch_id.is_(None),
                )
            )
        stmt = select(func.count(NeedCollaboration.id)).where(*filters)
        return int(self._session.execute(stmt).scalar_one())
