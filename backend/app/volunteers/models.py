"""SQLAlchemy ORM models for Volunteer Onboarding Applications, Documents, Consents & Audit Events."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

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
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.volunteers.enums import (
    BackgroundCheckStatus,
    VolunteerApplicationStatus,
    VolunteerDocumentCategory,
    VolunteerOccupation,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class VolunteerApplication(Base):
    """Full structured volunteer application linked to canonical UserAccount, Organization, and Branch."""

    __tablename__ = "volunteer_applications"
    __table_args__ = (
        Index("ix_vol_apps_org_id", "organization_id"),
        Index("ix_vol_apps_branch_id", "branch_id"),
        Index("ix_vol_apps_user_id", "user_id"),
        Index("ix_vol_apps_status", "status"),
        Index("ix_vol_apps_primary_phone", "primary_phone"),
        Index("ix_vol_apps_application_code", "application_code", unique=True),
        Index("ix_vol_apps_tracking_token_hash", "tracking_token_hash", unique=True),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'under_review', "
            "'additional_info_requested', 'resubmitted', 'approved', 'rejected', 'withdrawn')",
            name="ck_vol_apps_status_valid",
        ),
        CheckConstraint(
            "background_check_status IN ('not_required', 'not_started', 'pending', "
            "'submitted', 'under_review', 'verified', 'rejected', 'expired')",
            name="ck_vol_apps_bg_check_status_valid",
        ),
        CheckConstraint(
            "occupation IN ('student', 'employed', 'self_employed', 'unemployed', 'retired', 'other')",
            name="ck_vol_apps_occupation_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_code: Mapped[str] = mapped_column(String(32), nullable=False)
    tracking_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)

    # Canonical identity & NGO/Branch scope (Section 1)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("organization_branches.id", ondelete="SET NULL"), nullable=True
    )

    # Section 2: Personal Information (Age is always derived server-side from date_of_birth)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    gender: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Section 3: Contact Information
    primary_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    whatsapp_same_as_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    whatsapp_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)

    # Section 4: Residential Address (designed for West Bengal & future global expansion)
    address_line: Mapped[str] = mapped_column(String(500), nullable=False)
    city_locality: Mapped[str] = mapped_column(String(128), nullable=False)
    district: Mapped[str] = mapped_column(String(128), nullable=False)
    state: Mapped[str] = mapped_column(
        String(128), nullable=False, default="West Bengal"
    )
    pin_code: Mapped[str] = mapped_column(String(32), nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False, default="India")

    # Section 5: Emergency Contact (Sensitive PII)
    emergency_contact_name: Mapped[str] = mapped_column(String(255), nullable=False)
    emergency_contact_relationship: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    emergency_contact_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    emergency_contact_alternate: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    # Section 6: Availability (Structured)
    availability_days: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    availability_time_slots: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    preferred_hours_per_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    availability_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Section 7: Areas of Interest
    areas_of_interest: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )

    # Section 8: Skills & Qualifications
    skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    qualifications: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )

    # Section 9: Occupation
    occupation: Mapped[str] = mapped_column(
        String(32), nullable=False, default=VolunteerOccupation.OTHER.value
    )
    occupation_details: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Section 10: Volunteering Experience
    has_prior_experience: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    experience_entries: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )

    # Section 11: Government Identity Document (FK to existing encrypted GovernmentIDDocument)
    government_id_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("government_id_documents.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Section 12: Background, Medical Safety & Safeguarding Checks
    background_check_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=BackgroundCheckStatus.NOT_STARTED.value,
    )
    background_check_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    background_check_updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    background_check_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    medical_safety_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    medical_info_consent_given: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    is_minor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    guardian_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    guardian_relationship: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    guardian_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    guardian_email: Mapped[str | None] = mapped_column(String(320), nullable=True)

    # Lifecycle & NGO Review
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VolunteerApplicationStatus.SUBMITTED.value,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    additional_info_request_reason: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    internal_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("organization_memberships.id", ondelete="SET NULL"),
        nullable=True,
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


class VolunteerApplicationDocument(Base):
    """Encrypted private supporting documents (qualifications, guardian consent, background docs)."""

    __tablename__ = "volunteer_application_documents"
    __table_args__ = (
        Index("ix_vol_app_docs_app_id", "application_id"),
        Index("ix_vol_app_docs_user_id", "user_id"),
        CheckConstraint(
            "category IN ('qualification', 'background_check', 'guardian_consent', 'other')",
            name="ck_vol_app_docs_category_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("volunteer_applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VolunteerDocumentCategory.QUALIFICATION.value,
    )
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    is_encrypted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    encryption_key_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )


class VolunteerConsentRecord(Base):
    """Versioned legal/privacy/safeguarding consent record for a volunteer applicant."""

    __tablename__ = "volunteer_consents"
    __table_args__ = (
        Index("ix_vol_consents_app_id", "application_id"),
        Index("ix_vol_consents_user_id", "user_id"),
        CheckConstraint(
            "consent_type IN ('volunteer_declaration', 'accuracy_declaration', "
            "'privacy_data_consent', 'document_processing_consent', "
            "'ngo_volunteer_terms', 'guardian_consent')",
            name="ck_vol_consents_type_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("volunteer_applications.id", ondelete="CASCADE"),
        nullable=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    consent_type: Mapped[str] = mapped_column(String(64), nullable=False)
    agreement_version: Mapped[str] = mapped_column(String(32), nullable=False)
    accepted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)


class VolunteerApplicationEvent(Base):
    """Immutable audit log of volunteer application status changes and review actions."""

    __tablename__ = "volunteer_application_events"
    __table_args__ = (
        Index("ix_vol_app_events_app_id", "application_id"),
        Index("ix_vol_app_events_org_id", "organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("volunteer_applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        server_default=func.now(),
        nullable=False,
    )
