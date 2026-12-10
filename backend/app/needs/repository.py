"""SQLAlchemy persistence repository for Community Needs, Reporter Distribution,
Verification Lifecycle, Exclusive Occupancy, Audit Trail, and Collaborations.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, case, desc, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.needs.enums import (
    ACTIVE_COMMITMENT_STATUSES,
    CURRENTLY_WORKING_STATUSES,
    DUPLICATE_BLOCKING_STATUSES,
    POOL_ELIGIBLE_NEED_STATUSES,
    CollaborationStatus,
    NeedDistributionMode,
    NeedOccupancyStatus,
    NeedSourceType,
    NeedStatus,
    NeedUrgency,
    NeedVerificationStatus,
    NeedVisibilityScope,
    NeedWorkflowStatus,
)
from app.needs.models import CommunityNeed, NeedCollaboration, NeedLifecycleAuditLog

_URGENCY_ORDER = case(
    (CommunityNeed.urgency == NeedUrgency.CRITICAL.value, 0),
    (CommunityNeed.urgency == NeedUrgency.HIGH.value, 1),
    (CommunityNeed.urgency == NeedUrgency.MEDIUM.value, 2),
    else_=3,
)

_REPORTER_SOURCE_TYPES: tuple[str, ...] = (
    NeedSourceType.FIELD_REPORTER.value,
    NeedSourceType.INDEPENDENT_SOCIAL_WORKER.value,
)


class NeedsRepository:
    """Data-access layer for CommunityNeed, NeedCollaboration, and NeedLifecycleAuditLog entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add_need(self, need: CommunityNeed) -> CommunityNeed:
        self._session.add(need)
        self._session.flush()
        return need

    def get_need_by_id(
        self,
        need_id: UUID,
        *,
        load_collaborations: bool = True,
        for_update: bool = False,
    ) -> CommunityNeed | None:
        stmt = select(CommunityNeed).where(CommunityNeed.id == need_id)
        if load_collaborations:
            stmt = stmt.options(selectinload(CommunityNeed.collaborations))
        if (
            for_update
            and self._session.bind is not None
            and self._session.bind.dialect.name == "postgresql"
        ):
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def list_pool_needs(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        urgency: str | None = None,
        status: str | None = None,
        city: str | None = None,
        available_only: bool = False,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[CommunityNeed], int]:
        """List strictly verified eligible needs in the Verified Need Pool."""
        eligible_values = [s.value for s in POOL_ELIGIBLE_NEED_STATUSES]
        filters = [
            CommunityNeed.status.in_(eligible_values),
            CommunityNeed.visibility_scope == NeedVisibilityScope.PUBLIC_POOL.value,
            CommunityNeed.workflow_status == NeedWorkflowStatus.APPROVED.value,
            CommunityNeed.verification_status == NeedVerificationStatus.VERIFIED.value,
        ]

        if available_only:
            filters.append(CommunityNeed.claimed_by_organization_id.is_(None))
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
            CommunityNeed.verification_status == NeedVerificationStatus.VERIFIED.value,
        )
        return int(self._session.execute(stmt).scalar_one())

    def list_reporter_submissions_for_org(
        self,
        *,
        organization_id: UUID | None,
        is_platform_admin: bool = False,
        verification_status: str | None = None,
        distribution_mode: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[CommunityNeed], int, int, int]:
        """List Independent Field Reporter / Social Worker submissions routed to an eligible NGO."""
        base_filters: list[object] = [
            CommunityNeed.source_type.in_(_REPORTER_SOURCE_TYPES),
        ]

        if not is_platform_admin:
            assert organization_id is not None
            base_filters.append(
                or_(
                    and_(
                        CommunityNeed.distribution_mode
                        == NeedDistributionMode.SPECIFIC_NGO.value,
                        CommunityNeed.target_organization_id == organization_id,
                    ),
                    CommunityNeed.distribution_mode
                    == NeedDistributionMode.ALL_ELIGIBLE_NGOS.value,
                    and_(
                        CommunityNeed.verification_status
                        == NeedVerificationStatus.VERIFIED.value,
                        CommunityNeed.visibility_scope
                        == NeedVisibilityScope.PUBLIC_POOL.value,
                    ),
                )
            )

        pending_count = int(
            self._session.execute(
                select(func.count(CommunityNeed.id)).where(
                    *base_filters,
                    CommunityNeed.verification_status.in_(
                        [
                            NeedVerificationStatus.UNVERIFIED.value,
                            NeedVerificationStatus.UNDER_VERIFICATION.value,
                            NeedVerificationStatus.INQUIRY_REQUESTED.value,
                        ]
                    ),
                )
            ).scalar_one()
        )
        verified_unclaimed_count = int(
            self._session.execute(
                select(func.count(CommunityNeed.id)).where(
                    *base_filters,
                    CommunityNeed.verification_status
                    == NeedVerificationStatus.VERIFIED.value,
                    CommunityNeed.claimed_by_organization_id.is_(None),
                    CommunityNeed.status.in_(
                        [s.value for s in POOL_ELIGIBLE_NEED_STATUSES]
                    ),
                )
            ).scalar_one()
        )

        filters = list(base_filters)
        if verification_status:
            filters.append(CommunityNeed.verification_status == verification_status)
        if distribution_mode:
            filters.append(CommunityNeed.distribution_mode == distribution_mode)
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    CommunityNeed.title.ilike(term),
                    CommunityNeed.description.ilike(term),
                    CommunityNeed.city.ilike(term),
                    CommunityNeed.locality.ilike(term),
                    CommunityNeed.district.ilike(term),
                )
            )

        total = int(
            self._session.execute(
                select(func.count(CommunityNeed.id)).where(*filters)
            ).scalar_one()
        )
        items = list(
            self._session.execute(
                select(CommunityNeed)
                .where(*filters)
                .options(selectinload(CommunityNeed.collaborations))
                .order_by(_URGENCY_ORDER, desc(CommunityNeed.created_at))
                .offset(skip)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return items, total, pending_count, verified_unclaimed_count

    def list_needs_submitted_by_user(
        self,
        user_id: UUID,
        *,
        limit: int = 100,
    ) -> list[CommunityNeed]:
        stmt = (
            select(CommunityNeed)
            .where(CommunityNeed.submitted_by_user_id == user_id)
            .options(selectinload(CommunityNeed.collaborations))
            .order_by(desc(CommunityNeed.created_at))
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def atomic_claim_need(
        self,
        *,
        need_id: UUID,
        organization_id: UUID,
        user_id: UUID,
        claimed_at: datetime,
    ) -> bool:
        """Atomically assign exclusive operational ownership to the first winning NGO.

        Conditional SQL UPDATE guarantees that under concurrent acceptance attempts
        across transactions, at most one NGO wins (`rowcount == 1`).
        """
        stmt = (
            update(CommunityNeed)
            .where(CommunityNeed.id == need_id)
            .where(
                CommunityNeed.verification_status
                == NeedVerificationStatus.VERIFIED.value
            )
            .where(CommunityNeed.claimed_by_organization_id.is_(None))
            .where(
                CommunityNeed.status.in_(
                    [
                        NeedStatus.OPEN.value,
                        NeedStatus.PARTIALLY_COMMITTED.value,
                    ]
                )
            )
            .values(
                claimed_by_organization_id=organization_id,
                claimed_by_user_id=user_id,
                claimed_at=claimed_at,
                occupancy_status=NeedOccupancyStatus.CLAIMED.value,
                status=NeedStatus.IN_PROGRESS.value,
                updated_at=claimed_at,
            )
        )
        result = self._session.execute(stmt)
        self._session.flush()
        return bool(result.rowcount == 1)

    def count_recent_submissions_by_user(
        self,
        user_id: UUID,
        *,
        since: datetime,
    ) -> int:
        stmt = select(func.count(CommunityNeed.id)).where(
            CommunityNeed.submitted_by_user_id == user_id,
            CommunityNeed.created_at >= since,
        )
        return int(self._session.execute(stmt).scalar_one())

    def count_rejected_needs_by_user(self, user_id: UUID) -> int:
        stmt = select(func.count(CommunityNeed.id)).where(
            CommunityNeed.submitted_by_user_id == user_id,
            CommunityNeed.verification_status == NeedVerificationStatus.REJECTED.value,
        )
        return int(self._session.execute(stmt).scalar_one())

    def find_recent_duplicate_candidates(
        self,
        *,
        content_fingerprint: str,
        city: str,
        category: str,
        since: datetime,
        exclude_need_id: UUID | None = None,
    ) -> list[CommunityNeed]:
        filters = [
            CommunityNeed.created_at >= since,
            CommunityNeed.verification_status != NeedVerificationStatus.REJECTED.value,
            or_(
                CommunityNeed.content_fingerprint == content_fingerprint,
                and_(
                    func.lower(CommunityNeed.city) == city.strip().lower(),
                    CommunityNeed.category == category,
                ),
            ),
        ]
        if exclude_need_id is not None:
            filters.append(CommunityNeed.id != exclude_need_id)
        stmt = (
            select(CommunityNeed)
            .where(*filters)
            .order_by(desc(CommunityNeed.created_at))
            .limit(25)
        )
        return list(self._session.execute(stmt).scalars().all())

    def has_reused_evidence_checksum(
        self,
        *,
        checksum_sha256: str,
        exclude_need_id: UUID,
    ) -> bool:
        """Check whether an identical file checksum was previously attached to another need."""
        recent_needs = self._session.execute(
            select(CommunityNeed.id, CommunityNeed.evidence_attachments)
            .where(CommunityNeed.id != exclude_need_id)
            .order_by(desc(CommunityNeed.created_at))
            .limit(200)
        ).all()
        for _nid, attachments in recent_needs:
            if not isinstance(attachments, list):
                continue
            for item in attachments:
                if (
                    isinstance(item, dict)
                    and item.get("checksum_sha256") == checksum_sha256
                ):
                    return True
        return False

    def add_audit_log(self, log: NeedLifecycleAuditLog) -> NeedLifecycleAuditLog:
        self._session.add(log)
        self._session.flush()
        return log

    def list_audit_logs_for_need(self, need_id: UUID) -> list[NeedLifecycleAuditLog]:
        stmt = (
            select(NeedLifecycleAuditLog)
            .where(NeedLifecycleAuditLog.need_id == need_id)
            .order_by(NeedLifecycleAuditLog.created_at.asc())
        )
        return list(self._session.execute(stmt).scalars().all())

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
