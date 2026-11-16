"""SQLAlchemy ORM models for NGO Onboarding, Applicant Provisioning, and Verification (WP6-B)."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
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
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.database.base import Base
from app.onboarding.enums import (
    ApplicationStatus,
    CorrectionStatus,
    DocumentScanStatus,
    DocumentVerificationStatus,
    NgoCategory,
    VerificationStatus,
)


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class ApplicantEmailVerificationChallenge(Base):
    """Cryptographically secure email-verification challenge for self-registering applicants."""

    __tablename__ = "applicant_email_verifications"

    __table_args__ = (
        UniqueConstraint(
            "token_hash", name="uq_applicant_email_verifications_token_hash"
        ),
        Index(
            "ix_applicant_email_verifications_active",
            "token_hash",
            postgresql_where=text("consumed_at IS NULL"),
            sqlite_where=text("consumed_at IS NULL"),
        ),
        Index("ix_applicant_email_verifications_email", "email"),
        CheckConstraint("length(trim(token_hash)) > 0", name="token_hash_non_empty"),
        CheckConstraint("length(trim(email)) > 0", name="email_non_empty"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    phone: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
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

    @property
    def is_expired(self) -> bool:
        """Return True if the challenge has expired."""
        exp = self.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)
        return _utcnow() >= exp

    @property
    def is_consumed(self) -> bool:
        """Return True if challenge was already consumed."""
        return self.consumed_at is not None


class OrganizationApplication(Base):
    """Canonical NGO onboarding application holding wizard state and lifecycle status."""

    __tablename__ = "organization_applications"

    __table_args__ = (
        Index("ix_org_apps_applicant_user_id", "applicant_user_id"),
        Index("ix_org_apps_status", "status"),
        Index("ix_org_apps_reg_number", "registration_number"),
        Index("ix_org_apps_state_district", "state", "district"),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'under_review', 'correction_requested', 'approved', 'rejected', 'withdrawn')",
            name="ck_org_apps_status_valid",
        ),
        CheckConstraint(
            "verification_status IN ('not_submitted', 'pending', 'verified', 'reverification_required', 'revoked')",
            name="ck_org_apps_verification_status_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    applicant_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ApplicationStatus.DRAFT.value,
        server_default=text("'draft'"),
    )
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.NOT_SUBMITTED.value,
        server_default=text("'not_submitted'"),
    )
    current_revision_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )

    # Step 1: Legal Entity Info
    legal_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    ngo_category: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default=NgoCategory.SOCIETY.value,
        server_default=text("'society'"),
    )
    registration_number: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )
    registration_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    # Step 2: Contact & Registered Address (West Bengal / Kolkata defaults)
    official_email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
    )
    official_phone: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )
    website_url: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    address_line1: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    address_line2: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    city: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="Kolkata",
    )
    district: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="Kolkata",
    )
    state: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="West Bengal",
    )
    postal_code: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
    country: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="India",
    )

    # Step 3: Organizational Details
    mission_statement: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    assistance_categories: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    areas_of_operation: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    # Step 4: Primary Representative
    primary_representative_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    primary_representative_designation: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )
    primary_representative_email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
    )
    primary_representative_phone: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    # Rejection and linking
    rejection_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    previous_application_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_applications.id", ondelete="SET NULL"),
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
        onupdate=_utcnow,
        default=_utcnow,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    revisions: Mapped[list[ApplicationRevision]] = relationship(
        "ApplicationRevision",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationRevision.revision_number.desc()",
    )
    documents: Mapped[list[OrganizationDocument]] = relationship(
        "OrganizationDocument",
        back_populates="application",
        cascade="all, delete-orphan",
    )
    reviews: Mapped[list[OrganizationVerificationReview]] = relationship(
        "OrganizationVerificationReview",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="OrganizationVerificationReview.created_at.desc()",
    )
    correction_requests: Mapped[list[ApplicationCorrectionRequest]] = relationship(
        "ApplicationCorrectionRequest",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationCorrectionRequest.created_at.desc()",
    )
    duplicate_candidates: Mapped[list[DuplicateOrganizationCandidate]] = relationship(
        "DuplicateOrganizationCandidate",
        foreign_keys="[DuplicateOrganizationCandidate.application_id]",
        cascade="all, delete-orphan",
    )


class ApplicationRevision(Base):
    """Immutable snapshot of an application at submission or resubmission time."""

    __tablename__ = "application_revisions"

    __table_args__ = (
        UniqueConstraint(
            "application_id", "revision_number", name="uq_app_revisions_app_rev"
        ),
        Index("ix_app_revisions_application_id", "application_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_applications.id", ondelete="RESTRICT"),
        nullable=False,
    )
    revision_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    snapshot_data: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )
    submitted_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    submission_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    # Relationships
    application: Mapped[OrganizationApplication] = relationship(
        "OrganizationApplication",
        back_populates="revisions",
    )


class OrganizationDocument(Base):
    """Uploaded application compliance documents with private storage references."""

    __tablename__ = "organization_documents"

    __table_args__ = (
        Index("ix_org_docs_application_id", "application_id"),
        Index("ix_org_docs_doc_type", "document_type"),
        CheckConstraint(
            "document_type IN ('registration_certificate', 'pan_card', 'section_12a_80g', 'fcra_certificate', 'bylaws_trust_deed', 'address_proof', 'annual_report', 'other')",
            name="ck_org_docs_doc_type_valid",
        ),
        CheckConstraint(
            "scan_status IN ('pending', 'clean', 'flagged')",
            name="ck_org_docs_scan_status_valid",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected')",
            name="ck_org_docs_verif_status_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_applications.id", ondelete="RESTRICT"),
        nullable=False,
    )
    document_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    file_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    file_size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )
    mime_type: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )
    checksum_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    uploaded_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    scan_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=DocumentScanStatus.CLEAN.value,
        server_default=text("'clean'"),
    )
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=DocumentVerificationStatus.PENDING.value,
        server_default=text("'pending'"),
    )
    reviewer_notes: Mapped[str | None] = mapped_column(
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

    # Relationships
    application: Mapped[OrganizationApplication] = relationship(
        "OrganizationApplication",
        back_populates="documents",
    )


class OrganizationVerificationReview(Base):
    """Platform Admin verification review history record."""

    __tablename__ = "organization_verification_reviews"

    __table_args__ = (
        Index("ix_org_reviews_application_id", "application_id"),
        Index("ix_org_reviews_reviewer_id", "reviewer_user_id"),
        CheckConstraint(
            "decision IN ('approve', 'reject', 'request_correction')",
            name="ck_org_reviews_decision_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_applications.id", ondelete="RESTRICT"),
        nullable=False,
    )
    revision_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("application_revisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewer_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )
    decision_reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    review_checklist: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    # Relationships
    application: Mapped[OrganizationApplication] = relationship(
        "OrganizationApplication",
        back_populates="reviews",
    )


class ApplicationCorrectionRequest(Base):
    """Detailed request for applicant correction with itemized field/document issues."""

    __tablename__ = "application_correction_requests"

    __table_args__ = (
        Index("ix_app_corrections_application_id", "application_id"),
        CheckConstraint(
            "status IN ('pending', 'resolved')",
            name="ck_app_corrections_status_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_applications.id", ondelete="RESTRICT"),
        nullable=False,
    )
    revision_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("application_revisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewer_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_changes: Mapped[list[dict[str, str]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    general_comments: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CorrectionStatus.PENDING.value,
        server_default=text("'pending'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    application: Mapped[OrganizationApplication] = relationship(
        "OrganizationApplication",
        back_populates="correction_requests",
    )


class DuplicateOrganizationCandidate(Base):
    """Suspected duplicate organization or application signals flagged for human review."""

    __tablename__ = "duplicate_organization_candidates"

    __table_args__ = (Index("ix_dup_candidates_application_id", "application_id"),)

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_applications.id", ondelete="RESTRICT"),
        nullable=False,
    )
    matched_application_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_applications.id", ondelete="SET NULL"),
        nullable=True,
    )
    matched_organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    match_signals: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    confidence_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
    )
    is_reviewed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    reviewer_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolution_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
