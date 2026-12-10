"""SQLAlchemy ORM models for NGO memberships, volunteer invitations, KYC government IDs, worker profiles, field submissions, recovery authorizations, and idempotency."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.members.enums import (
    AccountCategory,
    GovernmentIDType,
    GovernmentIDVerificationStatus,
    MembershipStatus,
    SubmissionStatus,
    SubmissionUrgency,
    VolunteerAssignmentStatus,
    VolunteerInvitationStatus,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class OrganizationMembership(Base):
    """Canonical NGO and branch membership directory record."""

    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "organization_id",
            name="uq_org_memberships_user_org",
        ),
        Index("ix_org_memberships_org_id", "organization_id"),
        Index("ix_org_memberships_branch_id", "branch_id"),
        Index("ix_org_memberships_user_id", "user_id"),
        Index("ix_org_memberships_status", "status"),
        Index("ix_org_memberships_member_code", "member_code", unique=True),
        Index(
            "uq_org_memberships_one_active_primary_volunteer",
            "user_id",
            unique=True,
            postgresql_where=text(
                "role_code = 'volunteer' AND status = 'active' AND is_primary_ngo = true"
            ),
            sqlite_where=text(
                "role_code = 'volunteer' AND status = 'active' AND is_primary_ngo = 1"
            ),
        ),
        CheckConstraint(
            "status IN ('invited', 'registration_pending', 'membership_requested', "
            "'pending_approval', 'active', 'restricted', 'suspended', 'deactivated', 'removed')",
            name="ck_org_memberships_status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    member_code: Mapped[str] = mapped_column(String(32), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("organization_branches.id", ondelete="SET NULL"), nullable=True
    )
    role_code: Mapped[str] = mapped_column(
        String(64), nullable=False, default="volunteer"
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=MembershipStatus.PENDING_APPROVAL.value
    )
    is_primary_ngo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class VolunteerInvitation(Base):
    """Phone-first NGO volunteer invitation supporting new and existing UniteCare users."""

    __tablename__ = "volunteer_invitations"
    __table_args__ = (
        Index("ix_vol_invitations_org_id", "organization_id"),
        Index("ix_vol_invitations_branch_id", "branch_id"),
        Index("ix_vol_invitations_phone", "invitee_phone"),
        Index("ix_vol_invitations_code", "invite_code", unique=True),
        Index("ix_vol_invitations_status", "status"),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'redeemed', 'revoked', 'expired')",
            name="ck_vol_invitations_status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("organization_branches.id", ondelete="SET NULL"), nullable=True
    )
    invitee_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    invitee_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    invitee_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    existing_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    intended_role: Mapped[str] = mapped_column(
        String(64), nullable=False, default="volunteer"
    )
    invite_code: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_channel: Mapped[str] = mapped_column(
        String(32), nullable=False, default="sms"
    )
    delivery_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )
    resend_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_resent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=VolunteerInvitationStatus.PENDING.value
    )
    invited_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    redeemed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    redeemed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class GovernmentIDDocument(Base):
    """Private, encrypted government-issued ID document submitted by volunteers or independent workers."""

    __tablename__ = "government_id_documents"
    __table_args__ = (
        Index("ix_gov_id_docs_user_id", "user_id"),
        Index("ix_gov_id_docs_status", "verification_status"),
        CheckConstraint(
            "document_type IN ('masked_aadhaar', 'pan_card', 'voter_id', "
            "'driving_license', 'passport', 'other_govt_id')",
            name="ck_gov_id_doc_type_valid",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'approved', 'rejected', 'correction_requested')",
            name="ck_gov_id_status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    document_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default=GovernmentIDType.MASKED_AADHAAR.value
    )
    document_number_masked: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    document_number_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    front_storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    front_mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    front_file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    front_checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    back_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    back_mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    back_file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    back_checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_encrypted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    encryption_key_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=GovernmentIDVerificationStatus.PENDING.value,
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    retention_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class GovernmentIDAccessLog(Base):
    """Immutable audit trail for every authorized access or review of a government ID document."""

    __tablename__ = "government_id_access_logs"
    __table_args__ = (
        Index("ix_gov_id_access_doc_id", "document_id"),
        Index("ix_gov_id_access_actor_id", "actor_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("government_id_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class WorkerProfile(Base):
    """Registration profile and unique system-generated member code for Volunteers, Independent Workers, and Donors."""

    __tablename__ = "worker_profiles"
    __table_args__ = (
        Index("ix_worker_profiles_user_id", "user_id", unique=True),
        Index("ix_worker_profiles_member_code", "member_code", unique=True),
        CheckConstraint(
            "account_category IN ('volunteer', 'independent_worker', 'donor')",
            name="ck_worker_profiles_category_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    member_code: Mapped[str] = mapped_column(String(32), nullable=False)
    account_category: Mapped[str] = mapped_column(
        String(32), nullable=False, default=AccountCategory.VOLUNTEER.value
    )
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    profile_photo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    location_locality: Mapped[str | None] = mapped_column(String(150), nullable=True)
    location_district: Mapped[str | None] = mapped_column(String(128), nullable=True)
    skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    qualifications: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    languages: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    availability: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    availability_locked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    availability_lock_reason: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    manual_unavailable_reason: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    ai_assist_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    experience_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    role_specific_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    location_city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    location_state: Mapped[str | None] = mapped_column(String(128), nullable=True)
    location_postal_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    emergency_contact_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    emergency_contact_phone: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class VolunteerAssignment(Base):
    """NGO-dispatched assignment for an approved volunteer with backend-enforced availability locking."""

    __tablename__ = "volunteer_assignments"
    __table_args__ = (
        Index("ix_vol_assignments_user_status", "assigned_user_id", "status"),
        Index("ix_vol_assignments_org_status", "organization_id", "status"),
        Index("ix_vol_assignments_need_id", "need_id"),
        Index("ix_vol_assignments_collaboration_id", "collaboration_id"),
        Index(
            "uq_vol_assignments_active_need_user",
            "organization_id",
            "need_id",
            "assigned_user_id",
            unique=True,
            postgresql_where=text(
                "need_id IS NOT NULL AND status IN ('pending_acceptance', 'accepted', 'in_progress')"
            ),
            sqlite_where=text(
                "need_id IS NOT NULL AND status IN ('pending_acceptance', 'accepted', 'in_progress')"
            ),
        ),
        CheckConstraint(
            "urgency IN ('low', 'medium', 'high', 'critical')",
            name="ck_vol_assignments_urgency_valid",
        ),
        CheckConstraint(
            "status IN ('pending_acceptance', 'accepted', 'in_progress', "
            "'completed', 'declined', 'cancelled')",
            name="ck_vol_assignments_status_valid",
        ),
        CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name="ck_vol_assignments_progress_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("organization_branches.id", ondelete="SET NULL"), nullable=True
    )
    need_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("community_needs.id", ondelete="SET NULL"), nullable=True
    )
    collaboration_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("need_collaborations.id", ondelete="SET NULL"), nullable=True
    )
    assigned_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    location_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state_province: Mapped[str | None] = mapped_column(String(100), nullable=True)
    required_skills: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    urgency: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SubmissionUrgency.MEDIUM.value
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VolunteerAssignmentStatus.PENDING_ACCEPTANCE.value,
    )
    scheduled_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    coordinator_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    coordinator_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    coordinator_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completion_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completion_evidence: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    declined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    decline_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reassigned_from_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("volunteer_assignments.id", ondelete="SET NULL"),
        nullable=True,
    )
    reassignment_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class IndependentFieldReport(Base):
    """Independent field worker / social worker / reporter submission with multi-NGO selection."""

    __tablename__ = "independent_field_reports"
    __table_args__ = (
        Index("ix_ind_field_reports_reporter_id", "reporter_user_id"),
        Index("ix_ind_field_reports_status", "status"),
        CheckConstraint(
            "status IN ('submitted', 'under_review', 'verified', 'rejected', 'resolved')",
            name="ck_ind_field_reports_status_valid",
        ),
        CheckConstraint(
            "urgency IN ('low', 'medium', 'high', 'critical')",
            name="ck_ind_field_reports_urgency_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    reporter_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="other")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    urgency: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SubmissionUrgency.MEDIUM.value
    )
    selected_organization_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SubmissionStatus.SUBMITTED.value
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class RecoveryAuthorization(Base):
    """Auditable single-use authorization token for lost-phone account recovery."""

    __tablename__ = "recovery_authorizations"
    __table_args__ = (
        Index("ix_recovery_auth_user_id", "user_id"),
        Index("ix_recovery_auth_token_hash", "token_hash", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    authorized_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    new_phone_hint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class IdempotencyRecord(Base):
    """Server-side idempotency store preventing duplicate registrations, invitations, or requests."""

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint("idempotency_key", "scope", name="uq_idempotency_key_scope"),
        Index("ix_idempotency_key_scope", "idempotency_key", "scope"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    scope: Mapped[str] = mapped_column(String(64), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict] = mapped_column(JSON, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class MemberAuditLog(Base):
    """Immutable audit log of organization and branch member lifecycle events."""

    __tablename__ = "member_audit_logs"
    __table_args__ = (
        Index("ix_member_audit_org_id", "organization_id"),
        Index("ix_member_audit_membership_id", "membership_id"),
        Index("ix_member_audit_target_user_id", "target_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("organization_memberships.id", ondelete="SET NULL"),
        nullable=True,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    target_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )
