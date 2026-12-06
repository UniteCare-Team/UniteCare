"""Organization-scoped individual NGO dashboard service.

Builds real, strictly tenant-isolated dashboard payloads for both:
- Pending / Unverified NGOs (Application Status Dashboard with real progress & timeline)
- Verified / Active NGOs (Verified Operational & Factual Achievement Dashboard)

Never invents timestamps, fake metrics, or cross-tenant data.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from app.governance.enums import InvitationStatus, MembershipRequestStatus, OwnerStatus
from app.governance.models import (
    OrganizationAdminInvitation,
    OrganizationGovernanceHistory,
    OrganizationMembershipRequest,
    OrganizationOwner,
)
from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import IdentifierType, RoleCode, ScopeType
from app.identity.models import UserRoleGrant
from app.identity.service import IdentityService
from app.lifecycle.models import LifecycleActivityEvent, LifecycleAuditEvent
from app.needs.repository import NeedsRepository
from app.onboarding.enums import ApplicationStatus, DocumentType, ReviewDecision
from app.onboarding.models import OrganizationApplication
from app.onboarding.repository import OnboardingRepository
from app.onboarding.schemas import (
    ApplicationDetailResponse,
    DashboardAchievementItem,
    DashboardActivityItem,
    DashboardBranchSummary,
    DashboardModulePermission,
    DashboardNotificationItem,
    DashboardOperationalSummary,
    DashboardOrganizationSummary,
    DashboardProgressSummary,
    DashboardSectionProgress,
    DashboardTimelineEvent,
    DashboardUserSummary,
    DocumentResponseSchema,
    NgoDashboardResponse,
)
from app.organizations.authorization import OrganizationAccessPolicy
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.organizations.repository import BranchRepository, OrganizationRepository

MANDATORY_DOCUMENT_TYPES: tuple[str, ...] = (
    DocumentType.REGISTRATION_CERTIFICATE.value,
    DocumentType.PAN_CARD.value,
    DocumentType.BYLAWS_TRUST_DEED.value,
    DocumentType.ADDRESS_PROOF.value,
)

_DOCUMENT_LABELS: dict[str, str] = {
    DocumentType.REGISTRATION_CERTIFICATE.value: "Registration Certificate",
    DocumentType.PAN_CARD.value: "Organization PAN Card",
    DocumentType.SECTION_12A_80G.value: "12A / 80G Certificate",
    DocumentType.FCRA_CERTIFICATE.value: "FCRA Certificate",
    DocumentType.BYLAWS_TRUST_DEED.value: "Trust Deed / MOA / Bylaws",
    DocumentType.ADDRESS_PROOF.value: "Registered Address Proof",
    DocumentType.ANNUAL_REPORT.value: "Annual Report",
    DocumentType.OTHER.value: "Supporting Document",
}

_ADMIN_ROLES: frozenset[str] = frozenset(
    {
        RoleCode.NGO_OWNER.value,
        RoleCode.NGO_HQ_ADMIN.value,
        RoleCode.BRANCH_ADMIN.value,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER.value,
        RoleCode.FINANCE_MANAGER.value,
    }
)


class DashboardAuthorizationError(Exception):
    """Raised when a caller requests an organization dashboard they are not authorized for."""


class DashboardNotFoundError(Exception):
    """Raised when a requested organization does not exist."""


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _parse_json_details(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


class NgoDashboardService:
    """Computes strictly scoped, real-data individual NGO dashboards."""

    def __init__(
        self,
        session: Session,
        *,
        storage_provider_name: str | None = None,
        storage_bucket_name: str | None = None,
    ) -> None:
        self._session = session
        self._onboarding_repo = OnboardingRepository(session)
        self._org_repo = OrganizationRepository(session)
        self._branch_repo = BranchRepository(session)
        self._identity_service = IdentityService(session)
        self._storage_provider_name = storage_provider_name
        self._storage_bucket_name = storage_bucket_name

    def _has_table(self, table_name: str) -> bool:
        return sa_inspect(self._session.connection()).has_table(table_name)

    def _build_user_summary(
        self, principal: AuthenticatedPrincipal
    ) -> DashboardUserSummary:
        user = self._identity_service.get_user(principal.user_id)
        email: str | None = None
        phone: str | None = None
        if user is not None:
            identifiers = self._identity_service.repository.list_user_identifiers(
                user.id
            )
            email_ids = [
                i
                for i in identifiers
                if i.identifier_type == IdentifierType.EMAIL.value
            ]
            phone_ids = [
                i
                for i in identifiers
                if i.identifier_type == IdentifierType.PHONE.value
            ]
            primary_email = next((i for i in email_ids if i.is_primary), None)
            email = (
                primary_email.normalized_value
                if primary_email
                else (email_ids[0].normalized_value if email_ids else None)
            )
            primary_phone = next((i for i in phone_ids if i.is_primary), None)
            phone = (
                primary_phone.normalized_value
                if primary_phone
                else (phone_ids[0].normalized_value if phone_ids else None)
            )

        roles = sorted({g.role_code.value for g in principal.grants})
        return DashboardUserSummary(
            user_id=principal.user_id,
            full_name=(user.full_name if user and user.full_name else "NGO Account"),
            email=email,
            phone=phone,
            account_status=principal.status.value,
            roles=roles,
        )

    def _get_caller_authorized_org_ids(
        self, principal: AuthenticatedPrincipal
    ) -> tuple[set[UUID], dict[UUID, set[UUID]]]:
        """Return (org_ids_with_org_level_access, branch_ids_by_org_id)."""
        org_level_ids: set[UUID] = set()
        branch_ids_by_org: dict[UUID, set[UUID]] = {}

        for grant in principal.grants:
            if (
                grant.scope.scope_type == ScopeType.ORGANIZATION
                and grant.scope.scope_id
            ):
                org_level_ids.add(grant.scope.scope_id)
            elif grant.scope.scope_type == ScopeType.BRANCH and grant.scope.scope_id:
                branch = self._branch_repo.get_by_id(grant.scope.scope_id)
                if branch is not None:
                    branch_ids_by_org.setdefault(branch.organization_id, set()).add(
                        branch.id
                    )

        if self._has_table("organization_owners"):
            owner_org_ids = (
                self._session.execute(
                    select(OrganizationOwner.organization_id)
                    .where(OrganizationOwner.user_id == principal.user_id)
                    .where(OrganizationOwner.status == OwnerStatus.ACTIVE.value)
                )
                .scalars()
                .all()
            )
            org_level_ids.update(owner_org_ids)

        return org_level_ids, branch_ids_by_org

    def _get_latest_application_for_org(
        self, organization_id: UUID
    ) -> OrganizationApplication | None:
        if not self._has_table("organization_applications"):
            return None
        stmt = (
            select(OrganizationApplication.id)
            .where(OrganizationApplication.organization_id == organization_id)
            .order_by(desc(OrganizationApplication.created_at))
            .limit(1)
        )
        app_id = self._session.execute(stmt).scalar_one_or_none()
        if app_id is None:
            return None
        return self._onboarding_repo.get_application_by_id(app_id, load_relations=True)

    def _resolve_target_context(
        self,
        principal: AuthenticatedPrincipal,
        requested_organization_id: UUID | None = None,
    ) -> tuple[Organization | None, OrganizationApplication | None, set[UUID] | None]:
        """Resolve (organization, application, allowed_branch_ids) enforcing strict isolation.

        allowed_branch_ids == None means all branches of the organization are permitted;
        otherwise it is the set of branch UUIDs permitted for a branch-scoped user.
        """
        is_platform_admin = OrganizationAccessPolicy.is_platform_admin(principal)
        org_level_ids, branch_ids_by_org = self._get_caller_authorized_org_ids(
            principal
        )
        own_apps = (
            self._onboarding_repo.list_applications_by_applicant(principal.user_id)
            if self._has_table("organization_applications")
            else []
        )
        own_app_org_ids = {
            a.organization_id for a in own_apps if a.organization_id is not None
        }

        if requested_organization_id is not None:
            org = self._org_repo.get_by_id(requested_organization_id)
            if org is None:
                if not is_platform_admin:
                    raise DashboardAuthorizationError(
                        "You do not have permission to access this organization dashboard."
                    )
                raise DashboardNotFoundError(
                    f"Organization '{requested_organization_id}' was not found."
                )

            has_org_access = (
                is_platform_admin
                or requested_organization_id in org_level_ids
                or requested_organization_id in own_app_org_ids
            )
            has_branch_access = requested_organization_id in branch_ids_by_org

            if not has_org_access and not has_branch_access:
                raise DashboardAuthorizationError(
                    "You do not have permission to access this organization dashboard."
                )

            matching_app = next(
                (
                    self._onboarding_repo.get_application_by_id(
                        a.id, load_relations=True
                    )
                    for a in own_apps
                    if a.organization_id == requested_organization_id
                ),
                None,
            )
            if matching_app is None and (has_org_access or is_platform_admin):
                matching_app = self._get_latest_application_for_org(
                    requested_organization_id
                )
            allowed_branches = (
                None if has_org_access else branch_ids_by_org[requested_organization_id]
            )
            return org, matching_app, allowed_branches

        # No explicit organization_id supplied: derive caller's primary organization & application
        primary_org: Organization | None = None
        allowed_branches: set[UUID] | None = None

        # Prefer active/verified organization if user has one
        candidate_org_ids = list(
            org_level_ids | set(branch_ids_by_org.keys()) | own_app_org_ids
        )
        candidate_orgs: list[Organization] = []
        for oid in candidate_org_ids:
            o = self._org_repo.get_by_id(oid)
            if o is not None:
                candidate_orgs.append(o)

        if candidate_orgs:
            # Sort: active+verified first, then pending, then others, newest updated first
            def _org_priority(o: Organization) -> tuple[int, float]:
                if (
                    o.status == OrganizationStatus.ACTIVE.value
                    and o.verification_status == VerificationStatus.VERIFIED.value
                ):
                    rank = 0
                elif o.status == OrganizationStatus.PENDING.value:
                    rank = 1
                elif o.status == OrganizationStatus.SUSPENDED.value:
                    rank = 2
                else:
                    rank = 3
                ts = (
                    _ensure_utc(o.updated_at).timestamp()
                    if o.updated_at is not None
                    else 0.0
                )
                return (rank, -ts)

            candidate_orgs.sort(key=_org_priority)
            primary_org = candidate_orgs[0]
            if (
                primary_org.id not in org_level_ids
                and primary_org.id not in own_app_org_ids
                and primary_org.id in branch_ids_by_org
            ):
                allowed_branches = branch_ids_by_org[primary_org.id]

        primary_app: OrganizationApplication | None = None
        if primary_org is not None:
            for a in own_apps:
                if a.organization_id == primary_org.id:
                    primary_app = self._onboarding_repo.get_application_by_id(
                        a.id, load_relations=True
                    )
                    break
            if primary_app is None and (
                primary_org.id in org_level_ids or is_platform_admin
            ):
                primary_app = self._get_latest_application_for_org(primary_org.id)
        elif own_apps:
            primary_app = self._onboarding_repo.get_application_by_id(
                own_apps[0].id, load_relations=True
            )
            if primary_app is not None and primary_app.organization_id is not None:
                primary_org = self._org_repo.get_by_id(primary_app.organization_id)

        return primary_org, primary_app, allowed_branches

    def _compute_status_info(
        self,
        org: Organization | None,
        app: OrganizationApplication | None,
    ) -> tuple[str, str, str]:
        """Return (dashboard_mode, display_status, status_explanation)."""
        if org is not None and org.status == OrganizationStatus.SUSPENDED.value:
            return (
                "suspended",
                "Suspended",
                "Your organization is currently suspended. Operational actions are restricted pending platform review.",
            )

        if (
            org is not None
            and org.status == OrganizationStatus.ACTIVE.value
            and org.verification_status == VerificationStatus.VERIFIED.value
        ):
            return (
                "verified_operational",
                "Approved",
                "Your NGO is verified and active on UniteCare. Permitted operational modules and verified milestones are unlocked.",
            )

        if app is not None:
            if app.status == ApplicationStatus.DRAFT.value:
                return (
                    "pending_onboarding",
                    "Draft",
                    "Your NGO registration draft is saved. Upload all required compliance documents and submit for Platform Admin verification.",
                )
            if app.status == ApplicationStatus.SUBMITTED.value:
                if app.current_revision_number > 1:
                    return (
                        "pending_onboarding",
                        "Resubmitted",
                        f"Your revised application (Revision {app.current_revision_number}) has been resubmitted and is awaiting Platform Admin verification.",
                    )
                return (
                    "pending_onboarding",
                    "Submitted",
                    "Your NGO application has been submitted and is queued for Platform Admin verification review.",
                )
            if app.status == ApplicationStatus.UNDER_REVIEW.value:
                return (
                    "pending_onboarding",
                    "Under Review",
                    "A Platform Administrator is actively reviewing your organization details and uploaded compliance documents.",
                )
            if app.status == ApplicationStatus.CORRECTION_REQUESTED.value:
                return (
                    "pending_onboarding",
                    "Action Required",
                    "Platform Admin requested specific corrections before approval. Review the itemized feedback, update your details or documents, and resubmit.",
                )
            if app.status == ApplicationStatus.REJECTED.value:
                return (
                    "pending_onboarding",
                    "Rejected",
                    app.rejection_reason
                    or "Your NGO onboarding application was not approved. Review the verification determination below.",
                )
            if app.status == ApplicationStatus.WITHDRAWN.value:
                return (
                    "pending_onboarding",
                    "Withdrawn",
                    "This onboarding application was withdrawn and is no longer under review.",
                )
            if app.status == ApplicationStatus.APPROVED.value:
                return (
                    "verified_operational",
                    "Approved",
                    "Your NGO application has been approved.",
                )

        if org is not None:
            if org.verification_status == VerificationStatus.REJECTED.value:
                return (
                    "pending_onboarding",
                    "Rejected",
                    "Your organization verification was rejected by Platform Admin.",
                )
            return (
                "pending_onboarding",
                "Under Review",
                "Your organization is pending Platform Admin verification.",
            )

        return (
            "applicant_only",
            "Draft",
            "No NGO application is active yet. You can apply to join an existing verified NGO or register a new NGO.",
        )

    def _compute_progress(
        self,
        org: Organization | None,
        app: OrganizationApplication | None,
    ) -> DashboardProgressSummary | None:
        if app is None and org is None:
            return None

        if app is not None:
            profile_checks = [
                bool(app.legal_name and app.legal_name.strip()),
                bool(app.display_name and app.display_name.strip()),
                bool(app.ngo_category and app.ngo_category.strip()),
                bool(app.registration_number and app.registration_number.strip()),
                bool(app.official_email and app.official_email.strip()),
                bool(app.official_phone and app.official_phone.strip()),
                bool(app.address_line1 and app.address_line1.strip()),
                bool(app.city and app.city.strip()),
                bool(app.district and app.district.strip()),
                bool(app.state and app.state.strip()),
                bool(app.postal_code and app.postal_code.strip()),
                bool(app.mission_statement and app.mission_statement.strip()),
                bool(
                    app.primary_representative_name
                    and app.primary_representative_name.strip()
                ),
                bool(
                    app.primary_representative_designation
                    and app.primary_representative_designation.strip()
                ),
                bool(
                    app.primary_representative_email
                    and app.primary_representative_email.strip()
                ),
                bool(
                    app.primary_representative_phone
                    and app.primary_representative_phone.strip()
                ),
            ]
            uploaded_docs = list(app.documents or [])
            uploaded_types = {d.document_type for d in uploaded_docs}
            req_uploaded = sum(
                1 for dt in MANDATORY_DOCUMENT_TYPES if dt in uploaded_types
            )
            req_total = len(MANDATORY_DOCUMENT_TYPES)
            has_pending_correction = (
                app.status == ApplicationStatus.CORRECTION_REQUESTED.value
            )

            legal_ok = all(profile_checks[0:4])
            contact_ok = all(profile_checks[4:11])
            mission_ok = bool(
                app.mission_statement and app.mission_statement.strip()
            ) and bool(app.areas_of_operation or app.assistance_categories)
            rep_ok = all(profile_checks[12:16])

            sections = [
                DashboardSectionProgress(
                    key="legal_identity",
                    label="Legal Identity & Registration",
                    status="complete" if legal_ok else "in_progress",
                    detail=(
                        f"Registered as {app.ngo_category.replace('_', ' ').title()} ({app.registration_number})"
                        if legal_ok
                        else "Complete legal name and registration details."
                    ),
                ),
                DashboardSectionProgress(
                    key="contact_address",
                    label="Official Contact & Address",
                    status="complete" if contact_ok else "in_progress",
                    detail=(
                        f"{app.city}, {app.state} ({app.postal_code})"
                        if contact_ok
                        else "Complete official contact and registered headquarters address."
                    ),
                ),
                DashboardSectionProgress(
                    key="mission_operations",
                    label="Mission & Operational Scope",
                    status="complete" if mission_ok else "in_progress",
                    detail=(
                        f"{len(app.assistance_categories or [])} focus area(s), {len(app.areas_of_operation or [])} region(s)"
                        if mission_ok
                        else "Add mission statement and operational areas."
                    ),
                ),
                DashboardSectionProgress(
                    key="representative",
                    label="Primary Representative",
                    status="complete" if rep_ok else "in_progress",
                    detail=(
                        f"{app.primary_representative_name} ({app.primary_representative_designation})"
                        if rep_ok
                        else "Complete authorized representative contact details."
                    ),
                ),
                DashboardSectionProgress(
                    key="compliance_documents",
                    label="Compliance Documents",
                    status=(
                        "action_required"
                        if has_pending_correction
                        else (
                            "complete" if req_uploaded == req_total else "in_progress"
                        )
                    ),
                    detail=f"{req_uploaded} of {req_total} required documents uploaded ({len(uploaded_docs)} total)",
                ),
            ]
        else:
            assert org is not None
            profile_checks = [
                bool(org.name and org.name.strip()),
                bool(org.display_name and org.display_name.strip()),
                bool(org.category and org.category.strip()),
                bool(org.registration_number and org.registration_number.strip()),
                bool(org.contact_email and org.contact_email.strip()),
                bool(org.contact_phone and org.contact_phone.strip()),
                bool(org.address_line1 and org.address_line1.strip()),
                bool(org.city and org.city.strip()),
                bool(org.state_province and org.state_province.strip()),
                bool(org.postal_code and org.postal_code.strip()),
                bool(org.mission_statement and org.mission_statement.strip()),
                bool(org.operating_areas and org.operating_areas.strip()),
            ]
            uploaded_docs = []
            req_uploaded = 0
            req_total = len(MANDATORY_DOCUMENT_TYPES)
            sections = [
                DashboardSectionProgress(
                    key="organization_profile",
                    label="Organization Profile",
                    status="complete" if all(profile_checks) else "in_progress",
                    detail=f"{sum(profile_checks)} of {len(profile_checks)} profile fields completed",
                )
            ]

        completed = sum(1 for item in profile_checks if item)
        total = len(profile_checks)
        pct = round((completed / total) * 100) if total > 0 else 0

        return DashboardProgressSummary(
            profile_completed_fields=completed,
            profile_total_fields=total,
            profile_completion_percent=pct,
            required_documents_uploaded=req_uploaded,
            required_documents_total=req_total,
            total_documents_uploaded=len(uploaded_docs),
            sections=sections,
        )

    def _build_timeline(
        self,
        org: Organization | None,
        app: OrganizationApplication | None,
        gov_history: list[OrganizationGovernanceHistory],
    ) -> list[DashboardTimelineEvent]:
        events: list[DashboardTimelineEvent] = []

        if app is not None:
            events.append(
                DashboardTimelineEvent(
                    id=f"app-created-{app.id}",
                    event_type="application_created",
                    title="NGO Application Created",
                    description=f"Registration initialized for {app.legal_name} ({app.registration_number}).",
                    status="completed",
                    occurred_at=_ensure_utc(app.created_at),
                    actor_label=app.primary_representative_name,
                )
            )

            # Real document uploads (grouped summary using real latest timestamp if multiple, or per doc)
            sorted_docs = sorted(
                app.documents or [],
                key=lambda d: (
                    _ensure_utc(d.created_at) or datetime.min.replace(tzinfo=UTC)
                ),
            )
            for doc in sorted_docs:
                label = _DOCUMENT_LABELS.get(doc.document_type, doc.document_type)
                events.append(
                    DashboardTimelineEvent(
                        id=f"doc-uploaded-{doc.id}",
                        event_type="document_uploaded",
                        title=f"Document Uploaded: {label}",
                        description=f"{doc.file_name} ({doc.file_size_bytes:,} bytes) stored in private verification vault.",
                        status="completed",
                        occurred_at=_ensure_utc(doc.created_at),
                        actor_label=app.primary_representative_name,
                    )
                )

            # Immutable submitted / resubmitted revisions
            sorted_revisions = sorted(
                app.revisions or [],
                key=lambda r: r.revision_number,
            )
            for rev in sorted_revisions:
                is_resub = rev.revision_number > 1
                events.append(
                    DashboardTimelineEvent(
                        id=f"rev-{rev.id}",
                        event_type=(
                            "application_resubmitted"
                            if is_resub
                            else "application_submitted"
                        ),
                        title=(
                            f"Application Resubmitted (Revision {rev.revision_number})"
                            if is_resub
                            else "Application Submitted for Verification"
                        ),
                        description=(
                            rev.submission_notes
                            or (
                                "Updated details and compliance documents resubmitted for verification."
                                if is_resub
                                else "Complete application snapshot frozen and submitted for Platform Admin review."
                            )
                        ),
                        status="completed",
                        occurred_at=_ensure_utc(rev.created_at),
                        actor_label=app.primary_representative_name,
                    )
                )

            # Review started audit records
            for entry in gov_history:
                if entry.event_type == "onboarding.review_started":
                    events.append(
                        DashboardTimelineEvent(
                            id=f"review-started-{entry.id}",
                            event_type="review_started",
                            title="Platform Admin Started Review",
                            description="Verification reviewer began inspecting organization details and documents.",
                            status="completed",
                            occurred_at=_ensure_utc(entry.created_at),
                            actor_label="Platform Admin",
                        )
                    )

            # Formal verification review decisions
            sorted_reviews = sorted(
                app.reviews or [],
                key=lambda r: (
                    _ensure_utc(r.created_at) or datetime.min.replace(tzinfo=UTC)
                ),
            )
            for rev_entry in sorted_reviews:
                if rev_entry.decision == ReviewDecision.REQUEST_CORRECTION.value:
                    events.append(
                        DashboardTimelineEvent(
                            id=f"review-{rev_entry.id}",
                            event_type="correction_requested",
                            title="Corrections Requested by Platform Admin",
                            description=rev_entry.decision_reason,
                            status=(
                                "action_required"
                                if app.status
                                == ApplicationStatus.CORRECTION_REQUESTED.value
                                else "completed"
                            ),
                            occurred_at=_ensure_utc(rev_entry.created_at),
                            actor_label="Platform Admin",
                        )
                    )
                elif rev_entry.decision == ReviewDecision.APPROVE.value:
                    events.append(
                        DashboardTimelineEvent(
                            id=f"review-{rev_entry.id}",
                            event_type="application_approved",
                            title="Application Approved by Platform Admin",
                            description=rev_entry.decision_reason,
                            status="completed",
                            occurred_at=_ensure_utc(rev_entry.created_at),
                            actor_label="Platform Admin",
                        )
                    )
                elif rev_entry.decision == ReviewDecision.REJECT.value:
                    events.append(
                        DashboardTimelineEvent(
                            id=f"review-{rev_entry.id}",
                            event_type="application_rejected",
                            title="Application Rejected",
                            description=rev_entry.decision_reason,
                            status="rejected",
                            occurred_at=_ensure_utc(rev_entry.created_at),
                            actor_label="Platform Admin",
                        )
                    )

        if org is not None and org.verified_at is not None:
            events.append(
                DashboardTimelineEvent(
                    id=f"org-verified-{org.id}",
                    event_type="organization_verified",
                    title="Organization Verified & Activated",
                    description=f"{org.display_name or org.name} achieved Verified NGO status on UniteCare.",
                    status="completed",
                    occurred_at=_ensure_utc(org.verified_at),
                    actor_label="UniteCare Platform",
                )
            )

        events.sort(
            key=lambda e: _ensure_utc(e.occurred_at) or datetime.max.replace(tzinfo=UTC)
        )

        # Append an honest, non-timestamped current-wait step when awaiting review/action
        if app is not None and app.status in (
            ApplicationStatus.DRAFT.value,
            ApplicationStatus.SUBMITTED.value,
            ApplicationStatus.UNDER_REVIEW.value,
            ApplicationStatus.CORRECTION_REQUESTED.value,
        ):
            if app.status == ApplicationStatus.DRAFT.value:
                events.append(
                    DashboardTimelineEvent(
                        id="current-draft",
                        event_type="awaiting_submission",
                        title="Awaiting Submission",
                        description="Complete all required compliance documents and submit your application for verification.",
                        status="current",
                        occurred_at=None,
                    )
                )
            elif app.status == ApplicationStatus.SUBMITTED.value:
                events.append(
                    DashboardTimelineEvent(
                        id="current-submitted",
                        event_type="awaiting_review",
                        title="Awaiting Platform Admin Review",
                        description="Your application is in the verification queue. You will be notified once review begins or concludes.",
                        status="current",
                        occurred_at=None,
                    )
                )
            elif app.status == ApplicationStatus.UNDER_REVIEW.value:
                events.append(
                    DashboardTimelineEvent(
                        id="current-under-review",
                        event_type="under_review",
                        title="Verification Decision Pending",
                        description="Platform Admin is actively verifying your organization records and documents.",
                        status="current",
                        occurred_at=None,
                    )
                )
            elif app.status == ApplicationStatus.CORRECTION_REQUESTED.value:
                events.append(
                    DashboardTimelineEvent(
                        id="current-action-required",
                        event_type="awaiting_correction",
                        title="Action Required: Update & Resubmit",
                        description="Address the itemized feedback from Platform Admin and resubmit your application.",
                        status="action_required",
                        occurred_at=None,
                    )
                )

        return events

    def _compute_operational_summary(
        self,
        principal: AuthenticatedPrincipal,
        org: Organization | None,
        allowed_branch_ids: set[UUID] | None,
    ) -> DashboardOperationalSummary:
        is_operational_active = bool(
            org is not None
            and org.status == OrganizationStatus.ACTIVE.value
            and org.verification_status == VerificationStatus.VERIFIED.value
        )

        roles = {g.role_code for g in principal.grants}
        is_platform_admin = RoleCode.PLATFORM_ADMIN in roles
        is_org_level_admin = is_platform_admin or bool(
            roles & {RoleCode.NGO_OWNER, RoleCode.NGO_HQ_ADMIN}
        )
        is_branch_admin = RoleCode.BRANCH_ADMIN in roles
        is_ops_or_finance = bool(
            roles & {RoleCode.DEPARTMENT_OPERATIONS_MANAGER, RoleCode.FINANCE_MANAGER}
        )
        is_needs_officer = RoleCode.NEEDS_OFFICER in roles

        if org is None:
            return DashboardOperationalSummary(
                is_operational_active=False,
                permitted_modules=self._build_module_permissions(
                    is_operational_active=False,
                    is_org_level_admin=False,
                    is_branch_admin=False,
                    is_ops_or_finance=False,
                    is_needs_officer=False,
                    can_additional_approve_needs=False,
                ),
            )

        # Real persisted branch metrics
        all_branches = list(
            self._session.execute(
                select(OrganizationBranch)
                .where(OrganizationBranch.organization_id == org.id)
                .order_by(
                    desc(OrganizationBranch.is_headquarters),
                    OrganizationBranch.created_at,
                )
            )
            .scalars()
            .all()
        )
        scoped_branches = (
            [b for b in all_branches if b.id in allowed_branch_ids]
            if allowed_branch_ids is not None
            else all_branches
        )
        branch_ids_for_org = [b.id for b in all_branches]
        active_branches_count = sum(
            1
            for b in scoped_branches
            if b.operational_status == BranchOperationalStatus.ACTIVE.value
        )
        standby_branches_count = sum(
            1
            for b in scoped_branches
            if b.operational_status == BranchOperationalStatus.STANDBY.value
        )
        hq_branch = next((b for b in all_branches if b.is_headquarters), None)

        # Real persisted owners, administrators, and members
        active_owner_user_ids: set[UUID] = set()
        if self._has_table("organization_owners"):
            active_owner_user_ids = set(
                self._session.execute(
                    select(OrganizationOwner.user_id)
                    .where(OrganizationOwner.organization_id == org.id)
                    .where(OrganizationOwner.status == OwnerStatus.ACTIVE.value)
                )
                .scalars()
                .all()
            )

        active_admin_user_ids: set[UUID] = set(active_owner_user_ids)
        active_member_user_ids: set[UUID] = set(active_owner_user_ids)
        if self._has_table("user_role_grants"):
            org_grants = self._session.execute(
                select(UserRoleGrant.user_id, UserRoleGrant.role_code)
                .where(UserRoleGrant.revoked_at.is_(None))
                .where(UserRoleGrant.scope_type == ScopeType.ORGANIZATION.value)
                .where(UserRoleGrant.scope_id == org.id)
            ).all()
            for uid, rcode in org_grants:
                active_member_user_ids.add(uid)
                if rcode in _ADMIN_ROLES:
                    active_admin_user_ids.add(uid)

            if branch_ids_for_org:
                branch_grants = self._session.execute(
                    select(UserRoleGrant.user_id, UserRoleGrant.role_code)
                    .where(UserRoleGrant.revoked_at.is_(None))
                    .where(UserRoleGrant.scope_type == ScopeType.BRANCH.value)
                    .where(UserRoleGrant.scope_id.in_(branch_ids_for_org))
                ).all()
                for uid, rcode in branch_grants:
                    active_member_user_ids.add(uid)
                    if rcode in _ADMIN_ROLES:
                        active_admin_user_ids.add(uid)

        pending_invitations_count = 0
        if self._has_table("organization_admin_invitations"):
            pending_invitations_count = int(
                self._session.execute(
                    select(func.count(OrganizationAdminInvitation.id))
                    .where(OrganizationAdminInvitation.organization_id == org.id)
                    .where(
                        OrganizationAdminInvitation.status
                        == InvitationStatus.PENDING.value
                    )
                ).scalar_one()
            )

        pending_membership_requests_count = 0
        approved_membership_requests_count = 0
        if self._has_table("organization_membership_requests"):
            pending_membership_requests_count = int(
                self._session.execute(
                    select(func.count(OrganizationMembershipRequest.id))
                    .where(OrganizationMembershipRequest.organization_id == org.id)
                    .where(
                        OrganizationMembershipRequest.status
                        == MembershipRequestStatus.PENDING.value
                    )
                ).scalar_one()
            )
            approved_membership_requests_count = int(
                self._session.execute(
                    select(func.count(OrganizationMembershipRequest.id))
                    .where(OrganizationMembershipRequest.organization_id == org.id)
                    .where(
                        OrganizationMembershipRequest.status
                        == MembershipRequestStatus.APPROVED.value
                    )
                ).scalar_one()
            )

        need_pool_count = 0
        active_needs_count = 0
        pending_collaboration_requests_count = 0
        if (
            is_operational_active
            and (
                is_org_level_admin
                or is_branch_admin
                or is_ops_or_finance
                or is_needs_officer
            )
            and self._has_table("community_needs")
        ):
            needs_repo = NeedsRepository(self._session)
            need_pool_count = needs_repo.count_pool_eligible_needs()
            if self._has_table("need_collaborations"):
                scoped_branch_set = (
                    frozenset(allowed_branch_ids)
                    if allowed_branch_ids is not None
                    else None
                )
                active_needs_count = needs_repo.count_active_needs_for_org(
                    org.id,
                    allowed_branch_ids=scoped_branch_set,
                )
                pending_collaboration_requests_count = (
                    needs_repo.count_pending_collaboration_requests_for_org(
                        org.id,
                        allowed_branch_ids=scoped_branch_set,
                    )
                )

        visible_branches = (
            [
                DashboardBranchSummary(
                    id=b.id,
                    name=b.name,
                    branch_code=b.branch_code,
                    is_headquarters=b.is_headquarters,
                    operational_status=b.operational_status,
                    city=b.city,
                    state_province=b.state_province,
                )
                for b in scoped_branches
            ]
            if is_operational_active
            else []
        )

        allow_admin_additional_approval = True
        if is_operational_active and self._has_table("ngo_need_approval_policies"):
            from app.needs_officer.models import NgoNeedApprovalPolicy

            policy = self._session.execute(
                select(NgoNeedApprovalPolicy).where(
                    NgoNeedApprovalPolicy.organization_id == org.id
                )
            ).scalar_one_or_none()
            if policy is not None:
                allow_admin_additional_approval = (
                    policy.allow_ngo_admin_additional_approval
                )

        can_additional_approve_needs = is_needs_officer or (
            bool(roles & {RoleCode.NGO_OWNER, RoleCode.NGO_HQ_ADMIN})
            and allow_admin_additional_approval
        )

        return DashboardOperationalSummary(
            is_operational_active=is_operational_active,
            active_administrators_count=len(active_admin_user_ids),
            active_owners_count=len(active_owner_user_ids),
            active_members_count=len(active_member_user_ids),
            pending_invitations_count=pending_invitations_count,
            pending_membership_requests_count=pending_membership_requests_count,
            approved_membership_requests_count=approved_membership_requests_count,
            total_branches_count=len(scoped_branches) if is_operational_active else 0,
            active_branches_count=active_branches_count if is_operational_active else 0,
            standby_branches_count=standby_branches_count
            if is_operational_active
            else 0,
            need_pool_count=need_pool_count,
            active_needs_count=active_needs_count,
            pending_collaboration_requests_count=pending_collaboration_requests_count,
            has_headquarters=hq_branch is not None if is_operational_active else False,
            headquarters_city=hq_branch.city
            if (is_operational_active and hq_branch)
            else None,
            branches=visible_branches,
            permitted_modules=self._build_module_permissions(
                is_operational_active=is_operational_active,
                is_org_level_admin=is_org_level_admin,
                is_branch_admin=is_branch_admin,
                is_ops_or_finance=is_ops_or_finance,
                is_needs_officer=is_needs_officer,
                can_additional_approve_needs=can_additional_approve_needs,
            ),
        )

    @staticmethod
    def _build_module_permissions(
        *,
        is_operational_active: bool,
        is_org_level_admin: bool,
        is_branch_admin: bool,
        is_ops_or_finance: bool,
        is_needs_officer: bool = False,
        can_additional_approve_needs: bool = False,
    ) -> list[DashboardModulePermission]:
        locked_msg = (
            "Unlocks automatically once Platform Admin verifies and activates your NGO."
        )
        can_access_needs = (
            is_org_level_admin
            or is_branch_admin
            or is_ops_or_finance
            or is_needs_officer
        )
        return [
            DashboardModulePermission(
                key="overview",
                label="Verified NGO Dashboard",
                description="Verified status, real team counts, compliance progress, and recent activity.",
                route="/overview",
                enabled=is_operational_active,
                locked_reason=None if is_operational_active else locked_msg,
            ),
            DashboardModulePermission(
                key="needs_officer_workspace",
                label="Needs Officer Workspace",
                description="Restricted workspace for reviewing NGO field submissions, assessment groups, formal need drafts, approvals, and collaboration requests.",
                route="/officer/overview",
                enabled=is_operational_active and is_needs_officer,
                locked_reason=(
                    None
                    if (is_operational_active and is_needs_officer)
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to staff with the Needs Officer role."
                    )
                ),
            ),
            DashboardModulePermission(
                key="needs_officer_approvals",
                label="Need Approval Queue",
                description="Review and decide on formal NGO community needs awaiting approval.",
                route="/officer/approvals",
                enabled=is_operational_active and can_additional_approve_needs,
                locked_reason=(
                    None
                    if (is_operational_active and can_additional_approve_needs)
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to authorized Needs Officers and permitted additional approvers."
                    )
                ),
            ),
            DashboardModulePermission(
                key="need_pool",
                label="Need Pool",
                description="Discover eligible community needs and request multi-NGO collaboration.",
                route="/needs/pool",
                enabled=is_operational_active and can_access_needs,
                locked_reason=(
                    None
                    if (is_operational_active and can_access_needs)
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to authorized NGO operational roles."
                    )
                ),
            ),
            DashboardModulePermission(
                key="active_needs",
                label="My Active Needs",
                description="Track accepted community need commitments and update delivery progress.",
                route="/needs/active",
                enabled=is_operational_active and can_access_needs,
                locked_reason=(
                    None
                    if (is_operational_active and can_access_needs)
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to authorized NGO operational roles."
                    )
                ),
            ),
            DashboardModulePermission(
                key="achievements",
                label="Achievements & Milestones",
                description="Strictly data-backed verification, branch, and organizational milestones.",
                route="/achievements",
                enabled=is_operational_active,
                locked_reason=None if is_operational_active else locked_msg,
            ),
            DashboardModulePermission(
                key="branches",
                label="Branches & Operations",
                description="Manage headquarters and regional operational branches.",
                route="/branches",
                enabled=is_operational_active
                and (is_org_level_admin or is_branch_admin or is_ops_or_finance),
                locked_reason=(
                    None
                    if (
                        is_operational_active
                        and (is_org_level_admin or is_branch_admin or is_ops_or_finance)
                    )
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to organization or branch leadership roles."
                    )
                ),
            ),
            DashboardModulePermission(
                key="membership_requests",
                label="Membership Requests",
                description="Review incoming volunteer, operations, and administrator join applications.",
                route="/membership-requests",
                enabled=is_operational_active
                and (is_org_level_admin or is_branch_admin),
                locked_reason=(
                    None
                    if (
                        is_operational_active
                        and (is_org_level_admin or is_branch_admin)
                    )
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to NGO administrators."
                    )
                ),
            ),
            DashboardModulePermission(
                key="administrators",
                label="Active Administrators",
                description="Manage active, approved organization and branch administrators.",
                route="/administrators",
                enabled=is_operational_active
                and (is_org_level_admin or is_branch_admin),
                locked_reason=(
                    None
                    if (
                        is_operational_active
                        and (is_org_level_admin or is_branch_admin)
                    )
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to NGO administrators."
                    )
                ),
            ),
            DashboardModulePermission(
                key="governance",
                label="Governance & Invitations",
                description="Manage NGO owners, administrator invitations, and governance policies.",
                route="/governance/policy",
                enabled=is_operational_active and is_org_level_admin,
                locked_reason=(
                    None
                    if (is_operational_active and is_org_level_admin)
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to NGO owners and HQ administrators."
                    )
                ),
            ),
            DashboardModulePermission(
                key="lifecycle",
                label="HQ Identity & Compliance Standing",
                description="Manage verified headquarters records, compliance standing, and ownership.",
                route="/profile",
                enabled=is_operational_active
                and (is_org_level_admin or is_branch_admin),
                locked_reason=(
                    None
                    if (
                        is_operational_active
                        and (is_org_level_admin or is_branch_admin)
                    )
                    else (
                        locked_msg
                        if not is_operational_active
                        else "Restricted to NGO leadership roles."
                    )
                ),
            ),
        ]

    def _compute_factual_achievements(
        self,
        org: Organization | None,
        app: OrganizationApplication | None,
        op_summary: DashboardOperationalSummary,
    ) -> tuple[list[DashboardAchievementItem], str | None]:
        """Compute strictly data-backed achievements for verified active NGOs only.

        Zero fake counters, zero fabricated seed records, zero beneficiary PII.
        """
        if org is None or not op_summary.is_operational_active:
            return (
                [],
                "Verified achievements and operational milestones unlock after Platform Admin approves your NGO.",
            )

        achievements: list[DashboardAchievementItem] = []

        # 1. Official NGO Verification milestone
        if org.verified_at is not None:
            achievements.append(
                DashboardAchievementItem(
                    key="ngo_verified",
                    title="Verified NGO on UniteCare",
                    description=f"Completed Platform Admin compliance verification and activated {org.display_name or org.name}.",
                    category="verification",
                    achieved_at=_ensure_utc(org.verified_at) or datetime.now(UTC),
                    source_record_type="organization",
                    source_record_id=str(org.id),
                    metric_value="Verified",
                )
            )

        # 2. Complete Compliance Documentation milestone (only if all 4 required doc types exist on approved app)
        if app is not None and app.status == ApplicationStatus.APPROVED.value:
            uploaded_types = {d.document_type for d in (app.documents or [])}
            if all(dt in uploaded_types for dt in MANDATORY_DOCUMENT_TYPES):
                doc_ts = _ensure_utc(
                    app.reviewed_at or app.submitted_at or app.updated_at
                )
                if doc_ts is not None:
                    achievements.append(
                        DashboardAchievementItem(
                            key="compliance_documentation_complete",
                            title="Full Compliance Dossier Verified",
                            description="Submitted and verified all four mandatory legal and registration documents.",
                            category="compliance",
                            achieved_at=doc_ts,
                            source_record_type="organization_application",
                            source_record_id=str(app.id),
                            metric_value=f"{len(app.documents or [])} documents",
                        )
                    )

        # 3. Headquarters branch activated
        hq_branch = self._session.execute(
            select(OrganizationBranch)
            .where(OrganizationBranch.organization_id == org.id)
            .where(OrganizationBranch.is_headquarters.is_(True))
            .where(
                OrganizationBranch.operational_status
                == BranchOperationalStatus.ACTIVE.value
            )
            .limit(1)
        ).scalar_one_or_none()
        if hq_branch is not None:
            achievements.append(
                DashboardAchievementItem(
                    key="headquarters_established",
                    title="Headquarters Operations Activated",
                    description=f"Established primary headquarters in {hq_branch.city or org.city or 'India'}.",
                    category="infrastructure",
                    achieved_at=_ensure_utc(hq_branch.created_at) or datetime.now(UTC),
                    source_record_type="organization_branch",
                    source_record_id=str(hq_branch.id),
                    metric_value=hq_branch.branch_code,
                )
            )

        # 4. Regional branch expansion (only when >= 1 non-HQ active branch exists)
        regional_branch = self._session.execute(
            select(OrganizationBranch)
            .where(OrganizationBranch.organization_id == org.id)
            .where(OrganizationBranch.is_headquarters.is_(False))
            .where(
                OrganizationBranch.operational_status
                == BranchOperationalStatus.ACTIVE.value
            )
            .order_by(OrganizationBranch.created_at)
            .limit(1)
        ).scalar_one_or_none()
        if regional_branch is not None:
            achievements.append(
                DashboardAchievementItem(
                    key="regional_branch_expanded",
                    title="Multi-Branch Network Established",
                    description=f"Expanded field coverage beyond headquarters with active branch '{regional_branch.name}'.",
                    category="infrastructure",
                    achieved_at=_ensure_utc(regional_branch.created_at)
                    or datetime.now(UTC),
                    source_record_type="organization_branch",
                    source_record_id=str(regional_branch.id),
                    metric_value=f"{op_summary.active_branches_count} active branches",
                )
            )

        # 5. First approved Path A team/volunteer membership (only when real approved membership exists)
        if self._has_table("organization_membership_requests"):
            first_approved_member = self._session.execute(
                select(OrganizationMembershipRequest)
                .where(OrganizationMembershipRequest.organization_id == org.id)
                .where(
                    OrganizationMembershipRequest.status
                    == MembershipRequestStatus.APPROVED.value
                )
                .order_by(OrganizationMembershipRequest.reviewed_at)
                .limit(1)
            ).scalar_one_or_none()
            if first_approved_member is not None:
                achievements.append(
                    DashboardAchievementItem(
                        key="first_member_onboarded",
                        title="Community Team Member Onboarded",
                        description="Reviewed and approved incoming membership request to grow organizational capacity.",
                        category="team",
                        achieved_at=_ensure_utc(
                            first_approved_member.reviewed_at
                            or first_approved_member.updated_at
                        )
                        or datetime.now(UTC),
                        source_record_type="organization_membership_request",
                        source_record_id=str(first_approved_member.id),
                        metric_value=f"{op_summary.approved_membership_requests_count} approved",
                    )
                )

        # 6. Multi-administrator governance team (only when >= 2 distinct real admins exist)
        if op_summary.active_administrators_count >= 2:
            latest_grant = self._session.execute(
                select(UserRoleGrant)
                .where(UserRoleGrant.revoked_at.is_(None))
                .where(UserRoleGrant.scope_type == ScopeType.ORGANIZATION.value)
                .where(UserRoleGrant.scope_id == org.id)
                .order_by(desc(UserRoleGrant.created_at))
                .limit(1)
            ).scalar_one_or_none()
            if latest_grant is not None:
                achievements.append(
                    DashboardAchievementItem(
                        key="governance_team_established",
                        title="Multi-Administrator Governance Active",
                        description="Shared operational governance across multiple authorized administrators.",
                        category="team",
                        achieved_at=_ensure_utc(latest_grant.created_at)
                        or datetime.now(UTC),
                        source_record_type="user_role_grant",
                        source_record_id=str(latest_grant.id),
                        metric_value=f"{op_summary.active_administrators_count} administrators",
                    )
                )

        # 7. Real qualifying operational LifecycleActivityEvent milestones (if any recorded)
        if self._has_table("lifecycle_activity_events"):
            qualifying_events = list(
                self._session.execute(
                    select(LifecycleActivityEvent)
                    .where(LifecycleActivityEvent.organization_id == org.id)
                    .where(LifecycleActivityEvent.is_qualifying.is_(True))
                    .order_by(desc(LifecycleActivityEvent.occurred_at))
                    .limit(10)
                )
                .scalars()
                .all()
            )
            if qualifying_events:
                latest_ev = qualifying_events[0]
                total_qualifying = int(
                    self._session.execute(
                        select(func.count(LifecycleActivityEvent.event_id))
                        .where(LifecycleActivityEvent.organization_id == org.id)
                        .where(LifecycleActivityEvent.is_qualifying.is_(True))
                    ).scalar_one()
                )
                achievements.append(
                    DashboardAchievementItem(
                        key="verified_field_activity_recorded",
                        title="Verified Operational Activity Recorded",
                        description="Logged qualifying operational activities on the UniteCare platform.",
                        category="activity",
                        achieved_at=_ensure_utc(latest_ev.occurred_at)
                        or datetime.now(UTC),
                        source_record_type="lifecycle_activity_event",
                        source_record_id=str(latest_ev.event_id),
                        metric_value=f"{total_qualifying} recorded",
                    )
                )

        achievements.sort(key=lambda a: a.achieved_at, reverse=True)
        empty_msg = (
            "No operational milestones recorded yet. As your team expands branches, onboards members, and records qualifying activities, verified achievements will appear here."
            if not achievements
            else None
        )
        return achievements, empty_msg

    def _build_recent_activity(
        self,
        org: Organization | None,
        app: OrganizationApplication | None,
        gov_history: list[OrganizationGovernanceHistory],
    ) -> list[DashboardActivityItem]:
        items: list[DashboardActivityItem] = []

        _GOV_TITLES = {
            "onboarding.application_created": "Onboarding Application Initialized",
            "onboarding.document_uploaded": "Compliance Document Uploaded",
            "onboarding.document_replaced": "Compliance Document Replaced",
            "onboarding.application_submitted": "Application Submitted for Verification",
            "onboarding.application_resubmitted": "Application Resubmitted",
            "onboarding.application_withdrawn": "Application Withdrawn",
            "onboarding.review_started": "Verification Review Started",
            "onboarding.correction_requested": "Corrections Requested",
            "onboarding.application_approved": "Application Approved & Verified",
            "onboarding.application_rejected": "Application Rejected",
        }

        for entry in gov_history[:15]:
            details = _parse_json_details(entry.details)
            title = _GOV_TITLES.get(
                entry.event_type,
                entry.event_type.replace("_", " ").replace(".", " — ").title(),
            )
            desc_text = (
                details.get("reason")
                or details.get("general_comments")
                or (
                    f"Uploaded {details.get('file_name')} ({details.get('document_type')})"
                    if details.get("file_name")
                    else details.get("legal_name")
                    or f"Recorded event '{entry.event_type}'."
                )
            )
            items.append(
                DashboardActivityItem(
                    id=f"gov-{entry.id}",
                    event_type=entry.event_type,
                    title=title,
                    description=str(desc_text),
                    occurred_at=_ensure_utc(entry.created_at) or datetime.now(UTC),
                )
            )

        if org is not None and self._has_table("lifecycle_audit_events"):
            lc_audits = list(
                self._session.execute(
                    select(LifecycleAuditEvent)
                    .where(LifecycleAuditEvent.organization_id == org.id)
                    .order_by(desc(LifecycleAuditEvent.timestamp))
                    .limit(10)
                )
                .scalars()
                .all()
            )
            for ev in lc_audits:
                items.append(
                    DashboardActivityItem(
                        id=f"lc-{ev.id}",
                        event_type=ev.event_name,
                        title=ev.event_name.replace("_", " ").replace(".", " ").title(),
                        description=ev.reason
                        or f"Lifecycle state transitioned to '{ev.new_state}'.",
                        occurred_at=_ensure_utc(ev.timestamp) or datetime.now(UTC),
                    )
                )

        if not items and app is not None:
            for rev in (app.revisions or [])[:5]:
                items.append(
                    DashboardActivityItem(
                        id=f"rev-act-{rev.id}",
                        event_type="application_revision",
                        title=f"Submitted Revision {rev.revision_number}",
                        description=rev.submission_notes
                        or "Application submitted for verification.",
                        occurred_at=_ensure_utc(rev.created_at) or datetime.now(UTC),
                    )
                )

        items.sort(key=lambda x: x.occurred_at, reverse=True)
        return items[:20]

    def _build_notifications(
        self,
        org: Organization | None,
        app: OrganizationApplication | None,
        op_summary: DashboardOperationalSummary,
    ) -> list[DashboardNotificationItem]:
        notifications: list[DashboardNotificationItem] = []

        if app is not None:
            if app.status == ApplicationStatus.CORRECTION_REQUESTED.value:
                latest_corr = next(
                    (
                        c
                        for c in (app.correction_requests or [])
                        if c.status == "pending"
                    ),
                    (app.correction_requests[0] if app.correction_requests else None),
                )
                notifications.append(
                    DashboardNotificationItem(
                        id=f"notif-correction-{app.id}",
                        severity="warning",
                        title="Action Required on Your NGO Application",
                        message=(
                            latest_corr.general_comments
                            if latest_corr
                            else "Platform Admin requested updates before approving your NGO."
                        ),
                        created_at=_ensure_utc(
                            latest_corr.created_at if latest_corr else app.updated_at
                        ),
                        action_label="Review & Fix Application",
                        action_route=f"/applications/{app.id}",
                    )
                )
            elif app.status == ApplicationStatus.DRAFT.value:
                notifications.append(
                    DashboardNotificationItem(
                        id=f"notif-draft-{app.id}",
                        severity="info",
                        title="Complete & Submit Your NGO Application",
                        message="Upload all required compliance documents and submit your draft for Platform Admin verification.",
                        created_at=_ensure_utc(app.updated_at),
                        action_label="Continue Application",
                        action_route=f"/applications/{app.id}",
                    )
                )
            elif app.status == ApplicationStatus.REJECTED.value:
                notifications.append(
                    DashboardNotificationItem(
                        id=f"notif-rejected-{app.id}",
                        severity="error",
                        title="NGO Application Not Approved",
                        message=app.rejection_reason
                        or "Review the formal determination from Platform Admin.",
                        created_at=_ensure_utc(app.reviewed_at or app.updated_at),
                        action_label="View Determination",
                        action_route=f"/applications/{app.id}",
                    )
                )

        if op_summary.is_operational_active and org is not None:
            if op_summary.pending_membership_requests_count > 0:
                notifications.append(
                    DashboardNotificationItem(
                        id=f"notif-membership-pending-{org.id}",
                        severity="info",
                        title="Pending Membership Requests",
                        message=(
                            f"You have {op_summary.pending_membership_requests_count} pending "
                            f"membership request(s) waiting for administrator review."
                        ),
                        created_at=_ensure_utc(org.updated_at),
                        action_label="Review Requests",
                        action_route="/membership-requests",
                    )
                )
            if org.verified_at is not None:
                notifications.append(
                    DashboardNotificationItem(
                        id=f"notif-verified-{org.id}",
                        severity="success",
                        title="NGO Verified & Active",
                        message=f"{org.display_name or org.name} is verified and active on UniteCare.",
                        created_at=_ensure_utc(org.verified_at),
                    )
                )

        return notifications

    def get_dashboard(
        self,
        principal: AuthenticatedPrincipal,
        *,
        organization_id: UUID | None = None,
    ) -> NgoDashboardResponse:
        """Assemble the strictly scoped individual NGO dashboard for the caller."""
        org, app, allowed_branch_ids = self._resolve_target_context(
            principal,
            requested_organization_id=organization_id,
        )
        is_platform_admin = OrganizationAccessPolicy.is_platform_admin(principal)
        user_summary = self._build_user_summary(principal)

        gov_history: list[OrganizationGovernanceHistory] = []
        if org is not None and self._has_table("organization_governance_history"):
            gov_history = list(
                self._session.execute(
                    select(OrganizationGovernanceHistory)
                    .where(OrganizationGovernanceHistory.organization_id == org.id)
                    .order_by(desc(OrganizationGovernanceHistory.created_at))
                    .limit(30)
                )
                .scalars()
                .all()
            )

        dashboard_mode, display_status, status_explanation = self._compute_status_info(
            org, app
        )
        progress = self._compute_progress(org, app)
        timeline = self._build_timeline(org, app, gov_history)
        operational_summary = self._compute_operational_summary(
            principal, org, allowed_branch_ids
        )
        achievements, achievements_empty_msg = self._compute_factual_achievements(
            org, app, operational_summary
        )
        recent_activity = self._build_recent_activity(org, app, gov_history)
        notifications = self._build_notifications(org, app, operational_summary)

        org_summary: DashboardOrganizationSummary | None = None
        if org is not None:
            org_summary = DashboardOrganizationSummary(
                id=org.id,
                name=org.name,
                display_name=org.display_name,
                slug=org.slug,
                category=org.category,
                registration_number=org.registration_number,
                registration_date=org.registration_date,
                official_reference=f"UC-NGO-{str(org.id).split('-')[0].upper()}",
                status=org.status,
                verification_status=org.verification_status,
                verified_at=_ensure_utc(org.verified_at),
                contact_email=org.contact_email,
                contact_phone=org.contact_phone,
                website_url=org.website_url,
                address_line1=org.address_line1,
                address_line2=org.address_line2,
                city=org.city,
                state_province=org.state_province,
                postal_code=org.postal_code,
                country_code=org.country_code,
                mission_statement=org.mission_statement,
                operating_areas=org.operating_areas,
                jurisdiction=org.jurisdiction,
                created_at=_ensure_utc(org.created_at) or datetime.now(UTC),
                updated_at=_ensure_utc(org.updated_at) or datetime.now(UTC),
            )

        app_schema: ApplicationDetailResponse | None = None
        if app is not None:
            app_schema = ApplicationDetailResponse.model_validate(app)
            # Never expose internal duplicate review candidates to non-Platform-Admin callers
            if not is_platform_admin:
                app_schema.duplicate_candidates = []
            # Attach safe storage provider metadata to documents
            enriched_docs: list[DocumentResponseSchema] = []
            for d in app_schema.documents:
                d.storage_provider = self._storage_provider_name
                d.storage_bucket = self._storage_bucket_name
                enriched_docs.append(d)
            app_schema.documents = enriched_docs

        return NgoDashboardResponse(
            dashboard_mode=dashboard_mode,
            display_status=display_status,
            status_explanation=status_explanation,
            user=user_summary,
            organization=org_summary,
            application=app_schema,
            progress=progress,
            timeline=timeline,
            operational_summary=operational_summary,
            achievements=achievements,
            achievements_empty_message=achievements_empty_msg,
            recent_activity=recent_activity,
            notifications=notifications,
        )
