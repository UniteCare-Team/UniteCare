"""Domain service for Volunteer Onboarding Applications, Direct Registration, Invitations & Membership Policy."""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.otp.delivery import (
    build_delivery_provider_from_settings,
    get_delivery_provider,
    is_delivery_provider_overridden,
)
from app.core.config import Settings, get_settings
from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import AccountStatus, IdentifierType, RoleCode
from app.identity.exceptions import InvalidIdentifierError
from app.identity.models import UserAccount, UserIdentifier
from app.identity.normalizers import normalize_email, normalize_phone
from app.identity.service import IdentityService
from app.members.encryption import (
    GovernmentIDStorageError,
    PrivateGovernmentIDStore,
)
from app.members.enums import (
    AccountCategory,
    GovernmentIDVerificationStatus,
    GovIDAccessAction,
    MemberAuditAction,
    MembershipStatus,
    VolunteerInvitationStatus,
)
from app.members.models import (
    GovernmentIDAccessLog,
    GovernmentIDDocument,
    MemberAuditLog,
    OrganizationMembership,
    VolunteerInvitation,
)
from app.members.service import (
    MemberConflictError,
    MemberForbiddenError,
    MemberNotFoundError,
    MemberService,
    MemberValidationError,
    _as_utc,
    _generate_member_code,
)
from app.onboarding.document_validation import (
    CANONICAL_MIME_TO_DEFAULT_EXTENSION,
    detect_document_format_from_bytes,
)
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.volunteers.enums import (
    BackgroundCheckStatus,
    VolunteerApplicationStatus,
    VolunteerConsentType,
    VolunteerOccupation,
)
from app.volunteers.models import (
    VolunteerApplication,
    VolunteerApplicationDocument,
    VolunteerApplicationEvent,
    VolunteerConsentRecord,
)
from app.volunteers.schemas import (
    DirectRegisterVolunteerRequest,
    InlineSupportingDocumentInput,
    VolunteerApplicationCreateRequest,
    VolunteerApplicationUpdateRequest,
)

CURRENT_CONSENT_VERSION = "1.0"
MINIMUM_ADULT_AGE = 18
MINIMUM_VOLUNTEER_AGE = 14

REQUIRED_ADULT_CONSENTS = {
    VolunteerConsentType.VOLUNTEER_DECLARATION,
    VolunteerConsentType.ACCURACY_DECLARATION,
    VolunteerConsentType.PRIVACY_DATA_CONSENT,
    VolunteerConsentType.DOCUMENT_PROCESSING_CONSENT,
    VolunteerConsentType.NGO_VOLUNTEER_TERMS,
}

WEST_BENGAL_DISTRICTS = [
    "Alipurduar",
    "Bankura",
    "Birbhum",
    "Cooch Behar",
    "Dakshin Dinajpur",
    "Darjeeling",
    "Hooghly",
    "Howrah",
    "Jalpaiguri",
    "Jhargram",
    "Kalimpong",
    "Kolkata",
    "Malda",
    "Murshidabad",
    "Nadia",
    "North 24 Parganas",
    "Paschim Bardhaman",
    "Paschim Medinipur",
    "Purba Bardhaman",
    "Purba Medinipur",
    "Purulia",
    "South 24 Parganas",
    "Uttar Dinajpur",
]

DEFAULT_AREAS_OF_INTEREST = [
    "Food and nutrition",
    "Healthcare",
    "Education",
    "Disaster relief",
    "Community outreach",
    "Elderly care",
    "Child welfare",
    "Environmental activities",
    "Logistics and distribution",
    "Administrative support",
    "Digital and technical support",
    "Fundraising support",
]

DEFAULT_SKILLS = [
    "First aid",
    "Medical assistance",
    "Teaching",
    "Data entry",
    "Driving",
    "Logistics",
    "Communication",
    "Translation",
    "Computer skills",
    "Community outreach",
]

logger = logging.getLogger("unitecare.volunteers")


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _generate_application_code() -> str:
    return f"UC-VOL-{secrets.token_hex(4).upper()}"


def calculate_age(dob: date, *, as_of: date | None = None) -> int:
    """Reliably compute chronological age from date of birth on the server."""
    today = as_of or _utcnow().date()
    years = today.year - dob.year
    if (today.month, today.day) < (dob.month, dob.day):
        years -= 1
    return years


def _mask_phone(phone: str) -> str:
    if len(phone) <= 6:
        return "****"
    return f"{phone[:4]}****{phone[-3:]}"


