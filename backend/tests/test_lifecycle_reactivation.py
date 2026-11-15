"""Unit tests for reactivation workflow, reverification guards, and approval decisions."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.lifecycle.domain.reactivation import create_reactivation_request
from app.lifecycle.enums import ReactivationStatus
from app.lifecycle.exceptions import ReactivationNotAllowedError


class TestReactivationRequestCreation:
    """Test suite verifying reactivation request constraints."""

    def test_create_valid_reactivation_request(self) -> None:
        """Create valid request with updated details and verification document IDs."""
        org_id = uuid4()
        user_id = uuid4()
        t0 = datetime(2026, 4, 1, 10, 0, tzinfo=UTC)

        req = create_reactivation_request(
            entity_id=org_id,
            is_branch=False,
            requested_by=user_id,
            updated_information={
                "address": "Kolkata, WB",
                "contact_phone": "+919876543210",
            },
            document_reference_ids=["doc-pan-123", "doc-reg-456"],
            requested_at=t0,
        )

        assert req.entity_id == org_id
        assert req.is_branch is False
        assert req.requested_by == user_id
        assert req.status == ReactivationStatus.PENDING
        assert req.is_pending is True
        assert req.is_approved is False
        assert req.reverification_completed is False
        assert len(req.document_reference_ids) == 2

    def test_reject_empty_updated_information(self) -> None:
        """Reactivation without updated info must be rejected."""
        with pytest.raises(
            ReactivationNotAllowedError,
            match="requires updated organization or branch details",
        ):
            create_reactivation_request(
                entity_id=uuid4(),
                is_branch=False,
                requested_by=uuid4(),
                updated_information={},
            )


class TestReactivationDecisions:
    """Test suite verifying reverification prerequisites and review decisions."""

    def test_approval_blocked_without_reverification(self) -> None:
        """Cannot approve reactivation request before reverification is complete."""
        req = create_reactivation_request(
            entity_id=uuid4(),
            is_branch=False,
            requested_by=uuid4(),
            updated_information={"phone": "+919876543210"},
        )

        with pytest.raises(ReactivationNotAllowedError, match="before reverification"):
            req.approve(reviewer_id=uuid4(), reason="Premature approval")

    def test_successful_reverification_and_approval(self) -> None:
        """Full workflow: request -> reverify -> approve."""
        req = create_reactivation_request(
            entity_id=uuid4(),
            is_branch=False,
            requested_by=uuid4(),
            updated_information={"phone": "+919876543210"},
        )

        # 1. WP6-B reverification completed
        req.complete_reverification(
            notes="All submitted documents verified with state registry."
        )
        assert req.reverification_completed is True

        # 2. Platform Admin reviews and approves
        admin_id = uuid4()
        req.approve(reviewer_id=admin_id, reason="Compliance criteria met.")

        assert req.status == ReactivationStatus.APPROVED
        assert req.is_approved is True
        assert req.reviewed_by == admin_id
        assert req.decision_reason == "Compliance criteria met."

    def test_rejection_workflow(self) -> None:
        """Reject reactivation request and record reason."""
        req = create_reactivation_request(
            entity_id=uuid4(),
            is_branch=True,
            requested_by=uuid4(),
            updated_information={"phone": "+919876543210"},
        )

        admin_id = uuid4()
        req.reject(
            reviewer_id=admin_id,
            reason="Provided certificate of incorporation has expired.",
        )

        assert req.status == ReactivationStatus.REJECTED
        assert req.is_approved is False
        assert req.reviewed_by == admin_id
        assert "certificate of incorporation has expired" in req.decision_reason

    def test_rejection_requires_reason(self) -> None:
        """Rejection requires an explicit reason."""
        req = create_reactivation_request(
            entity_id=uuid4(),
            is_branch=False,
            requested_by=uuid4(),
            updated_information={"phone": "+919876543210"},
        )

        with pytest.raises(
            ReactivationNotAllowedError, match="reason must be provided"
        ):
            req.reject(reviewer_id=uuid4(), reason="   ")

    def test_cannot_modify_already_reviewed_request(self) -> None:
        """Cannot approve or reject a request that is already approved or rejected."""
        req = create_reactivation_request(
            entity_id=uuid4(),
            is_branch=False,
            requested_by=uuid4(),
            updated_information={"phone": "+919876543210"},
        )
        req.complete_reverification()
        req.approve(reviewer_id=uuid4())

        with pytest.raises(ReactivationNotAllowedError):
            req.reject(reviewer_id=uuid4(), reason="Too late")
