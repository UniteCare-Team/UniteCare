"""Domain service for Platform Admin NGO application review and verification decisions (WP6-B)."""

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import inspect as sa_inspect

from app.auth.contracts import SecurityAuditLogger
from app.core.config import Settings, get_settings
from app.onboarding.contracts import (
    OnboardingNotificationDispatcher,
    OrganizationCoreAdapter,
)
from app.onboarding.enums import (
    ApplicationStatus,
    CorrectionStatus,
    ReviewDecision,
    VerificationStatus,
)
from app.onboarding.models import (
    ApplicationCorrectionRequest,
    OrganizationApplication,
    OrganizationVerificationReview,
)
from app.onboarding.repository import OnboardingRepository


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class ReviewValidationError(Exception):
    """Raised when review actions or reasons fail validation."""


class ReviewAuthorizationError(Exception):
    """Raised when self-verification or unauthorized review is attempted."""


class ApplicationReviewService:
    """Platform Admin review workspace service."""

    def __init__(
        self,
        repository: OnboardingRepository,
        *,
        organization_core_adapter: OrganizationCoreAdapter | None = None,
        notification_dispatcher: OnboardingNotificationDispatcher | None = None,
        audit_logger: SecurityAuditLogger | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._repo = repository
        self._org_core = organization_core_adapter
        self._notifications = notification_dispatcher
        self._audit_logger = audit_logger
        self._settings = settings or get_settings()

    def _record_durable_audit_event(
        self,
        *,
        organization_id: UUID | None,
        event_type: str,
        actor_user_id: UUID | None,
        target_user_id: UUID | None = None,
        details: dict[str, Any],
    ) -> None:
        """Persist a durable verification review audit event when governance history is available."""
        if organization_id is None:
            return
        session = getattr(self._repo, "_session", None)
        if session is None:
            return
        inspector = sa_inspect(session.connection())
        if not inspector.has_table("organization_governance_history"):
            return
        from app.governance.models import OrganizationGovernanceHistory

        entry = OrganizationGovernanceHistory(
            organization_id=organization_id,
            event_type=event_type[:64],
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            details=json.dumps(details, default=str),
        )
        session.add(entry)
        session.flush()

    def start_review(
        self,
        application_id: UUID,
        reviewer_user_id: UUID,
    ) -> OrganizationApplication:
        """Mark a submitted application as actively under review by a Platform Administrator."""
        app = self._repo.get_application_by_id(application_id, for_update=True)
        if app is None:
            raise ReviewValidationError("Application not found.")

        if app.applicant_user_id == reviewer_user_id:
            raise ReviewAuthorizationError(
                "Conflict of interest: Applicants cannot review their own application."
            )

        if app.status == ApplicationStatus.UNDER_REVIEW.value:
            return app

        if app.status != ApplicationStatus.SUBMITTED.value:
            raise ReviewValidationError(
                f"Application in status '{app.status}' cannot enter 'under_review'. It must be 'submitted'."
            )

        app.status = ApplicationStatus.UNDER_REVIEW.value
        app.updated_at = _utcnow()

        self._record_durable_audit_event(
            organization_id=app.organization_id,
            event_type="onboarding.review_started",
            actor_user_id=reviewer_user_id,
            target_user_id=app.applicant_user_id,
            details={
                "application_id": str(app.id),
                "revision_number": app.current_revision_number,
                "status": app.status,
            },
        )

        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_application_review_started",
                user_id=reviewer_user_id,
                details={
                    "application_id": str(app.id),
                    "organization_id": str(app.organization_id)
                    if app.organization_id
                    else None,
                },
            )

        return app

    def list_applications(
        self,
        *,
        status: str | None = None,
        category: str | None = None,
        state: str | None = None,
        district: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[OrganizationApplication], int]:
        """List applications with server-side pagination and filters."""
        return self._repo.list_applications(
            status=status,
            category=category,
            state=state,
            district=district,
            search=search,
            page=page,
            page_size=page_size,
        )

    def get_application_review_bundle(
        self,
        application_id: UUID,
    ) -> OrganizationApplication:
        """Retrieve full application bundle for review workspace."""
        app = self._repo.get_application_by_id(application_id, load_relations=True)
        if app is None:
            raise ReviewValidationError("Application not found.")
        return app

    def approve_application(
        self,
        application_id: UUID,
        reviewer_user_id: UUID,
        *,
        decision_reason: str,
        review_checklist: dict[str, Any] | None = None,
    ) -> OrganizationApplication:
        """Approve NGO application and mark organization as verified."""
        if not decision_reason or not decision_reason.strip():
            raise ReviewValidationError("A valid approval decision reason is required.")

        app = self._repo.get_application_by_id(application_id, for_update=True)
        if app is None:
            raise ReviewValidationError("Application not found.")

        # Hard Rule: Prevent self-verification / applicant approval
        if app.applicant_user_id == reviewer_user_id:
            raise ReviewAuthorizationError(
                "Conflict of interest: Applicants are strictly forbidden from approving their own application."
            )

        if app.status not in (
            ApplicationStatus.SUBMITTED.value,
            ApplicationStatus.UNDER_REVIEW.value,
        ):
            raise ReviewValidationError(
                f"Application in status '{app.status}' cannot be approved. It must be 'submitted' or 'under_review'."
            )

        latest_rev = self._repo.get_latest_revision(app.id)

        # Transition application and verification states independently
        app.status = ApplicationStatus.APPROVED.value
        app.verification_status = VerificationStatus.VERIFIED.value
        app.reviewed_at = _utcnow()
        app.updated_at = _utcnow()

        # Create audit review record
        review = OrganizationVerificationReview(
            application_id=app.id,
            revision_id=latest_rev.id if latest_rev else None,
            reviewer_user_id=reviewer_user_id,
            decision=ReviewDecision.APPROVE.value,
            decision_reason=decision_reason.strip(),
            review_checklist=review_checklist or {},
        )
        self._repo.create_review(review)

        # Activate organization in Organization Core if available
        if self._org_core is not None:
            if app.organization_id is None:
                try:
                    app.organization_id = self._org_core.create_draft_organization(
                        legal_name=app.legal_name,
                        display_name=app.display_name or app.legal_name,
                        category=app.ngo_category,
                        registration_number=app.registration_number,
                        official_email=app.official_email,
                        official_phone=app.official_phone,
                        registration_date=app.registration_date,
                        address_line1=app.address_line1,
                        address_line2=app.address_line2,
                        city=app.city,
                        state_province=app.state,
                        postal_code=app.postal_code,
                        country_code="IN",
                        mission_statement=app.mission_statement,
                        website_url=app.website_url,
                    )
                except TypeError:
                    app.organization_id = self._org_core.create_draft_organization(
                        legal_name=app.legal_name,
                        display_name=app.display_name or app.legal_name,
                        category=app.ngo_category,
                        registration_number=app.registration_number,
                        official_email=app.official_email,
                        official_phone=app.official_phone,
                    )

            try:
                self._org_core.activate_organization(
                    app.organization_id,
                    reviewer_user_id=reviewer_user_id,
                    applicant_user_id=app.applicant_user_id,
                )
            except TypeError:
                self._org_core.activate_organization(app.organization_id)

        # Dispatch notifications
        if self._notifications is not None:
            self._notifications.send_application_approved_email(
                email=app.official_email,
                application_id=app.id,
                legal_name=app.legal_name,
            )

        self._record_durable_audit_event(
            organization_id=app.organization_id,
            event_type="onboarding.application_approved",
            actor_user_id=reviewer_user_id,
            target_user_id=app.applicant_user_id,
            details={
                "application_id": str(app.id),
                "organization_id": str(app.organization_id)
                if app.organization_id
                else None,
                "reason": decision_reason.strip(),
            },
        )

        # Log audit event
        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_application_approved",
                user_id=reviewer_user_id,
                details={
                    "application_id": str(app.id),
                    "organization_id": str(app.organization_id)
                    if app.organization_id
                    else None,
                    "reason": decision_reason.strip(),
                },
            )

        return app

    def request_correction(
        self,
        application_id: UUID,
        reviewer_user_id: UUID,
        *,
        general_comments: str,
        requested_changes: list[dict[str, str]],
    ) -> OrganizationApplication:
        """Request specific corrections from the applicant."""
        if not general_comments or not general_comments.strip():
            raise ReviewValidationError(
                "General comments explaining the requested corrections are required."
            )
        if not requested_changes:
            raise ReviewValidationError(
                "At least one itemized correction requirement must be specified."
            )

        normalized_changes: list[dict[str, str]] = []
        for item in requested_changes:
            field_or_doc = (
                str(item.get("field_or_doc", "")).strip()
                if isinstance(item, dict)
                else ""
            )
            instructions = (
                str(item.get("instructions", "")).strip()
                if isinstance(item, dict)
                else ""
            )
            if not field_or_doc or not instructions:
                raise ReviewValidationError(
                    "Each itemized correction requirement must specify both a field or document and clear instructions."
                )
            normalized_changes.append(
                {"field_or_doc": field_or_doc, "instructions": instructions}
            )

        app = self._repo.get_application_by_id(application_id, for_update=True)
        if app is None:
            raise ReviewValidationError("Application not found.")

        if app.applicant_user_id == reviewer_user_id:
            raise ReviewAuthorizationError(
                "Conflict of interest: Applicants cannot review their own application."
            )

        if app.status not in (
            ApplicationStatus.SUBMITTED.value,
            ApplicationStatus.UNDER_REVIEW.value,
        ):
            raise ReviewValidationError(
                f"Application in status '{app.status}' cannot receive correction requests."
            )

        latest_rev = self._repo.get_latest_revision(app.id)

        # Transition state
        app.status = ApplicationStatus.CORRECTION_REQUESTED.value
        app.reviewed_at = _utcnow()
        app.updated_at = _utcnow()

        # Create correction request
        corr_req = ApplicationCorrectionRequest(
            application_id=app.id,
            revision_id=latest_rev.id if latest_rev else None,
            reviewer_user_id=reviewer_user_id,
            requested_changes=normalized_changes,
            general_comments=general_comments.strip(),
            status=CorrectionStatus.PENDING.value,
        )
        self._repo.create_correction_request(corr_req)

        # Record review entry
        review = OrganizationVerificationReview(
            application_id=app.id,
            revision_id=latest_rev.id if latest_rev else None,
            reviewer_user_id=reviewer_user_id,
            decision=ReviewDecision.REQUEST_CORRECTION.value,
            decision_reason=general_comments.strip(),
            review_checklist={"requested_changes": normalized_changes},
        )
        self._repo.create_review(review)

        # Notify applicant
        if self._notifications is not None:
            self._notifications.send_correction_requested_email(
                email=app.official_email,
                application_id=app.id,
                legal_name=app.legal_name,
                comments=general_comments.strip(),
                requested_changes=normalized_changes,
            )

        self._record_durable_audit_event(
            organization_id=app.organization_id,
            event_type="onboarding.correction_requested",
            actor_user_id=reviewer_user_id,
            target_user_id=app.applicant_user_id,
            details={
                "application_id": str(app.id),
                "general_comments": general_comments.strip(),
                "correction_items_count": len(normalized_changes),
            },
        )

        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_application_correction_requested",
                user_id=reviewer_user_id,
                details={
                    "application_id": str(app.id),
                    "correction_items_count": len(normalized_changes),
                },
            )

        return app

    def reject_application(
        self,
        application_id: UUID,
        reviewer_user_id: UUID,
        *,
        rejection_reason: str,
    ) -> OrganizationApplication:
        """Formally reject an NGO application with recorded reasoning."""
        if not rejection_reason or not rejection_reason.strip():
            raise ReviewValidationError(
                "A clear formal rejection reason must be provided."
            )

        app = self._repo.get_application_by_id(application_id, for_update=True)
        if app is None:
            raise ReviewValidationError("Application not found.")

        if app.applicant_user_id == reviewer_user_id:
            raise ReviewAuthorizationError(
                "Conflict of interest: Applicants cannot reject their own application."
            )

        if app.status not in (
            ApplicationStatus.SUBMITTED.value,
            ApplicationStatus.UNDER_REVIEW.value,
        ):
            raise ReviewValidationError(
                f"Application in status '{app.status}' cannot be rejected."
            )

        latest_rev = self._repo.get_latest_revision(app.id)

        # Transition state
        app.status = ApplicationStatus.REJECTED.value
        app.rejection_reason = rejection_reason.strip()
        app.reviewed_at = _utcnow()
        app.updated_at = _utcnow()

        # Record review entry
        review = OrganizationVerificationReview(
            application_id=app.id,
            revision_id=latest_rev.id if latest_rev else None,
            reviewer_user_id=reviewer_user_id,
            decision=ReviewDecision.REJECT.value,
            decision_reason=rejection_reason.strip(),
        )
        self._repo.create_review(review)

        if app.organization_id is not None and self._org_core is not None:
            reject_org_fn = getattr(self._org_core, "mark_organization_rejected", None)
            if callable(reject_org_fn):
                reject_org_fn(app.organization_id)

        # Notify applicant
        if self._notifications is not None:
            self._notifications.send_application_rejected_email(
                email=app.official_email,
                application_id=app.id,
                legal_name=app.legal_name,
                reason=rejection_reason.strip(),
            )

        self._record_durable_audit_event(
            organization_id=app.organization_id,
            event_type="onboarding.application_rejected",
            actor_user_id=reviewer_user_id,
            target_user_id=app.applicant_user_id,
            details={
                "application_id": str(app.id),
                "reason": rejection_reason.strip(),
            },
        )

        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_application_rejected",
                user_id=reviewer_user_id,
                details={
                    "application_id": str(app.id),
                    "reason": rejection_reason.strip(),
                },
            )

        return app
