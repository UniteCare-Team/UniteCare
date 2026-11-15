"""Canonical lifecycle event definitions for UniteCare.

Follows the specified event naming conventions and versioned payloads
for audit history and outbox distribution.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

# Canonical Event Names
ORGANIZATION_STANDBY_STARTED: Final[str] = "organization.lifecycle.standby_started"
ORGANIZATION_STANDBY_ENDED: Final[str] = "organization.lifecycle.standby_ended"
ORGANIZATION_INACTIVITY_WARNING: Final[str] = (
    "organization.lifecycle.inactivity_warning"
)
ORGANIZATION_BECAME_INACTIVE: Final[str] = "organization.lifecycle.became_inactive"
ORGANIZATION_REACTIVATION_REQUESTED: Final[str] = (
    "organization.lifecycle.reactivation_requested"
)
ORGANIZATION_REACTIVATED: Final[str] = "organization.lifecycle.reactivated"
ORGANIZATION_SUSPENDED: Final[str] = "organization.lifecycle.suspended"
ORGANIZATION_CLOSED: Final[str] = "organization.lifecycle.closed"

BRANCH_STANDBY_STARTED: Final[str] = "organization.branch.lifecycle.standby_started"
BRANCH_STANDBY_ENDED: Final[str] = "organization.branch.lifecycle.standby_ended"
BRANCH_INACTIVITY_WARNING: Final[str] = (
    "organization.branch.lifecycle.inactivity_warning"
)
BRANCH_BECAME_INACTIVE: Final[str] = "organization.branch.lifecycle.became_inactive"
BRANCH_CLOSURE_REQUESTED: Final[str] = "organization.branch.closure_requested"
BRANCH_CLOSED: Final[str] = "organization.branch.closed"


@dataclass(frozen=True, slots=True)
class LifecycleEvent:
    """Versioned lifecycle domain event payload for audit logging and outbox publishing."""

    event_name: str
    organization_id: UUID
    branch_id: UUID | None
    actor_id: UUID | None
    previous_state: str | None
    new_state: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    reason: str | None = None
    approval_reference: str | None = None
    source: str = "lifecycle_engine"
    payload_version: str = "1.0"
    details: dict[str, Any] = field(default_factory=dict)

    def to_audit_dict(self) -> dict[str, Any]:
        """Convert event payload to sanitized dictionary for audit logging."""
        return {
            "event_name": self.event_name,
            "organization_id": str(self.organization_id),
            "branch_id": str(self.branch_id) if self.branch_id else None,
            "actor_id": str(self.actor_id) if self.actor_id else None,
            "previous_state": self.previous_state,
            "new_state": self.new_state,
            "timestamp": self.timestamp.isoformat(),
            "reason": self.reason,
            "approval_reference": self.approval_reference,
            "source": self.source,
            "payload_version": self.payload_version,
            "details": self.details,
        }
