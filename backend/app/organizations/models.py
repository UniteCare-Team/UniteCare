"""SQLAlchemy ORM models for organizations and branches (WP6-A).

Follows SQLAlchemy 2.x declarative standards with typed mappings (Mapped, mapped_column),
strict PostgreSQL-friendly types, foreign-key constraints with RESTRICT delete behavior,
and composite uniqueness constraints.
"""

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)

_ORG_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in OrganizationStatus)
_VERIFICATION_STATUS_VALUES = ", ".join(f"'{v.value}'" for v in VerificationStatus)
_ORG_CATEGORY_VALUES = ", ".join(f"'{c.value}'" for c in OrganizationCategory)
_BRANCH_STATUS_VALUES = ", ".join(f"'{b.value}'" for b in BranchOperationalStatus)


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Organization(Base):
    """Central organizational entity representing an NGO."""

    __tablename__ = "organizations"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_ORG_STATUS_VALUES})",
            name="organizations_status_valid",
        ),
        CheckConstraint(
            f"verification_status IN ({_VERIFICATION_STATUS_VALUES})",
            name="organizations_verification_status_valid",
        ),
        CheckConstraint(
            f"category IN ({_ORG_CATEGORY_VALUES})",
            name="organizations_category_valid",
        ),
        Index("ix_organizations_status", "status"),
        Index("ix_organizations_verification_status", "verification_status"),
        Index("ix_organizations_category", "category"),
        Index("ix_organizations_registration_number", "registration_number"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    display_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    slug: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default=OrganizationCategory.COMMUNITY_DEVELOPMENT.value,
        server_default=text(f"'{OrganizationCategory.COMMUNITY_DEVELOPMENT.value}'"),
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    mission_statement: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Legal & Registration Details
    registration_number: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    tax_identifier: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    registration_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    # Lifecycle & Verification
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=OrganizationStatus.ACTIVE.value,
        server_default=text(f"'{OrganizationStatus.ACTIVE.value}'"),
    )
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.UNVERIFIED.value,
        server_default=text(f"'{VerificationStatus.UNVERIFIED.value}'"),
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Official Contact Details
    contact_email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True,
    )
    contact_phone: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    website_url: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )

    # Headquarters Address Details
    address_line1: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    address_line2: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    city: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    state_province: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    postal_code: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    country_code: Mapped[str | None] = mapped_column(
        String(2),
        nullable=True,
    )

    # Operational Scope
    operating_areas: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    jurisdiction: Mapped[str | None] = mapped_column(
        String(100),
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
    branches: Mapped[list[OrganizationBranch]] = relationship(
        "OrganizationBranch",
        back_populates="organization",
        cascade="save-update, merge",
        passive_deletes=True,
    )


class OrganizationBranch(Base):
    """Operational branch office belonging to an NGO organization."""

    __tablename__ = "organization_branches"

    __table_args__ = (
        CheckConstraint(
            f"operational_status IN ({_BRANCH_STATUS_VALUES})",
            name="organization_branches_operational_status_valid",
        ),
        UniqueConstraint(
            "organization_id",
            "branch_code",
            name="uq_organization_branches_org_branch_code",
        ),
        Index("ix_organization_branches_organization_id", "organization_id"),
        Index("ix_organization_branches_operational_status", "operational_status"),
        Index(
            "uq_org_branches_one_hq_per_org",
            "organization_id",
            unique=True,
            postgresql_where=text("is_headquarters = TRUE"),
            sqlite_where=text("is_headquarters = 1"),
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90.0 AND latitude <= 90.0)",
            name="ck_org_branches_latitude_valid",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180.0 AND longitude <= 180.0)",
            name="ck_org_branches_longitude_valid",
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
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    branch_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    is_headquarters: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    operational_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=BranchOperationalStatus.ACTIVE.value,
        server_default=text(f"'{BranchOperationalStatus.ACTIVE.value}'"),
    )

    # Contact Details
    contact_email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True,
    )
    contact_phone: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )

    # Location & Address
    address_line1: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    address_line2: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    city: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    state_province: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    postal_code: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    country_code: Mapped[str | None] = mapped_column(
        String(2),
        nullable=True,
    )

    # Geographic Coordinates & Coverage
    latitude: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    longitude: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    coverage_area: Mapped[str | None] = mapped_column(
        String(255),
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
    organization: Mapped[Organization] = relationship(
        "Organization",
        back_populates="branches",
    )
