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
    NeedSourceType,
    NeedStatus,
    NeedUrgency,
)

_NEED_CATEGORY_VALUES = ", ".join(f"'{c.value}'" for c in NeedCategory)
_NEED_URGENCY_VALUES = ", ".join(f"'{u.value}'" for u in NeedUrgency)
_NEED_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in NeedStatus)
_NEED_SOURCE_TYPE_VALUES = ", ".join(f"'{s.value}'" for s in NeedSourceType)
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
        Index("ix_community_needs_status", "status"),
        Index("ix_community_needs_category", "category"),
        Index("ix_community_needs_urgency", "urgency"),
        Index("ix_community_needs_city", "city"),
        Index("ix_community_needs_state_province", "state_province"),
        Index("ix_community_needs_submitting_org_id", "submitting_organization_id"),
        Index("ix_community_needs_created_at", "created_at"),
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
