"""SQLAlchemy ORM models for NGO Governance, Ownership, and Invitations (WP6-C).

Follows SQLAlchemy 2.0 declarative standards with typed mappings (Mapped, mapped_column),
strict UUID primary keys, UTC timezone-aware datetimes, and audit preservation.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.governance.enums import (
    ApprovalDecision,
    ApprovalMode,
    ApprovalType,
    InvitationStatus,
    MembershipRequestStatus,
    OwnerStatus,
    TransferStatus,
)


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class OrganizationOwner(Base):
    """Represents legal or designated ownership of an NGO.

    An NGO may have multiple concurrent owners. Ownership grants governance authority,
    subject to platform verification and internal governance policies.
    """

    __tablename__ = "organization_owners"

    __table_args__ = (
        Index(
            "ix_org_owners_org_user_active",
            "organization_id",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index("ix_org_owners_org_id", "organization_id"),
        Index("ix_org_owners_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    is_primary_representative: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default=OwnerStatus.ACTIVE.value,
        nullable=False,
        index=True,
    )
    appointed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    appointed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    removed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    removed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    removal_reason: Mapped[str | None] = mapped_column(
        String(255),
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
        onupdate=_utcnow,
        default=_utcnow,
    )

    # Relationships
    user = relationship("UserAccount", foreign_keys=[user_id])
    appointed_by = relationship("UserAccount", foreign_keys=[appointed_by_user_id])
    removed_by = relationship("UserAccount", foreign_keys=[removed_by_user_id])

    @property
    def is_active(self) -> bool:
        """Return True if this owner record is actively standing."""
        return self.status == OwnerStatus.ACTIVE.value and self.removed_at is None


class OrganizationAdminInvitation(Base):
    """Cryptographically protected invitation for an NGO Administrator or Owner."""

    __tablename__ = "organization_admin_invitations"

    __table_args__ = (
        Index("ix_org_invitations_org_id", "organization_id"),
        Index("ix_org_invitations_email", "recipient_email"),
        Index(
            "ix_org_invitations_pending_active",
            "organization_id",
            "recipient_email",
            postgresql_where=text("status = 'pending'"),
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
    )
    recipient_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    recipient_email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
    )
    intended_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    intended_role: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    scope_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )
    scope_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
    )
    invited_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default=InvitationStatus.PENDING.value,
        nullable=False,
        index=True,
    )
    personal_message: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    accepted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    rejected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    revocation_reason: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    resend_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    last_resent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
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
        onupdate=_utcnow,
        default=_utcnow,
    )

    # Relationships
    invited_by = relationship("UserAccount", foreign_keys=[invited_by_user_id])
    accepted_by = relationship("UserAccount", foreign_keys=[accepted_by_user_id])
    revoked_by = relationship("UserAccount", foreign_keys=[revoked_by_user_id])

    @property
    def is_pending(self) -> bool:
        """Return True if the invitation is currently pending."""
        return self.status == InvitationStatus.PENDING.value

    @property
    def is_expired(self) -> bool:
        """Return True if the invitation has passed its expiry timestamp."""
        exp = (
            self.expires_at
            if self.expires_at.tzinfo
            else self.expires_at.replace(tzinfo=UTC)
        )
        return _utcnow() >= exp


class OwnershipTransferRequest(Base):
    """Governed workflow for transferring or sharing NGO ownership."""

    __tablename__ = "ownership_transfer_requests"

    __table_args__ = (
        Index("ix_transfer_requests_org_id", "organization_id"),
        Index("ix_transfer_requests_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    current_owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    proposed_owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(64),
        default=TransferStatus.SUBMITTED.value,
        nullable=False,
        index=True,
    )
    policy_version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )
    approval_mode: Mapped[str] = mapped_column(
        String(32),
        default=ApprovalMode.SINGLE_APPROVER.value,
        nullable=False,
    )
    required_approvals: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )
    current_approval_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    rejected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    rejection_reason: Mapped[str | None] = mapped_column(
        String(500),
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
        onupdate=_utcnow,
        default=_utcnow,
    )

    # Relationships
    current_owner = relationship("UserAccount", foreign_keys=[current_owner_id])
    proposed_owner = relationship("UserAccount", foreign_keys=[proposed_owner_id])
    approvals: Mapped[list[GovernanceApproval]] = relationship(
        "GovernanceApproval",
        back_populates="transfer_request",
        cascade="all, delete-orphan",
        order_by="GovernanceApproval.created_at",
    )


class GovernanceApproval(Base):
    """Specific organizational or platform approval entry for a transfer request."""

    __tablename__ = "governance_approvals"

    __table_args__ = (
        Index(
            "ix_gov_approvals_request_approver",
            "transfer_request_id",
            "approver_user_id",
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    transfer_request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ownership_transfer_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    approval_type: Mapped[str] = mapped_column(
        String(32),
        default=ApprovalType.ORGANIZATION_OWNER.value,
        nullable=False,
        index=True,
    )
    approver_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    decision: Mapped[str] = mapped_column(
        String(32),
        default=ApprovalDecision.PENDING.value,
        nullable=False,
        index=True,
    )
    comments: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    # Relationships
    transfer_request = relationship(
        "OwnershipTransferRequest", back_populates="approvals"
    )
    approver = relationship("UserAccount", foreign_keys=[approver_user_id])


class OrganizationGovernancePolicy(Base):
    """Configuration governing ownership changes and major decisions."""

    __tablename__ = "organization_governance_policies"

    __table_args__ = (
        Index(
            "ix_gov_policies_org_active",
            "organization_id",
            unique=True,
            postgresql_where=text("is_active = true"),
            sqlite_where=text("is_active = 1"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    policy_version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )
    approval_mode: Mapped[str] = mapped_column(
        String(32),
        default=ApprovalMode.SINGLE_APPROVER.value,
        nullable=False,
    )
    quorum_percentage: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    min_approvers: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )
    require_platform_admin_approval: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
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
        onupdate=_utcnow,
        default=_utcnow,
    )


class OrganizationGovernanceHistory(Base):
    """Immutable audit trail of ownership, governance, and administrator lifecycle actions."""

    __tablename__ = "organization_governance_history"

    __table_args__ = (
        Index("ix_gov_history_org_id", "organization_id"),
        Index("ix_gov_history_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    target_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    details: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )


class OrganizationOutboxEvent(Base):
    """Reliable outbox event storage for cross-system event publication."""

    __tablename__ = "organization_outbox_events"

    __table_args__ = (
        Index("ix_org_outbox_status", "status"),
        Index("ix_org_outbox_org_id", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    event_name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    schema_version: Mapped[str] = mapped_column(
        String(16),
        default="1.0",
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    entity_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    correlation_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    payload: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default="pending",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class OrganizationMembershipRequest(Base):
    """Self-service application to join an existing active NGO (Path A)."""

    __tablename__ = "organization_membership_requests"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'revoked', 'correction_requested')",
            name="ck_membership_request_status_valid",
        ),
        CheckConstraint(
            "requested_role IN ('ngo_hq_admin', 'branch_admin', 'department_operations_manager', 'finance_manager', 'needs_officer', 'field_coordinator', 'volunteer')",
            name="ck_membership_request_role_valid",
        ),
        Index("ix_org_membership_requests_org_id", "organization_id"),
        Index("ix_org_membership_requests_applicant_id", "applicant_user_id"),
        Index("ix_org_membership_requests_status", "status"),
        Index(
            "uq_org_membership_requests_pending_user",
            "organization_id",
            "applicant_user_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    applicant_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    applicant_full_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    applicant_email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True,
        index=True,
    )
    applicant_phone: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    requested_role: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="volunteer",
    )
    assigned_role: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    scope_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="organization",
    )
    scope_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default=MembershipRequestStatus.PENDING.value,
        nullable=False,
    )
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    decision_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    correction_notes: Mapped[str | None] = mapped_column(
        Text,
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
        onupdate=_utcnow,
        default=_utcnow,
    )

    applicant = relationship("UserAccount", foreign_keys=[applicant_user_id])
    reviewed_by = relationship("UserAccount", foreign_keys=[reviewed_by_user_id])
