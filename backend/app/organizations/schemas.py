"""Pydantic v2 validation and serialization schemas for Organizations and Branches (WP6-A)."""

import re
from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
)

_SLUG_REGEX = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_BRANCH_CODE_REGEX = re.compile(r"^[A-Za-z0-9_-]{2,64}$")


# ==============================================================================
# Organization Schemas
# ==============================================================================


class OrganizationBaseSchema(BaseModel):
    """Shared fields for Organization input validation."""

    name: str = Field(
        ...,
        min_length=2,
        max_length=255,
        description="Legal or primary name of the organization",
    )
    display_name: str | None = Field(
        default=None, max_length=255, description="Optional public display/trading name"
    )
    category: OrganizationCategory = Field(
        default=OrganizationCategory.COMMUNITY_DEVELOPMENT,
        description="Humanitarian domain category",
    )
    description: str | None = Field(
        default=None, description="Detailed organization summary"
    )
    mission_statement: str | None = Field(
        default=None, description="Official organizational mission statement"
    )
    contact_email: str | None = Field(
        default=None, max_length=320, description="Official contact email"
    )
    contact_phone: str | None = Field(
        default=None, max_length=32, description="Official contact phone number"
    )
    website_url: str | None = Field(
        default=None, max_length=512, description="Official website URL"
    )
    address_line1: str | None = Field(
        default=None, max_length=255, description="Headquarters street address line 1"
    )
    address_line2: str | None = Field(
        default=None, max_length=255, description="Headquarters street address line 2"
    )
    city: str | None = Field(
        default=None, max_length=100, description="Headquarters city"
    )
    state_province: str | None = Field(
        default=None, max_length=100, description="State or province"
    )
    postal_code: str | None = Field(
        default=None, max_length=32, description="Postal or ZIP code"
    )
    country_code: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="ISO 2-letter country code",
    )
    operating_areas: str | None = Field(
        default=None, description="Regions or operating districts served"
    )
    jurisdiction: str | None = Field(
        default=None, max_length=100, description="Legal operating jurisdiction"
    )

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().upper()
            if len(clean) != 2:
                raise ValueError(
                    "Country code must be exactly 2 characters (ISO 3166-1 alpha-2)."
                )
            return clean
        return None

    @field_validator("contact_email")
    @classmethod
    def validate_contact_email(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().lower()
            if "@" not in clean or "." not in clean.split("@")[-1]:
                raise ValueError("Invalid contact email format.")
            return clean
        return None


class OrganizationCreate(OrganizationBaseSchema):
    """Schema for creating a new organization."""

    slug: str | None = Field(
        default=None,
        max_length=100,
        description="Unique URL slug; auto-generated from name if omitted",
    )
    registration_number: str | None = Field(
        default=None, max_length=100, description="Legal registration/charity number"
    )
    tax_identifier: str | None = Field(
        default=None, max_length=100, description="Tax ID or exemption number"
    )
    registration_date: date | None = Field(
        default=None, description="Date of official registration"
    )

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().lower()
            if not _SLUG_REGEX.match(clean):
                raise ValueError(
                    "Slug must consist of lowercase alphanumeric characters and hyphens."
                )
            return clean
        return None


class OrganizationUpdate(BaseModel):
    """Schema for updating permitted organization operational profile fields.

    Protected legal identity and verification fields (legal name, status, verification_status,
    registration_number, tax_identifier) are intentionally excluded and forbidden.
    """

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=255)
    category: OrganizationCategory | None = None
    description: str | None = None
    mission_statement: str | None = None
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=32)
    website_url: str | None = Field(default=None, max_length=512)
    address_line1: str | None = Field(default=None, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    state_province: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    operating_areas: str | None = None
    jurisdiction: str | None = Field(default=None, max_length=100)

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().upper()
            if len(clean) != 2:
                raise ValueError("Country code must be exactly 2 characters.")
            return clean
        return None

    @field_validator("contact_email")
    @classmethod
    def validate_contact_email(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().lower()
            if "@" not in clean or "." not in clean.split("@")[-1]:
                raise ValueError("Invalid contact email format.")
            return clean
        return None


class OrganizationCapabilities(BaseModel):
    """Server-computed UI capabilities for an organization context."""

    can_view_branches: bool = False
    can_create_branches: bool = False
    can_update_profile: bool = False
    can_view_full_summary: bool = False


class OrganizationResponse(BaseModel):
    """Complete public Organization response model."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    display_name: str | None = None
    slug: str
    category: str
    description: str | None = None
    mission_statement: str | None = None
    registration_number: str | None = None
    tax_identifier: str | None = None
    registration_date: date | None = None
    status: str
    verification_status: str
    verified_at: datetime | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    website_url: str | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    state_province: str | None = None
    postal_code: str | None = None
    country_code: str | None = None
    operating_areas: str | None = None
    jurisdiction: str | None = None
    created_at: datetime
    updated_at: datetime
    capabilities: OrganizationCapabilities | None = None


class BranchStatusBreakdown(BaseModel):
    """Operational status breakdown for organization branches."""

    active: int = 0
    standby: int = 0
    temporarily_closed: int = 0
    inactive: int = 0
    total: int = 0


class OrganizationSummaryResponse(BaseModel):
    """Organizational summary providing operational metrics and HQ context."""

    organization: OrganizationResponse
    branch_counts: BranchStatusBreakdown
    has_headquarters: bool
    headquarters_city: str | None = None


class OrganizationListResponse(BaseModel):
    """Paginated list of organizations."""

    items: list[OrganizationResponse]
    total: int
    skip: int
    limit: int


# ==============================================================================
# Branch Schemas
# ==============================================================================


class BranchBaseSchema(BaseModel):
    """Base fields for Branch validation."""

    name: str = Field(
        ..., min_length=2, max_length=255, description="Name of the branch office"
    )
    branch_code: str = Field(
        ...,
        min_length=2,
        max_length=64,
        description="Unique code within organization (e.g. BR-KOL-01)",
    )
    is_headquarters: bool = Field(
        default=False,
        description="Whether this branch serves as organizational headquarters",
    )
    contact_email: str | None = Field(
        default=None, max_length=320, description="Branch email"
    )
    contact_phone: str | None = Field(
        default=None, max_length=32, description="Branch phone"
    )
    address_line1: str | None = Field(
        default=None, max_length=255, description="Street address"
    )
    address_line2: str | None = Field(
        default=None, max_length=255, description="Suite / unit"
    )
    city: str | None = Field(default=None, max_length=100, description="City")
    state_province: str | None = Field(
        default=None, max_length=100, description="State / Province"
    )
    postal_code: str | None = Field(
        default=None, max_length=32, description="Postal / ZIP code"
    )
    country_code: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="ISO 2-letter country code",
    )
    latitude: float | None = Field(
        default=None, ge=-90.0, le=90.0, description="Latitude coordinate (-90 to +90)"
    )
    longitude: float | None = Field(
        default=None,
        ge=-180.0,
        le=180.0,
        description="Longitude coordinate (-180 to +180)",
    )
    coverage_area: str | None = Field(
        default=None, max_length=255, description="Service coverage description"
    )

    @field_validator("branch_code")
    @classmethod
    def validate_branch_code(cls, v: str) -> str:
        clean = v.strip().upper()
        if not _BRANCH_CODE_REGEX.match(clean):
            raise ValueError(
                "Branch code must be 2-64 alphanumeric characters, underscores, or hyphens."
            )
        return clean

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().upper()
            if len(clean) != 2:
                raise ValueError("Country code must be exactly 2 characters.")
            return clean
        return None

    @field_validator("contact_email")
    @classmethod
    def validate_contact_email(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().lower()
            if "@" not in clean or "." not in clean.split("@")[-1]:
                raise ValueError("Invalid contact email format.")
            return clean
        return None


class BranchCreate(BranchBaseSchema):
    """Schema for creating a branch."""

    operational_status: BranchOperationalStatus = Field(
        default=BranchOperationalStatus.ACTIVE,
        description="Initial operational status",
    )


class BranchUpdate(BaseModel):
    """Schema for updating permitted branch information."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=255)
    branch_code: str | None = Field(default=None, min_length=2, max_length=64)
    is_headquarters: bool | None = None
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=32)
    address_line1: str | None = Field(default=None, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    state_province: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    coverage_area: str | None = Field(default=None, max_length=255)

    @field_validator("branch_code")
    @classmethod
    def validate_branch_code(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().upper()
            if not _BRANCH_CODE_REGEX.match(clean):
                raise ValueError(
                    "Branch code must be 2-64 alphanumeric characters, underscores, or hyphens."
                )
            return clean
        return None

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().upper()
            if len(clean) != 2:
                raise ValueError("Country code must be exactly 2 characters.")
            return clean
        return None

    @field_validator("contact_email")
    @classmethod
    def validate_contact_email(cls, v: str | None) -> str | None:
        if v:
            clean = v.strip().lower()
            if "@" not in clean or "." not in clean.split("@")[-1]:
                raise ValueError("Invalid contact email format.")
            return clean
        return None


class BranchStatusUpdate(BaseModel):
    """Schema for modifying branch operational status."""

    operational_status: BranchOperationalStatus = Field(
        ...,
        description="Target operational status",
    )


class BranchCapabilities(BaseModel):
    """Server-computed UI capabilities for a specific branch."""

    can_update: bool = False
    can_manage_structural_fields: bool = False
    allowed_status_transitions: list[str] = Field(default_factory=list)


class BranchResponse(BaseModel):
    """Complete public Branch response model."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    branch_code: str
    is_headquarters: bool
    operational_status: str
    contact_email: str | None = None
    contact_phone: str | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    state_province: str | None = None
    postal_code: str | None = None
    country_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    coverage_area: str | None = None
    created_at: datetime
    updated_at: datetime
    capabilities: BranchCapabilities | None = None


class BranchListResponse(BaseModel):
    """Paginated list of branches."""

    items: list[BranchResponse]
    total: int
    skip: int
    limit: int
