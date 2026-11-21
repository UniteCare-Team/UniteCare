"""Read-only inspection and deterministic reconciliation report for existing records.

Implements Part 10 / Refinement #6:
- Produces a non-destructive read-only migration and reconciliation report identifying
  all existing users, credentials, verification challenges, organizations, applications,
  ownership relationships, role grants, and invitations.
- Identifies deterministic, verifiable mappings (such as unambiguous user full_name
  backfills) separately from ambiguous or partial records requiring manual operator review.
- Never automatically creates organizations, grants NGO_OWNER roles, or modifies
  records based on assumptions.
"""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import UserPasswordCredential
from app.governance.models import (
    OrganizationAdminInvitation,
    OrganizationOwner,
)
from app.identity.models import UserAccount, UserIdentifier, UserRoleGrant
from app.onboarding.models import (
    ApplicantEmailVerificationChallenge,
    OrganizationApplication,
)
from app.organizations.models import Organization


@dataclass(frozen=True, slots=True)
class DeterministicNameMapping:
    """Verifiable 1:1 personal name mapping for a user account lacking full_name."""

    user_id: UUID
    email: str | None
    resolved_full_name: str
    source: str


@dataclass(frozen=True, slots=True)
class AmbiguousRecordEntry:
    """Record flagged for manual administrative review rather than automatic mutation."""

    entity_type: str
    entity_id: str
    reason: str
    details: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ReconciliationReport:
    """Complete read-only reconciliation snapshot of existing database records."""

    total_users: int
    total_email_identifiers: int
    total_password_credentials: int
    total_verification_challenges: int
    total_organizations: int
    total_applications: int
    total_owners: int
    total_role_grants: int
    total_invitations: int
    deterministic_name_mappings: tuple[DeterministicNameMapping, ...]
    linked_applications: tuple[dict[str, str], ...]
    ambiguous_records: tuple[AmbiguousRecordEntry, ...]


