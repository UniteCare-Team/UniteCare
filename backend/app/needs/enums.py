"""Domain enumerations for Community Needs and Multi-NGO Collaborations."""

from enum import StrEnum


class NeedCategory(StrEnum):
    """Operational category of a community need (aligned with OrganizationCategory)."""

    DISASTER_RELIEF = "disaster_relief"
    HEALTHCARE = "healthcare"
    EDUCATION = "education"
    CHILD_WELFARE = "child_welfare"
    COMMUNITY_DEVELOPMENT = "community_development"
    FOOD_AND_NUTRITION = "food_and_nutrition"
    HOUSING_AND_SHELTER = "housing_and_shelter"
    ENVIRONMENT = "environment"
    OTHER = "other"


class NeedUrgency(StrEnum):
    """Urgency classification for triage and prioritization."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class NeedStatus(StrEnum):
    """Overall lifecycle status of a community need.

    Distinct from individual NGO collaboration/contribution statuses.
    """

    OPEN = "open"
    PARTIALLY_COMMITTED = "partially_committed"
    IN_PROGRESS = "in_progress"
    FULFILLED = "fulfilled"
    CLOSED = "closed"
    CANCELLED = "cancelled"

    @property
    def is_pool_eligible(self) -> bool:
        """Return True if NGOs may still view and request collaboration on this need."""
        return self in POOL_ELIGIBLE_NEED_STATUSES


class NeedSourceType(StrEnum):
    """Authorized UniteCare submission source for a community need."""

    NGO = "ngo"
    VOLUNTEER = "volunteer"
    INDEPENDENT_SOCIAL_WORKER = "independent_social_worker"
    FIELD_REPORTER = "field_reporter"
    PLATFORM_ADMIN = "platform_admin"


class NeedVisibilityScope(StrEnum):
    """Distinguishes NGO-internal verified Needs from cross-NGO Need Pool items."""

    PUBLIC_POOL = "public_pool"
    NGO_INTERNAL = "ngo_internal"


class NeedWorkflowStatus(StrEnum):
    """Formal approval workflow lifecycle for NGO Needs Officer prepared Needs."""

    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    AWAITING_ADDITIONAL_APPROVAL = "awaiting_additional_approval"
    RETURNED_FOR_CORRECTION = "returned_for_correction"
    APPROVED = "approved"
    REJECTED = "rejected"


class NeedDistributionMode(StrEnum):
    """How a community need was routed for NGO review and operational intake."""

    NGO_DIRECT = "ngo_direct"
    SPECIFIC_NGO = "specific_ngo"
    ALL_ELIGIBLE_NGOS = "all_eligible_ngos"


class NeedVerificationStatus(StrEnum):
    """Legitimacy verification state, strictly separate from operational acceptance."""

    UNVERIFIED = "unverified"
    UNDER_VERIFICATION = "under_verification"
    INQUIRY_REQUESTED = "inquiry_requested"
    VERIFIED = "verified"
    REJECTED = "rejected"


class ReporterInvalidCategory(StrEnum):
    """Structured invalidation categories for incoming independent reporter requests."""

    FRAUDULENT = "fraudulent"
    SPAM = "spam"
    DUPLICATE = "duplicate"
    FABRICATED = "fabricated"
    INSUFFICIENT_INFO = "insufficient_info"
    OUTSIDE_SCOPE = "outside_scope"
    OTHER = "other"


class NeedOccupancyStatus(StrEnum):
    """Operational responsibility / exclusive claim state for a verified community need."""

    UNCLAIMED = "unclaimed"
    CLAIMED = "claimed"
    IN_PROGRESS = "in_progress"
    RELEASED_TO_POOL = "released_to_pool"
    COMPLETED = "completed"


class CollaborationStatus(StrEnum):
    """Lifecycle status of an individual NGO's collaboration/contribution on a need.

    Request phase (NOT an active commitment):
    - REQUESTED: Submitted by an NGO; pending review/approval. Never auto-approved.
    - DECLINED: Request was declined during review.
    - WITHDRAWN: Requesting NGO withdrew its pending request.

    Active commitment phase (displayed in My Active Needs):
    - ACCEPTED: Collaboration request approved; NGO is committed.
    - IN_PROGRESS: NGO is actively delivering its contribution.
    - COMPLETED: NGO completed its committed contribution.
    - CANCELLED: NGO cancelled an accepted or in-progress commitment with audit reason.
    """

    REQUESTED = "requested"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"
    CANCELLED = "cancelled"

    @property
    def is_active_commitment(self) -> bool:
        """Return True if this record represents an accepted/active/completed NGO commitment."""
        return self in ACTIVE_COMMITMENT_STATUSES


POOL_ELIGIBLE_NEED_STATUSES: frozenset[NeedStatus] = frozenset(
    {
        NeedStatus.OPEN,
        NeedStatus.PARTIALLY_COMMITTED,
        NeedStatus.IN_PROGRESS,
    }
)

ACTIVE_COMMITMENT_STATUSES: frozenset[CollaborationStatus] = frozenset(
    {
        CollaborationStatus.ACCEPTED,
        CollaborationStatus.IN_PROGRESS,
        CollaborationStatus.COMPLETED,
    }
)

CURRENTLY_WORKING_STATUSES: frozenset[CollaborationStatus] = frozenset(
    {
        CollaborationStatus.ACCEPTED,
        CollaborationStatus.IN_PROGRESS,
    }
)

DUPLICATE_BLOCKING_STATUSES: frozenset[CollaborationStatus] = frozenset(
    {
        CollaborationStatus.REQUESTED,
        CollaborationStatus.ACCEPTED,
        CollaborationStatus.IN_PROGRESS,
    }
)
