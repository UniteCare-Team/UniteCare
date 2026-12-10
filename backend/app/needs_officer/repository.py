"""Efficient SQLAlchemy 2.x repository for WP7 Needs Officer Workspace.

Performance guarantees:
- Compact aggregate SQL queries for Officer Overview dashboard counts (never loads full rows).
- List endpoints compute attachment counts via SQL GROUP BY subquery (never loads attachment files).
- Server-side filtering and pagination on all list queries.
- Strict NGO & branch filtering pushed directly into SQL WHERE clauses.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, asc, case, desc, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.identity.models import UserAccount
from app.needs.enums import (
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
from app.needs.models import CommunityNeed, NeedLifecycleAuditLog
from app.needs_officer.enums import (
    AssessmentGroupStatus,
    AttachmentKind,
    AuditEntityType,
    ClinicalReviewStatus,
    DuplicateReviewState,
    FieldSubmissionStatus,
    GroupOrigin,
    SubmissionVerificationState,
)
from app.needs_officer.models import (
    AssessmentGroup,
    AssessmentGroupSubmission,
    FieldSubmission,
    FieldSubmissionAttachment,
    NeedApprovalRecord,
    NeedCollaborationRequest,
    NeedsOfficerAuditLog,
    NeedSourceSubmission,
    NgoNeedApprovalPolicy,
    SubmissionVerificationLog,
)
from app.organizations.models import OrganizationBranch

_SUBMISSION_URGENCY_ORDER = case(
    (FieldSubmission.urgency == NeedUrgency.CRITICAL.value, 0),
    (FieldSubmission.urgency == NeedUrgency.HIGH.value, 1),
    (FieldSubmission.urgency == NeedUrgency.MEDIUM.value, 2),
    else_=3,
)

_NEED_URGENCY_ORDER = case(
    (CommunityNeed.urgency == NeedUrgency.CRITICAL.value, 0),
    (CommunityNeed.urgency == NeedUrgency.HIGH.value, 1),
    (CommunityNeed.urgency == NeedUrgency.MEDIUM.value, 2),
    else_=3,
)


class NeedsOfficerRepository:
    """Data access layer for all Needs Officer Workspace entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Helper Lookups (batched to avoid N+1)
    # ------------------------------------------------------------------

    def load_user_names(self, user_ids: set[UUID]) -> dict[UUID, str]:
        if not user_ids:
            return {}
        rows = self._session.execute(
            select(UserAccount.id, UserAccount.full_name).where(
                UserAccount.id.in_(user_ids)
            )
        ).all()
        return {uid: (name or f"User {str(uid)[:8]}") for uid, name in rows}

    def load_branch_names(self, branch_ids: set[UUID]) -> dict[UUID, str]:
        if not branch_ids:
            return {}
        rows = self._session.execute(
            select(OrganizationBranch.id, OrganizationBranch.name).where(
                OrganizationBranch.id.in_(branch_ids)
            )
        ).all()
        return {bid: name for bid, name in rows}

    def load_attachment_counts(self, submission_ids: set[UUID]) -> dict[UUID, int]:
        if not submission_ids:
            return {}
        rows = self._session.execute(
            select(
                FieldSubmissionAttachment.submission_id,
                func.count(FieldSubmissionAttachment.id),
            )
            .where(FieldSubmissionAttachment.submission_id.in_(submission_ids))
            .group_by(FieldSubmissionAttachment.submission_id)
        ).all()
        return {sid: int(cnt) for sid, cnt in rows}

    def load_geo_attachment_counts(self, submission_ids: set[UUID]) -> dict[UUID, int]:
        if not submission_ids:
            return {}
        rows = self._session.execute(
            select(
                FieldSubmissionAttachment.submission_id,
                func.count(FieldSubmissionAttachment.id),
            )
            .where(
                FieldSubmissionAttachment.submission_id.in_(submission_ids),
                or_(
                    FieldSubmissionAttachment.attachment_kind
                    == AttachmentKind.GEO_TAGGED_PHOTOGRAPH.value,
                    FieldSubmissionAttachment.geo_latitude.is_not(None),
                ),
            )
            .group_by(FieldSubmissionAttachment.submission_id)
        ).all()
        return {sid: int(cnt) for sid, cnt in rows}

    def load_contact_log_counts(self, submission_ids: set[UUID]) -> dict[UUID, int]:
        if not submission_ids:
            return {}
        rows = self._session.execute(
            select(
                SubmissionVerificationLog.submission_id,
                func.count(SubmissionVerificationLog.id),
            )
            .where(SubmissionVerificationLog.submission_id.in_(submission_ids))
            .group_by(SubmissionVerificationLog.submission_id)
        ).all()
        return {sid: int(cnt) for sid, cnt in rows}

    # ------------------------------------------------------------------
    # Approval Policy
    # ------------------------------------------------------------------

    def get_approval_policy(
        self, organization_id: UUID
    ) -> NgoNeedApprovalPolicy | None:
        return self._session.execute(
            select(NgoNeedApprovalPolicy).where(
                NgoNeedApprovalPolicy.organization_id == organization_id
            )
        ).scalar_one_or_none()

    def save_approval_policy(
        self, policy: NgoNeedApprovalPolicy
    ) -> NgoNeedApprovalPolicy:
        self._session.add(policy)
        self._session.flush()
        return policy

    # ------------------------------------------------------------------
    # Overview Aggregate Counts (compact single-query counts)
    # ------------------------------------------------------------------

    def get_overview_counts(
        self,
        organization_id: UUID,
        allowed_branch_ids: frozenset[UUID] | None = None,
    ) -> dict[str, int]:
        sub_filters = [FieldSubmission.organization_id == organization_id]
        need_filters = [
            CommunityNeed.submitting_organization_id == organization_id,
            CommunityNeed.visibility_scope == NeedVisibilityScope.NGO_INTERNAL.value,
        ]
        if allowed_branch_ids is not None:
            branch_list = list(allowed_branch_ids)
            if not branch_list:
                return {
                    "new_submissions_awaiting_review": 0,
                    "drafts_in_progress": 0,
                    "needs_awaiting_approval": 0,
                    "submissions_requiring_clarification": 0,
                    "total_open_queue": 0,
                    "food_nutrition_count": 0,
                    "healthcare_medical_count": 0,
                    "critical_high_count": 0,
                    "duplicate_review_pending_count": 0,
                    "clinical_review_requested_count": 0,
                    "work_order_ready_count": 0,
                    "approved_work_orders_count": 0,
                }
            sub_filters.append(FieldSubmission.branch_id.in_(branch_list))
            need_filters.append(CommunityNeed.branch_id.in_(branch_list))

        open_statuses = [
            FieldSubmissionStatus.SUBMITTED.value,
            FieldSubmissionStatus.UNDER_REVIEW.value,
            FieldSubmissionStatus.CLARIFICATION_REQUIRED.value,
        ]

        sub_rows = self._session.execute(
            select(FieldSubmission.status, func.count(FieldSubmission.id))
            .where(*sub_filters)
            .where(FieldSubmission.status.in_(open_statuses))
            .group_by(FieldSubmission.status)
        ).all()
        sub_counts = {st: int(cnt) for st, cnt in sub_rows}

        cat_rows = self._session.execute(
            select(FieldSubmission.category, func.count(FieldSubmission.id))
            .where(*sub_filters)
            .where(FieldSubmission.status.in_(open_statuses))
            .group_by(FieldSubmission.category)
        ).all()
        cat_counts = {cat: int(cnt) for cat, cnt in cat_rows}

        critical_high_count = int(
            self._session.execute(
                select(func.count(FieldSubmission.id))
                .where(*sub_filters)
                .where(
                    FieldSubmission.status.in_(open_statuses),
                    FieldSubmission.urgency.in_(
                        [NeedUrgency.CRITICAL.value, NeedUrgency.HIGH.value]
                    ),
                )
            ).scalar_one()
        )
        dup_pending_count = int(
            self._session.execute(
                select(func.count(FieldSubmission.id))
                .where(*sub_filters)
                .where(
                    FieldSubmission.status.in_(open_statuses),
                    FieldSubmission.duplicate_review_state
                    == DuplicateReviewState.PENDING_REVIEW.value,
                )
            ).scalar_one()
        )
        clinical_req_count = int(
            self._session.execute(
                select(func.count(FieldSubmission.id))
                .where(*sub_filters)
                .where(
                    FieldSubmission.status.in_(open_statuses),
                    FieldSubmission.clinical_review_status.in_(
                        [
                            ClinicalReviewStatus.REQUESTED.value,
                            ClinicalReviewStatus.IN_REVIEW.value,
                        ]
                    ),
                )
            ).scalar_one()
        )
        work_order_ready_count = int(
            self._session.execute(
                select(func.count(FieldSubmission.id))
                .where(*sub_filters)
                .where(
                    FieldSubmission.status.in_(open_statuses),
                    FieldSubmission.verification_state
                    == SubmissionVerificationState.VERIFIED.value,
                )
            ).scalar_one()
        )

        need_rows = self._session.execute(
            select(CommunityNeed.workflow_status, func.count(CommunityNeed.id))
            .where(*need_filters)
            .where(
                CommunityNeed.workflow_status.in_(
                    [
                        NeedWorkflowStatus.DRAFT.value,
                        NeedWorkflowStatus.RETURNED_FOR_CORRECTION.value,
                        NeedWorkflowStatus.PENDING_APPROVAL.value,
                        NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value,
                        NeedWorkflowStatus.APPROVED.value,
                    ]
                )
            )
            .group_by(CommunityNeed.workflow_status)
        ).all()
        need_counts = {st: int(cnt) for st, cnt in need_rows}

        awaiting_review = sub_counts.get(
            FieldSubmissionStatus.SUBMITTED.value, 0
        ) + sub_counts.get(FieldSubmissionStatus.UNDER_REVIEW.value, 0)
        clarif_count = sub_counts.get(
            FieldSubmissionStatus.CLARIFICATION_REQUIRED.value, 0
        )

        return {
            "new_submissions_awaiting_review": awaiting_review,
            "drafts_in_progress": need_counts.get(NeedWorkflowStatus.DRAFT.value, 0)
            + need_counts.get(NeedWorkflowStatus.RETURNED_FOR_CORRECTION.value, 0),
            "needs_awaiting_approval": need_counts.get(
                NeedWorkflowStatus.PENDING_APPROVAL.value, 0
            )
            + need_counts.get(NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value, 0),
            "submissions_requiring_clarification": clarif_count,
            "total_open_queue": awaiting_review + clarif_count,
            "food_nutrition_count": cat_counts.get(
                NeedCategory.FOOD_AND_NUTRITION.value, 0
            ),
            "healthcare_medical_count": cat_counts.get(
                NeedCategory.HEALTHCARE.value, 0
            ),
            "critical_high_count": critical_high_count,
            "duplicate_review_pending_count": dup_pending_count,
            "clinical_review_requested_count": clinical_req_count,
            "work_order_ready_count": work_order_ready_count,
            "approved_work_orders_count": need_counts.get(
                NeedWorkflowStatus.APPROVED.value, 0
            ),
            "need_requests_pending_count": int(
                self._session.execute(
                    select(func.count(CommunityNeed.id)).where(
                        *self._need_request_base_filters(organization_id),
                        CommunityNeed.claimed_by_organization_id.is_(None),
                        CommunityNeed.verification_status.in_(
                            [
                                NeedVerificationStatus.UNVERIFIED.value,
                                NeedVerificationStatus.UNDER_VERIFICATION.value,
                                NeedVerificationStatus.VERIFIED.value,
                            ]
                        ),
                        CommunityNeed.status.in_(
                            [
                                NeedStatus.OPEN.value,
                                NeedStatus.PARTIALLY_COMMITTED.value,
                            ]
                        ),
                    )
                ).scalar_one()
            ),
            "need_requests_inquiry_count": int(
                self._session.execute(
                    select(func.count(CommunityNeed.id)).where(
                        *self._need_request_base_filters(organization_id),
                        CommunityNeed.claimed_by_organization_id.is_(None),
                        CommunityNeed.verification_status
                        == NeedVerificationStatus.INQUIRY_REQUESTED.value,
                        CommunityNeed.status.in_(
                            [
                                NeedStatus.OPEN.value,
                                NeedStatus.PARTIALLY_COMMITTED.value,
                            ]
                        ),
                    )
                ).scalar_one()
            ),
        }

    # ------------------------------------------------------------------
    # Need Requests (Independent Field Reporter Intake Queue)
    # ------------------------------------------------------------------

    @staticmethod
    def _need_request_base_filters(organization_id: UUID) -> list[object]:
        return [
            CommunityNeed.source_type.in_(
                [
                    NeedSourceType.FIELD_REPORTER.value,
                    NeedSourceType.INDEPENDENT_SOCIAL_WORKER.value,
                ]
            ),
            or_(
                and_(
                    CommunityNeed.distribution_mode
                    == NeedDistributionMode.SPECIFIC_NGO.value,
                    CommunityNeed.target_organization_id == organization_id,
                ),
                CommunityNeed.distribution_mode
                == NeedDistributionMode.ALL_ELIGIBLE_NGOS.value,
                CommunityNeed.claimed_by_organization_id == organization_id,
            ),
        ]

    def get_reporter_need_by_id(self, need_id: UUID) -> CommunityNeed | None:
        return self._session.execute(
            select(CommunityNeed).where(
                CommunityNeed.id == need_id,
                CommunityNeed.source_type.in_(
                    [
                        NeedSourceType.FIELD_REPORTER.value,
                        NeedSourceType.INDEPENDENT_SOCIAL_WORKER.value,
                    ]
                ),
            )
        ).scalar_one_or_none()

    def get_submission_by_source_need_id(
        self, source_need_id: UUID
    ) -> FieldSubmission | None:
        return self._session.execute(
            select(FieldSubmission).where(
                FieldSubmission.source_community_need_id == source_need_id
            )
        ).scalar_one_or_none()

    def list_need_requests(
        self,
        *,
        organization_id: UUID,
        status_filter: str | None = None,
        urgency: str | None = None,
        category: str | None = None,
        distribution_mode: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> tuple[Sequence[CommunityNeed], int, dict[str, int]]:
        base_filters = self._need_request_base_filters(organization_id)
        open_need_statuses = [
            NeedStatus.OPEN.value,
            NeedStatus.PARTIALLY_COMMITTED.value,
        ]

        pending_review_count = int(
            self._session.execute(
                select(func.count(CommunityNeed.id)).where(
                    *base_filters,
                    CommunityNeed.claimed_by_organization_id.is_(None),
                    CommunityNeed.verification_status.in_(
                        [
                            NeedVerificationStatus.UNVERIFIED.value,
                            NeedVerificationStatus.UNDER_VERIFICATION.value,
                            NeedVerificationStatus.VERIFIED.value,
                        ]
                    ),
                    CommunityNeed.status.in_(open_need_statuses),
                )
            ).scalar_one()
        )
        inquiry_requested_count = int(
            self._session.execute(
                select(func.count(CommunityNeed.id)).where(
                    *base_filters,
                    CommunityNeed.claimed_by_organization_id.is_(None),
                    CommunityNeed.verification_status
                    == NeedVerificationStatus.INQUIRY_REQUESTED.value,
                    CommunityNeed.status.in_(open_need_statuses),
                )
            ).scalar_one()
        )
        accepted_count = int(
            self._session.execute(
                select(func.count(CommunityNeed.id)).where(
                    *base_filters,
                    CommunityNeed.claimed_by_organization_id.is_not(None),
                    CommunityNeed.verification_status
                    != NeedVerificationStatus.REJECTED.value,
                )
            ).scalar_one()
        )
        invalid_count = int(
            self._session.execute(
                select(func.count(CommunityNeed.id)).where(
                    *base_filters,
                    CommunityNeed.verification_status
                    == NeedVerificationStatus.REJECTED.value,
                )
            ).scalar_one()
        )

        filters = list(base_filters)
        if status_filter == "pending_review":
            filters.extend(
                [
                    CommunityNeed.claimed_by_organization_id.is_(None),
                    CommunityNeed.verification_status.in_(
                        [
                            NeedVerificationStatus.UNVERIFIED.value,
                            NeedVerificationStatus.UNDER_VERIFICATION.value,
                            NeedVerificationStatus.VERIFIED.value,
                        ]
                    ),
                    CommunityNeed.status.in_(open_need_statuses),
                ]
            )
        elif status_filter == "inquiry_requested":
            filters.extend(
                [
                    CommunityNeed.claimed_by_organization_id.is_(None),
                    CommunityNeed.verification_status
                    == NeedVerificationStatus.INQUIRY_REQUESTED.value,
                    CommunityNeed.status.in_(open_need_statuses),
                ]
            )
        elif status_filter == "accepted":
            filters.extend(
                [
                    CommunityNeed.claimed_by_organization_id.is_not(None),
                    CommunityNeed.verification_status
                    != NeedVerificationStatus.REJECTED.value,
                ]
            )
        elif status_filter == "invalid":
            filters.append(
                CommunityNeed.verification_status
                == NeedVerificationStatus.REJECTED.value
            )

        if urgency:
            filters.append(CommunityNeed.urgency == urgency)
        if category:
            filters.append(CommunityNeed.category == category)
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
                    CommunityNeed.pin_code.ilike(term),
                )
            )

        total = int(
            self._session.execute(
                select(func.count(CommunityNeed.id)).where(*filters)
            ).scalar_one()
        )
        unresolved_order = case(
            (
                and_(
                    CommunityNeed.claimed_by_organization_id.is_(None),
                    CommunityNeed.verification_status
                    != NeedVerificationStatus.REJECTED.value,
                ),
                0,
            ),
            else_=1,
        )
        items = list(
            self._session.execute(
                select(CommunityNeed)
                .where(*filters)
                .order_by(
                    _NEED_URGENCY_ORDER,
                    unresolved_order,
                    asc(CommunityNeed.created_at),
                )
                .offset(skip)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return (
            items,
            total,
            {
                "pending_review_count": pending_review_count,
                "inquiry_requested_count": inquiry_requested_count,
                "accepted_count": accepted_count,
                "invalid_count": invalid_count,
            },
        )

    def atomic_claim_reporter_request(
        self,
        *,
        need_id: UUID,
        organization_id: UUID,
        user_id: UUID,
        claimed_at: datetime,
    ) -> bool:
        """Atomically assign exclusive NGO acceptance on a reporter request into Field Submission workflow."""
        stmt = (
            update(CommunityNeed)
            .where(CommunityNeed.id == need_id)
            .where(
                CommunityNeed.source_type.in_(
                    [
                        NeedSourceType.FIELD_REPORTER.value,
                        NeedSourceType.INDEPENDENT_SOCIAL_WORKER.value,
                    ]
                )
            )
            .where(
                or_(
                    CommunityNeed.distribution_mode
                    == NeedDistributionMode.ALL_ELIGIBLE_NGOS.value,
                    and_(
                        CommunityNeed.distribution_mode
                        == NeedDistributionMode.SPECIFIC_NGO.value,
                        CommunityNeed.target_organization_id == organization_id,
                    ),
                )
            )
            .where(CommunityNeed.claimed_by_organization_id.is_(None))
            .where(
                CommunityNeed.verification_status.in_(
                    [
                        NeedVerificationStatus.UNVERIFIED.value,
                        NeedVerificationStatus.UNDER_VERIFICATION.value,
                        NeedVerificationStatus.INQUIRY_REQUESTED.value,
                        NeedVerificationStatus.VERIFIED.value,
                    ]
                )
            )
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
                verification_status=NeedVerificationStatus.VERIFIED.value,
                verified_by_organization_id=func.coalesce(
                    CommunityNeed.verified_by_organization_id, organization_id
                ),
                verified_by_user_id=func.coalesce(
                    CommunityNeed.verified_by_user_id, user_id
                ),
                verified_at=func.coalesce(CommunityNeed.verified_at, claimed_at),
                visibility_scope=NeedVisibilityScope.NGO_INTERNAL.value,
                workflow_status=NeedWorkflowStatus.PENDING_APPROVAL.value,
                status=NeedStatus.IN_PROGRESS.value,
                updated_at=claimed_at,
            )
        )
        result = self._session.execute(stmt)
        self._session.flush()
        return int(getattr(result, "rowcount", 0) or 0) == 1

    # ------------------------------------------------------------------
    # Field Submissions
    # ------------------------------------------------------------------

    def add_submission(self, submission: FieldSubmission) -> FieldSubmission:
        self._session.add(submission)
        self._session.flush()
        return submission

    def get_submission_by_id(
        self, submission_id: UUID, *, load_attachments: bool = False
    ) -> FieldSubmission | None:
        stmt = select(FieldSubmission).where(FieldSubmission.id == submission_id)
        if load_attachments:
            stmt = stmt.options(selectinload(FieldSubmission.attachments))
        return self._session.execute(stmt).scalar_one_or_none()

    def list_submissions(
        self,
        *,
        organization_id: UUID,
        allowed_branch_ids: frozenset[UUID] | None = None,
        status: str | None = None,
        queue_scope: str | None = None,
        urgency: str | None = None,
        category: str | None = None,
        verification_state: str | None = None,
        duplicate_review_state: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
        order_mode: str = "urgency",
    ) -> tuple[Sequence[FieldSubmission], int]:
        filters = [FieldSubmission.organization_id == organization_id]

        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return [], 0
            filters.append(FieldSubmission.branch_id.in_(list(allowed_branch_ids)))
        if queue_scope in ("active", "progressed"):
            officer_group_subq = (
                select(AssessmentGroupSubmission.submission_id)
                .join(
                    AssessmentGroup,
                    AssessmentGroup.id == AssessmentGroupSubmission.group_id,
                )
                .where(
                    AssessmentGroup.group_origin != GroupOrigin.SYSTEM_SUGGESTED.value,
                    AssessmentGroup.status != AssessmentGroupStatus.CLOSED.value,
                )
                .scalar_subquery()
            )
            need_source_subq = (
                select(NeedSourceSubmission.submission_id)
                .join(CommunityNeed, CommunityNeed.id == NeedSourceSubmission.need_id)
                .where(
                    CommunityNeed.workflow_status != NeedWorkflowStatus.REJECTED.value
                )
                .scalar_subquery()
            )
            progressed_clause = or_(
                FieldSubmission.status.in_(
                    [
                        FieldSubmissionStatus.PROCESSED.value,
                        FieldSubmissionStatus.REJECTED.value,
                        FieldSubmissionStatus.DUPLICATE_LINKED.value,
                    ]
                ),
                FieldSubmission.linked_need_id.is_not(None),
                FieldSubmission.id.in_(officer_group_subq),
                FieldSubmission.id.in_(need_source_subq),
            )
            if queue_scope == "active":
                filters.append(~progressed_clause)
            else:
                filters.append(progressed_clause)
        if status:
            filters.append(FieldSubmission.status == status)
        if urgency:
            filters.append(FieldSubmission.urgency == urgency)
        if category:
            filters.append(FieldSubmission.category == category)
        if verification_state:
            filters.append(FieldSubmission.verification_state == verification_state)
        if duplicate_review_state:
            filters.append(
                FieldSubmission.duplicate_review_state == duplicate_review_state
            )
        if date_from is not None:
            filters.append(FieldSubmission.submitted_at >= date_from)
        if date_to is not None:
            filters.append(FieldSubmission.submitted_at <= date_to)
        if search and search.strip():
            term = f"%{search.strip()}%"
            submitter_subq = (
                select(UserAccount.id)
                .where(UserAccount.full_name.ilike(term))
                .scalar_subquery()
            )
            filters.append(
                or_(
                    FieldSubmission.title.ilike(term),
                    FieldSubmission.description.ilike(term),
                    FieldSubmission.locality.ilike(term),
                    FieldSubmission.city.ilike(term),
                    FieldSubmission.district.ilike(term),
                    FieldSubmission.submitter_membership_ref.ilike(term),
                    FieldSubmission.submitted_by_user_id.in_(submitter_subq),
                )
            )

        total = int(
            self._session.execute(
                select(func.count(FieldSubmission.id)).where(*filters)
            ).scalar_one()
        )
        if order_mode == "updated_at":
            order_clauses = (
                desc(FieldSubmission.updated_at),
                desc(FieldSubmission.submitted_at),
            )
        elif order_mode == "submitted_at":
            order_clauses = (desc(FieldSubmission.submitted_at),)
        else:
            order_clauses = (
                _SUBMISSION_URGENCY_ORDER,
                desc(FieldSubmission.submitted_at),
            )

        items = list(
            self._session.execute(
                select(FieldSubmission)
                .where(*filters)
                .order_by(*order_clauses)
                .offset(skip)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return items, total

    def add_contact_log(
        self, entry: SubmissionVerificationLog
    ) -> SubmissionVerificationLog:
        self._session.add(entry)
        self._session.flush()
        return entry

    def list_contact_logs(self, submission_id: UUID) -> list[SubmissionVerificationLog]:
        return list(
            self._session.execute(
                select(SubmissionVerificationLog)
                .where(SubmissionVerificationLog.submission_id == submission_id)
                .order_by(desc(SubmissionVerificationLog.created_at))
            )
            .scalars()
            .all()
        )

    def list_org_submissions_for_duplicate_scan(
        self,
        *,
        organization_id: UUID,
        allowed_branch_ids: frozenset[UUID] | None = None,
        limit: int = 80,
    ) -> list[FieldSubmission]:
        filters = [
            FieldSubmission.organization_id == organization_id,
            FieldSubmission.status != FieldSubmissionStatus.REJECTED.value,
        ]
        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return []
            filters.append(FieldSubmission.branch_id.in_(list(allowed_branch_ids)))
        return list(
            self._session.execute(
                select(FieldSubmission)
                .where(*filters)
                .order_by(desc(FieldSubmission.submitted_at))
                .limit(limit)
            )
            .scalars()
            .all()
        )

    def list_merged_duplicates_for_submission(
        self, primary_submission_id: UUID
    ) -> list[FieldSubmission]:
        return list(
            self._session.execute(
                select(FieldSubmission)
                .where(
                    FieldSubmission.duplicate_of_submission_id == primary_submission_id
                )
                .order_by(desc(FieldSubmission.submitted_at))
            )
            .scalars()
            .all()
        )

    def add_attachment(
        self, attachment: FieldSubmissionAttachment
    ) -> FieldSubmissionAttachment:
        self._session.add(attachment)
        self._session.flush()
        return attachment

    def get_attachment_by_id(
        self, attachment_id: UUID
    ) -> FieldSubmissionAttachment | None:
        return self._session.execute(
            select(FieldSubmissionAttachment).where(
                FieldSubmissionAttachment.id == attachment_id
            )
        ).scalar_one_or_none()

    # ------------------------------------------------------------------
    # Assessment Groups
    # ------------------------------------------------------------------

    def add_group(self, group: AssessmentGroup) -> AssessmentGroup:
        self._session.add(group)
        self._session.flush()
        return group

    def get_group_by_id(
        self, group_id: UUID, *, load_links: bool = True
    ) -> AssessmentGroup | None:
        stmt = select(AssessmentGroup).where(AssessmentGroup.id == group_id)
        if load_links:
            stmt = stmt.options(
                selectinload(AssessmentGroup.submission_links).selectinload(
                    AssessmentGroupSubmission.submission
                )
            )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_groups(
        self,
        *,
        organization_id: UUID,
        allowed_branch_ids: frozenset[UUID] | None = None,
        status: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> tuple[Sequence[AssessmentGroup], int]:
        filters = [AssessmentGroup.organization_id == organization_id]
        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return [], 0
            filters.append(AssessmentGroup.branch_id.in_(list(allowed_branch_ids)))
        if status:
            filters.append(AssessmentGroup.status == status)
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    AssessmentGroup.title.ilike(term),
                    AssessmentGroup.locality.ilike(term),
                )
            )

        total = int(
            self._session.execute(
                select(func.count(AssessmentGroup.id)).where(*filters)
            ).scalar_one()
        )
        items = list(
            self._session.execute(
                select(AssessmentGroup)
                .where(*filters)
                .options(
                    selectinload(AssessmentGroup.submission_links).selectinload(
                        AssessmentGroupSubmission.submission
                    )
                )
                .order_by(desc(AssessmentGroup.updated_at))
                .offset(skip)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return items, total

    def get_group_submission_link(
        self, group_id: UUID, submission_id: UUID
    ) -> AssessmentGroupSubmission | None:
        return self._session.execute(
            select(AssessmentGroupSubmission).where(
                AssessmentGroupSubmission.group_id == group_id,
                AssessmentGroupSubmission.submission_id == submission_id,
            )
        ).scalar_one_or_none()

    def add_group_submission_link(
        self, link: AssessmentGroupSubmission
    ) -> AssessmentGroupSubmission:
        self._session.add(link)
        self._session.flush()
        return link

    def delete_group_submission_link(self, link: AssessmentGroupSubmission) -> None:
        self._session.delete(link)
        self._session.flush()

    def delete_group(self, group: AssessmentGroup) -> None:
        self._session.delete(group)
        self._session.flush()

    def get_group_ids_for_submission(self, submission_id: UUID) -> list[UUID]:
        return list(
            self._session.execute(
                select(AssessmentGroupSubmission.group_id).where(
                    AssessmentGroupSubmission.submission_id == submission_id
                )
            )
            .scalars()
            .all()
        )

    def load_groups_for_submissions(
        self, submission_ids: set[UUID]
    ) -> dict[UUID, list[tuple[UUID, str]]]:
        if not submission_ids:
            return {}
        rows = self._session.execute(
            select(
                AssessmentGroupSubmission.submission_id,
                AssessmentGroup.id,
                AssessmentGroup.title,
            )
            .join(
                AssessmentGroup,
                AssessmentGroup.id == AssessmentGroupSubmission.group_id,
            )
            .where(AssessmentGroupSubmission.submission_id.in_(submission_ids))
            .order_by(AssessmentGroup.updated_at.desc())
        ).all()
        result: dict[UUID, list[tuple[UUID, str]]] = {}
        for sub_id, group_id, group_title in rows:
            result.setdefault(sub_id, []).append((group_id, group_title))
        return result

    # ------------------------------------------------------------------
    # Formal Community Needs (Drafts, Approvals, Approved Needs)
    # ------------------------------------------------------------------

    def get_internal_need_by_id(self, need_id: UUID) -> CommunityNeed | None:
        return self._session.execute(
            select(CommunityNeed)
            .where(CommunityNeed.id == need_id)
            .options(selectinload(CommunityNeed.collaborations))
        ).scalar_one_or_none()

    def list_internal_needs(
        self,
        *,
        organization_id: UUID,
        workflow_statuses: Sequence[str],
        allowed_branch_ids: frozenset[UUID] | None = None,
        urgency: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> tuple[Sequence[CommunityNeed], int]:
        filters = [
            CommunityNeed.submitting_organization_id == organization_id,
            CommunityNeed.visibility_scope == NeedVisibilityScope.NGO_INTERNAL.value,
            CommunityNeed.workflow_status.in_(list(workflow_statuses)),
        ]
        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return [], 0
            filters.append(CommunityNeed.branch_id.in_(list(allowed_branch_ids)))
        if urgency:
            filters.append(CommunityNeed.urgency == urgency)
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    CommunityNeed.title.ilike(term),
                    CommunityNeed.description.ilike(term),
                    CommunityNeed.locality.ilike(term),
                    CommunityNeed.city.ilike(term),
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
                .order_by(_NEED_URGENCY_ORDER, desc(CommunityNeed.updated_at))
                .offset(skip)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return items, total

    def load_source_submission_links(self, need_id: UUID) -> list[NeedSourceSubmission]:
        return list(
            self._session.execute(
                select(NeedSourceSubmission)
                .where(NeedSourceSubmission.need_id == need_id)
                .options(selectinload(NeedSourceSubmission.submission))
                .order_by(NeedSourceSubmission.linked_at.asc())
            )
            .scalars()
            .all()
        )

    def count_source_submissions_by_need(self, need_ids: set[UUID]) -> dict[UUID, int]:
        if not need_ids:
            return {}
        rows = self._session.execute(
            select(
                NeedSourceSubmission.need_id,
                func.count(NeedSourceSubmission.id),
            )
            .where(NeedSourceSubmission.need_id.in_(need_ids))
            .group_by(NeedSourceSubmission.need_id)
        ).all()
        return {nid: int(cnt) for nid, cnt in rows}

    def load_approval_records(self, need_id: UUID) -> list[NeedApprovalRecord]:
        return list(
            self._session.execute(
                select(NeedApprovalRecord)
                .where(NeedApprovalRecord.need_id == need_id)
                .order_by(NeedApprovalRecord.decided_at.asc())
            )
            .scalars()
            .all()
        )

    def load_approval_records_for_needs(
        self, need_ids: set[UUID]
    ) -> dict[UUID, list[NeedApprovalRecord]]:
        if not need_ids:
            return {}
        rows = list(
            self._session.execute(
                select(NeedApprovalRecord)
                .where(NeedApprovalRecord.need_id.in_(need_ids))
                .order_by(NeedApprovalRecord.decided_at.asc())
            )
            .scalars()
            .all()
        )
        grouped: dict[UUID, list[NeedApprovalRecord]] = {}
        for rec in rows:
            grouped.setdefault(rec.need_id, []).append(rec)
        return grouped

    def add_approval_record(self, record: NeedApprovalRecord) -> NeedApprovalRecord:
        self._session.add(record)
        self._session.flush()
        return record

    # ------------------------------------------------------------------
    # Collaboration Requests
    # ------------------------------------------------------------------

    def add_collaboration_request(
        self, req: NeedCollaborationRequest
    ) -> NeedCollaborationRequest:
        self._session.add(req)
        self._session.flush()
        return req

    def get_collaboration_request_by_id(
        self, request_id: UUID
    ) -> NeedCollaborationRequest | None:
        return self._session.execute(
            select(NeedCollaborationRequest).where(
                NeedCollaborationRequest.id == request_id
            )
        ).scalar_one_or_none()

    def list_collaboration_requests(
        self,
        *,
        organization_id: UUID,
        allowed_branch_ids: frozenset[UUID] | None = None,
        status: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> tuple[Sequence[NeedCollaborationRequest], int]:
        filters = [NeedCollaborationRequest.organization_id == organization_id]
        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return [], 0
            filters.append(
                NeedCollaborationRequest.branch_id.in_(list(allowed_branch_ids))
            )
        if status:
            filters.append(NeedCollaborationRequest.status == status)
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    NeedCollaborationRequest.title.ilike(term),
                    NeedCollaborationRequest.assistance_sought.ilike(term),
                )
            )

        total = int(
            self._session.execute(
                select(func.count(NeedCollaborationRequest.id)).where(*filters)
            ).scalar_one()
        )
        items = list(
            self._session.execute(
                select(NeedCollaborationRequest)
                .where(*filters)
                .order_by(desc(NeedCollaborationRequest.updated_at))
                .offset(skip)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return items, total

    def load_latest_collaboration_requests_by_source_need(
        self, need_ids: set[UUID]
    ) -> dict[UUID, NeedCollaborationRequest]:
        if not need_ids:
            return {}
        rows = list(
            self._session.execute(
                select(NeedCollaborationRequest)
                .where(NeedCollaborationRequest.source_need_id.in_(need_ids))
                .order_by(desc(NeedCollaborationRequest.created_at))
            )
            .scalars()
            .all()
        )
        result: dict[UUID, NeedCollaborationRequest] = {}
        for row in rows:
            if row.source_need_id not in result:
                result[row.source_need_id] = row
        return result

    # ------------------------------------------------------------------
    # Audit Logs
    # ------------------------------------------------------------------

    def add_audit_log(self, entry: NeedsOfficerAuditLog) -> NeedsOfficerAuditLog:
        self._session.add(entry)
        self._session.flush()
        return entry

    def list_need_lifecycle_audit_logs(
        self, need_id: UUID
    ) -> list[NeedLifecycleAuditLog]:
        return list(
            self._session.execute(
                select(NeedLifecycleAuditLog)
                .where(NeedLifecycleAuditLog.need_id == need_id)
                .order_by(NeedLifecycleAuditLog.created_at.asc())
            )
            .scalars()
            .all()
        )

    def list_audit_logs_for_entity(
        self, entity_type: AuditEntityType, entity_id: UUID, limit: int = 50
    ) -> list[NeedsOfficerAuditLog]:
        return list(
            self._session.execute(
                select(NeedsOfficerAuditLog)
                .where(
                    NeedsOfficerAuditLog.entity_type == entity_type.value,
                    NeedsOfficerAuditLog.entity_id == entity_id,
                )
                .order_by(desc(NeedsOfficerAuditLog.created_at))
                .limit(limit)
            )
            .scalars()
            .all()
        )

    def list_recent_audit_logs(
        self,
        organization_id: UUID,
        allowed_branch_ids: frozenset[UUID] | None = None,
        limit: int = 12,
    ) -> list[NeedsOfficerAuditLog]:
        filters = [NeedsOfficerAuditLog.organization_id == organization_id]
        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return []
            filters.append(NeedsOfficerAuditLog.branch_id.in_(list(allowed_branch_ids)))
        return list(
            self._session.execute(
                select(NeedsOfficerAuditLog)
                .where(*filters)
                .order_by(desc(NeedsOfficerAuditLog.created_at))
                .limit(limit)
            )
            .scalars()
            .all()
        )
