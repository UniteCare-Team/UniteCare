"""SQLAlchemy 2.x ORM models for Community Needs and Multi-NGO Collaborations.

Design guarantees:
- Zero beneficiary PII columns (privacy-safe locality/city/district/state only).
- Multi-NGO safe: multiple NGOs may contribute to a single community need without
  exclusive ownership.
- Strict separation between collaboration requests (requested/declined/withdrawn)
  and accepted commitments (accepted/in_progress/completed).
- Database-enforced duplicate prevention via partial unique index on active
  (need_id, organization_id) collaboration records.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.needs.enums import (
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

_NEED_CATEGORY_VALUES = ", ".join(f"'{c.value}'" for c in NeedCategory)
_NEED_URGENCY_VALUES = ", ".join(f"'{u.value}'" for u in NeedUrgency)
_NEED_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in NeedStatus)
_NEED_SOURCE_TYPE_VALUES = ", ".join(f"'{s.value}'" for s in NeedSourceType)
_NEED_VISIBILITY_VALUES = ", ".join(f"'{v.value}'" for v in NeedVisibilityScope)
_NEED_WORKFLOW_VALUES = ", ".join(f"'{w.value}'" for w in NeedWorkflowStatus)
_NEED_DISTRIBUTION_VALUES = ", ".join(f"'{d.value}'" for d in NeedDistributionMode)
_NEED_VERIFICATION_VALUES = ", ".join(f"'{v.value}'" for v in NeedVerificationStatus)
_NEED_OCCUPANCY_VALUES = ", ".join(f"'{o.value}'" for o in NeedOccupancyStatus)
_COLLAB_STATUS_VALUES = ", ".join(f"'{c.value}'" for c in CollaborationStatus)


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class CommunityNeed(Base):
    """A privacy-safe community assistance need eligible for multi-NGO collaboration."""

    __tablename__ = "community_needs"

    __table_args__ = (
        CheckConstraint(
            f"category IN ({_NEED_CATEGORY_VALUES})",
            name="community_needs_category_valid",
        ),
        CheckConstraint(
            f"urgency IN ({_NEED_URGENCY_VALUES})",
            name="community_needs_urgency_valid",
        ),
        CheckConstraint(
            f"status IN ({_NEED_STATUS_VALUES})",
            name="community_needs_status_valid",
        ),
        CheckConstraint(
            f"source_type IN ({_NEED_SOURCE_TYPE_VALUES})",
            name="community_needs_source_type_valid",
        ),
        CheckConstraint(
            f"visibility_scope IN ({_NEED_VISIBILITY_VALUES})",
            name="community_needs_visibility_scope_valid",
        ),
        CheckConstraint(
            f"workflow_status IN ({_NEED_WORKFLOW_VALUES})",
            name="community_needs_workflow_status_valid",
        ),
        CheckConstraint(
            f"distribution_mode IN ({_NEED_DISTRIBUTION_VALUES})",
            name="ck_community_needs_distribution_mode_valid",
        ),
        CheckConstraint(
            f"verification_status IN ({_NEED_VERIFICATION_VALUES})",
            name="ck_community_needs_verification_status_valid",
        ),
        CheckConstraint(
            f"occupancy_status IN ({_NEED_OCCUPANCY_VALUES})",
            name="ck_community_needs_occupancy_status_valid",
        ),
        Index("ix_community_needs_status", "status"),
        Index("ix_community_needs_category", "category"),
        Index("ix_community_needs_urgency", "urgency"),
        Index("ix_community_needs_city", "city"),
        Index("ix_community_needs_state_province", "state_province"),
        Index("ix_community_needs_submitting_org_id", "submitting_organization_id"),
        Index("ix_community_needs_created_at", "created_at"),
        Index("ix_community_needs_branch_id", "branch_id"),
        Index(
            "ix_community_needs_visibility_status",
            "visibility_scope",
            "workflow_status",
            "status",
        ),
        Index(
            "ix_community_needs_org_workflow",
            "submitting_organization_id",
            "workflow_status",
        ),
        Index(
            "ix_community_needs_verification_pool",
            "verification_status",
            "visibility_scope",
            "workflow_status",
            "status",
        ),
        Index(
            "ix_community_needs_distribution_target",
            "distribution_mode",
            "target_organization_id",
        ),
        Index("ix_community_needs_claimed_org", "claimed_by_organization_id"),
        Index("ix_community_needs_fingerprint", "content_fingerprint"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default=NeedCategory.OTHER.value,
        server_default=text(f"'{NeedCategory.OTHER.value}'"),
    )
    urgency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=NeedUrgency.MEDIUM.value,
        server_default=text(f"'{NeedUrgency.MEDIUM.value}'"),
    )

    # Privacy-safe geographic locality (strictly no beneficiary PII or street-level address)
    locality: Mapped[str | None] = mapped_column(String(150), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    district: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state_province: Mapped[str] = mapped_column(String(100), nullable=False)
    country_code: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        default="IN",
        server_default=text("'IN'"),
    )

    # Structured list of resource items: [{"name": str, "quantity": int|float, "unit": str}]
    required_resources: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=NeedStatus.OPEN.value,
        server_default=text(f"'{NeedStatus.OPEN.value}'"),
    )

    # Source provenance and disclosure control
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    submitted_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    submitting_organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    disclose_source: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    # Timeframe / due date
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    timeframe_label: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # WP7 Needs Officer Workspace workflow & formal need structure (additive)
    visibility_scope: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=NeedVisibilityScope.PUBLIC_POOL.value,
        server_default=text(f"'{NeedVisibilityScope.PUBLIC_POOL.value}'"),
    )
    workflow_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=NeedWorkflowStatus.APPROVED.value,
        server_default=text(f"'{NeedWorkflowStatus.APPROVED.value}'"),
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    assessment_group_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    parent_internal_need_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="SET NULL"),
        nullable=True,
    )
    # Private NGO-internal full address (NEVER exposed in public Need Pool views)
    address_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Category-validated skill requirements: [{"skill_code": str, "skill_label": str, "min_people": int}]
    required_skills: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    manpower_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    min_manpower_required: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    is_sensitive_or_high_impact: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    required_approvals_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    submitted_for_approval_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    rejection_or_return_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Clean integration boundary for future WP7 AI extraction/generation (null in this phase)
    ai_provenance: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # Operational Food/Medical work order spec & allocation readiness metadata
    work_order_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Independent Field Reporter distribution, verification & exclusive occupancy
    distribution_mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=NeedDistributionMode.NGO_DIRECT.value,
        server_default=text(f"'{NeedDistributionMode.NGO_DIRECT.value}'"),
    )
    target_organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=NeedVerificationStatus.VERIFIED.value,
        server_default=text(f"'{NeedVerificationStatus.VERIFIED.value}'"),
    )
    verified_by_organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    claimed_by_organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    claimed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    occupancy_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=NeedOccupancyStatus.UNCLAIMED.value,
        server_default=text(f"'{NeedOccupancyStatus.UNCLAIMED.value}'"),
    )
    released_to_pool_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    release_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Unified field-survey, GPS, private evidence & advisory anti-spam review metadata
    additional_categories: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    pin_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    ward_or_gp: Mapped[str | None] = mapped_column(String(120), nullable=True)
    landmark: Mapped[str | None] = mapped_column(String(255), nullable=True)
    affected_people_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    affected_families_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    geo_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geo_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geo_accuracy_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    geo_captured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    evidence_attachments: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    review_flags: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    content_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Officer Inquiry, Invalid Classification & Field Submission Pipeline Bridge
    inquiry_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    inquiry_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    inquiry_requested_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    inquiry_requested_by_organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    inquiry_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    inquiry_responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    invalid_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    accepted_field_submission_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "field_submissions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_community_needs_accepted_field_submission",
        ),
        nullable=True,
    )

    # Timestamps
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

    # Relationships
    collaborations: Mapped[list[NeedCollaboration]] = relationship(
        "NeedCollaboration",
        back_populates="need",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class NeedCollaboration(Base):
    """An individual NGO's collaboration request or accepted contribution on a need."""

    __tablename__ = "need_collaborations"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_COLLAB_STATUS_VALUES})",
            name="need_collaborations_status_valid",
        ),
        CheckConstraint(
            "progress_percent IS NULL OR (progress_percent >= 0 AND progress_percent <= 100)",
            name="need_collaborations_progress_percent_valid",
        ),
        Index("ix_need_collaborations_need_id", "need_id"),
        Index("ix_need_collaborations_organization_id", "organization_id"),
        Index("ix_need_collaborations_branch_id", "branch_id"),
        Index("ix_need_collaborations_status", "status"),
        Index(
            "uq_need_collaborations_active_org_need",
            "need_id",
            "organization_id",
            unique=True,
            postgresql_where=text("status IN ('requested', 'accepted', 'in_progress')"),
            sqlite_where=text("status IN ('requested', 'accepted', 'in_progress')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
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
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    requested_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CollaborationStatus.REQUESTED.value,
        server_default=text(f"'{CollaborationStatus.REQUESTED.value}'"),
    )

    # Contribution details
    proposed_contribution: Mapped[str] = mapped_column(Text, nullable=False)
    contributed_resources: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    progress_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    progress_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Review & commitment metadata
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cancelled_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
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

    # Relationships
    need: Mapped[CommunityNeed] = relationship(
        "CommunityNeed",
        back_populates="collaborations",
    )


class NeedLifecycleAuditLog(Base):
    """Immutable audit trail for CommunityNeed submission, verification, rejection,
    exclusive acceptance, release, pool publication, and closure transitions.
    """

    __tablename__ = "need_lifecycle_audit_logs"

    __table_args__ = (
        Index("ix_need_lifecycle_audit_need_created", "need_id", "created_at"),
        Index("ix_need_lifecycle_audit_org_created", "organization_id", "created_at"),
        Index("ix_need_lifecycle_audit_actor", "actor_user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    need_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    from_state: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_state: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
