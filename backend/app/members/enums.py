"""Enumerations for NGO memberships, volunteer invitations, government IDs, and independent field submissions."""

from enum import StrEnum


class MembershipStatus(StrEnum):
    """Canonical lifecycle states for an organization/branch member."""

    INVITED = "invited"
    REGISTRATION_PENDING = "registration_pending"
    MEMBERSHIP_REQUESTED = "membership_requested"
    PENDING_APPROVAL = "pending_approval"
    ACTIVE = "active"
    RESTRICTED = "restricted"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"
    REMOVED = "removed"


class VolunteerInvitationStatus(StrEnum):
    """Lifecycle states for phone-based NGO volunteer invitations."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REDEEMED = "redeemed"
    REVOKED = "revoked"
    EXPIRED = "expired"


class AccountCategory(StrEnum):
    """Mobile OTP self-registration categories."""

    VOLUNTEER = "volunteer"
    INDEPENDENT_WORKER = "independent_worker"
    DONOR = "donor"


class VolunteerAssignmentStatus(StrEnum):
    """Lifecycle states for NGO-dispatched volunteer assignments."""

    PENDING_ACCEPTANCE = "pending_acceptance"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    DECLINED = "declined"
    CANCELLED = "cancelled"


class GovernmentIDType(StrEnum):
    """Accepted government-issued identity documents (never Aadhaar-only)."""

    MASKED_AADHAAR = "masked_aadhaar"
    PAN_CARD = "pan_card"
    VOTER_ID = "voter_id"
    DRIVING_LICENSE = "driving_license"
    PASSPORT = "passport"
    OTHER_GOVT_ID = "other_govt_id"


class GovernmentIDVerificationStatus(StrEnum):
    """Review states for uploaded government identity documents."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CORRECTION_REQUESTED = "correction_requested"


class GovIDAccessAction(StrEnum):
    """Auditable actions on government identity documents."""

    UPLOAD = "upload"
    VIEW_METADATA = "view_metadata"
    DOWNLOAD_FRONT = "download_front"
    DOWNLOAD_BACK = "download_back"
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_CORRECTION = "request_correction"
    DELETE = "delete"


class SubmissionStatus(StrEnum):
    """Lifecycle states for independent field worker / reporter submissions."""

    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    VERIFIED = "verified"
    REJECTED = "rejected"
    RESOLVED = "resolved"


class SubmissionUrgency(StrEnum):
    """Urgency classification for field submissions."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MemberAuditAction(StrEnum):
    """Auditable member administration actions."""

    INVITED = "invited"
    INVITATION_RESENT = "invitation_resent"
    INVITATION_REVOKED = "invitation_revoked"
    INVITATION_REDEEMED = "invitation_redeemed"
    DIRECT_REGISTERED = "direct_registered"
    MEMBERSHIP_REQUESTED = "membership_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    CORRECTION_REQUESTED = "correction_requested"
    BRANCH_CHANGED = "branch_changed"
    ROLE_CHANGED = "role_changed"
    SUSPENDED = "suspended"
    RESTRICTED = "restricted"
    DEACTIVATED = "deactivated"
    RESIGNED = "resigned"
    REACTIVATED = "reactivated"
    REMOVED = "removed"
    RECOVERY_AUTHORIZED = "recovery_authorized"
    ASSIGNMENT_CREATED = "assignment_created"
    ASSIGNMENT_ACCEPTED = "assignment_accepted"
    ASSIGNMENT_DECLINED = "assignment_declined"
    ASSIGNMENT_STARTED = "assignment_started"
    ASSIGNMENT_COMPLETED = "assignment_completed"
    ASSIGNMENT_CANCELLED = "assignment_cancelled"
    ASSIGNMENT_REASSIGNED = "assignment_reassigned"
