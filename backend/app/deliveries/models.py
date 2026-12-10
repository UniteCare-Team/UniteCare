"""SQLAlchemy 2.x ORM models for Stage F (Assistance Delivery & Verification)
and Stage G (Verified Need Impact Records).

Guarantees:
- Preserves direct provenance to CommunityNeed, NeedCollaboration, and optional VolunteerAssignment.
- Separates dispatch, delivery reporting, human verification, and verified impact.
- Never stores sensitive beneficiary PII or public storage URLs.
- Uses partial unique index `uq_need_impact_active_delivery` to make double-counting impossible.
- Preserves historical verification decisions and supports auditable reversals/corrections.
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
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.deliveries.enums import (
    DeliveryEvidenceKind,
    DeliveryEvidenceReviewStatus,
    DeliveryReportedOutcome,
    DeliveryStatus,
    DeliveryVerificationDecision,
)

_DELIVERY_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in DeliveryStatus)
_REPORTED_OUTCOME_VALUES = ", ".join(f"'{o.value}'" for o in DeliveryReportedOutcome)
_EVIDENCE_KIND_VALUES = ", ".join(f"'{k.value}'" for k in DeliveryEvidenceKind)
_EVIDENCE_REVIEW_VALUES = ", ".join(
    f"'{r.value}'" for r in DeliveryEvidenceReviewStatus
)
_VERIFICATION_DECISION_VALUES = ", ".join(
    f"'{d.value}'" for d in DeliveryVerificationDecision
)


def _utcnow() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class AssistanceDelivery(Base):
    """Operational assistance delivery linked to a Need, Collaboration, and optional Assignment."""

    __tablename__ = "assistance_deliveries"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({_DELIVERY_STATUS_VALUES})",
            name="ck_assistance_deliveries_status_valid",
        ),
        CheckConstraint(
            f"reported_outcome IS NULL OR reported_outcome IN ({_REPORTED_OUTCOME_VALUES})",
            name="ck_assistance_deliveries_reported_outcome_valid",
        ),
        CheckConstraint(
            "expected_quantity > 0",
            name="ck_assistance_deliveries_expected_qty_positive",
        ),
        CheckConstraint(
            "dispatched_quantity >= 0",
            name="ck_assistance_deliveries_dispatched_qty_nonneg",
        ),
        CheckConstraint(
            "reported_delivered_quantity IS NULL OR reported_delivered_quantity >= 0",
            name="ck_assistance_deliveries_reported_qty_nonneg",
        ),
        CheckConstraint(
            "verified_delivered_quantity >= 0",
            name="ck_assistance_deliveries_verified_qty_nonneg",
        ),
        CheckConstraint(
            "version >= 1",
            name="ck_assistance_deliveries_version_positive",
        ),
        Index("ix_assistance_deliveries_need_id", "need_id"),
        Index("ix_assistance_deliveries_collab_id", "collaboration_id"),
        Index("ix_assistance_deliveries_assignment_id", "volunteer_assignment_id"),
        Index("ix_assistance_deliveries_org_status", "organization_id", "status"),
        Index("ix_assistance_deliveries_branch_id", "branch_id"),
        Index("ix_assistance_deliveries_code", "delivery_code", unique=True),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    delivery_code: Mapped[str] = mapped_column(String(40), nullable=False)

    need_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    collaboration_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("need_collaborations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    volunteer_assignment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("volunteer_assignments.id", ondelete="SET NULL"),
        nullable=True,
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

    category: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)

    expected_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    dispatched_quantity: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default=text("0")
    )
    reported_delivered_quantity: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    verified_delivered_quantity: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default=text("0")
    )

    reported_outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=DeliveryStatus.DRAFT.value,
        server_default=text(f"'{DeliveryStatus.DRAFT.value}'"),
    )

    additional_evidence_requested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    evidence_request_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    dispatch_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    dispute_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    dispatched_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reported_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cancelled_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    dispatch_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivery_report_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verification_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    evidence_items: Mapped[list[DeliveryEvidence]] = relationship(
        "DeliveryEvidence",
        back_populates="delivery",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DeliveryEvidence.created_at",
    )
    verifications: Mapped[list[DeliveryVerification]] = relationship(
        "DeliveryVerification",
        back_populates="delivery",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DeliveryVerification.created_at",
    )


class DeliveryEvidence(Base):
    """Private delivery proof artifact stored behind authenticated backend access."""

    __tablename__ = "delivery_evidence"
    __table_args__ = (
        CheckConstraint(
            f"evidence_kind IN ({_EVIDENCE_KIND_VALUES})",
            name="ck_delivery_evidence_kind_valid",
        ),
        CheckConstraint(
            f"review_status IN ({_EVIDENCE_REVIEW_VALUES})",
            name="ck_delivery_evidence_review_status_valid",
        ),
        CheckConstraint(
            "file_size_bytes > 0",
            name="ck_delivery_evidence_size_positive",
        ),
        Index("ix_delivery_evidence_delivery_id", "delivery_id"),
        Index("ix_delivery_evidence_org_id", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    delivery_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assistance_deliveries.id", ondelete="CASCADE"),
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
    evidence_kind: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=DeliveryEvidenceKind.CONFIRMATION_DOCUMENT.value,
        server_default=text(f"'{DeliveryEvidenceKind.CONFIRMATION_DOCUMENT.value}'"),
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(128), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(500), nullable=True)

    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=DeliveryEvidenceReviewStatus.PENDING.value,
        server_default=text(f"'{DeliveryEvidenceReviewStatus.PENDING.value}'"),
    )
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    delivery: Mapped[AssistanceDelivery] = relationship(
        "AssistanceDelivery", back_populates="evidence_items"
    )


class DeliveryVerification(Base):
    """Immutable human officer verification, rejection, dispute, or reversal decision."""

    __tablename__ = "delivery_verifications"
    __table_args__ = (
        CheckConstraint(
            f"decision IN ({_VERIFICATION_DECISION_VALUES})",
            name="ck_delivery_verifications_decision_valid",
        ),
        CheckConstraint(
            "verified_quantity >= 0",
            name="ck_delivery_verifications_qty_nonneg",
        ),
        Index("ix_delivery_verifications_delivery_id", "delivery_id", "created_at"),
        Index("ix_delivery_verifications_org_id", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    delivery_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assistance_deliveries.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    verifier_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    verifier_role: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(40), nullable=False)
    resulting_status: Mapped[str] = mapped_column(String(40), nullable=False)
    verified_quantity: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default=text("0")
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_evidence_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    delivery: Mapped[AssistanceDelivery] = relationship(
        "AssistanceDelivery", back_populates="verifications"
    )


class NeedImpactRecord(Base):
    """Verified, provenance-linked impact record derived strictly from human-verified deliveries."""

    __tablename__ = "need_impact_records"
    __table_args__ = (
        CheckConstraint(
            "verified_quantity > 0",
            name="ck_need_impact_records_qty_positive",
        ),
        Index("ix_need_impact_records_need_id", "need_id"),
        Index("ix_need_impact_records_collab_id", "collaboration_id"),
        Index("ix_need_impact_records_org_branch", "organization_id", "branch_id"),
        Index("ix_need_impact_records_category_verified", "category", "verified_at"),
        Index(
            "uq_need_impact_active_delivery",
            "delivery_id",
            unique=True,
            postgresql_where=text("is_reversed IS FALSE"),
            sqlite_where=text("is_reversed = 0"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    need_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    collaboration_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("need_collaborations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    delivery_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assistance_deliveries.id", ondelete="RESTRICT"),
        nullable=False,
    )
    verification_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("delivery_verifications.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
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
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    is_partial: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    delivered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    verified_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    is_reversed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    reversed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reversed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reversal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    supersedes_record_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("need_impact_records.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )


class DeliveryAuditLog(Base):
    """Immutable audit log capturing every delivery, evidence, verification, and impact event."""

    __tablename__ = "delivery_audit_logs"
    __table_args__ = (
        Index("ix_delivery_audit_logs_delivery_created", "delivery_id", "created_at"),
        Index("ix_delivery_audit_logs_need_created", "need_id", "created_at"),
        Index("ix_delivery_audit_logs_org_created", "organization_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    delivery_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assistance_deliveries.id", ondelete="CASCADE"),
        nullable=False,
    )
    need_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("community_needs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    collaboration_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("need_collaborations.id", ondelete="RESTRICT"),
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
    actor_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    from_state: Mapped[str | None] = mapped_column(String(40), nullable=True)
    to_state: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, server_default=text("'{}'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
