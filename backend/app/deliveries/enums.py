"""Domain enumerations for Assistance Deliveries, Evidence Review, Human Verification, and Impact Records."""

from enum import StrEnum


class DeliveryStatus(StrEnum):
    """Lifecycle states of an NGO operational assistance delivery."""

    DRAFT = "draft"
    DISPATCHED = "dispatched"
    DELIVERED_AWAITING_VERIFICATION = "delivered_awaiting_verification"
    PARTIALLY_DELIVERED = "partially_delivered"
    VERIFIED = "verified"
    FAILED = "failed"
    DISPUTED = "disputed"
    CANCELLED = "cancelled"


class DeliveryReportedOutcome(StrEnum):
    """Reported field delivery outcome before or alongside officer review."""

    FULL = "full"
    PARTIAL = "partial"
    FAILED = "failed"


class DeliveryEvidenceKind(StrEnum):
    """Permitted non-sensitive delivery proof classifications."""

    CONFIRMATION_DOCUMENT = "confirmation_document"
    PHOTOGRAPH = "photograph"
    RECEIPT_ACKNOWLEDGEMENT = "receipt_acknowledgement"
    OTHER = "other"


class DeliveryEvidenceReviewStatus(StrEnum):
    """Officer review state of an individual delivery evidence item."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class DeliveryVerificationDecision(StrEnum):
    """Structured human officer verification or reversal actions."""

    APPROVE_FULL = "approve_full"
    APPROVE_PARTIAL = "approve_partial"
    REJECT = "reject"
    MARK_DISPUTED = "mark_disputed"
    REQUEST_EVIDENCE = "request_evidence"
    REVERSED = "reversed"
    CORRECTED = "corrected"


class DeliveryAuditAction(StrEnum):
    """Immutable audit actions recorded across delivery and impact workflows."""

    CREATED = "delivery.created"
    DISPATCHED = "delivery.dispatched"
    REPORTED = "delivery.reported"
    EVIDENCE_ADDED = "delivery.evidence_added"
    EVIDENCE_ACCEPTED = "delivery.evidence_accepted"
    EVIDENCE_REJECTED = "delivery.evidence_rejected"
    EVIDENCE_REQUESTED = "delivery.evidence_requested"
    VERIFIED_FULL = "delivery.verified_full"
    VERIFIED_PARTIAL = "delivery.verified_partial"
    REJECTED = "delivery.rejected"
    DISPUTED = "delivery.disputed"
    CANCELLED = "delivery.cancelled"
    VERIFICATION_REVERSED = "delivery.verification_reversed"
    VERIFICATION_CORRECTED = "delivery.verification_corrected"


IMPACT_ELIGIBLE_DELIVERY_STATUSES: frozenset[DeliveryStatus] = frozenset(
    {
        DeliveryStatus.VERIFIED,
        DeliveryStatus.PARTIALLY_DELIVERED,
    }
)

ACTIVE_ALLOCATED_DELIVERY_STATUSES: frozenset[DeliveryStatus] = frozenset(
    {
        DeliveryStatus.DRAFT,
        DeliveryStatus.DISPATCHED,
        DeliveryStatus.DELIVERED_AWAITING_VERIFICATION,
        DeliveryStatus.PARTIALLY_DELIVERED,
        DeliveryStatus.VERIFIED,
    }
)
