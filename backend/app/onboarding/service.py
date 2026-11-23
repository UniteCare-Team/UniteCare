"""Domain service for NGO Onboarding lifecycle, revisions, and document management (WP6-B)."""

import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import inspect as sa_inspect

from app.auth.contracts import SecurityAuditLogger
from app.core.config import Settings, get_settings
from app.onboarding.contracts import (
    FileStorageService,
    OnboardingNotificationDispatcher,
    OrganizationCoreAdapter,
)
from app.onboarding.duplicate_detection import DuplicateDetectionEngine
from app.onboarding.enums import (
    ApplicationStatus,
    DocumentScanStatus,
    DocumentType,
    DocumentVerificationStatus,
    NgoCategory,
    VerificationStatus,
)
from app.onboarding.models import (
    ApplicationRevision,
    OrganizationApplication,
    OrganizationDocument,
)
from app.onboarding.repository import OnboardingRepository
from app.onboarding.storage import EXTENSION_TO_CANONICAL_MIME

logger = logging.getLogger("unitecare.onboarding.service")


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class ApplicationValidationError(Exception):
    """Raised when application payload or state fails validation."""


class ApplicationAlreadySubmittedError(ApplicationValidationError):
    """Raised when attempting to submit an application that is already submitted or under review."""


class DuplicateActiveOrganizationError(ApplicationValidationError):
    """Raised when registering a new NGO whose registration number already belongs to a verified active NGO."""


class ApplicationAuthorizationError(Exception):
    """Raised when an applicant attempts unauthorized operations on an application."""