class VolunteerOnboardingService:
    """Coordinates volunteer applications (Route A), direct NGO registration (Route B),
    invitations (Route C), single-active-primary-NGO policy, safeguarding, and notifications.
    """

    def __init__(
        self,
        session: Session,
        settings: Settings | None = None,
        doc_store: PrivateGovernmentIDStore | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._identity = IdentityService(session)
        self._member_service = MemberService(
            session=session, settings=self._settings, gov_id_store=doc_store
        )
        self._doc_store = doc_store or PrivateGovernmentIDStore(self._settings)

    # ------------------------------------------------------------------
    # Public Configuration & Eligible NGOs
    # ------------------------------------------------------------------

    def get_onboarding_config(self) -> dict[str, Any]:
        return {
            "default_state": "West Bengal",
            "default_country": "India",
            "west_bengal_districts": WEST_BENGAL_DISTRICTS,
            "areas_of_interest": DEFAULT_AREAS_OF_INTEREST,
            "skills": DEFAULT_SKILLS,
            "occupations": [o.value for o in VolunteerOccupation],
            "availability_days": [
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
            ],
            "availability_time_slots": [
                "Morning (6 AM - 12 PM)",
                "Afternoon (12 PM - 5 PM)",
                "Evening (5 PM - 9 PM)",
                "Flexible / On-call",
            ],
            "consent_version": CURRENT_CONSENT_VERSION,
            "safeguarding_policy": {
                "adult_minimum_age": MINIMUM_ADULT_AGE,
                "minor_minimum_age": MINIMUM_VOLUNTEER_AGE,
                "guardian_consent_required_under_18": True,
                "note": (
                    "Applicants under 18 require documented parent/guardian consent "
                    "and are restricted from hazardous field deployments pending NGO safeguarding review."
                ),
            },
        }

    def list_eligible_ngos_for_volunteers(
        self, *, search: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        """List verified and operational NGOs eligible to accept volunteer applications."""
        stmt = (
            select(Organization)
            .where(
                Organization.status == OrganizationStatus.ACTIVE.value,
                Organization.verification_status == VerificationStatus.VERIFIED.value,
            )
            .order_by(Organization.name.asc())
        )
        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Organization.name.ilike(term),
                    Organization.display_name.ilike(term),
                    Organization.city.ilike(term),
                    Organization.operating_areas.ilike(term),
                )
            )
        orgs = self._session.execute(stmt.limit(limit)).scalars().all()
        results: list[dict[str, Any]] = []
        for org in orgs:
            branches = (
                self._session.execute(
                    select(OrganizationBranch)
                    .where(
                        OrganizationBranch.organization_id == org.id,
                        OrganizationBranch.operational_status
                        == BranchOperationalStatus.ACTIVE.value,
                    )
                    .order_by(
                        OrganizationBranch.is_headquarters.desc(),
                        OrganizationBranch.name.asc(),
                    )
                )
                .scalars()
                .all()
            )
            results.append(
                {
                    "id": org.id,
                    "name": org.name,
                    "display_name": org.display_name,
                    "description": org.description,
                    "category": org.category,
                    "city": org.city,
                    "state_province": org.state_province,
                    "operating_areas": org.operating_areas,
                    "branches": [
                        {
                            "id": b.id,
                            "name": b.name,
                            "city": b.city,
                            "state_province": b.state_province,
                            "is_headquarters": b.is_headquarters,
                        }
                        for b in branches
                    ],
                }
            )
        return results

    # ------------------------------------------------------------------
    # Internal Helpers: Canonical Identity, Notifications & Policy
    # ------------------------------------------------------------------

    def _validate_eligible_ngo(
        self, organization_id: UUID, branch_id: UUID | None
    ) -> tuple[Organization, OrganizationBranch | None]:
        org = self._session.get(Organization, organization_id)
        if org is None:
            raise MemberNotFoundError("Selected NGO organization was not found.")
        if (
            org.status != OrganizationStatus.ACTIVE.value
            or org.verification_status != VerificationStatus.VERIFIED.value
        ):
            raise MemberValidationError(
                "Selected NGO is not currently verified and active for volunteer onboarding."
            )
        branch: OrganizationBranch | None = None
        if branch_id is not None:
            branch = self._session.get(OrganizationBranch, branch_id)
            if branch is None or branch.organization_id != organization_id:
                raise MemberValidationError(
                    "Selected branch does not belong to the chosen NGO."
                )
            if branch.operational_status != BranchOperationalStatus.ACTIVE.value:
                raise MemberValidationError(
                    "Selected branch is not currently operational."
                )
        return org, branch

    def _resolve_or_create_canonical_user(
        self,
        *,
        normalized_phone: str,
        full_name: str,
        normalized_email: str | None = None,
        authenticated_user_id: UUID | None = None,
    ) -> tuple[UserAccount, bool, bool]:
        """Reuse existing canonical UserAccount by phone (never duplicate!).

        Returns:
            (user, existing_account_reused, phone_is_verified)
        """
        existing_phone_ident = self._session.execute(
            select(UserIdentifier).where(
                UserIdentifier.identifier_type == IdentifierType.PHONE.value,
                UserIdentifier.normalized_value == normalized_phone,
            )
        ).scalar_one_or_none()

        if existing_phone_ident is not None:
            user = self._session.get(UserAccount, existing_phone_ident.user_id)
            if user is None:
                raise MemberNotFoundError("Associated user account not found.")
            if user.status in {
                AccountStatus.SUSPENDED.value,
                AccountStatus.DEACTIVATED.value,
                AccountStatus.BANNED.value,
            }:
                raise MemberForbiddenError(
                    "This account is currently restricted from new volunteer onboarding."
                )
            if not user.full_name and full_name:
                user.full_name = full_name.strip()
            self._session.flush()
            return user, True, bool(existing_phone_ident.is_verified)

        if authenticated_user_id is not None:
            user = self._session.get(UserAccount, authenticated_user_id)
            if user is not None:
                self._identity.register_identifier(
                    user.id,
                    IdentifierType.PHONE,
                    normalized_phone,
                    is_verified=False,
                    make_primary=False,
                )
                if not user.full_name and full_name:
                    user.full_name = full_name.strip()
                self._session.flush()
                return user, True, False

        # Create a new canonical identity with an unverified phone identifier
        # (never creates a password; volunteer must verify phone via OTP before full access)
        user = UserAccount(
            status=AccountStatus.ACTIVE.value,
            full_name=full_name.strip(),
        )
        self._session.add(user)
        self._session.flush()

        self._identity.register_identifier(
            user.id,
            IdentifierType.PHONE,
            normalized_phone,
            is_verified=False,
            make_primary=False,
        )

        # Attach email as unverified secondary identifier only if not already owned by another account
        if normalized_email:
            existing_email_ident = self._session.execute(
                select(UserIdentifier).where(
                    UserIdentifier.identifier_type == IdentifierType.EMAIL.value,
                    UserIdentifier.normalized_value == normalized_email,
                )
            ).scalar_one_or_none()
            if existing_email_ident is None:
                self._identity.register_identifier(
                    user.id,
                    IdentifierType.EMAIL,
                    normalized_email,
                    is_verified=False,
                    make_primary=False,
                )

        self._session.flush()
        return user, False, False

    def _notify_sms_best_effort(
        self, phone: str, message: str, *, purpose: str
    ) -> bool:
        """Send non-PII operational notification via existing SMS delivery provider if supported."""
        provider = (
            get_delivery_provider()
            if is_delivery_provider_overridden()
            else build_delivery_provider_from_settings(self._settings)
        )
        send_text = getattr(provider, "send_text", None)
        if not callable(send_text):
            return False
        try:
            send_text(phone, message, purpose=purpose)
            return True
        except Exception:  # noqa: BLE001
            return False

    def _enforce_single_active_primary_ngo(
        self, *, user_id: UUID, target_org_id: UUID
    ) -> None:
        """Transactionally enforce that a volunteer holds at most one active primary NGO membership."""
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.role_code == RoleCode.VOLUNTEER.value,
            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
            OrganizationMembership.is_primary_ngo.is_(True),
            OrganizationMembership.organization_id != target_org_id,
        )
        dialect_name = self._session.bind.dialect.name if self._session.bind else ""
        if dialect_name != "sqlite":
            stmt = stmt.with_for_update()

        conflict = self._session.execute(stmt).scalar_one_or_none()
        if conflict is not None:
            conflict_org = self._session.get(Organization, conflict.organization_id)
            org_label = (
                (conflict_org.display_name or conflict_org.name)
                if conflict_org
                else "another NGO"
            )
            raise MemberConflictError(
                f"This volunteer already has an active primary NGO membership with {org_label}. "
                "They must formally leave or end their current primary membership before joining another NGO."
            )

    def _record_event(
        self,
        *,
        application: VolunteerApplication,
        event_type: str,
        actor_user_id: UUID | None = None,
        from_status: str | None = None,
        to_status: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._session.add(
            VolunteerApplicationEvent(
                application_id=application.id,
                organization_id=application.organization_id,
                actor_user_id=actor_user_id,
                event_type=event_type,
                from_status=from_status,
                to_status=to_status,
                reason=reason,
                metadata_json=metadata,
            )
        )

    def _save_supporting_document(
        self,
        *,
        application: VolunteerApplication,
        doc_input: InlineSupportingDocumentInput,
    ) -> VolunteerApplicationDocument:
        raw_b64 = (doc_input.content_base64 or "").strip()
        if not raw_b64:
            raise GovernmentIDStorageError(
                "Supporting document file cannot be empty. Accepted formats: PDF (.pdf), PNG (.png), and JPEG (.jpg, .jpeg) up to 10 MB.",
                error_code="DOCUMENT_MISSING_FILE",
                http_status=400,
                diagnostic_reason="missing_or_empty_file",
            )
        try:
            raw_bytes = base64.b64decode(raw_b64, validate=True)
        except Exception as exc:
            raise MemberValidationError(
                f"Invalid base64 encoding for document '{doc_input.file_name}'."
            ) from exc

        saved = self._doc_store.save_encrypted(
            user_id=application.user_id,
            file_content=raw_bytes,
            filename=doc_input.file_name,
            mime_type=doc_input.mime_type,
        )

        safe_name = str(saved["safe_filename"])
        doc = VolunteerApplicationDocument(
            application_id=application.id,
            user_id=application.user_id,
            category=doc_input.category.value,
            title=doc_input.title.strip() if doc_input.title else safe_name,
            file_name=safe_name,
            mime_type=str(saved["mime_type"]),
            file_size_bytes=int(saved["file_size"]),  # type: ignore[arg-type]
            checksum_sha256=str(saved["checksum_sha256"]),
            storage_key=str(saved["storage_key"]),
            is_encrypted=True,
            encryption_key_id=str(saved["encryption_key_id"]),
            verification_status="pending",
        )
        self._session.add(doc)
        self._session.flush()
        return doc

    # ------------------------------------------------------------------
    # Serialization Helpers
    # ------------------------------------------------------------------

    def _serialize_summary(self, app: VolunteerApplication) -> dict[str, Any]:
        org = self._session.get(Organization, app.organization_id)
        branch = (
            self._session.get(OrganizationBranch, app.branch_id)
            if app.branch_id
            else None
        )
        gov_doc = (
            self._session.get(GovernmentIDDocument, app.government_id_document_id)
            if app.government_id_document_id
            else None
        )
        membership = (
            self._session.get(OrganizationMembership, app.approved_membership_id)
            if app.approved_membership_id
            else None
        )
        return {
            "id": app.id,
            "application_code": app.application_code,
            "user_id": app.user_id,
            "organization_id": app.organization_id,
            "organization_name": (org.display_name or org.name) if org else None,
            "branch_id": app.branch_id,
            "branch_name": branch.name if branch else None,
            "full_name": app.full_name,
            "calculated_age": calculate_age(app.date_of_birth),
            "is_minor": app.is_minor,
            "primary_phone": app.primary_phone,
            "email": app.email,
            "city_locality": app.city_locality,
            "district": app.district,
            "state": app.state,
            "occupation": app.occupation,
            "areas_of_interest": app.areas_of_interest or [],
            "skills": app.skills or [],
            "status": app.status,
            "background_check_status": app.background_check_status,
            "gov_id_status": gov_doc.verification_status if gov_doc else None,
            "additional_info_request_reason": app.additional_info_request_reason,
            "rejection_reason": app.rejection_reason,
            "approved_membership_id": app.approved_membership_id,
            "member_code": membership.member_code if membership else None,
            "membership_status": membership.status if membership else None,
            "submitted_at": app.submitted_at,
            "reviewed_at": app.reviewed_at,
            "created_at": app.created_at,
            "updated_at": app.updated_at,
        }

    def _serialize_detail(
        self, app: VolunteerApplication, *, include_internal_notes: bool = False
    ) -> dict[str, Any]:
        summary = self._serialize_summary(app)
        gov_doc = (
            self._session.get(GovernmentIDDocument, app.government_id_document_id)
            if app.government_id_document_id
            else None
        )
        docs = (
            self._session.execute(
                select(VolunteerApplicationDocument)
                .where(VolunteerApplicationDocument.application_id == app.id)
                .order_by(VolunteerApplicationDocument.created_at.desc())
            )
            .scalars()
            .all()
        )
        consents = (
            self._session.execute(
                select(VolunteerConsentRecord)
                .where(VolunteerConsentRecord.application_id == app.id)
                .order_by(VolunteerConsentRecord.accepted_at.asc())
            )
            .scalars()
            .all()
        )
        events = (
            self._session.execute(
                select(VolunteerApplicationEvent)
                .where(VolunteerApplicationEvent.application_id == app.id)
                .order_by(VolunteerApplicationEvent.created_at.desc())
            )
            .scalars()
            .all()
        )
        summary.update(
            {
                "date_of_birth": app.date_of_birth,
                "gender": app.gender,
                "whatsapp_same_as_primary": app.whatsapp_same_as_primary,
                "whatsapp_phone": app.whatsapp_phone,
                "address_line": app.address_line,
                "pin_code": app.pin_code,
                "country": app.country,
                "emergency_contact_name": app.emergency_contact_name,
                "emergency_contact_relationship": app.emergency_contact_relationship,
                "emergency_contact_phone": app.emergency_contact_phone,
                "emergency_contact_alternate": app.emergency_contact_alternate,
                "availability_days": app.availability_days or [],
                "availability_time_slots": app.availability_time_slots or [],
                "preferred_hours_per_week": app.preferred_hours_per_week,
                "availability_notes": app.availability_notes,
                "qualifications": app.qualifications or [],
                "occupation_details": app.occupation_details,
                "has_prior_experience": app.has_prior_experience,
                "experience_entries": app.experience_entries or [],
                "government_id_document_id": app.government_id_document_id,
                "government_id_metadata": (
                    self._member_service._serialize_gov_id(gov_doc) if gov_doc else None
                ),
                "background_check_notes": (
                    app.background_check_notes if include_internal_notes else None
                ),
                "background_check_updated_at": app.background_check_updated_at,
                "medical_safety_notes": app.medical_safety_notes,
                "medical_info_consent_given": app.medical_info_consent_given,
                "guardian_name": app.guardian_name,
                "guardian_relationship": app.guardian_relationship,
                "guardian_phone": app.guardian_phone,
                "guardian_email": app.guardian_email,
                "internal_review_notes": (
                    app.internal_review_notes if include_internal_notes else None
                ),
                "documents": [
                    {
                        "id": d.id,
                        "application_id": d.application_id,
                        "category": d.category,
                        "title": d.title,
                        "file_name": d.file_name,
                        "mime_type": d.mime_type,
                        "file_size_bytes": d.file_size_bytes,
                        "is_encrypted": d.is_encrypted,
                        "verification_status": d.verification_status,
                        "created_at": d.created_at,
                    }
                    for d in docs
                ],
                "consents": [
                    {
                        "id": c.id,
                        "consent_type": c.consent_type,
                        "agreement_version": c.agreement_version,
                        "accepted": c.accepted,
                        "accepted_at": c.accepted_at,
                    }
                    for c in consents
                ],
                "events": [
                    {
                        "id": e.id,
                        "event_type": e.event_type,
                        "from_status": e.from_status,
                        "to_status": e.to_status,
                        "reason": e.reason,
                        "actor_user_id": e.actor_user_id,
                        "created_at": e.created_at,
                    }
                    for e in events
                ],
            }
        )
        return summary

    # ------------------------------------------------------------------
    # Route A: Public / Applicant Volunteer Application Flow
    # ------------------------------------------------------------------

    def create_volunteer_application(
        self,
        *,
        payload: VolunteerApplicationCreateRequest,
        authenticated_user_id: UUID | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> dict[str, Any]:
        """Create and submit (or save draft) a volunteer application without requiring email+password."""
        org, branch = self._validate_eligible_ngo(
            payload.organization_id, payload.branch_id
        )

        # Normalize & validate phone numbers and email
        try:
            primary_phone = normalize_phone(payload.primary_phone)
        except InvalidIdentifierError as exc:
            raise MemberValidationError(f"Primary phone invalid: {exc}") from exc

        if payload.whatsapp_same_as_primary:
            whatsapp_phone = primary_phone
        else:
            if not payload.whatsapp_phone:
                raise MemberValidationError(
                    "WhatsApp phone number is required when not using primary phone."
                )
            try:
                whatsapp_phone = normalize_phone(payload.whatsapp_phone)
            except InvalidIdentifierError as exc:
                raise MemberValidationError(f"WhatsApp phone invalid: {exc}") from exc

        try:
            normalized_email = normalize_email(payload.email)
        except InvalidIdentifierError as exc:
            raise MemberValidationError(f"Email address invalid: {exc}") from exc

        try:
            emergency_phone = normalize_phone(payload.emergency_contact_phone)
        except InvalidIdentifierError as exc:
            raise MemberValidationError(
                f"Emergency contact phone invalid: {exc}"
            ) from exc

        # Reliable server-side age calculation & safeguarding checks
        age = calculate_age(payload.date_of_birth)
        if age < MINIMUM_VOLUNTEER_AGE:
            raise MemberValidationError(
                f"Applicants must be at least {MINIMUM_VOLUNTEER_AGE} years old to apply as a volunteer."
            )
        if age > 110:
            raise MemberValidationError("Please provide a valid date of birth.")

        is_minor = age < MINIMUM_ADULT_AGE
        guardian_phone: str | None = None
        if is_minor:
            if (
                not payload.guardian_name
                or not payload.guardian_relationship
                or not payload.guardian_phone
            ):
                raise MemberValidationError(
                    "Applicants under 18 must provide guardian name, relationship, and phone number."
                )
            try:
                guardian_phone = normalize_phone(payload.guardian_phone)
            except InvalidIdentifierError as exc:
                raise MemberValidationError(f"Guardian phone invalid: {exc}") from exc

        if payload.medical_safety_notes and not payload.medical_info_consent_given:
            raise MemberValidationError(
                "Explicit consent is required to store optional medical safety information."
            )

        # Enforce required versioned consents when submitting
        if not payload.save_as_draft:
            accepted_types = {c.consent_type for c in payload.consents if c.accepted}
            missing = REQUIRED_ADULT_CONSENTS - accepted_types
            if missing:
                missing_str = ", ".join(sorted(m.value for m in missing))
                raise MemberValidationError(
                    f"Required consent declarations must be accepted before submission: {missing_str}."
                )
            if is_minor and VolunteerConsentType.GUARDIAN_CONSENT not in accepted_types:
                raise MemberValidationError(
                    "Guardian consent declaration is required for applicants under 18."
                )

        # Reuse existing canonical person identity or create one without duplicating
        user, existing_reused, _phone_verified = self._resolve_or_create_canonical_user(
            normalized_phone=primary_phone,
            full_name=payload.full_name,
            normalized_email=normalized_email,
            authenticated_user_id=authenticated_user_id,
        )

        # Prevent duplicate active open application to the same NGO
        open_existing = self._session.execute(
            select(VolunteerApplication).where(
                VolunteerApplication.user_id == user.id,
                VolunteerApplication.organization_id == org.id,
                VolunteerApplication.status.in_(
                    [
                        VolunteerApplicationStatus.SUBMITTED.value,
                        VolunteerApplicationStatus.UNDER_REVIEW.value,
                        VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED.value,
                        VolunteerApplicationStatus.RESUBMITTED.value,
                    ]
                ),
            )
        ).scalar_one_or_none()
        if open_existing is not None:
            raise MemberConflictError(
                f"You already have an open volunteer application ({open_existing.application_code}) for this NGO."
            )

        # Ensure worker profile exists and stays synchronized
        availability_summary = (
            ", ".join(payload.availability_days[:3])
            if payload.availability_days
            else None
        )
        self._member_service.ensure_worker_profile(
            user_id=user.id,
            account_category=AccountCategory.VOLUNTEER,
            full_name=payload.full_name,
            skills=payload.skills,
            availability=availability_summary,
            location_city=payload.city_locality,
            location_state=payload.state,
            location_postal_code=payload.pin_code,
            emergency_contact_name=payload.emergency_contact_name,
            emergency_contact_phone=emergency_phone,
        )

        # Optional inline encrypted Government ID upload
        gov_id_doc_id: UUID | None = None
        uploaded_storage_keys: list[str] = []
        if payload.government_id is not None:
            raw_front_b64 = (payload.government_id.front_content_base64 or "").strip()
            if not raw_front_b64:
                raise GovernmentIDStorageError(
                    "Government ID document file cannot be empty. Accepted formats: PDF (.pdf), PNG (.png), and JPEG (.jpg, .jpeg) up to 10 MB.",
                    error_code="DOCUMENT_MISSING_FILE",
                    http_status=400,
                    diagnostic_reason="missing_or_empty_file",
                )
            try:
                front_bytes = base64.b64decode(raw_front_b64, validate=True)
                back_b64 = (payload.government_id.back_content_base64 or "").strip()
                back_bytes = (
                    base64.b64decode(back_b64, validate=True) if back_b64 else None
                )
            except Exception as exc:
                raise MemberValidationError(
                    "Invalid base64 encoding for government ID document."
                ) from exc
            gov_meta = self._member_service.upload_government_id(
                user_id=user.id,
                document_type=payload.government_id.document_type,
                document_number=payload.government_id.document_number,
                front_bytes=front_bytes,
                front_filename=payload.government_id.front_file_name,
                front_mime_type=payload.government_id.front_mime_type,
                back_bytes=back_bytes,
                back_filename=payload.government_id.back_file_name,
                back_mime_type=payload.government_id.back_mime_type,
                ip_address=ip_address,
            )
            gov_id_doc_id = gov_meta["id"]
            gov_doc = self._session.get(GovernmentIDDocument, gov_id_doc_id)
            if gov_doc is not None:
                uploaded_storage_keys.append(gov_doc.front_storage_key)
                if gov_doc.back_storage_key:
                    uploaded_storage_keys.append(gov_doc.back_storage_key)

        raw_tracking_token = f"UC-TRK-{secrets.token_urlsafe(24)}"
        now = _utcnow()
        initial_status = (
            VolunteerApplicationStatus.DRAFT.value
            if payload.save_as_draft
            else VolunteerApplicationStatus.SUBMITTED.value
        )

        application = VolunteerApplication(
            application_code=_generate_application_code(),
            tracking_token_hash=_hash_token(raw_tracking_token),
            user_id=user.id,
            organization_id=org.id,
            branch_id=branch.id if branch else None,
            full_name=payload.full_name.strip(),
            date_of_birth=payload.date_of_birth,
            gender=payload.gender.strip() if payload.gender else None,
            primary_phone=primary_phone,
            whatsapp_same_as_primary=payload.whatsapp_same_as_primary,
            whatsapp_phone=whatsapp_phone,
            email=normalized_email,
            address_line=payload.address_line.strip(),
            city_locality=payload.city_locality.strip(),
            district=payload.district.strip(),
            state=payload.state.strip(),
            pin_code=payload.pin_code.strip(),
            country=payload.country.strip(),
            emergency_contact_name=payload.emergency_contact_name.strip(),
            emergency_contact_relationship=payload.emergency_contact_relationship.strip(),
            emergency_contact_phone=emergency_phone,
            emergency_contact_alternate=(
                payload.emergency_contact_alternate.strip()
                if payload.emergency_contact_alternate
                else None
            ),
            availability_days=payload.availability_days,
            availability_time_slots=payload.availability_time_slots,
            preferred_hours_per_week=payload.preferred_hours_per_week,
            availability_notes=payload.availability_notes,
            areas_of_interest=payload.areas_of_interest,
            skills=payload.skills,
            qualifications=[q.model_dump() for q in payload.qualifications],
            occupation=payload.occupation.value,
            occupation_details=payload.occupation_details,
            has_prior_experience=payload.has_prior_experience,
            experience_entries=[e.model_dump() for e in payload.experience_entries],
            government_id_document_id=gov_id_doc_id,
            background_check_status=BackgroundCheckStatus.NOT_STARTED.value,
            medical_safety_notes=payload.medical_safety_notes,
            medical_info_consent_given=payload.medical_info_consent_given,
            is_minor=is_minor,
            guardian_name=payload.guardian_name.strip()
            if payload.guardian_name
            else None,
            guardian_relationship=(
                payload.guardian_relationship.strip()
                if payload.guardian_relationship
                else None
            ),
            guardian_phone=guardian_phone,
            guardian_email=payload.guardian_email.strip().lower()
            if payload.guardian_email
            else None,
            status=initial_status,
            submitted_at=None if payload.save_as_draft else now,
        )
        self._session.add(application)
        self._session.flush()

        # Persist supporting encrypted documents (clean up uploaded blobs on failure)
        try:
            for doc_in in payload.supporting_documents:
                doc = self._save_supporting_document(
                    application=application, doc_input=doc_in
                )
                uploaded_storage_keys.append(doc.storage_key)

            # Persist versioned consent records
            for c in payload.consents:
                if c.accepted:
                    self._session.add(
                        VolunteerConsentRecord(
                            application_id=application.id,
                            user_id=user.id,
                            consent_type=c.consent_type.value,
                            agreement_version=c.agreement_version,
                            accepted=True,
                            accepted_at=now,
                            ip_address=ip_address,
                            user_agent=user_agent[:512] if user_agent else None,
                        )
                    )

            self._record_event(
                application=application,
                event_type="application_saved_draft"
                if payload.save_as_draft
                else "application_submitted",
                actor_user_id=user.id,
                from_status=None,
                to_status=initial_status,
                metadata={
                    "existing_account_reused": existing_reused,
                    "is_minor": is_minor,
                },
            )
            self._session.flush()
        except Exception:
            for key in uploaded_storage_keys:
                self._doc_store.delete(key)
            raise

        if not payload.save_as_draft:
            self._notify_sms_best_effort(
                primary_phone,
                f"UniteCare: Your volunteer application {application.application_code} "
                f"for {org.display_name or org.name} has been received.",
                purpose="volunteer_application_submitted",
            )

        return {
            "application": self._serialize_summary(application),
            "tracking_token": raw_tracking_token,
            "existing_account_reused": existing_reused,
        }

    def _authorize_applicant_access(
        self,
        application: VolunteerApplication,
        *,
        principal: AuthenticatedPrincipal | None,
        tracking_token: str | None,
    ) -> None:
        if principal is not None and principal.user_id == application.user_id:
            return
        if (
            tracking_token
            and _hash_token(tracking_token.strip()) == application.tracking_token_hash
        ):
            return
        raise MemberForbiddenError(
            "You are not authorized to access or modify this volunteer application."
        )

    def track_volunteer_application(
        self, *, application_code: str, raw_phone: str
    ) -> dict[str, Any]:
        """Public status lookup using application_code + primary_phone.

        Never exposes sensitive PII (Gov ID, medical notes, emergency contacts).
        """
        try:
            normalized_phone = normalize_phone(raw_phone)
        except InvalidIdentifierError as exc:
            raise MemberValidationError(f"Invalid phone number: {exc}") from exc

        code = application_code.strip().upper()
        app = self._session.execute(
            select(VolunteerApplication).where(
                VolunteerApplication.application_code == code,
                VolunteerApplication.primary_phone == normalized_phone,
            )
        ).scalar_one_or_none()
        if app is None:
            raise MemberNotFoundError(
                "No volunteer application found matching that reference code and phone number."
            )

        org = self._session.get(Organization, app.organization_id)
        branch = (
            self._session.get(OrganizationBranch, app.branch_id)
            if app.branch_id
            else None
        )
        membership = (
            self._session.get(OrganizationMembership, app.approved_membership_id)
            if app.approved_membership_id
            else None
        )
        events = (
            self._session.execute(
                select(VolunteerApplicationEvent)
                .where(VolunteerApplicationEvent.application_id == app.id)
                .order_by(VolunteerApplicationEvent.created_at.desc())
            )
            .scalars()
            .all()
        )

        # Rotate a fresh tracking token when applicant verifies code+phone and needs to edit
        can_edit = app.status in {
            VolunteerApplicationStatus.DRAFT.value,
            VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED.value,
        }
        can_withdraw = app.status in {
            VolunteerApplicationStatus.DRAFT.value,
            VolunteerApplicationStatus.SUBMITTED.value,
            VolunteerApplicationStatus.UNDER_REVIEW.value,
            VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED.value,
            VolunteerApplicationStatus.RESUBMITTED.value,
        }
        tracking_token: str | None = None
        if can_edit or can_withdraw:
            tracking_token = f"UC-TRK-{secrets.token_urlsafe(24)}"
            app.tracking_token_hash = _hash_token(tracking_token)
            self._session.flush()

        return {
            "id": app.id,
            "application_code": app.application_code,
            "organization_id": app.organization_id,
            "organization_name": (org.display_name or org.name) if org else None,
            "branch_id": app.branch_id,
            "branch_name": branch.name if branch else None,
            "full_name": app.full_name,
            "status": app.status,
            "background_check_status": app.background_check_status,
            "additional_info_request_reason": app.additional_info_request_reason,
            "rejection_reason": app.rejection_reason,
            "member_code": membership.member_code if membership else None,
            "membership_status": membership.status if membership else None,
            "submitted_at": app.submitted_at,
            "reviewed_at": app.reviewed_at,
            "can_edit_and_resubmit": can_edit,
            "can_withdraw": can_withdraw,
            "tracking_token": tracking_token,
            "events": [
                {
                    "id": e.id,
                    "event_type": e.event_type,
                    "from_status": e.from_status,
                    "to_status": e.to_status,
                    "reason": e.reason,
                    "actor_user_id": e.actor_user_id,
                    "created_at": e.created_at,
                }
                for e in events
            ],
        }

    def list_my_applications(self, user_id: UUID) -> list[dict[str, Any]]:
        rows = (
            self._session.execute(
                select(VolunteerApplication)
                .where(VolunteerApplication.user_id == user_id)
                .order_by(VolunteerApplication.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [self._serialize_summary(r) for r in rows]

    def get_applicant_application_detail(
        self,
        *,
        application_id: UUID,
        principal: AuthenticatedPrincipal | None,
        tracking_token: str | None,
    ) -> dict[str, Any]:
        app = self._session.get(VolunteerApplication, application_id)
        if app is None:
            raise MemberNotFoundError("Volunteer application not found.")
        self._authorize_applicant_access(
            app, principal=principal, tracking_token=tracking_token
        )
        return self._serialize_detail(app, include_internal_notes=False)

    def update_applicant_application(
        self,
        *,
        application_id: UUID,
        payload: VolunteerApplicationUpdateRequest,
        principal: AuthenticatedPrincipal | None,
        tracking_token: str | None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        app = self._session.get(VolunteerApplication, application_id)
        if app is None:
            raise MemberNotFoundError("Volunteer application not found.")
        self._authorize_applicant_access(
            app, principal=principal, tracking_token=tracking_token
        )

        if app.status not in {
            VolunteerApplicationStatus.DRAFT.value,
            VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED.value,
        }:
            raise MemberConflictError(
                f"Application in '{app.status}' status cannot be edited by the applicant."
            )

        data = payload.model_dump(exclude_unset=True)
        if "branch_id" in data and data["branch_id"] is not None:
            self._validate_eligible_ngo(app.organization_id, data["branch_id"])
            app.branch_id = data["branch_id"]

        if data.get("email"):
            try:
                app.email = normalize_email(data["email"])
            except InvalidIdentifierError as exc:
                raise MemberValidationError(str(exc)) from exc

        if "whatsapp_same_as_primary" in data:
            app.whatsapp_same_as_primary = bool(data["whatsapp_same_as_primary"])
            if app.whatsapp_same_as_primary:
                app.whatsapp_phone = app.primary_phone
        if (
            "whatsapp_phone" in data
            and data["whatsapp_phone"]
            and not app.whatsapp_same_as_primary
        ):
            try:
                app.whatsapp_phone = normalize_phone(data["whatsapp_phone"])
            except InvalidIdentifierError as exc:
                raise MemberValidationError(str(exc)) from exc

        if data.get("emergency_contact_phone"):
            try:
                app.emergency_contact_phone = normalize_phone(
                    data["emergency_contact_phone"]
                )
            except InvalidIdentifierError as exc:
                raise MemberValidationError(str(exc)) from exc

        if data.get("guardian_phone"):
            try:
                app.guardian_phone = normalize_phone(data["guardian_phone"])
            except InvalidIdentifierError as exc:
                raise MemberValidationError(str(exc)) from exc

        simple_fields = (
            "full_name",
            "gender",
            "address_line",
            "city_locality",
            "district",
            "state",
            "pin_code",
            "country",
            "emergency_contact_name",
            "emergency_contact_relationship",
            "emergency_contact_alternate",
            "availability_days",
            "availability_time_slots",
            "preferred_hours_per_week",
            "availability_notes",
            "areas_of_interest",
            "skills",
            "occupation_details",
            "has_prior_experience",
            "medical_safety_notes",
            "medical_info_consent_given",
            "guardian_name",
            "guardian_relationship",
            "guardian_email",
        )
        for field in simple_fields:
            if field in data and data[field] is not None:
                setattr(app, field, data[field])

        if "occupation" in data and data["occupation"] is not None:
            app.occupation = (
                payload.occupation.value if payload.occupation else app.occupation
            )
        if "qualifications" in data and payload.qualifications is not None:
            app.qualifications = [q.model_dump() for q in payload.qualifications]
        if "experience_entries" in data and payload.experience_entries is not None:
            app.experience_entries = [
                e.model_dump() for e in payload.experience_entries
            ]

        newly_uploaded_keys: list[str] = []
        if payload.government_id is not None:
            raw_front_b64 = (payload.government_id.front_content_base64 or "").strip()
            if not raw_front_b64:
                raise GovernmentIDStorageError(
                    "Government ID document content cannot be empty. Accepted formats: PDF (.pdf), PNG (.png), and JPEG (.jpg, .jpeg) up to 10 MB.",
                    error_code="DOCUMENT_MISSING_FILE",
                    http_status=400,
                    diagnostic_reason="missing_or_empty_file",
                )
            try:
                front_bytes = base64.b64decode(raw_front_b64, validate=True)
                back_b64 = (payload.government_id.back_content_base64 or "").strip()
                back_bytes = (
                    base64.b64decode(back_b64, validate=True) if back_b64 else None
                )
            except (ValueError, TypeError) as exc:
                raise MemberValidationError(str(exc)) from exc
            gov_meta = self._member_service.upload_government_id(
                user_id=app.user_id,
                document_type=payload.government_id.document_type,
                document_number=payload.government_id.document_number,
                front_bytes=front_bytes,
                front_filename=payload.government_id.front_file_name,
                front_mime_type=payload.government_id.front_mime_type,
                back_bytes=back_bytes,
                back_filename=payload.government_id.back_file_name,
                back_mime_type=payload.government_id.back_mime_type,
                ip_address=ip_address,
            )
            gov_doc = self._session.get(GovernmentIDDocument, gov_meta["id"])
            if gov_doc is not None:
                newly_uploaded_keys.append(gov_doc.front_storage_key)
                if gov_doc.back_storage_key:
                    newly_uploaded_keys.append(gov_doc.back_storage_key)
            app.government_id_document_id = gov_meta["id"]

        try:
            if payload.resubmit:
                prev_status = app.status
                new_status = (
                    VolunteerApplicationStatus.RESUBMITTED.value
                    if prev_status
                    == VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED.value
                    else VolunteerApplicationStatus.SUBMITTED.value
                )
                app.status = new_status
                if app.submitted_at is None:
                    app.submitted_at = _utcnow()
                self._record_event(
                    application=app,
                    event_type="application_resubmitted",
                    actor_user_id=app.user_id,
                    from_status=prev_status,
                    to_status=new_status,
                    reason=payload.resubmission_note,
                )

            self._session.flush()
        except Exception:
            for key in newly_uploaded_keys:
                self._doc_store.delete(key)
            raise
        return self._serialize_detail(app, include_internal_notes=False)

    def withdraw_application(
        self,
        *,
        application_id: UUID,
        principal: AuthenticatedPrincipal | None,
        tracking_token: str | None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        app = self._session.get(VolunteerApplication, application_id)
        if app is None:
            raise MemberNotFoundError("Volunteer application not found.")
        self._authorize_applicant_access(
            app, principal=principal, tracking_token=tracking_token
        )
        if app.status in {
            VolunteerApplicationStatus.APPROVED.value,
            VolunteerApplicationStatus.REJECTED.value,
            VolunteerApplicationStatus.WITHDRAWN.value,
        }:
            raise MemberConflictError(
                f"Cannot withdraw application in '{app.status}' status."
            )

        prev = app.status
        app.status = VolunteerApplicationStatus.WITHDRAWN.value
        self._record_event(
            application=app,
            event_type="application_withdrawn",
            actor_user_id=app.user_id,
            from_status=prev,
            to_status=app.status,
            reason=reason,
        )
        self._session.flush()
        return self._serialize_summary(app)

    def upload_application_document(
        self,
        *,
        application_id: UUID,
        doc_input: InlineSupportingDocumentInput,
        principal: AuthenticatedPrincipal | None,
        tracking_token: str | None,
    ) -> dict[str, Any]:
        app = self._session.get(VolunteerApplication, application_id)
        if app is None:
            raise MemberNotFoundError("Volunteer application not found.")
        self._authorize_applicant_access(
            app, principal=principal, tracking_token=tracking_token
        )
        if app.status in {
            VolunteerApplicationStatus.APPROVED.value,
            VolunteerApplicationStatus.REJECTED.value,
            VolunteerApplicationStatus.WITHDRAWN.value,
        }:
            raise MemberConflictError(
                "Documents cannot be uploaded to a finalized application."
            )
        doc = self._save_supporting_document(application=app, doc_input=doc_input)
        return {
            "id": doc.id,
            "application_id": doc.application_id,
            "category": doc.category,
            "title": doc.title,
            "file_name": doc.file_name,
            "mime_type": doc.mime_type,
            "file_size_bytes": doc.file_size_bytes,
            "is_encrypted": doc.is_encrypted,
            "verification_status": doc.verification_status,
            "created_at": doc.created_at,
        }

    def download_application_document(
        self,
        *,
        application_id: UUID,
        document_id: UUID,
        principal: AuthenticatedPrincipal | None,
        tracking_token: str | None,
    ) -> tuple[bytes, str, str]:
        """Authorized decrypted stream for supporting documents (owner or authorized NGO/branch reviewer)."""
        app = self._session.get(VolunteerApplication, application_id)
        if app is None:
            raise MemberNotFoundError("Volunteer application not found.")

        authorized = False
        if (
            principal is not None
            and principal.user_id == app.user_id
            or (
                tracking_token
                and _hash_token(tracking_token.strip()) == app.tracking_token_hash
            )
        ):
            authorized = True
        elif (
            principal is not None
            and app.status != VolunteerApplicationStatus.DRAFT.value
        ):
            is_hq, branch_ids = self._member_service._get_actor_org_scope(
                principal, app.organization_id
            )
            if is_hq or (app.branch_id is not None and app.branch_id in branch_ids):
                authorized = True

        if not authorized:
            raise MemberForbiddenError(
                "You are not authorized to view this private volunteer document."
            )

        doc = self._session.get(VolunteerApplicationDocument, document_id)
        if doc is None or doc.application_id != app.id:
            raise MemberNotFoundError("Supporting document not found.")

        content = self._doc_store.read_decrypted(
            user_id=doc.user_id, storage_key=doc.storage_key
        )
        detected = detect_document_format_from_bytes(content)
        canonical_mime = detected[1] if detected else doc.mime_type
        logger.info(
            "volunteer_supporting_document_accessed application_id=%s document_id=%s actor_user_id=%s via_tracking=%s",
            str(app.id),
            str(doc.id),
            str(principal.user_id) if principal else "tracking_token",
            bool(tracking_token and not principal),
        )
        return content, canonical_mime, doc.file_name

    def _authorize_org_reviewer_for_application(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        application_id: UUID,
    ) -> VolunteerApplication:
        is_hq, branch_ids = self._member_service._get_actor_org_scope(
            principal, organization_id
        )
        app = self._session.get(VolunteerApplication, application_id)
        if (
            app is None
            or app.organization_id != organization_id
            or app.status == VolunteerApplicationStatus.DRAFT.value
        ):
            raise MemberNotFoundError("Volunteer application not found.")
        if not is_hq and (app.branch_id is None or app.branch_id not in branch_ids):
            raise MemberForbiddenError(
                "Branch administrators may only review applications for their assigned branch."
            )
        return app

    def download_org_application_document(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        application_id: UUID,
        document_id: UUID,
    ) -> tuple[bytes, str, str]:
        """Authorized decrypted supporting document retrieval scoped to NGO/branch reviewer."""
        app = self._authorize_org_reviewer_for_application(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
        )
        doc = self._session.get(VolunteerApplicationDocument, document_id)
        if doc is None or doc.application_id != app.id:
            raise MemberNotFoundError("Supporting document not found.")

        content = self._doc_store.read_decrypted(
            user_id=doc.user_id, storage_key=doc.storage_key
        )
        detected = detect_document_format_from_bytes(content)
        canonical_mime = detected[1] if detected else doc.mime_type
        logger.info(
            "org_volunteer_supporting_document_accessed org_id=%s application_id=%s document_id=%s actor_user_id=%s",
            str(organization_id),
            str(app.id),
            str(doc.id),
            str(principal.user_id),
        )
        return content, canonical_mime, doc.file_name

    def download_org_application_government_id(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        application_id: UUID,
        side: str,
        ip_address: str | None = None,
    ) -> tuple[bytes, str, str]:
        """Authorized decrypted government ID front/back retrieval for NGO/branch reviewer."""
        app = self._authorize_org_reviewer_for_application(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
        )
        if not app.government_id_document_id:
            raise MemberNotFoundError(
                "No government ID document is attached to this application."
            )
        doc = self._session.get(GovernmentIDDocument, app.government_id_document_id)
        if doc is None or doc.user_id != app.user_id:
            raise MemberNotFoundError("Government ID document not found.")

        if side == "front":
            key = doc.front_storage_key
            mime = doc.front_mime_type
            action = GovIDAccessAction.DOWNLOAD_FRONT
        elif side == "back":
            if not doc.back_storage_key or not doc.back_mime_type:
                raise MemberNotFoundError("Back-side document was not uploaded.")
            key = doc.back_storage_key
            mime = doc.back_mime_type
            action = GovIDAccessAction.DOWNLOAD_BACK
        else:
            raise MemberValidationError("Side must be 'front' or 'back'.")

        content = self._doc_store.read_decrypted(user_id=doc.user_id, storage_key=key)
        detected = detect_document_format_from_bytes(content)
        canonical_mime = detected[1] if detected else mime
        ext = (
            detected[0]
            if detected
            else CANONICAL_MIME_TO_DEFAULT_EXTENSION.get(canonical_mime, "")
        )
        file_name = f"gov-id-{doc.document_type}-{side}{ext}"

        self._session.add(
            GovernmentIDAccessLog(
                document_id=doc.id,
                actor_user_id=principal.user_id,
                action=action.value,
                organization_id=organization_id,
                ip_address=ip_address,
            )
        )
        self._session.flush()
        return content, canonical_mime, file_name

    def review_org_application_government_id(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        application_id: UUID,
        decision: GovernmentIDVerificationStatus,
        notes: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Record human reviewer verification decision on a volunteer application's Government ID."""
        app = self._authorize_org_reviewer_for_application(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
        )
        if not app.government_id_document_id:
            raise MemberNotFoundError(
                "No government ID document is attached to this application."
            )
        doc = self._session.get(GovernmentIDDocument, app.government_id_document_id)
        if doc is None or doc.user_id != app.user_id:
            raise MemberNotFoundError("Government ID document not found.")

        result = self._member_service.review_member_government_id(
            principal=principal,
            organization_id=organization_id,
            target_user_id=app.user_id,
            document_id=doc.id,
            decision=decision,
            notes=notes,
            ip_address=ip_address,
        )
        self._record_event(
            application=app,
            event_type="government_id_reviewed",
            actor_user_id=principal.user_id,
            reason=notes,
            metadata={"decision": decision.value, "document_id": str(doc.id)},
        )
        self._session.flush()
        return result

    # ------------------------------------------------------------------
    # NGO Admin Volunteer Dashboard & Application Review
    # ------------------------------------------------------------------

    def get_volunteer_dashboard_summary(
        self, *, principal: AuthenticatedPrincipal, organization_id: UUID
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._member_service._get_actor_org_scope(
            principal, organization_id
        )

        mem_stmt = select(func.count(OrganizationMembership.id)).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.role_code == RoleCode.VOLUNTEER.value,
            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
        )
        app_base = select(VolunteerApplication).where(
            VolunteerApplication.organization_id == organization_id
        )
        inv_stmt = select(func.count(VolunteerInvitation.id)).where(
            VolunteerInvitation.organization_id == organization_id,
            VolunteerInvitation.status == VolunteerInvitationStatus.PENDING.value,
        )
        audit_stmt = select(MemberAuditLog).where(
            MemberAuditLog.organization_id == organization_id
        )

        if not is_hq:
            mem_stmt = mem_stmt.where(OrganizationMembership.branch_id.in_(branch_ids))
            app_base = app_base.where(VolunteerApplication.branch_id.in_(branch_ids))
            inv_stmt = inv_stmt.where(VolunteerInvitation.branch_id.in_(branch_ids))
            audit_stmt = audit_stmt.where(MemberAuditLog.branch_id.in_(branch_ids))

        active_volunteers = self._session.execute(mem_stmt).scalar() or 0
        pending_invitations = self._session.execute(inv_stmt).scalar() or 0

        apps = self._session.execute(app_base).scalars().all()
        pending_applications = sum(
            1
            for a in apps
            if a.status
            in {
                VolunteerApplicationStatus.SUBMITTED.value,
                VolunteerApplicationStatus.RESUBMITTED.value,
            }
        )
        under_review = sum(
            1 for a in apps if a.status == VolunteerApplicationStatus.UNDER_REVIEW.value
        )
        info_requested = sum(
            1
            for a in apps
            if a.status == VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED.value
        )
        requiring_verification = sum(
            1
            for a in apps
            if a.status
            in {
                VolunteerApplicationStatus.SUBMITTED.value,
                VolunteerApplicationStatus.UNDER_REVIEW.value,
                VolunteerApplicationStatus.RESUBMITTED.value,
            }
            and a.background_check_status
            in {
                BackgroundCheckStatus.NOT_STARTED.value,
                BackgroundCheckStatus.PENDING.value,
                BackgroundCheckStatus.SUBMITTED.value,
                BackgroundCheckStatus.UNDER_REVIEW.value,
            }
        )

        recent_logs = (
            self._session.execute(
                audit_stmt.order_by(desc(MemberAuditLog.created_at)).limit(10)
            )
            .scalars()
            .all()
        )
        recent_activity = [
            {
                "id": str(log.id),
                "action": log.action,
                "target_user_id": str(log.target_user_id),
                "branch_id": str(log.branch_id) if log.branch_id else None,
                "details": log.details,
                "created_at": log.created_at.isoformat(),
            }
            for log in recent_logs
        ]

        return {
            "organization_id": organization_id,
            "active_volunteers": active_volunteers,
            "pending_applications": pending_applications,
            "under_review_applications": under_review,
            "additional_info_requested": info_requested,
            "pending_invitations": pending_invitations,
            "volunteers_requiring_verification": requiring_verification,
            "recent_activity": recent_activity,
        }

    def list_organization_applications(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        search: str | None = None,
        status_filter: str | None = None,
        branch_id: UUID | None = None,
        sort: str = "newest",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._member_service._get_actor_org_scope(
            principal, organization_id
        )
        stmt: Select[tuple[VolunteerApplication]] = select(VolunteerApplication).where(
            VolunteerApplication.organization_id == organization_id,
            VolunteerApplication.status != VolunteerApplicationStatus.DRAFT.value,
        )
        if not is_hq:
            stmt = stmt.where(VolunteerApplication.branch_id.in_(branch_ids))
        elif branch_id is not None:
            stmt = stmt.where(VolunteerApplication.branch_id == branch_id)

        if status_filter and status_filter != "all":
            stmt = stmt.where(VolunteerApplication.status == status_filter)

        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    VolunteerApplication.full_name.ilike(term),
                    VolunteerApplication.primary_phone.ilike(term),
                    VolunteerApplication.email.ilike(term),
                    VolunteerApplication.application_code.ilike(term),
                    VolunteerApplication.district.ilike(term),
                )
            )

        total = (
            self._session.execute(
                select(func.count()).select_from(stmt.subquery())
            ).scalar()
            or 0
        )

        order_clause = (
            VolunteerApplication.created_at.asc()
            if sort == "oldest"
            else VolunteerApplication.created_at.desc()
        )
        rows = (
            self._session.execute(
                stmt.order_by(order_clause)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return {
            "items": [self._serialize_summary(r) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_organization_application_detail(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        application_id: UUID,
    ) -> dict[str, Any]:
        app = self._authorize_org_reviewer_for_application(
            principal=principal,
            organization_id=organization_id,
            application_id=application_id,
        )
        return self._serialize_detail(app, include_internal_notes=True)

    def update_background_check(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        application_id: UUID,
        new_status: BackgroundCheckStatus,
        notes: str | None = None,
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._member_service._get_actor_org_scope(
            principal, organization_id
        )
        app = self._session.get(VolunteerApplication, application_id)
        if app is None or app.organization_id != organization_id:
            raise MemberNotFoundError("Volunteer application not found.")
        if not is_hq and (app.branch_id is None or app.branch_id not in branch_ids):
            raise MemberForbiddenError(
                "Branch administrators may only update checks for their assigned branch."
            )

        prev = app.background_check_status
        app.background_check_status = new_status.value
        app.background_check_notes = notes
        app.background_check_updated_by_user_id = principal.user_id
        app.background_check_updated_at = _utcnow()

        self._record_event(
            application=app,
            event_type="background_check_updated",
            actor_user_id=principal.user_id,
            from_status=prev,
            to_status=new_status.value,
            reason=notes,
        )
        self._session.flush()
        return self._serialize_detail(app, include_internal_notes=True)

    def review_application(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        application_id: UUID,
        decision: VolunteerApplicationStatus,
        branch_id: UUID | None = None,
        reason: str | None = None,
        internal_notes: str | None = None,
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._member_service._get_actor_org_scope(
            principal, organization_id
        )
        app = self._session.get(VolunteerApplication, application_id)
        if app is None or app.organization_id != organization_id:
            raise MemberNotFoundError("Volunteer application not found.")
        if not is_hq and (app.branch_id is None or app.branch_id not in branch_ids):
            raise MemberForbiddenError(
                "Branch administrators may only review applications for their assigned branch."
            )

        allowed_decisions = {
            VolunteerApplicationStatus.UNDER_REVIEW,
            VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED,
            VolunteerApplicationStatus.APPROVED,
            VolunteerApplicationStatus.REJECTED,
        }
        if decision not in allowed_decisions:
            raise MemberValidationError(
                "Review decision must be under_review, additional_info_requested, approved, or rejected."
            )
        if app.status in {
            VolunteerApplicationStatus.APPROVED.value,
            VolunteerApplicationStatus.REJECTED.value,
            VolunteerApplicationStatus.WITHDRAWN.value,
        }:
            raise MemberConflictError(
                f"Application has already been finalized in '{app.status}' status."
            )

        if decision == VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED and (
            not reason or len(reason.strip()) < 3
        ):
            raise MemberValidationError(
                "A clear reason is required when requesting additional information."
            )
        if decision == VolunteerApplicationStatus.REJECTED and (
            not reason or len(reason.strip()) < 3
        ):
            raise MemberValidationError(
                "A clear reason is required when rejecting an application."
            )

        target_branch_id = branch_id if branch_id is not None else app.branch_id
        if target_branch_id is not None:
            if not is_hq and target_branch_id not in branch_ids:
                raise MemberForbiddenError(
                    "Cannot assign volunteer to an unauthorized branch."
                )
            self._member_service._assert_branch_in_org(
                organization_id, target_branch_id
            )
            app.branch_id = target_branch_id

        prev_status = app.status
        now = _utcnow()
        app.reviewed_by_user_id = principal.user_id
        app.reviewed_at = now
        if internal_notes is not None:
            app.internal_review_notes = internal_notes

        org = self._session.get(Organization, organization_id)
        org_name = (org.display_name or org.name) if org else "your NGO"

        if decision == VolunteerApplicationStatus.APPROVED:
            # Enforce single active primary NGO membership policy transactionally
            self._enforce_single_active_primary_ngo(
                user_id=app.user_id, target_org_id=organization_id
            )

            # Check if phone is already verified via OTP
            phone_ident = self._session.execute(
                select(UserIdentifier).where(
                    UserIdentifier.user_id == app.user_id,
                    UserIdentifier.identifier_type == IdentifierType.PHONE.value,
                    UserIdentifier.normalized_value == app.primary_phone,
                )
            ).scalar_one_or_none()
            phone_verified = bool(phone_ident and phone_ident.is_verified)

            membership = self._session.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == app.user_id,
                    OrganizationMembership.organization_id == organization_id,
                )
            ).scalar_one_or_none()

            target_mem_status = (
                MembershipStatus.ACTIVE.value
                if phone_verified
                else MembershipStatus.REGISTRATION_PENDING.value
            )

            try:
                if membership is None:
                    membership = OrganizationMembership(
                        member_code=_generate_member_code("UC-MEM"),
                        user_id=app.user_id,
                        organization_id=organization_id,
                        branch_id=app.branch_id,
                        role_code=RoleCode.VOLUNTEER.value,
                        status=target_mem_status,
                        is_primary_ngo=True,
                        joined_at=now if phone_verified else None,
                        status_changed_at=now,
                        status_reason=(
                            "Approved via volunteer application"
                            if phone_verified
                            else "Approved via volunteer application; awaiting mobile OTP verification"
                        ),
                        created_by_user_id=principal.user_id,
                        updated_by_user_id=principal.user_id,
                    )
                    self._session.add(membership)
                else:
                    membership.branch_id = app.branch_id
                    membership.role_code = RoleCode.VOLUNTEER.value
                    membership.status = target_mem_status
                    membership.is_primary_ngo = True
                    if phone_verified and membership.joined_at is None:
                        membership.joined_at = now
                    membership.status_changed_at = now
                    membership.status_reason = (
                        "Approved via volunteer application"
                        if phone_verified
                        else "Approved via volunteer application; awaiting mobile OTP verification"
                    )
                    membership.updated_by_user_id = principal.user_id

                self._session.flush()
            except IntegrityError as exc:
                raise MemberConflictError(
                    "Volunteer already holds an active primary NGO membership."
                ) from exc

            if phone_verified:
                self._member_service._sync_role_grant_for_membership(
                    membership, actor_user_id=principal.user_id
                )

            app.approved_membership_id = membership.id
            app.status = VolunteerApplicationStatus.APPROVED.value

            self._member_service._audit(
                organization_id=organization_id,
                membership_id=membership.id,
                target_user_id=app.user_id,
                actor_user_id=principal.user_id,
                action=MemberAuditAction.APPROVED,
                branch_id=app.branch_id,
                details={
                    "application_code": app.application_code,
                    "member_code": membership.member_code,
                    "phone_verified": phone_verified,
                },
            )
            self._notify_sms_best_effort(
                app.primary_phone,
                f"UniteCare: Your volunteer application for {org_name} is approved! "
                f"Member ID: {membership.member_code}. Sign in on the UniteCare Android app with OTP.",
                purpose="volunteer_application_approved",
            )
        elif decision == VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED:
            app.status = VolunteerApplicationStatus.ADDITIONAL_INFO_REQUESTED.value
            app.additional_info_request_reason = reason.strip() if reason else None
            self._notify_sms_best_effort(
                app.primary_phone,
                f"UniteCare: {org_name} requested additional information on application {app.application_code}. "
                "Please check your application status to update and resubmit.",
                purpose="volunteer_application_info_requested",
            )
        elif decision == VolunteerApplicationStatus.REJECTED:
            app.status = VolunteerApplicationStatus.REJECTED.value
            app.rejection_reason = reason.strip() if reason else None
            self._notify_sms_best_effort(
                app.primary_phone,
                f"UniteCare: Your volunteer application {app.application_code} for {org_name} was not approved.",
                purpose="volunteer_application_rejected",
            )
        else:
            app.status = VolunteerApplicationStatus.UNDER_REVIEW.value

        self._record_event(
            application=app,
            event_type=f"application_{app.status}",
            actor_user_id=principal.user_id,
            from_status=prev_status,
            to_status=app.status,
            reason=reason,
        )
        self._session.flush()
        return self._serialize_detail(app, include_internal_notes=True)

    # ------------------------------------------------------------------
    # Route B: NGO Administrator Direct Volunteer Registration
    # ------------------------------------------------------------------

    def direct_register_volunteer(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        payload: DirectRegisterVolunteerRequest,
    ) -> dict[str, Any]:
        """Directly register a volunteer from the NGO Portal dashboard.

        Security invariants:
        - Never creates or sets a password for the volunteer.
        - Reuses existing canonical UserAccount if phone already exists.
        - Enforces single active primary NGO membership policy transactionally.
        - If phone is not yet verified via OTP, membership stays in 'registration_pending'
          until the volunteer completes mobile OTP verification.
        """
        is_hq, branch_ids = self._member_service._get_actor_org_scope(
            principal, organization_id
        )
        org = self._session.get(Organization, organization_id)
        if org is None:
            raise MemberNotFoundError("Organization not found.")

        if not is_hq and (
            payload.branch_id is None or payload.branch_id not in branch_ids
        ):
            raise MemberForbiddenError(
                "Branch administrators may only register volunteers into their assigned branch."
            )
        branch = self._member_service._assert_branch_in_org(
            organization_id, payload.branch_id
        )

        try:
            normalized_phone = normalize_phone(payload.phone)
        except InvalidIdentifierError as exc:
            raise MemberValidationError(f"Invalid mobile number: {exc}") from exc

        normalized_email: str | None = None
        if payload.email:
            try:
                normalized_email = normalize_email(payload.email)
            except InvalidIdentifierError as exc:
                raise MemberValidationError(f"Invalid email address: {exc}") from exc

        emergency_phone: str | None = None
        if payload.emergency_contact_phone:
            try:
                emergency_phone = normalize_phone(payload.emergency_contact_phone)
            except InvalidIdentifierError as exc:
                raise MemberValidationError(
                    f"Invalid emergency contact phone: {exc}"
                ) from exc

        # Reuse existing person identity or create without password
        user, existing_reused, phone_verified = self._resolve_or_create_canonical_user(
            normalized_phone=normalized_phone,
            full_name=payload.full_name,
            normalized_email=normalized_email,
        )

        # Enforce single active primary NGO membership policy before activating
        self._enforce_single_active_primary_ngo(
            user_id=user.id, target_org_id=organization_id
        )

        # Create/update WorkerProfile
        self._member_service.ensure_worker_profile(
            user_id=user.id,
            account_category=AccountCategory.VOLUNTEER,
            full_name=payload.full_name,
            skills=payload.skills,
            availability=payload.availability,
            location_city=payload.location_city,
            location_state=payload.location_state,
            location_postal_code=payload.location_postal_code,
            emergency_contact_name=payload.emergency_contact_name,
            emergency_contact_phone=emergency_phone,
        )

        existing_mem = self._session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.organization_id == organization_id,
            )
        ).scalar_one_or_none()

        if (
            existing_mem is not None
            and existing_mem.status == MembershipStatus.ACTIVE.value
        ):
            raise MemberConflictError(
                f"This person is already an active member ({existing_mem.member_code}) of this NGO."
            )

        now = _utcnow()
        target_status = (
            MembershipStatus.ACTIVE.value
            if phone_verified
            else MembershipStatus.REGISTRATION_PENDING.value
        )

        try:
            if existing_mem is None:
                membership = OrganizationMembership(
                    member_code=_generate_member_code("UC-MEM"),
                    user_id=user.id,
                    organization_id=organization_id,
                    branch_id=branch.id if branch else None,
                    role_code=RoleCode.VOLUNTEER.value,
                    status=target_status,
                    is_primary_ngo=True,
                    joined_at=now if phone_verified else None,
                    status_changed_at=now,
                    status_reason=(
                        payload.notes
                        or (
                            "Directly registered by NGO admin (verified identity)"
                            if phone_verified
                            else "Directly registered by NGO admin; pending mobile OTP verification"
                        )
                    ),
                    created_by_user_id=principal.user_id,
                    updated_by_user_id=principal.user_id,
                )
                self._session.add(membership)
            else:
                membership = existing_mem
                membership.branch_id = branch.id if branch else None
                membership.role_code = RoleCode.VOLUNTEER.value
                membership.status = target_status
                membership.is_primary_ngo = True
                if phone_verified and membership.joined_at is None:
                    membership.joined_at = now
                membership.status_changed_at = now
                membership.status_reason = (
                    payload.notes or "Directly registered by NGO admin"
                )
                membership.updated_by_user_id = principal.user_id

            self._session.flush()
        except IntegrityError as exc:
            raise MemberConflictError(
                "Volunteer already holds an active primary NGO membership."
            ) from exc

        # Only grant active volunteer role if phone identity is already verified!
        if phone_verified:
            self._member_service._sync_role_grant_for_membership(
                membership, actor_user_id=principal.user_id
            )

        self._member_service._audit(
            organization_id=organization_id,
            membership_id=membership.id,
            target_user_id=user.id,
            actor_user_id=principal.user_id,
            action=MemberAuditAction.APPROVED,
            branch_id=membership.branch_id,
            details={
                "source": "direct_ngo_registration",
                "member_code": membership.member_code,
                "existing_account_reused": existing_reused,
                "phone_verified": phone_verified,
            },
        )
        self._session.flush()

        org_name = org.display_name or org.name
        notified = self._notify_sms_best_effort(
            normalized_phone,
            f"UniteCare: {org_name} registered you as a volunteer (Member ID: {membership.member_code}). "
            "Download the UniteCare Android app and sign in with OTP using this mobile number.",
            purpose="volunteer_direct_registered",
        )

        msg = (
            f"Volunteer registered and activated (Member ID: {membership.member_code})."
            if phone_verified
            else (
                f"Volunteer registered (Member ID: {membership.member_code}). "
                "Membership will activate automatically once the volunteer verifies their phone via OTP on the Android app."
            )
        )
        return {
            "membership_id": membership.id,
            "member_code": membership.member_code,
            "user_id": user.id,
            "organization_id": organization_id,
            "organization_name": org_name,
            "branch_id": membership.branch_id,
            "branch_name": branch.name if branch else None,
            "full_name": user.full_name or payload.full_name.strip(),
            "phone": normalized_phone,
            "status": membership.status,
            "phone_verified": phone_verified,
            "existing_account_reused": existing_reused,
            "notification_sent": notified,
            "message": msg,
        }

    # ------------------------------------------------------------------
    # Route C: Public Volunteer Invitation Lookup & OTP-Verified Acceptance
    # ------------------------------------------------------------------

    def lookup_volunteer_invitation(self, invite_code: str) -> dict[str, Any]:
        code = invite_code.strip().upper()
        inv = self._session.execute(
            select(VolunteerInvitation).where(VolunteerInvitation.invite_code == code)
        ).scalar_one_or_none()
        if inv is None:
            raise MemberNotFoundError("Invitation code not found.")

        now = _utcnow()
        exp = _as_utc(inv.expires_at)
        if inv.status == VolunteerInvitationStatus.PENDING.value and exp and exp <= now:
            inv.status = VolunteerInvitationStatus.EXPIRED.value
            self._session.flush()

        org = self._session.get(Organization, inv.organization_id)
        branch = (
            self._session.get(OrganizationBranch, inv.branch_id)
            if inv.branch_id
            else None
        )
        is_valid = inv.status == VolunteerInvitationStatus.PENDING.value
        return {
            "invite_code": inv.invite_code,
            "organization_id": inv.organization_id,
            "organization_name": (org.display_name or org.name) if org else None,
            "branch_id": inv.branch_id,
            "branch_name": branch.name if branch else None,
            "intended_role": inv.intended_role,
            "status": inv.status,
            "invitee_phone_masked": _mask_phone(inv.invitee_phone),
            "invitee_name": inv.invitee_name,
            "is_existing_user": inv.existing_user_id is not None,
            "expires_at": inv.expires_at,
            "is_valid": is_valid,
            "message": inv.message if is_valid else f"Invitation is {inv.status}.",
        }

    def accept_volunteer_invitation_with_otp(
        self,
        *,
        invite_code: str,
        challenge_id: UUID,
        otp_code: str,
        full_name: str | None = None,
    ) -> dict[str, Any]:
        """Verify phone via existing OTP challenge and redeem the invitation cleanly."""
        from app.auth.otp.service import OTPService

        code = invite_code.strip().upper()
        inv = self._session.execute(
            select(VolunteerInvitation).where(VolunteerInvitation.invite_code == code)
        ).scalar_one_or_none()
        if inv is None:
            raise MemberNotFoundError("Invitation code not found.")

        otp_svc = OTPService(session=self._session)
        try:
            challenge = otp_svc.verify_otp(
                challenge_id=challenge_id, provided_otp=otp_code
            )
        except Exception as exc:
            raise MemberValidationError(str(exc)) from exc

        verified_phone = normalize_phone(challenge.phone)
        if normalize_phone(inv.invitee_phone) != verified_phone:
            raise MemberForbiddenError(
                "Verified mobile number does not match the invited phone number."
            )

        # Reuse existing canonical account or create a verified one
        resolved_name = (
            (full_name or "").strip() or (inv.invitee_name or "").strip() or "Volunteer"
        )
        user, existing_reused, was_verified = self._resolve_or_create_canonical_user(
            normalized_phone=verified_phone,
            full_name=resolved_name,
            normalized_email=inv.invitee_email,
        )
        if not was_verified:
            ident = self._session.execute(
                select(UserIdentifier).where(
                    UserIdentifier.user_id == user.id,
                    UserIdentifier.identifier_type == IdentifierType.PHONE.value,
                    UserIdentifier.normalized_value == verified_phone,
                )
            ).scalar_one_or_none()
            if ident is not None:
                self._identity.verify_identifier(ident.id, make_primary=True)

        self._member_service.ensure_worker_profile(
            user_id=user.id,
            account_category=AccountCategory.VOLUNTEER,
            full_name=resolved_name,
        )

        # Redeem invitation into pending NGO approval (never bypasses approval!)
        mem = self._member_service.redeem_volunteer_invitation(
            user_id=user.id,
            verified_phone=verified_phone,
            invite_code=code,
        )
        return {
            "membership_id": mem["id"],
            "member_code": mem["member_code"],
            "user_id": user.id,
            "organization_id": mem["organization_id"],
            "organization_name": mem["organization_name"],
            "branch_id": mem["branch_id"],
            "branch_name": mem["branch_name"],
            "status": mem["status"],
            "existing_account_reused": existing_reused,
            "message": (
                "Invitation accepted and phone verified. Your membership is now pending final NGO activation."
            ),
        }

    # ------------------------------------------------------------------
    # Volunteer Resignation (Single Active Primary NGO Policy)
    # ------------------------------------------------------------------

    def resign_membership(
        self,
        *,
        principal: AuthenticatedPrincipal,
        membership_id: UUID,
        reason: str,
    ) -> dict[str, Any]:
        """Formally end a volunteer's own active NGO membership while preserving history & independent roles."""
        mem = self._session.get(OrganizationMembership, membership_id)
        if mem is None or mem.user_id != principal.user_id:
            raise MemberNotFoundError("Membership record not found.")
        if mem.role_code == RoleCode.NGO_OWNER.value:
            raise MemberForbiddenError(
                "NGO Owners cannot leave an organization directly. Please transfer organization ownership through the NGO Portal governance workflow first."
            )
        if mem.status in {
            MembershipStatus.DEACTIVATED.value,
            MembershipStatus.REMOVED.value,
        }:
            raise MemberConflictError("This membership has already ended.")

        old_status = mem.status
        mem.status = MembershipStatus.DEACTIVATED.value
        mem.status_changed_at = _utcnow()
        mem.status_reason = f"Volunteer resigned: {reason.strip()}"
        mem.updated_by_user_id = principal.user_id

        self._member_service._sync_role_grant_for_membership(
            mem, actor_user_id=principal.user_id
        )
        self._member_service._audit(
            organization_id=mem.organization_id,
            membership_id=mem.id,
            target_user_id=mem.user_id,
            actor_user_id=principal.user_id,
            action=MemberAuditAction.DEACTIVATED,
            branch_id=mem.branch_id,
            details={
                "source": "volunteer_resignation",
                "from_status": old_status,
                "reason": reason.strip(),
            },
        )
        self._session.flush()
        return self._member_service._serialize_membership(mem)