def generate_reconciliation_report(session: Session) -> ReconciliationReport:
    """Inspect existing identity, onboarding, and organization records read-only."""
    users = list(session.scalars(select(UserAccount)).all())
    identifiers = list(session.scalars(select(UserIdentifier)).all())
    credentials = list(session.scalars(select(UserPasswordCredential)).all())
    challenges = list(
        session.scalars(select(ApplicantEmailVerificationChallenge)).all()
    )
    organizations = list(session.scalars(select(Organization)).all())
    applications = list(session.scalars(select(OrganizationApplication)).all())
    owners = list(session.scalars(select(OrganizationOwner)).all())
    role_grants = list(session.scalars(select(UserRoleGrant)).all())
    invitations = list(session.scalars(select(OrganizationAdminInvitation)).all())

    email_by_user: dict[UUID, str] = {}
    for ident in identifiers:
        if ident.identifier_type == "email" and (
            ident.user_id not in email_by_user or ident.is_primary
        ):
            email_by_user[ident.user_id] = ident.normalized_value

    cred_user_ids = {c.user_id for c in credentials}
    active_invite_user_ids = {
        inv.intended_user_id
        for inv in invitations
        if inv.intended_user_id is not None and inv.status == "pending"
    }
    active_invite_emails = {
        inv.recipient_email for inv in invitations if inv.status == "pending"
    }
    org_by_id = {o.id: o for o in organizations}
    active_owners_by_org: dict[UUID, set[UUID]] = {}
    for o in owners:
        if o.status == "active" and o.removed_at is None:
            active_owners_by_org.setdefault(o.organization_id, set()).add(o.user_id)

    apps_by_user: dict[UUID, list[OrganizationApplication]] = {}
    for app in applications:
        apps_by_user.setdefault(app.applicant_user_id, []).append(app)

    challenges_by_email: dict[str, list[ApplicantEmailVerificationChallenge]] = {}
    for ch in challenges:
        challenges_by_email.setdefault(ch.email.strip().lower(), []).append(ch)

    deterministic_names: list[DeterministicNameMapping] = []
    ambiguous: list[AmbiguousRecordEntry] = []
    linked_apps: list[dict[str, str]] = []

    # 1. Inspect users for deterministic name backfill vs orphaned/partial state
    for user in users:
        user_email = email_by_user.get(user.id)
        if not user.full_name:
            candidate_names: set[str] = set()
            source = ""
            for app in apps_by_user.get(user.id, []):
                if (
                    app.primary_representative_name
                    and app.primary_representative_name.strip()
                ):
                    candidate_names.add(app.primary_representative_name.strip())
                    source = "organization_application.primary_representative_name"
            if not candidate_names and user_email:
                for ch in challenges_by_email.get(user_email, []):
                    if ch.full_name and ch.full_name.strip():
                        candidate_names.add(ch.full_name.strip())
                        source = "applicant_email_verifications.full_name"

            if len(candidate_names) == 1:
                deterministic_names.append(
                    DeterministicNameMapping(
                        user_id=user.id,
                        email=user_email,
                        resolved_full_name=next(iter(candidate_names)),
                        source=source,
                    )
                )
            elif len(candidate_names) > 1:
                ambiguous.append(
                    AmbiguousRecordEntry(
                        entity_type="user",
                        entity_id=str(user.id),
                        reason="multiple_conflicting_personal_names",
                        details={
                            "email": user_email,
                            "candidate_names": sorted(candidate_names),
                        },
                    )
                )

        if (
            user.id not in cred_user_ids
            and user.id not in active_invite_user_ids
            and (not user_email or user_email not in active_invite_emails)
        ):
            ambiguous.append(
                AmbiguousRecordEntry(
                    entity_type="user",
                    entity_id=str(user.id),
                    reason="partial_account_without_password_or_pending_invitation",
                    details={"email": user_email, "status": user.status},
                )
            )

    # 2. Inspect applications and organization linkages
    for app in applications:
        if app.organization_id is None:
            ambiguous.append(
                AmbiguousRecordEntry(
                    entity_type="organization_application",
                    entity_id=str(app.id),
                    reason="application_missing_organization_id",
                    details={
                        "applicant_user_id": str(app.applicant_user_id),
                        "legal_name": app.legal_name,
                        "status": app.status,
                    },
                )
            )
            continue

        org = org_by_id.get(app.organization_id)
        if org is None:
            ambiguous.append(
                AmbiguousRecordEntry(
                    entity_type="organization_application",
                    entity_id=str(app.id),
                    reason="application_references_missing_organization",
                    details={
                        "organization_id": str(app.organization_id),
                        "applicant_user_id": str(app.applicant_user_id),
                    },
                )
            )
            continue

        org_owners = active_owners_by_org.get(org.id, set())
        linked_apps.append(
            {
                "application_id": str(app.id),
                "organization_id": str(org.id),
                "applicant_user_id": str(app.applicant_user_id),
                "application_status": app.status,
                "organization_status": org.status,
                "applicant_is_owner": str(app.applicant_user_id in org_owners).lower(),
            }
        )
        if app.applicant_user_id not in org_owners:
            ambiguous.append(
                AmbiguousRecordEntry(
                    entity_type="organization_application",
                    entity_id=str(app.id),
                    reason="applicant_not_recorded_in_organization_owners",
                    details={
                        "organization_id": str(org.id),
                        "applicant_user_id": str(app.applicant_user_id),
                        "application_status": app.status,
                    },
                )
            )

    return ReconciliationReport(
        total_users=len(users),
        total_email_identifiers=sum(
            1 for i in identifiers if i.identifier_type == "email"
        ),
        total_password_credentials=len(credentials),
        total_verification_challenges=len(challenges),
        total_organizations=len(organizations),
        total_applications=len(applications),
        total_owners=len(owners),
        total_role_grants=len(role_grants),
        total_invitations=len(invitations),
        deterministic_name_mappings=tuple(deterministic_names),
        linked_applications=tuple(linked_apps),
        ambiguous_records=tuple(ambiguous),
    )


def apply_deterministic_name_backfill(session: Session) -> int:
    """Apply only deterministic 1:1 user full_name backfills where user.full_name is NULL.

    Never creates organizations, never grants NGO_OWNER roles, and never mutates
    ambiguous records.
    """
    report = generate_reconciliation_report(session)
    updated_count = 0
    for mapping in report.deterministic_name_mappings:
        user = session.get(UserAccount, mapping.user_id)
        if user is not None and not user.full_name:
            user.full_name = mapping.resolved_full_name
            updated_count += 1
    if updated_count > 0:
        session.flush()
    return updated_count
