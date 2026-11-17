"""Domain model and policies for organization and branch reactivation.

Enforces:
- Formal reactivation submission with updated details and verification documents.
- Reverification completion requirement before Platform Admin approval.
- Platform Admin review decision (approve or reject with preserved history).
- Prohibition of operational permissions during pending or rejected states.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.lifecycle.enums import ReactivationStatus
from app.lifecycle.exceptions import ReactivationNotAllowedError


@dataclass
class ReactivationRequest:
    """Represents a formal reactivation request for an inactive organization or branch."""

    request_id: UUID
    entity_id: UUID
    is_branch: bool
    status: ReactivationStatus
    requested_by: UUID
    requested_at: datetime
    updated_information: dict[str, Any]
    document_reference_ids: list[str] = field(default_factory=list)
    reverification_completed: bool = False
    reverification_notes: str | None = None
    reverified_at: datetime | None = None
    reviewed_by: UUID | None = None
    reviewed_at: datetime | None = None
    decision_reason: str | None = None

    @property
    def is_pending(self) -> bool:
        """Return True if this reactivation request is pending review."""
        return self.status == ReactivationStatus.PENDING

    @property
    def is_approved(self) -> bool:
        """Return True if approved by Platform Admin."""
        return self.status == ReactivationStatus.APPROVED

    def complete_reverification(
        self,
        notes: str = "Reverification completed successfully",
        reverified_at: datetime | None = None,
    ) -> None:
        """Mark reverification as successfully satisfied by WP6-B verification provider."""
        if not self.is_pending:
            raise ReactivationNotAllowedError(
                f"Cannot reverify reactivation request in status '{self.status}'."
            )
        self.reverification_completed = True
        self.reverification_notes = notes
        self.reverified_at = reverified_at or datetime.now(UTC)

    def approve(
        self,
        reviewer_id: UUID,
        reason: str = "Reactivation approved by Platform Admin",
        reviewed_at: datetime | None = None,
    ) -> None:
        """Approve reactivation request.

        Requires reverification to be completed first.
        """
        if not self.is_pending:
            raise ReactivationNotAllowedError(
                f"Cannot approve reactivation request in status '{self.status}'."
            )
        if not self.reverification_completed:
            raise ReactivationNotAllowedError(
                "Cannot approve reactivation before reverification has been successfully completed."
            )

        self.status = ReactivationStatus.APPROVED
        self.reviewed_by = reviewer_id
        self.reviewed_at = reviewed_at or datetime.now(UTC)
        self.decision_reason = reason

    def reject(
        self,
        reviewer_id: UUID,
        reason: str,
        reviewed_at: datetime | None = None,
    ) -> None:
        """Reject reactivation request and preserve review notes."""
        if not self.is_pending:
            raise ReactivationNotAllowedError(
                f"Cannot reject reactivation request in status '{self.status}'."
            )
        if not reason or not reason.strip():
            raise ReactivationNotAllowedError("Rejection reason must be provided.")

        self.status = ReactivationStatus.REJECTED
        self.reviewed_by = reviewer_id
        self.reviewed_at = reviewed_at or datetime.now(UTC)
        self.decision_reason = reason.strip()


def create_reactivation_request(
    entity_id: UUID,
    is_branch: bool,
    requested_by: UUID,
    updated_information: dict[str, Any],
    document_reference_ids: list[str] | None = None,
    requested_at: datetime | None = None,
) -> ReactivationRequest:
    """Initialize a valid ReactivationRequest."""
    if not updated_information:
        raise ReactivationNotAllowedError(
            "Reactivation request requires updated organization or branch details."
        )

    req_time = requested_at or datetime.now(UTC)
    if req_time.tzinfo is None:
        raise ValueError("requested_at must be timezone-aware.")

    return ReactivationRequest(
        request_id=uuid4(),
        entity_id=entity_id,
        is_branch=is_branch,
        status=ReactivationStatus.PENDING,
        requested_by=requested_by,
        requested_at=req_time,
        updated_information=dict(updated_information),
        document_reference_ids=list(document_reference_ids or []),
    )
