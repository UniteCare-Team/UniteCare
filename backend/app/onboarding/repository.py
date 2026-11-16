"""Database repository for NGO Onboarding entities and revisions (WP6-B)."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.onboarding.enums import CorrectionStatus
from app.onboarding.models import (
    ApplicationCorrectionRequest,
    ApplicationRevision,
    OrganizationApplication,
    OrganizationDocument,
    OrganizationVerificationReview,
)


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class OnboardingRepository:
    """Repository handling persistence for NGO applications, revisions, and reviews."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_application(
        self, application: OrganizationApplication
    ) -> OrganizationApplication:
        """Persist a new draft organization application."""
        self._session.add(application)
        self._session.flush()
        return application

    def get_application_by_id(
        self,
        application_id: UUID,
        *,
        for_update: bool = False,
        load_relations: bool = True,
    ) -> OrganizationApplication | None:
        """Retrieve an application by its primary key."""
        stmt = select(OrganizationApplication).where(
            OrganizationApplication.id == application_id
        )
        if load_relations:
            stmt = stmt.options(
                selectinload(OrganizationApplication.revisions),
                selectinload(OrganizationApplication.documents),
                selectinload(OrganizationApplication.reviews),
                selectinload(OrganizationApplication.correction_requests),
                selectinload(OrganizationApplication.duplicate_candidates),
            )
        if for_update:
            stmt = stmt.with_for_update()

        return self._session.execute(stmt).scalar_one_or_none()

    def list_applications_by_applicant(
        self,
        applicant_user_id: UUID,
    ) -> list[OrganizationApplication]:
        """List all applications initiated by an applicant."""
        stmt = (
            select(OrganizationApplication)
            .where(OrganizationApplication.applicant_user_id == applicant_user_id)
            .options(
                selectinload(OrganizationApplication.documents),
                selectinload(OrganizationApplication.revisions),
                selectinload(OrganizationApplication.correction_requests),
            )
            .order_by(desc(OrganizationApplication.created_at))
        )
        return list(self._session.execute(stmt).scalars().all())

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
        """Paginated query for Platform Admin review workspace with search and filters."""
        stmt = select(OrganizationApplication)

        if status:
            stmt = stmt.where(OrganizationApplication.status == status)
        if category:
            stmt = stmt.where(OrganizationApplication.ngo_category == category)
        if state:
            stmt = stmt.where(OrganizationApplication.state.ilike(f"%{state}%"))
        if district:
            stmt = stmt.where(OrganizationApplication.district.ilike(f"%{district}%"))
        if search:
            search_pat = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    OrganizationApplication.legal_name.ilike(search_pat),
                    OrganizationApplication.display_name.ilike(search_pat),
                    OrganizationApplication.registration_number.ilike(search_pat),
                    OrganizationApplication.official_email.ilike(search_pat),
                    OrganizationApplication.primary_representative_name.ilike(
                        search_pat
                    ),
                )
            )

        # Count total matches
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_count = self._session.execute(count_stmt).scalar_one()

        # Paginate results
        offset = max(0, (page - 1) * page_size)
        paginated_stmt = (
            stmt.options(
                selectinload(OrganizationApplication.documents),
                selectinload(OrganizationApplication.reviews),
                selectinload(OrganizationApplication.revisions),
                selectinload(OrganizationApplication.correction_requests),
                selectinload(OrganizationApplication.duplicate_candidates),
            )
            .order_by(desc(OrganizationApplication.updated_at))
            .offset(offset)
            .limit(page_size)
        )
        items = list(self._session.execute(paginated_stmt).scalars().all())

        return items, total_count

    def create_revision(self, revision: ApplicationRevision) -> ApplicationRevision:
        """Persist a new application revision snapshot."""
        self._session.add(revision)
        self._session.flush()
        return revision

    def get_revisions(self, application_id: UUID) -> list[ApplicationRevision]:
        """List all revisions for an application ordered newest first."""
        stmt = (
            select(ApplicationRevision)
            .where(ApplicationRevision.application_id == application_id)
            .order_by(desc(ApplicationRevision.revision_number))
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_latest_revision(self, application_id: UUID) -> ApplicationRevision | None:
        """Get the latest revision for an application."""
        stmt = (
            select(ApplicationRevision)
            .where(ApplicationRevision.application_id == application_id)
            .order_by(desc(ApplicationRevision.revision_number))
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def create_document(self, document: OrganizationDocument) -> OrganizationDocument:
        """Persist document upload metadata."""
        self._session.add(document)
        self._session.flush()
        return document

    def get_documents_by_application(
        self, application_id: UUID
    ) -> list[OrganizationDocument]:
        """List all documents for an application."""
        stmt = select(OrganizationDocument).where(
            OrganizationDocument.application_id == application_id
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_document_by_id(self, document_id: UUID) -> OrganizationDocument | None:
        """Retrieve document metadata by ID."""
        stmt = select(OrganizationDocument).where(
            OrganizationDocument.id == document_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def delete_document(self, document: OrganizationDocument) -> None:
        """Delete document record from database."""
        self._session.delete(document)
        self._session.flush()

    def create_review(
        self, review: OrganizationVerificationReview
    ) -> OrganizationVerificationReview:
        """Persist a verification review decision."""
        self._session.add(review)
        self._session.flush()
        return review

    def get_reviews(self, application_id: UUID) -> list[OrganizationVerificationReview]:
        """List all reviews for an application."""
        stmt = (
            select(OrganizationVerificationReview)
            .where(OrganizationVerificationReview.application_id == application_id)
            .order_by(desc(OrganizationVerificationReview.created_at))
        )
        return list(self._session.execute(stmt).scalars().all())

    def create_correction_request(
        self, req: ApplicationCorrectionRequest
    ) -> ApplicationCorrectionRequest:
        """Persist a correction request."""
        self._session.add(req)
        self._session.flush()
        return req

    def get_correction_requests(
        self, application_id: UUID
    ) -> list[ApplicationCorrectionRequest]:
        """List all correction requests for an application."""
        stmt = (
            select(ApplicationCorrectionRequest)
            .where(ApplicationCorrectionRequest.application_id == application_id)
            .order_by(desc(ApplicationCorrectionRequest.created_at))
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_pending_correction_request(
        self, application_id: UUID
    ) -> ApplicationCorrectionRequest | None:
        """Get currently pending correction request if any."""
        stmt = (
            select(ApplicationCorrectionRequest)
            .where(ApplicationCorrectionRequest.application_id == application_id)
            .where(
                ApplicationCorrectionRequest.status == CorrectionStatus.PENDING.value
            )
            .order_by(desc(ApplicationCorrectionRequest.created_at))
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def resolve_correction_requests(self, application_id: UUID) -> None:
        """Mark pending correction requests as resolved upon resubmission."""
        stmt = (
            select(ApplicationCorrectionRequest)
            .where(ApplicationCorrectionRequest.application_id == application_id)
            .where(
                ApplicationCorrectionRequest.status == CorrectionStatus.PENDING.value
            )
        )
        pending = self._session.execute(stmt).scalars().all()
        now = _utcnow()
        for p in pending:
            p.status = CorrectionStatus.RESOLVED.value
            p.resolved_at = now
        self._session.flush()
