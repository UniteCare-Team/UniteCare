"""Domain enumerations for organizations and branches in UniteCare.

Defines lifecycle status, verification standing, categories, and branch operational states.
"""

from enum import StrEnum


class OrganizationStatus(StrEnum):
    """Lifecycle status of an organization."""

    ACTIVE = "active"
    PENDING = "pending"
    SUSPENDED = "suspended"
    INACTIVE = "inactive"


class VerificationStatus(StrEnum):
    """Verification standing of an NGO organization."""

    UNVERIFIED = "unverified"
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class OrganizationCategory(StrEnum):
    """Operational / humanitarian category of an NGO organization."""

    DISASTER_RELIEF = "disaster_relief"
    HEALTHCARE = "healthcare"
    EDUCATION = "education"
    CHILD_WELFARE = "child_welfare"
    COMMUNITY_DEVELOPMENT = "community_development"
    FOOD_AND_NUTRITION = "food_and_nutrition"
    HOUSING_AND_SHELTER = "housing_and_shelter"
    ENVIRONMENT = "environment"
    OTHER = "other"


class BranchOperationalStatus(StrEnum):
    """Operational status of an individual organization branch."""

    ACTIVE = "active"
    STANDBY = "standby"
    TEMPORARILY_CLOSED = "temporarily_closed"
    INACTIVE = "inactive"
