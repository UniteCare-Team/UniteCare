"""Lifecycle enumerations for organizations and branches in UniteCare.

Defines canonical lifecycle states, operational activity classifications,
inactivity reminder milestones, and closure readiness categories.
"""

from enum import StrEnum


class OrganizationLifecycleState(StrEnum):
    """Canonical lifecycle states for an NGO Organization (and its Headquarters).

    Policy:
    - PENDING_ACTIVATION: Newly registered organization awaiting initial verification and approval.
    - ACTIVE: Operational standing; allows full organization operations.
    - STANDBY: Temporarily paused operations; pauses inactivity countdown.
    - INACTIVE: Deactivated due to 180 days of inactivity; requires reverification to resume.
    - SUSPENDED: Administratively suspended; prohibited from operating.
    - CLOSED: Terminal state; permanent closure.
    """

    PENDING_ACTIVATION = "pending_activation"
    ACTIVE = "active"
    STANDBY = "standby"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    CLOSED = "closed"

    @property
    def is_terminal(self) -> bool:
        """Return True if this is a permanent terminal state."""
        return self == OrganizationLifecycleState.CLOSED

    @property
    def is_operational(self) -> bool:
        """Return True if the organization is currently active and operational."""
        return self == OrganizationLifecycleState.ACTIVE


class BranchLifecycleState(StrEnum):
    """Canonical lifecycle states for an NGO Branch.

    Policy:
    - ACTIVE: Operational standing; branch can conduct local operations.
    - STANDBY: Temporarily paused local operations.
    - INACTIVE: Deactivated due to 180 days of branch inactivity.
    - SUSPENDED: Administratively suspended.
    - CLOSURE_PENDING: Branch undergoing closure-readiness verification.
    - CLOSED: Terminal state; branch permanently closed.
    """

    ACTIVE = "active"
    STANDBY = "standby"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    CLOSURE_PENDING = "closure_pending"
    CLOSED = "closed"

    @property
    def is_terminal(self) -> bool:
        """Return True if this is a permanent terminal state."""
        return self == BranchLifecycleState.CLOSED

    @property
    def is_operational(self) -> bool:
        """Return True if the branch is currently active and operational."""
        return self == BranchLifecycleState.ACTIVE


class ActivityCategory(StrEnum):
    """Classification of an activity event: qualifying vs non-qualifying."""

    QUALIFYING = "qualifying"
    NON_QUALIFYING = "non_qualifying"


class ActivityType(StrEnum):
    """Standardized operational and system activity types."""

    # Qualifying operational activities (resets inactivity clock)
    NEED_REVIEW = "need_review"
    NEED_PROCESSING = "need_processing"
    NEED_VERIFICATION = "need_verification"
    ASSISTANCE_DELIVERY = "assistance_delivery"
    VOLUNTEER_ASSIGNMENT_COMPLETED = "volunteer_assignment_completed"
    INVENTORY_STOCK_TRANSACTION = "inventory_stock_transaction"
    OPERATIONAL_ACTION = "operational_action"

    # Non-qualifying activities (must NOT reset inactivity clock)
    USER_LOGIN = "user_login"
    USER_LOGOUT = "user_logout"
    DASHBOARD_VIEW = "dashboard_view"
    APP_OPEN = "app_open"
    PROFILE_VIEW = "profile_view"
    NOTIFICATION_VIEW = "notification_view"
    NOTIFICATION_RECEIVED = "notification_received"
    BACKGROUND_POLL = "background_poll"
    SYSTEM_HEALTH_CHECK = "system_health_check"
    EMPTY_STATUS_CHANGE = "empty_status_change"

    @property
    def is_qualifying(self) -> bool:
        """Return True if this activity qualifies to reset the inactivity clock."""
        return self in {
            ActivityType.NEED_REVIEW,
            ActivityType.NEED_PROCESSING,
            ActivityType.NEED_VERIFICATION,
            ActivityType.ASSISTANCE_DELIVERY,
            ActivityType.VOLUNTEER_ASSIGNMENT_COMPLETED,
            ActivityType.INVENTORY_STOCK_TRANSACTION,
            ActivityType.OPERATIONAL_ACTION,
        }


class ReminderMilestone(StrEnum):
    """Inactivity reminder milestones leading to 180-day inactivity."""

    DAY_30 = "day_30"
    DAY_14 = "day_14"
    DAY_7 = "day_7"
    DAY_1 = "day_1"
    DAY_0 = "day_0"  # Transition to INACTIVE

    @property
    def days_remaining(self) -> int:
        """Return remaining days threshold for this milestone."""
        match self:
            case ReminderMilestone.DAY_30:
                return 30
            case ReminderMilestone.DAY_14:
                return 14
            case ReminderMilestone.DAY_7:
                return 7
            case ReminderMilestone.DAY_1:
                return 1
            case ReminderMilestone.DAY_0:
                return 0


class StandbyStatus(StrEnum):
    """Status of a standby period."""

    ACTIVE = "active"
    RESUMED = "resumed"
    EXTENDED = "extended"
    EXPIRED = "expired"


class ReactivationStatus(StrEnum):
    """Status of a reactivation request."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ClosureCheckType(StrEnum):
    """Obligation categories checked before branch or organization closure."""

    VOLUNTEERS = "volunteers"
    INVENTORY = "inventory"
    ASSISTANCE = "assistance"


class ClosureReadinessStatus(StrEnum):
    """Readiness assessment status for closure checks."""

    READY = "ready"
    BLOCKED = "blocked"
    ERROR = "error"
