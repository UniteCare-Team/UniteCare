"""Domain enumerations for the WP7 Needs Officer Workspace."""

from enum import StrEnum


class FieldSubmissionStatus(StrEnum):
    """Canonical review lifecycle for NGO-internal Field Submissions."""

    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    CLARIFICATION_REQUIRED = "clarification_required"
    PROCESSED = "processed"
    REJECTED = "rejected"
    DUPLICATE_LINKED = "duplicate_linked"


class AttachmentKind(StrEnum):
    """Classification of private evidence attachments uploaded with a Field Submission."""

    FORM_DOCUMENT = "form_document"
    PHOTOGRAPH = "photograph"
    GEO_TAGGED_PHOTOGRAPH = "geo_tagged_photograph"
    SUPPORTING_DOCUMENT = "supporting_document"


class AssessmentGroupStatus(StrEnum):
    """Lifecycle status of an officer-controlled Assessment Group."""

    SUGGESTED = "suggested"
    OPEN = "open"
    IN_REVIEW = "in_review"
    FINALIZED = "finalized"
    DRAFT_CREATED = "draft_created"
    CLOSED = "closed"


class GroupOrigin(StrEnum):
    """Distinguishes machine-suggested clusters from officer-reviewed/created groups."""

    SYSTEM_SUGGESTED = "system_suggested"
    OFFICER_REVIEWED = "officer_reviewed"
    OFFICER_CREATED = "officer_created"


class MatchingStatus(StrEnum):
    """Background similarity matching status for a Field Submission."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    STALE = "stale"


class SimilarityConfidenceBand(StrEnum):
    """Qualitative similarity confidence classification (avoids misleading false precision)."""

    HIGH_SIMILARITY = "high_similarity"
    POSSIBLE_RELATIONSHIP = "possible_relationship"
    LOW_SIMILARITY = "low_similarity"


class SimilarityDecisionState(StrEnum):
    """Officer decision on a machine-generated similarity relationship."""

    SUGGESTED = "suggested"
    CONFIRMED_SAME_NEED = "confirmed_same_need"
    RELATED_BUT_SEPARATE = "related_but_separate"
    REJECTED = "rejected"
    CONFIRMED_DUPLICATE = "confirmed_duplicate"


class MatchingJobStatus(StrEnum):
    """Execution status of a PostgreSQL-backed similarity matching background job."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class GroupSubmissionRelation(StrEnum):
    """Relationship classification of a Field Submission inside an Assessment Group."""

    PRIMARY = "primary"
    SUPPORTING = "supporting"
    FOLLOW_UP = "follow_up"
    DUPLICATE = "duplicate"
    KEPT_SEPARATE = "kept_separate"


class NeedSourceLinkType(StrEnum):
    """Relationship between a formal Community Need and a source Field Submission."""

    SOURCE_EVIDENCE = "source_evidence"
    FOLLOW_UP = "follow_up"
    DUPLICATE_REFERENCE = "duplicate_reference"


class NeedApprovalDecision(StrEnum):
    """Decision recorded during formal Need approval review."""

    APPROVED = "approved"
    RETURNED_FOR_CORRECTION = "returned_for_correction"
    REJECTED = "rejected"


class CollaborationRequestStatus(StrEnum):
    """Lifecycle of an originating NGO's Collaboration Request linked to its internal Need."""

    DRAFT = "draft"
    PUBLISHED = "published"
    RESPONDED = "responded"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ISSUE_RAISED = "issue_raised"
    CANCELLED = "cancelled"


class AssistanceType(StrEnum):
    """Type of assistance sought from partner NGOs."""

    RESOURCE = "resource"
    SKILL = "skill"
    MANPOWER = "manpower"
    MIXED = "mixed"


class AuditEntityType(StrEnum):
    """Audited entity categories inside the Needs Officer Workspace."""

    FIELD_SUBMISSION = "field_submission"
    ASSESSMENT_GROUP = "assessment_group"
    COMMUNITY_NEED = "community_need"
    COLLABORATION_REQUEST = "collaboration_request"
    APPROVAL_POLICY = "approval_policy"


class SubmissionVerificationState(StrEnum):
    """Operational verification progress state for a Field Submission."""

    UNVERIFIED = "unverified"
    IN_PROGRESS = "in_progress"
    CLARIFICATION_REQUESTED = "clarification_requested"
    VERIFIED = "verified"
    REJECTED = "rejected"


class DuplicateReviewState(StrEnum):
    """Human-reviewed duplicate triage state for a Field Submission."""

    PENDING_REVIEW = "pending_review"
    CLEARED = "cleared"
    MERGED = "merged"
    KEPT_SEPARATE = "kept_separate"


class ClinicalReviewStatus(StrEnum):
    """Escalation & review status when Healthcare & Medical submissions need clinical oversight."""

    NOT_REQUIRED = "not_required"
    REQUESTED = "requested"
    IN_REVIEW = "in_review"
    COMPLETED = "completed"


class ContactTargetRole(StrEnum):
    """Role of the contacted party during NGO verification."""

    BENEFICIARY_REPRESENTATIVE = "beneficiary_representative"
    REPORTER_VOLUNTEER = "reporter_volunteer"
    LOCAL_CLINIC_HOSPITAL = "local_clinic_hospital"
    COMMUNITY_LEADER = "community_leader"
    OTHER = "other"


class ContactChannel(StrEnum):
    """Channel used for verification contact."""

    PHONE_CALL = "phone_call"
    IN_PERSON = "in_person"
    WHATSAPP_OR_SMS = "whatsapp_or_sms"
    EMAIL = "email"
    OTHER = "other"


class ContactOutcome(StrEnum):
    """Recorded outcome of a verification contact attempt."""

    VERIFIED = "verified"
    UNANSWERED = "unanswered"
    CALLBACK_SCHEDULED = "callback_scheduled"
    DISCREPANCY_FOUND = "discrepancy_found"
    UNREACHABLE = "unreachable"


class WorkflowStage(StrEnum):
    """Clear 4-stage operational workflow indicator for Needs Officers."""

    INCOMING_TRIAGE = "incoming_triage"
    DUPLICATE_REVIEW = "duplicate_review"
    VERIFICATION = "verification"
    WORK_ORDER = "work_order"
