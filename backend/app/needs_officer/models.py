"""SQLAlchemy 2.x ORM models for WP7 Needs Officer Workspace.

Reuses existing canonical entities:
- CommunityNeed & NeedCollaboration (app.needs.models) for formal Needs, My Active Needs, and Need Pool.
- Organization & OrganizationBranch (app.organizations.models) for multi-tenant & branch isolation.
- UserAccount & UserRoleGrant (app.identity.models) for authentication & RBAC.
- Private document storage (app.onboarding.storage / supabase_storage) for attachment file content.

Adds only the minimum tables genuinely required for the officer workflow:
1. ngo_need_approval_policies
2. field_submissions
3. field_submission_attachments
4. assessment_groups
5. assessment_group_submissions
6. need_source_submissions
7. need_approval_records
8. need_collaboration_requests
9. needs_officer_audit_logs
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.ai.enums import (
    ClusterEligibilityState,
    ContextVerificationStatus,
    MatchEligibilityState,
)
from app.database.base import Base
from app.needs.enums import NeedCategory, NeedUrgency
from app.needs_officer.enums import (
    AssessmentGroupStatus,
    AssistanceType,
    AttachmentKind,
    AuditEntityType,
    ClinicalReviewStatus,
    CollaborationRequestStatus,
    ContactChannel,
    ContactOutcome,
    ContactTargetRole,
    DuplicateReviewState,
    FieldSubmissionStatus,
    GroupOrigin,
    GroupSubmissionRelation,
    MatchingJobStatus,
    MatchingStatus,
    NeedApprovalDecision,
    NeedSourceLinkType,
    SimilarityConfidenceBand,
    SimilarityDecisionState,
    SubmissionVerificationState,
)

_URGENCY_VALUES = ", ".join(f"'{u.value}'" for u in NeedUrgency)
_CATEGORY_VALUES = ", ".join(f"'{c.value}'" for c in NeedCategory)
_SUBMISSION_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in FieldSubmissionStatus)
_VERIFICATION_STATE_VALUES = ", ".join(
    f"'{v.value}'" for v in SubmissionVerificationState
)
_DUPLICATE_REVIEW_VALUES = ", ".join(f"'{d.value}'" for d in DuplicateReviewState)
_CLINICAL_REVIEW_VALUES = ", ".join(f"'{c.value}'" for c in ClinicalReviewStatus)
_CONTACT_ROLE_VALUES = ", ".join(f"'{r.value}'" for r in ContactTargetRole)
_CONTACT_CHANNEL_VALUES = ", ".join(f"'{c.value}'" for c in ContactChannel)
_CONTACT_OUTCOME_VALUES = ", ".join(f"'{o.value}'" for o in ContactOutcome)
_ATTACHMENT_KIND_VALUES = ", ".join(f"'{k.value}'" for k in AttachmentKind)
_GROUP_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in AssessmentGroupStatus)
_GROUP_ORIGIN_VALUES = ", ".join(f"'{o.value}'" for o in GroupOrigin)
_MATCHING_STATUS_VALUES = ", ".join(f"'{m.value}'" for m in MatchingStatus)
_SIMILARITY_BAND_VALUES = ", ".join(f"'{b.value}'" for b in SimilarityConfidenceBand)
_SIMILARITY_DECISION_VALUES = ", ".join(f"'{d.value}'" for d in SimilarityDecisionState)
_AI_VERIFICATION_STATUS_VALUES = ", ".join(
    f"'{s}'"
    for s in (
        *(c.value for c in ContextVerificationStatus),
        "unavailable",
        "pending",
    )
)
_MATCH_ELIGIBILITY_STATE_VALUES = ", ".join(
    f"'{s.value}'" for s in MatchEligibilityState
)
_CLUSTER_ELIGIBILITY_STATE_VALUES = ", ".join(
    f"'{s.value}'" for s in ClusterEligibilityState
)
_CLUSTER_HUMAN_REVIEW_DECISION_VALUES = "'confirmed', 'rejected'"
_MATCHING_JOB_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in MatchingJobStatus)
_GROUP_REL_VALUES = ", ".join(f"'{r.value}'" for r in GroupSubmissionRelation)
_SOURCE_LINK_VALUES = ", ".join(f"'{t.value}'" for t in NeedSourceLinkType)
_APPROVAL_DECISION_VALUES = ", ".join(f"'{d.value}'" for d in NeedApprovalDecision)
_COLLAB_REQ_STATUS_VALUES = ", ".join(
    f"'{s.value}'" for s in CollaborationRequestStatus
)
_ASSISTANCE_TYPE_VALUES = ", ".join(f"'{a.value}'" for a in AssistanceType)
_AUDIT_ENTITY_VALUES = ", ".join(f"'{e.value}'" for e in AuditEntityType)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class NgoNeedApprovalPolicy(Base):
    """Per-NGO configurable approval policy for formal Community Needs."""

    __tablename__ = "ngo_need_approval_policies"

    __table_args__ = (
        CheckConstraint(
            "ordinary_required_approvers >= 1 AND ordinary_required_approvers <= 2",
            name="ck_need_policy_ordinary_approvers",
        ),
        CheckConstraint(
            "sensitive_required_approvers >= 1 AND sensitive_required_approvers <= 2",
            name="ck_need_policy_sensitive_approvers",
        ),
        CheckConstraint(
            "high_manpower_threshold IS NULL OR high_manpower_threshold >= 1",
            name="ck_need_policy_manpower_threshold",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    ordinary_required_approvers: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    sensitive_required_approvers: Mapped[int] = mapped_column(
        Integer, nullable=False, default=2, server_default=text("2")
    )
    require_additional_approval_for_critical: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    high_manpower_threshold: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=25, server_default=text("25")
    )
    allow_ngo_admin_additional_approval: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    allow_self_approval_ordinary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
        onupdate=_utcnow,
    )


class FieldSubmission(Base):
    """NGO-internal raw ground report submitted by NGO field workers/volunteers/coordinators."""

    __tablename__ = "field_submissions"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_SUBMISSION_STATUS_VALUES})",
            name="ck_field_submissions_status_valid",
        ),
        CheckConstraint(
            f"urgency IN ({_URGENCY_VALUES})",
            name="ck_field_submissions_urgency_valid",
        ),
        CheckConstraint(
            f"category IN ({_CATEGORY_VALUES})",
            name="ck_field_submissions_category_valid",
        ),
        CheckConstraint(
            f"verification_state IN ({_VERIFICATION_STATE_VALUES})",
            name="ck_field_submissions_verification_state_valid",
        ),
        CheckConstraint(
            f"duplicate_review_state IN ({_DUPLICATE_REVIEW_VALUES})",
            name="ck_field_submissions_duplicate_review_valid",
        ),
        CheckConstraint(
            f"clinical_review_status IN ({_CLINICAL_REVIEW_VALUES})",
            name="ck_field_submissions_clinical_review_valid",
        ),
        CheckConstraint(
            f"matching_status IN ({_MATCHING_STATUS_VALUES})",
            name="ck_field_submissions_matching_status_valid",
        ),
        CheckConstraint(
            "affected_people_count IS NULL OR affected_people_count >= 0",
            name="ck_field_submissions_people_nonneg",
        ),
        CheckConstraint(
            "affected_families_count IS NULL OR affected_families_count >= 0",
            name="ck_field_submissions_families_nonneg",
        ),
        Index("ix_field_submissions_org_status", "organization_id", "status"),
        Index(
            "ix_field_submissions_org_branch_status",
            "organization_id",
            "branch_id",
            "status",
        ),
        Index("ix_field_submissions_org_urgency", "organization_id", "urgency"),
        Index(
            "ix_field_submissions_org_submitted_at", "organization_id", "submitted_at"
        ),
        Index("ix_field_submissions_org_pin_code", "organization_id", "pin_code"),
        Index(
            "ix_field_submissions_org_matching_status",
            "organization_id",
            "matching_status",
        ),
        Index("ix_field_submissions_linked_need", "linked_need_id"),
        Index(
            "uq_field_submissions_source_community_need",
            "source_community_need_id",
            unique=True,
            postgresql_where=text("source_community_need_id IS NOT NULL"),
            sqlite_where=text("source_community_need_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    submitted_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    submitter_role: Mapped[str] = mapped_column(String(64), nullable=False)
    submitter_membership_ref: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    locality: Mapped[str | None] = mapped_column(String(150), nullable=True)
    pin_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    ward_or_gp: Mapped[str | None] = mapped_column(String(120), nullable=True)
    landmark: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    district: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state_province: Mapped[str] = mapped_column(String(100), nullable=False)
    country_code: Mapped[str] = mapped_column(
        String(2), nullable=False, default="IN", server_default=text("'IN'")
    )
    address_line: Mapped[str | None] = mapped_column(Text, nullable=True)

    affected_people_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    affected_families_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    beneficiary_family_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    urgency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=NeedUrgency.MEDIUM.value,
        server_default=text(f"'{NeedUrgency.MEDIUM.value}'"),
    )
    source_of_information: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    additional_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    additional_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=FieldSubmissionStatus.SUBMITTED.value,
        server_default=text(f"'{FieldSubmissionStatus.SUBMITTED.value}'"),
    )
    duplicate_of_submission_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("field_submissions.id", ondelete="SET NULL"),
        nullable=True,
    )
    duplicate_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    linked_need_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_follow_up: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    clarification_request_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    clarification_response_notes: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    clarification_responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Future WP7 AI extraction boundary (always None unless real extraction result stored)
    ai_extraction_result: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )

    # Operational domain, verification, duplicate, clinical & private contact fields
    category: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default=NeedCategory.OTHER.value,
        server_default=text(f"'{NeedCategory.OTHER.value}'"),
    )
    verification_state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SubmissionVerificationState.UNVERIFIED.value,
        server_default=text(f"'{SubmissionVerificationState.UNVERIFIED.value}'"),
    )
    duplicate_review_state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=DuplicateReviewState.PENDING_REVIEW.value,
        server_default=text(f"'{DuplicateReviewState.PENDING_REVIEW.value}'"),
    )
    clinical_review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ClinicalReviewStatus.NOT_REQUIRED.value,
        server_default=text(f"'{ClinicalReviewStatus.NOT_REQUIRED.value}'"),
    )
    clinical_review_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    clinical_review_requested_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    clinical_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    clinical_reviewer_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    beneficiary_contact_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    beneficiary_contact_phone: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )
    beneficiary_contact_email: Mapped[str | None] = mapped_column(
        String(320), nullable=True
    )
    domain_verification_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    # Continuous similarity matching & immutable source provenance fields
    normalized_matching_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    matching_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MatchingStatus.PENDING.value,
        server_default=text(f"'{MatchingStatus.PENDING.value}'"),
    )
    matching_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    original_submission_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    source_community_need_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="SET NULL"),
        nullable=True,
    )
    intake_provenance: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    additional_categories: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    geo_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geo_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geo_accuracy_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    geo_captured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
        onupdate=_utcnow,
    )

    attachments: Mapped[list[FieldSubmissionAttachment]] = relationship(
        "FieldSubmissionAttachment",
        back_populates="submission",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    contact_verification_logs: Mapped[list[SubmissionVerificationLog]] = relationship(
        "SubmissionVerificationLog",
        back_populates="submission",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class FieldSubmissionAttachment(Base):
    """Metadata for a privately stored form, document, photo, or geo-tagged photo."""

    __tablename__ = "field_submission_attachments"

    __table_args__ = (
        CheckConstraint(
            f"attachment_kind IN ({_ATTACHMENT_KIND_VALUES})",
            name="ck_field_submission_attachments_kind_valid",
        ),
        CheckConstraint(
            "file_size_bytes > 0",
            name="ck_field_submission_attachments_size_pos",
        ),
        Index("ix_field_submission_attachments_submission", "submission_id"),
        Index("ix_field_submission_attachments_org", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("field_submissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    uploaded_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    attachment_kind: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AttachmentKind.SUPPORTING_DOCUMENT.value,
        server_default=text(f"'{AttachmentKind.SUPPORTING_DOCUMENT.value}'"),
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Geo metadata stored strictly for private officer review on geo-tagged photos (never public)
    geo_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geo_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geo_captured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    geo_location_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_private: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    submission: Mapped[FieldSubmission] = relationship(
        "FieldSubmission",
        back_populates="attachments",
    )


class AssessmentGroup(Base):
    """Officer-controlled container relating multiple submissions describing a situation."""

    __tablename__ = "assessment_groups"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_GROUP_STATUS_VALUES})",
            name="ck_assessment_groups_status_valid",
        ),
        CheckConstraint(
            f"group_origin IN ({_GROUP_ORIGIN_VALUES})",
            name="ck_assessment_groups_origin_valid",
        ),
        CheckConstraint(
            f"cluster_eligibility_state IN ({_CLUSTER_ELIGIBILITY_STATE_VALUES})",
            name="ck_assessment_groups_eligibility_valid",
        ),
        CheckConstraint(
            f"ai_verification_status IS NULL OR ai_verification_status IN ({_AI_VERIFICATION_STATUS_VALUES})",
            name="ck_assessment_groups_ai_status_valid",
        ),
        CheckConstraint(
            f"human_review_decision IS NULL OR human_review_decision IN ({_CLUSTER_HUMAN_REVIEW_DECISION_VALUES})",
            name="ck_assessment_groups_human_review_decision_valid",
        ),
        Index("ix_assessment_groups_org_status", "organization_id", "status"),
        Index("ix_assessment_groups_org_branch", "organization_id", "branch_id"),
        Index("ix_assessment_groups_org_origin", "organization_id", "group_origin"),
        Index(
            "ix_assessment_groups_org_eligibility",
            "organization_id",
            "cluster_eligibility_state",
        ),
        Index(
            "ix_assessment_groups_verification_status",
            "ai_verification_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    locality: Mapped[str | None] = mapped_column(String(200), nullable=True)
    primary_pin_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    primary_landmark: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AssessmentGroupStatus.OPEN.value,
        server_default=text(f"'{AssessmentGroupStatus.OPEN.value}'"),
    )
    group_origin: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=GroupOrigin.OFFICER_CREATED.value,
        server_default=text(f"'{GroupOrigin.OFFICER_CREATED.value}'"),
    )
    is_finalized: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    finalized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finalized_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cluster_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    similarity_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    # Phase 4 AI group context verification, eligibility lifecycle, provenance & human review
    ai_verification_status: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )
    cluster_eligibility_state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ClusterEligibilityState.CANDIDATE_CLUSTER.value,
        server_default=text(f"'{ClusterEligibilityState.CANDIDATE_CLUSTER.value}'"),
    )
    ai_context_fingerprint: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    ai_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ai_verification_result: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    ai_verification_provenance: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    human_review_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    human_reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    human_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    human_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
        onupdate=_utcnow,
    )

    submission_links: Mapped[list[AssessmentGroupSubmission]] = relationship(
        "AssessmentGroupSubmission",
        back_populates="group",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class AssessmentGroupSubmission(Base):
    """Non-destructive link between an Assessment Group and a source Field Submission."""

    __tablename__ = "assessment_group_submissions"

    __table_args__ = (
        UniqueConstraint("group_id", "submission_id", name="uq_group_submission"),
        CheckConstraint(
            f"relation_type IN ({_GROUP_REL_VALUES})",
            name="ck_group_submission_relation_valid",
        ),
        Index("ix_assessment_group_submissions_group", "group_id"),
        Index("ix_assessment_group_submissions_submission", "submission_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    group_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_groups.id", ondelete="CASCADE"),
        nullable=False,
    )
    submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("field_submissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    relation_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=GroupSubmissionRelation.SUPPORTING.value,
        server_default=text(f"'{GroupSubmissionRelation.SUPPORTING.value}'"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    added_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    group: Mapped[AssessmentGroup] = relationship(
        "AssessmentGroup", back_populates="submission_links"
    )
    submission: Mapped[FieldSubmission] = relationship("FieldSubmission")


class NeedSourceSubmission(Base):
    """Preserves immutable provenance links from a formal CommunityNeed to FieldSubmissions."""

    __tablename__ = "need_source_submissions"

    __table_args__ = (
        UniqueConstraint("need_id", "submission_id", name="uq_need_source_submission"),
        CheckConstraint(
            f"link_type IN ({_SOURCE_LINK_VALUES})",
            name="ck_need_source_link_type_valid",
        ),
        Index("ix_need_source_submissions_need", "need_id"),
        Index("ix_need_source_submissions_submission", "submission_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    need_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="CASCADE"),
        nullable=False,
    )
    submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("field_submissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    link_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=NeedSourceLinkType.SOURCE_EVIDENCE.value,
        server_default=text(f"'{NeedSourceLinkType.SOURCE_EVIDENCE.value}'"),
    )
    linked_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    submission: Mapped[FieldSubmission] = relationship("FieldSubmission")


class NeedApprovalRecord(Base):
    """Immutable decision record for primary and additional Need approvals."""

    __tablename__ = "need_approval_records"

    __table_args__ = (
        CheckConstraint(
            f"decision IN ({_APPROVAL_DECISION_VALUES})",
            name="ck_need_approval_decision_valid",
        ),
        CheckConstraint(
            "step_number >= 1 AND step_number <= 2", name="ck_need_approval_step"
        ),
        Index("ix_need_approval_records_need", "need_id"),
        Index("ix_need_approval_records_org", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    need_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    step_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    approver_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approver_role: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    policy_applied: Mapped[str] = mapped_column(String(120), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )


class NeedCollaborationRequest(Base):
    """Public collaboration coordination object linked to an NGO's internal Need.

    Publishes a sanitized representation into the existing Need Pool (`pool_need_id`)
    while preserving strict privacy and NGO ownership on `source_need_id`.
    """

    __tablename__ = "need_collaboration_requests"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_COLLAB_REQ_STATUS_VALUES})",
            name="ck_collab_req_status_valid",
        ),
        CheckConstraint(
            f"assistance_type IN ({_ASSISTANCE_TYPE_VALUES})",
            name="ck_collab_req_assistance_type_valid",
        ),
        CheckConstraint(
            f"urgency IN ({_URGENCY_VALUES})",
            name="ck_collab_req_urgency_valid",
        ),
        CheckConstraint(
            "manpower_needed IS NULL OR manpower_needed >= 0",
            name="ck_collab_req_manpower_nonneg",
        ),
        Index("ix_collab_req_org_status", "organization_id", "status"),
        Index("ix_collab_req_source_need", "source_need_id"),
        Index("ix_collab_req_pool_need", "pool_need_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_need_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="CASCADE"),
        nullable=False,
    )
    pool_need_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="SET NULL"),
        nullable=True,
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    assistance_sought: Mapped[str] = mapped_column(Text, nullable=False)
    assistance_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AssistanceType.MIXED.value,
        server_default=text(f"'{AssistanceType.MIXED.value}'"),
    )
    requested_resources: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    requested_skills: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    manpower_needed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    urgency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=NeedUrgency.MEDIUM.value,
        server_default=text(f"'{NeedUrgency.MEDIUM.value}'"),
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CollaborationRequestStatus.DRAFT.value,
        server_default=text(f"'{CollaborationRequestStatus.DRAFT.value}'"),
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    published_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    issue_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    issue_raised_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
        onupdate=_utcnow,
    )


class NeedsOfficerAuditLog(Base):
    """Immutable audit trail for consequential Needs Officer Workspace actions."""

    __tablename__ = "needs_officer_audit_logs"

    __table_args__ = (
        CheckConstraint(
            f"entity_type IN ({_AUDIT_ENTITY_VALUES})",
            name="ck_needs_officer_audit_entity_valid",
        ),
        Index("ix_needs_officer_audit_org_created", "organization_id", "created_at"),
        Index(
            "ix_needs_officer_audit_entity",
            "entity_type",
            "entity_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    actor_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )


class SubmissionVerificationLog(Base):
    """Persisted beneficiary, reporter, and clinic contact verification log entry."""

    __tablename__ = "submission_verification_logs"

    __table_args__ = (
        CheckConstraint(
            f"contact_target_role IN ({_CONTACT_ROLE_VALUES})",
            name="ck_submission_verification_logs_role_valid",
        ),
        CheckConstraint(
            f"contact_channel IN ({_CONTACT_CHANNEL_VALUES})",
            name="ck_submission_verification_logs_channel_valid",
        ),
        CheckConstraint(
            f"contact_outcome IN ({_CONTACT_OUTCOME_VALUES})",
            name="ck_submission_verification_logs_outcome_valid",
        ),
        Index("ix_sub_verification_logs_submission", "submission_id", "created_at"),
        Index("ix_sub_verification_logs_org", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("field_submissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    contact_target_role: Mapped[str] = mapped_column(String(64), nullable=False)
    contact_channel: Mapped[str] = mapped_column(String(32), nullable=False)
    contact_outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    contacted_person_label: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    summary_notes: Mapped[str] = mapped_column(Text, nullable=False)
    actor_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    submission: Mapped[FieldSubmission] = relationship(
        "FieldSubmission",
        back_populates="contact_verification_logs",
    )


class SubmissionSimilarityMatch(Base):
    """Persisted pairwise similarity signals, explanations, and officer decisions.

    Pairs are stored in canonical order (source_submission_id < target_submission_id)
    unless target_group_id is set for a finalized-group review alert.
    """

    __tablename__ = "submission_similarity_matches"

    __table_args__ = (
        UniqueConstraint(
            "source_submission_id",
            "target_submission_id",
            name="uq_similarity_match_pair",
        ),
        CheckConstraint(
            f"confidence_band IN ({_SIMILARITY_BAND_VALUES})",
            name="ck_similarity_match_band_valid",
        ),
        CheckConstraint(
            f"decision_state IN ({_SIMILARITY_DECISION_VALUES})",
            name="ck_similarity_match_decision_valid",
        ),
        CheckConstraint(
            "similarity_score >= 0.0 AND similarity_score <= 1.0",
            name="ck_similarity_match_score_range",
        ),
        CheckConstraint(
            f"match_eligibility_state IN ({_MATCH_ELIGIBILITY_STATE_VALUES})",
            name="ck_similarity_match_eligibility_valid",
        ),
        CheckConstraint(
            f"ai_verification_status IS NULL OR ai_verification_status IN ({_AI_VERIFICATION_STATUS_VALUES})",
            name="ck_similarity_match_ai_status_valid",
        ),
        Index("ix_similarity_matches_org", "organization_id", "decision_state"),
        Index(
            "ix_similarity_matches_org_eligibility",
            "organization_id",
            "match_eligibility_state",
        ),
        Index(
            "ix_similarity_matches_verification_status",
            "ai_verification_status",
        ),
        Index("ix_similarity_matches_source", "source_submission_id"),
        Index("ix_similarity_matches_target", "target_submission_id"),
        Index("ix_similarity_matches_target_group", "target_group_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("field_submissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("field_submissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_group_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_groups.id", ondelete="SET NULL"),
        nullable=True,
    )
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence_band: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SimilarityConfidenceBand.LOW_SIMILARITY.value,
        server_default=text(f"'{SimilarityConfidenceBand.LOW_SIMILARITY.value}'"),
    )
    layer_scores: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    explanations: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    conflicts: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    decision_state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SimilarityDecisionState.SUGGESTED.value,
        server_default=text(f"'{SimilarityDecisionState.SUGGESTED.value}'"),
    )
    decided_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Phase 3: Task-specific AI context verification, eligibility lifecycle & provenance
    ai_verification_status: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )
    match_eligibility_state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MatchEligibilityState.CANDIDATE_RANKED.value,
        server_default=text(f"'{MatchEligibilityState.CANDIDATE_RANKED.value}'"),
    )
    ai_context_fingerprint: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    ai_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ai_verification_result: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    ai_verification_provenance: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
        onupdate=_utcnow,
    )


class SimilarityMatchingJob(Base):
    """Lightweight PostgreSQL-backed idempotent job queue for continuous matching."""

    __tablename__ = "similarity_matching_jobs"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_MATCHING_JOB_STATUS_VALUES})",
            name="ck_similarity_jobs_status_valid",
        ),
        Index("ix_similarity_jobs_status_sched", "status", "scheduled_at"),
        Index("ix_similarity_jobs_org_status", "organization_id", "status"),
        Index("ix_similarity_jobs_submission", "submission_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("field_submissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    trigger_reason: Mapped[str] = mapped_column(
        String(48), nullable=False, default="created"
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(128), nullable=False, unique=True
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=MatchingJobStatus.QUEUED.value,
        server_default=text(f"'{MatchingJobStatus.QUEUED.value}'"),
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default=text("3")
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
        onupdate=_utcnow,
    )
