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

from sqlalchemy import case, desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.identity.models import UserAccount
from app.needs.enums import NeedUrgency, NeedVisibilityScope, NeedWorkflowStatus
from app.needs.models import CommunityNeed
from app.needs_officer.enums import (
    AuditEntityType,
    FieldSubmissionStatus,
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
                }
            sub_filters.append(FieldSubmission.branch_id.in_(branch_list))
            need_filters.append(CommunityNeed.branch_id.in_(branch_list))

        sub_rows = self._session.execute(
            select(FieldSubmission.status, func.count(FieldSubmission.id))
            .where(*sub_filters)
            .where(
                FieldSubmission.status.in_(
                    [
                        FieldSubmissionStatus.SUBMITTED.value,
                        FieldSubmissionStatus.UNDER_REVIEW.value,
                        FieldSubmissionStatus.CLARIFICATION_REQUIRED.value,
                    ]
                )
            )
            .group_by(FieldSubmission.status)
        ).all()
        sub_counts = {st: int(cnt) for st, cnt in sub_rows}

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
                    ]
                )
            )
            .group_by(CommunityNeed.workflow_status)
        ).all()
        need_counts = {st: int(cnt) for st, cnt in need_rows}

        return {
            "new_submissions_awaiting_review": sub_counts.get(
                FieldSubmissionStatus.SUBMITTED.value, 0
            )
            + sub_counts.get(FieldSubmissionStatus.UNDER_REVIEW.value, 0),
            "drafts_in_progress": need_counts.get(NeedWorkflowStatus.DRAFT.value, 0)
            + need_counts.get(NeedWorkflowStatus.RETURNED_FOR_CORRECTION.value, 0),
            "needs_awaiting_approval": need_counts.get(
                NeedWorkflowStatus.PENDING_APPROVAL.value, 0
            )
            + need_counts.get(NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value, 0),
            "submissions_requiring_clarification": sub_counts.get(
                FieldSubmissionStatus.CLARIFICATION_REQUIRED.value, 0
            ),
        }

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
        urgency: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> tuple[Sequence[FieldSubmission], int]:
        filters = [FieldSubmission.organization_id == organization_id]

        if allowed_branch_ids is not None:
            if not allowed_branch_ids:
                return [], 0
            filters.append(FieldSubmission.branch_id.in_(list(allowed_branch_ids)))
        if status:
            filters.append(FieldSubmission.status == status)
        if urgency:
            filters.append(FieldSubmission.urgency == urgency)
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
        items = list(
            self._session.execute(
                select(FieldSubmission)
                .where(*filters)
                .order_by(_SUBMISSION_URGENCY_ORDER, desc(FieldSubmission.submitted_at))
                .offset(skip)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return items, total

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