class NgoOnboardingService:
    """Orchestrates NGO onboarding applications, revisions, and compliance documents."""

    def __init__(
        self,
        repository: OnboardingRepository,
        storage_service: FileStorageService,
        duplicate_engine: DuplicateDetectionEngine,
        *,
        organization_core_adapter: OrganizationCoreAdapter | None = None,
        notification_dispatcher: OnboardingNotificationDispatcher | None = None,
        audit_logger: SecurityAuditLogger | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._repo = repository
        self._storage = storage_service
        self._duplicate_engine = duplicate_engine
        self._org_core = organization_core_adapter
        self._notifications = notification_dispatcher
        self._audit_logger = audit_logger
        self._settings = settings or get_settings()
        self._deferred_delete_paths: list[str] = []
        self._last_uploaded_new_storage_path: str | None = None

    @property
    def last_uploaded_new_storage_path(self) -> str | None:
        """Return the storage path newly written during the most recent upload, or None on idempotent reuse."""
        return self._last_uploaded_new_storage_path

    def cleanup_deferred_files(self) -> None:
        """Delete superseded private storage objects after the database transaction commits."""
        paths = list(self._deferred_delete_paths)
        self._deferred_delete_paths.clear()
        for path in paths:
            try:
                self._storage.delete_file(path)
            except OSError, RuntimeError, ValueError:
                logger.warning(
                    "deferred_storage_cleanup_failed path=%s",
                    path,
                )

    def discard_deferred_files(self) -> None:
        """Clear pending post-commit storage deletions after a transaction rollback."""
        self._deferred_delete_paths.clear()

    def _record_durable_audit_event(
        self,
        *,
        organization_id: UUID | None,
        event_type: str,
        actor_user_id: UUID | None,
        details: dict[str, Any],
    ) -> None:
        """Persist a durable onboarding audit event to organization_governance_history when available."""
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
            target_user_id=actor_user_id,
            details=json.dumps(details, default=str),
        )
        session.add(entry)
        session.flush()

    def _user_can_read_application_documents(
        self,
        app: OrganizationApplication,
        requesting_user_id: UUID,
        is_platform_admin: bool,
    ) -> bool:
        """Return True if caller is Platform Admin, applicant, or authorized NGO owner/HQ admin."""
        if is_platform_admin or app.applicant_user_id == requesting_user_id:
            return True
        if app.organization_id is None:
            return False
        session = getattr(self._repo, "_session", None)
        if session is None:
            return False
        inspector = sa_inspect(session.connection())
        if inspector.has_table("organization_owners"):
            from sqlalchemy import select

            from app.governance.enums import OwnerStatus
            from app.governance.models import OrganizationOwner

            is_owner = (
                session.execute(
                    select(OrganizationOwner.id)
                    .where(OrganizationOwner.organization_id == app.organization_id)
                    .where(OrganizationOwner.user_id == requesting_user_id)
                    .where(OrganizationOwner.status == OwnerStatus.ACTIVE.value)
                    .limit(1)
                ).scalar_one_or_none()
                is not None
            )
            if is_owner:
                return True
        if inspector.has_table("user_role_grants"):
            from sqlalchemy import select

            from app.identity.enums import RoleCode, ScopeType
            from app.identity.models import UserRoleGrant

            is_org_admin = (
                session.execute(
                    select(UserRoleGrant.id)
                    .where(UserRoleGrant.user_id == requesting_user_id)
                    .where(UserRoleGrant.revoked_at.is_(None))
                    .where(UserRoleGrant.scope_type == ScopeType.ORGANIZATION.value)
                    .where(UserRoleGrant.scope_id == app.organization_id)
                    .where(
                        UserRoleGrant.role_code.in_(
                            [RoleCode.NGO_OWNER.value, RoleCode.NGO_HQ_ADMIN.value]
                        )
                    )
                    .limit(1)
                ).scalar_one_or_none()
                is not None
            )
            if is_org_admin:
                return True
        return False

    def _storage_object_exists(self, storage_path: str) -> bool:
        exists_fn = getattr(self._storage, "object_exists", None)
        if callable(exists_fn):
            try:
                return bool(exists_fn(storage_path))
            except OSError, RuntimeError, ValueError:
                return False
        return True

    def _is_document_referenced_in_revisions(
        self,
        application_id: UUID,
        document: OrganizationDocument,
    ) -> bool:
        """Preserve storage objects referenced by immutable submitted revisions."""
        revisions = self._repo.get_revisions(application_id)
        doc_id_str = str(document.id)
        for rev in revisions:
            snapshot = rev.snapshot_data or {}
            for snap_doc in snapshot.get("documents", []):
                if snap_doc.get("document_id") == doc_id_str or (
                    snap_doc.get("storage_path")
                    and snap_doc.get("storage_path") == document.storage_path
                ):
                    return True
        return False

    def create_draft_application(
        self,
        applicant_user_id: UUID,
        *,
        legal_name: str,
        display_name: str,
        ngo_category: str = NgoCategory.SOCIETY.value,
        registration_number: str,
        registration_date=None,
        official_email: str,
        official_phone: str,
        website_url: str | None = None,
        address_line1: str,
        address_line2: str | None = None,
        city: str = "Kolkata",
        district: str = "Kolkata",
        state: str = "West Bengal",
        postal_code: str,
        country: str = "India",
        mission_statement: str | None = None,
        assistance_categories: list[str] | None = None,
        areas_of_operation: list[str] | None = None,
        primary_representative_name: str,
        primary_representative_designation: str,
        primary_representative_email: str,
        primary_representative_phone: str,
        previous_application_id: UUID | None = None,
    ) -> OrganizationApplication:
        """Create a new draft application."""
        if not legal_name.strip():
            raise ApplicationValidationError("Legal name is required.")
        if not registration_number.strip():
            raise ApplicationValidationError("Registration number is required.")

        # Reference draft organization in Organization Core if adapter available
        org_id = None
        if self._org_core is not None:
            try:
                org_id = self._org_core.create_draft_organization(
                    legal_name=legal_name.strip(),
                    display_name=display_name.strip() or legal_name.strip(),
                    category=ngo_category,
                    registration_number=registration_number.strip(),
                    official_email=official_email.strip().lower(),
                    official_phone=official_phone.strip(),
                    registration_date=registration_date,
                    address_line1=address_line1.strip(),
                    address_line2=address_line2.strip() if address_line2 else None,
                    city=city.strip(),
                    state_province=state.strip(),
                    postal_code=postal_code.strip(),
                    country_code="IN",
                    mission_statement=mission_statement.strip()
                    if mission_statement
                    else None,
                    website_url=website_url.strip() if website_url else None,
                    operating_areas=", ".join(areas_of_operation)
                    if areas_of_operation
                    else None,
                    jurisdiction=f"{state.strip()} / {district.strip()}",
                    applicant_user_id=applicant_user_id,
                )
            except TypeError:
                org_id = self._org_core.create_draft_organization(
                    legal_name=legal_name.strip(),
                    display_name=display_name.strip() or legal_name.strip(),
                    category=ngo_category,
                    registration_number=registration_number.strip(),
                    official_email=official_email.strip().lower(),
                    official_phone=official_phone.strip(),
                )

        app = OrganizationApplication(
            applicant_user_id=applicant_user_id,
            organization_id=org_id,
            status=ApplicationStatus.DRAFT.value,
            verification_status=VerificationStatus.NOT_SUBMITTED.value,
            current_revision_number=1,
            legal_name=legal_name.strip(),
            display_name=display_name.strip() or legal_name.strip(),
            ngo_category=ngo_category,
            registration_number=registration_number.strip(),
            registration_date=registration_date,
            official_email=official_email.strip().lower(),
            official_phone=official_phone.strip(),
            website_url=website_url.strip() if website_url else None,
            address_line1=address_line1.strip(),
            address_line2=address_line2.strip() if address_line2 else None,
            city=city.strip(),
            district=district.strip(),
            state=state.strip(),
            postal_code=postal_code.strip(),
            country=country.strip(),
            mission_statement=mission_statement.strip() if mission_statement else None,
            assistance_categories=assistance_categories or [],
            areas_of_operation=areas_of_operation or [],
            primary_representative_name=primary_representative_name.strip(),
            primary_representative_designation=primary_representative_designation.strip(),
            primary_representative_email=primary_representative_email.strip().lower(),
            primary_representative_phone=primary_representative_phone.strip(),
            previous_application_id=previous_application_id,
        )

        persisted = self._repo.create_application(app)

        self._record_durable_audit_event(
            organization_id=persisted.organization_id,
            event_type="onboarding.application_created",
            actor_user_id=applicant_user_id,
            details={
                "application_id": str(persisted.id),
                "legal_name": persisted.legal_name,
                "status": persisted.status,
            },
        )

        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_application_draft_created",
                user_id=applicant_user_id,
                details={
                    "application_id": str(persisted.id),
                    "legal_name": persisted.legal_name,
                },
            )

        return persisted

    def update_draft_application(
        self,
        application_id: UUID,
        applicant_user_id: UUID,
        updates: dict[str, Any],
    ) -> OrganizationApplication:
        """Update fields on a draft or correction-requested application."""
        app = self._repo.get_application_by_id(application_id, for_update=True)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if app.applicant_user_id != applicant_user_id:
            raise ApplicationAuthorizationError(
                "You do not have permission to edit this application."
            )

        status_enum = ApplicationStatus(app.status)
        if not status_enum.allows_applicant_edit:
            raise ApplicationValidationError(
                f"Application in status '{app.status}' cannot be edited by the applicant."
            )

        # Permitted fields to update
        editable_fields = {
            "legal_name",
            "display_name",
            "ngo_category",
            "registration_number",
            "registration_date",
            "official_email",
            "official_phone",
            "website_url",
            "address_line1",
            "address_line2",
            "city",
            "district",
            "state",
            "postal_code",
            "country",
            "mission_statement",
            "assistance_categories",
            "areas_of_operation",
            "primary_representative_name",
            "primary_representative_designation",
            "primary_representative_email",
            "primary_representative_phone",
        }

        for key, val in updates.items():
            if key in editable_fields and val is not None:
                setattr(app, key, val)

        app.updated_at = _utcnow()

        if app.organization_id is not None and self._org_core is not None:
            sync_fn = getattr(self._org_core, "sync_draft_organization_fields", None)
            if callable(sync_fn):
                sync_fn(app.organization_id, updates)

        return app

    def upload_document(
        self,
        application_id: UUID,
        applicant_user_id: UUID,
        *,
        document_type: str,
        filename: str,
        file_content: bytes,
        mime_type: str | None = None,
        replace_existing: bool = False,
        defer_old_file_cleanup: bool = False,
    ) -> OrganizationDocument:
        """Upload a compliance document atomically with optional non-destructive replacement.

        Guarantees:
        - File validation (extension, MIME, size, magic bytes) runs before storage write.
        - Idempotent retries with identical (document_type, filename, sha256) return the
          existing verified document without creating duplicate rows or orphan objects.
        - If database metadata persistence fails, the newly uploaded object is immediately
          removed via compensating deletion.
        - When replace_existing=True, the new file is uploaded and persisted FIRST; old
          document metadata is removed ONLY after the new record succeeds, and storage
          objects referenced by historical submitted revisions are preserved.
        """
        self._last_uploaded_new_storage_path = None
        app = self._repo.get_application_by_id(application_id)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if app.applicant_user_id != applicant_user_id:
            raise ApplicationAuthorizationError(
                "You do not have permission to upload documents to this application."
            )

        status_enum = ApplicationStatus(app.status)
        if not status_enum.allows_applicant_edit:
            raise ApplicationValidationError(
                f"Documents cannot be uploaded while application is in status '{app.status}'."
            )

        # Validate doc type
        try:
            doc_type_enum = DocumentType(document_type)
        except ValueError:
            raise ApplicationValidationError(
                f"Invalid document type '{document_type}'. Allowed types: {[e.value for e in DocumentType]}."
            )

        # Compute deterministic checksum before write to support safe idempotent retries
        checksum_candidate = hashlib.sha256(file_content).hexdigest()
        existing_docs = self._repo.get_documents_by_application(application_id)
        same_type_docs = [
            d for d in existing_docs if d.document_type == doc_type_enum.value
        ]
        for existing in same_type_docs:
            if (
                existing.checksum_sha256 == checksum_candidate
                and existing.file_name == filename
                and self._storage_object_exists(existing.storage_path)
            ):
                return existing

        # Save through private storage (validates extension/MIME/size/magic-bytes + post-upload verification)
        try:
            storage_path, checksum, file_size = self._storage.save_file(
                file_content=file_content,
                filename=filename,
                application_id=application_id,
                mime_type=mime_type,
            )
        except TypeError:
            storage_path, checksum, file_size = self._storage.save_file(
                file_content=file_content,
                filename=filename,
                application_id=application_id,
            )

        ext = Path(filename).suffix.lower()
        canonical_mime = (
            mime_type.split(";")[0].strip().lower()
            if mime_type
            else EXTENSION_TO_CANONICAL_MIME.get(ext, "application/octet-stream")
        )

        doc = OrganizationDocument(
            application_id=application_id,
            document_type=doc_type_enum.value,
            file_name=filename,
            file_size_bytes=file_size,
            mime_type=canonical_mime,
            storage_path=storage_path,
            checksum_sha256=checksum,
            uploaded_by_user_id=applicant_user_id,
            scan_status=DocumentScanStatus.CLEAN.value,
            verification_status=DocumentVerificationStatus.PENDING.value,
        )

        try:
            persisted = self._repo.create_document(doc)
        except Exception:
            try:
                self._storage.delete_file(storage_path)
            except OSError, RuntimeError, ValueError:
                logger.warning(
                    "compensating_storage_delete_failed path=%s",
                    storage_path,
                )
            raise

        self._last_uploaded_new_storage_path = storage_path

        # Non-destructive replacement: only remove superseded records AFTER new record is persisted
        if replace_existing and same_type_docs:
            for old_doc in same_type_docs:
                if old_doc.id == persisted.id:
                    continue
                old_path = old_doc.storage_path
                keep_for_history = self._is_document_referenced_in_revisions(
                    application_id, old_doc
                )
                self._repo.delete_document(old_doc)
                if not keep_for_history and old_path and old_path != storage_path:
                    if defer_old_file_cleanup:
                        self._deferred_delete_paths.append(old_path)
                    else:
                        try:
                            self._storage.delete_file(old_path)
                        except OSError, RuntimeError, ValueError:
                            logger.warning(
                                "superseded_storage_delete_failed path=%s",
                                old_path,
                            )

        self._record_durable_audit_event(
            organization_id=app.organization_id,
            event_type=(
                "onboarding.document_replaced"
                if (replace_existing and same_type_docs)
                else "onboarding.document_uploaded"
            ),
            actor_user_id=applicant_user_id,
            details={
                "application_id": str(application_id),
                "document_id": str(persisted.id),
                "document_type": persisted.document_type,
                "file_name": persisted.file_name,
                "file_size_bytes": persisted.file_size_bytes,
                "checksum_sha256": checksum,
                "replaced_count": len(same_type_docs) if replace_existing else 0,
            },
        )

        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_document_uploaded",
                user_id=applicant_user_id,
                details={
                    "application_id": str(application_id),
                    "document_id": str(persisted.id),
                    "document_type": persisted.document_type,
                    "checksum": checksum,
                    "replaced_existing": bool(replace_existing and same_type_docs),
                },
            )

        return persisted

    def replace_document(
        self,
        application_id: UUID,
        document_id: UUID,
        applicant_user_id: UUID,
        *,
        filename: str,
        file_content: bytes,
        mime_type: str | None = None,
        defer_old_file_cleanup: bool = False,
    ) -> OrganizationDocument:
        """Atomically replace a specific uploaded compliance document without losing the old one on failure."""
        app = self._repo.get_application_by_id(application_id)
        if app is None:
            raise ApplicationValidationError("Application not found.")
        if app.applicant_user_id != applicant_user_id:
            raise ApplicationAuthorizationError(
                "You do not have permission to replace documents on this application."
            )
        status_enum = ApplicationStatus(app.status)
        if not status_enum.allows_applicant_edit:
            raise ApplicationValidationError(
                f"Documents cannot be replaced while application is in status '{app.status}'."
            )
        existing_doc = self._repo.get_document_by_id(document_id)
        if existing_doc is None or existing_doc.application_id != application_id:
            raise ApplicationValidationError("Document not found.")

        return self.upload_document(
            application_id=application_id,
            applicant_user_id=applicant_user_id,
            document_type=existing_doc.document_type,
            filename=filename,
            file_content=file_content,
            mime_type=mime_type,
            replace_existing=True,
            defer_old_file_cleanup=defer_old_file_cleanup,
        )

    def delete_document(
        self,
        application_id: UUID,
        document_id: UUID,
        applicant_user_id: UUID,
        *,
        defer_file_cleanup: bool = False,
    ) -> None:
        """Delete an uploaded document while editable (preserving objects needed by historical revisions)."""
        app = self._repo.get_application_by_id(application_id)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if app.applicant_user_id != applicant_user_id:
            raise ApplicationAuthorizationError(
                "You do not have permission to delete documents on this application."
            )

        status_enum = ApplicationStatus(app.status)
        if not status_enum.allows_applicant_edit:
            raise ApplicationValidationError(
                f"Cannot delete documents while application is in status '{app.status}'."
            )

        doc = self._repo.get_document_by_id(document_id)
        if doc is None or doc.application_id != application_id:
            raise ApplicationValidationError("Document not found.")

        keep_for_history = self._is_document_referenced_in_revisions(
            application_id, doc
        )
        old_path = doc.storage_path
        self._repo.delete_document(doc)

        if not keep_for_history and old_path:
            if defer_file_cleanup:
                self._deferred_delete_paths.append(old_path)
            else:
                self._storage.delete_file(old_path)

    def download_document(
        self,
        application_id: UUID,
        document_id: UUID,
        requesting_user_id: UUID,
        is_platform_admin: bool = False,
    ) -> tuple[bytes, str, str]:
        """Authorized download of document bytes. Returns (bytes, filename, mime_type)."""
        app = self._repo.get_application_by_id(application_id)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if not self._user_can_read_application_documents(
            app, requesting_user_id, is_platform_admin
        ):
            raise ApplicationAuthorizationError(
                "Unauthorized access to application document."
            )

        doc = self._repo.get_document_by_id(document_id)
        if doc is None or doc.application_id != application_id:
            raise ApplicationValidationError("Document not found.")

        content = self._storage.read_file(doc.storage_path)
        return content, doc.file_name, doc.mime_type

    def generate_document_signed_url(
        self,
        application_id: UUID,
        document_id: UUID,
        requesting_user_id: UUID,
        *,
        is_platform_admin: bool = False,
        expires_in: int = 300,
    ) -> tuple[str | None, str, int]:
        """Generate a short-lived signed download URL when backed by cloud object storage."""
        app = self._repo.get_application_by_id(application_id)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if not self._user_can_read_application_documents(
            app, requesting_user_id, is_platform_admin
        ):
            raise ApplicationAuthorizationError(
                "Unauthorized access to application document."
            )

        doc = self._repo.get_document_by_id(document_id)
        if doc is None or doc.application_id != application_id:
            raise ApplicationValidationError("Document not found.")

        signer = getattr(self._storage, "generate_presigned_download_url", None)
        ttl = max(30, min(int(expires_in), 900))
        signed_url = (
            signer(doc.storage_path, filename=doc.file_name, expires_in=ttl)
            if callable(signer)
            else None
        )
        return signed_url, doc.file_name, ttl

    def submit_application(
        self,
        application_id: UUID,
        applicant_user_id: UUID,
        submission_notes: str | None = None,
    ) -> ApplicationRevision:
        """Submit draft application, generate revision 1 snapshot, and trigger duplicate detection."""
        app = self._repo.get_application_by_id(application_id, for_update=True)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if app.applicant_user_id != applicant_user_id:
            raise ApplicationAuthorizationError(
                "You do not have permission to submit this application."
            )

        if app.status in (
            ApplicationStatus.SUBMITTED.value,
            ApplicationStatus.UNDER_REVIEW.value,
        ):
            raise ApplicationAlreadySubmittedError(
                "This application has already been submitted and is currently under review."
            )

        if app.status != ApplicationStatus.DRAFT.value:
            raise ApplicationValidationError(
                f"Application can only be submitted from 'draft' status. Current status: '{app.status}'."
            )

        # Validate mandatory submission requirements
        self._validate_for_submission(app)

        # Create immutable snapshot of application data and documents
        snapshot = self._build_snapshot(app)

        revision = ApplicationRevision(
            application_id=app.id,
            revision_number=app.current_revision_number,
            snapshot_data=snapshot,
            submitted_by_user_id=applicant_user_id,
            submission_notes=submission_notes,
        )
        self._repo.create_revision(revision)

        # Transition application state
        app.status = ApplicationStatus.SUBMITTED.value
        app.verification_status = VerificationStatus.PENDING.value
        app.submitted_at = _utcnow()
        app.updated_at = _utcnow()

        # Run duplicate detection scan
        candidates = self._duplicate_engine.scan_for_duplicates(app)
        if candidates:
            self._duplicate_engine.record_duplicate_candidates(app.id, candidates)

        # Dispatch notification
        if self._notifications is not None:
            self._notifications.send_application_submitted_email(
                email=app.official_email,
                application_id=app.id,
                legal_name=app.legal_name,
            )

        self._record_durable_audit_event(
            organization_id=app.organization_id,
            event_type="onboarding.application_submitted",
            actor_user_id=applicant_user_id,
            details={
                "application_id": str(app.id),
                "revision_number": revision.revision_number,
                "legal_name": app.legal_name,
                "duplicate_candidates_count": len(candidates),
            },
        )

        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_application_submitted",
                user_id=applicant_user_id,
                details={
                    "application_id": str(app.id),
                    "revision_number": revision.revision_number,
                    "legal_name": app.legal_name,
                    "duplicate_candidates_count": len(candidates),
                },
            )

        return revision

    def resubmit_application(
        self,
        application_id: UUID,
        applicant_user_id: UUID,
        submission_notes: str | None = None,
    ) -> ApplicationRevision:
        """Resubmit application after corrections, generating a new revision snapshot."""
        app = self._repo.get_application_by_id(application_id, for_update=True)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if app.applicant_user_id != applicant_user_id:
            raise ApplicationAuthorizationError(
                "You do not have permission to resubmit this application."
            )

        if app.status in (
            ApplicationStatus.SUBMITTED.value,
            ApplicationStatus.UNDER_REVIEW.value,
        ):
            raise ApplicationAlreadySubmittedError(
                "This application has already been submitted and is currently under review."
            )

        if app.status != ApplicationStatus.CORRECTION_REQUESTED.value:
            raise ApplicationValidationError(
                f"Application can only be resubmitted from 'correction_requested' status. Current: '{app.status}'."
            )

        self._validate_for_submission(app)

        # Resolve pending correction requests
        self._repo.resolve_correction_requests(app.id)

        # Increment revision number
        app.current_revision_number += 1
        snapshot = self._build_snapshot(app)

        revision = ApplicationRevision(
            application_id=app.id,
            revision_number=app.current_revision_number,
            snapshot_data=snapshot,
            submitted_by_user_id=applicant_user_id,
            submission_notes=submission_notes,
        )
        self._repo.create_revision(revision)

        # Transition back to submitted
        app.status = ApplicationStatus.SUBMITTED.value
        app.verification_status = VerificationStatus.PENDING.value
        app.submitted_at = _utcnow()
        app.updated_at = _utcnow()

        # Re-scan for duplicates
        candidates = self._duplicate_engine.scan_for_duplicates(app)
        if candidates:
            self._duplicate_engine.record_duplicate_candidates(app.id, candidates)

        if self._notifications is not None:
            self._notifications.send_application_submitted_email(
                email=app.official_email,
                application_id=app.id,
                legal_name=app.legal_name,
            )

        self._record_durable_audit_event(
            organization_id=app.organization_id,
            event_type="onboarding.application_resubmitted",
            actor_user_id=applicant_user_id,
            details={
                "application_id": str(app.id),
                "revision_number": revision.revision_number,
                "legal_name": app.legal_name,
                "submission_notes": submission_notes,
            },
        )

        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_application_resubmitted",
                user_id=applicant_user_id,
                details={
                    "application_id": str(app.id),
                    "revision_number": revision.revision_number,
                    "legal_name": app.legal_name,
                },
            )

        return revision

    def withdraw_application(
        self,
        application_id: UUID,
        applicant_user_id: UUID,
        reason: str | None = None,
    ) -> OrganizationApplication:
        """Withdraw an application."""
        app = self._repo.get_application_by_id(application_id, for_update=True)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if app.applicant_user_id != applicant_user_id:
            raise ApplicationAuthorizationError(
                "You do not have permission to withdraw this application."
            )

        status_enum = ApplicationStatus(app.status)
        if status_enum.is_terminal:
            raise ApplicationValidationError(
                f"Application in status '{app.status}' cannot be withdrawn."
            )

        app.status = ApplicationStatus.WITHDRAWN.value
        app.updated_at = _utcnow()

        self._record_durable_audit_event(
            organization_id=app.organization_id,
            event_type="onboarding.application_withdrawn",
            actor_user_id=applicant_user_id,
            details={"application_id": str(app.id), "reason": reason},
        )

        if self._audit_logger is not None:
            self._audit_logger.log_audit_event(
                "ngo_application_withdrawn",
                user_id=applicant_user_id,
                details={"application_id": str(app.id), "reason": reason},
            )

        return app

    def get_application(
        self,
        application_id: UUID,
        requesting_user_id: UUID,
        is_platform_admin: bool = False,
    ) -> OrganizationApplication:
        """Retrieve application detail with authorization check."""
        app = self._repo.get_application_by_id(application_id)
        if app is None:
            raise ApplicationValidationError("Application not found.")

        if not is_platform_admin and app.applicant_user_id != requesting_user_id:
            raise ApplicationAuthorizationError("Unauthorized access to application.")

        return app

    def list_own_applications(
        self, applicant_user_id: UUID
    ) -> list[OrganizationApplication]:
        """List all applications owned by this applicant."""
        return self._repo.list_applications_by_applicant(applicant_user_id)

    def _validate_for_submission(self, app: OrganizationApplication) -> None:
        """Check all required information and at least one compliance document exist."""
        errors: list[str] = []

        if not app.legal_name or not app.legal_name.strip():
            errors.append("Legal name is required.")
        if not app.registration_number or not app.registration_number.strip():
            errors.append("Registration number is required.")
        if not app.official_email or not app.official_email.strip():
            errors.append("Official email is required.")
        if not app.official_phone or not app.official_phone.strip():
            errors.append("Official phone is required.")
        if not app.address_line1 or not app.address_line1.strip():
            errors.append("Registered address is required.")
        if not app.city or not app.city.strip():
            errors.append("City is required.")
        if not app.district or not app.district.strip():
            errors.append("District is required.")
        if not app.state or not app.state.strip():
            errors.append("State is required.")
        if not app.postal_code or not app.postal_code.strip():
            errors.append("Postal code is required.")
        if (
            not app.primary_representative_name
            or not app.primary_representative_name.strip()
        ):
            errors.append("Primary representative name is required.")
        if (
            not app.primary_representative_email
            or not app.primary_representative_email.strip()
        ):
            errors.append("Primary representative email is required.")
        if (
            not app.primary_representative_phone
            or not app.primary_representative_phone.strip()
        ):
            errors.append("Primary representative phone is required.")
        docs = self._repo.get_documents_by_application(app.id)
        if not docs:
            errors.append(
                "At least one compliance document must be uploaded before submission."
            )

        if errors:
            raise ApplicationValidationError("; ".join(errors))

    def _build_snapshot(self, app: OrganizationApplication) -> dict[str, Any]:
        """Create a complete serializable snapshot of the application state."""
        docs = self._repo.get_documents_by_application(app.id)
        return {
            "application_id": str(app.id),
            "applicant_user_id": str(app.applicant_user_id),
            "organization_id": str(app.organization_id)
            if app.organization_id
            else None,
            "legal_name": app.legal_name,
            "display_name": app.display_name,
            "ngo_category": app.ngo_category,
            "registration_number": app.registration_number,
            "registration_date": app.registration_date.isoformat()
            if app.registration_date
            else None,
            "official_email": app.official_email,
            "official_phone": app.official_phone,
            "website_url": app.website_url,
            "address": {
                "address_line1": app.address_line1,
                "address_line2": app.address_line2,
                "city": app.city,
                "district": app.district,
                "state": app.state,
                "postal_code": app.postal_code,
                "country": app.country,
            },
            "operational_details": {
                "mission_statement": app.mission_statement,
                "assistance_categories": list(app.assistance_categories or []),
                "areas_of_operation": list(app.areas_of_operation or []),
            },
            "representative": {
                "name": app.primary_representative_name,
                "designation": app.primary_representative_designation,
                "email": app.primary_representative_email,
                "phone": app.primary_representative_phone,
            },
            "documents": [
                {
                    "document_id": str(doc.id),
                    "document_type": doc.document_type,
                    "file_name": doc.file_name,
                    "file_size_bytes": doc.file_size_bytes,
                    "checksum_sha256": doc.checksum_sha256,
                    "mime_type": doc.mime_type,
                    "storage_path": doc.storage_path,
                }
                for doc in docs
            ],
            "timestamp": _utcnow().isoformat(),
        }
