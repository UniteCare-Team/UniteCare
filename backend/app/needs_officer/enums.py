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

    OPEN = "open"
    IN_REVIEW = "in_review"
    DRAFT_CREATED = "draft_created"
    CLOSED = "closed"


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
