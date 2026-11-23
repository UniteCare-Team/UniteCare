"""Authoritative Organization Core integration adapter for NGO Onboarding (WP6-B).

Implements OrganizationCoreAdapter and OrganizationApplicationPort directly
over Krishnendu's WP6-A Organization models and repository.
"""

import re
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.onboarding.contracts import OrganizationCoreAdapter
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.organizations.repository import BranchRepository, OrganizationRepository


def _slugify(text: str) -> str:
    """Generate a clean URL slug from text."""
    clean = re.sub(r"[^\w\s-]", "", text.lower())
    clean = re.sub(r"[-\s]+", "-", clean).strip("-")
    return clean or "organization"


class AuthoritativeOrganizationCoreAdapter(OrganizationCoreAdapter):
    """Authoritative bridge connecting NGO Onboarding directly to WP6-A Organization Core."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = OrganizationRepository(session)
        self._branch_repo = BranchRepository(session)

    def create_draft_organization(
        self,
        *,
        legal_name: str,
        display_name: str,
        category: str,
        registration_number: str,
        official_email: str,
        official_phone: str,
        registration_date: date | None = None,
        address_line1: str | None = None,
        address_line2: str | None = None,
        city: str | None = None,
        state_province: str | None = None,
        postal_code: str | None = None,
        country_code: str = "IN",
        mission_statement: str | None = None,
        website_url: str | None = None,
        operating_areas: str | None = None,
        jurisdiction: str | None = None,
        applicant_user_id: UUID | None = None,
    ) -> UUID:
        """Create a draft/pending organization in Organization Core and link initial administrator."""
        base_slug = _slugify(display_name or legal_name)
        slug = base_slug
        counter = 1
        while self._repo.get_by_slug(slug) is not None:
            slug = f"{base_slug}-{counter}"
            counter += 1

        # Match category enum value if valid, fallback to OTHER
        cat_val = category.lower() if category else "other"
        valid_cats = {c.value for c in OrganizationCategory}
        if cat_val not in valid_cats:
            cat_val = OrganizationCategory.OTHER.value

        now = datetime.now(UTC)
        org = Organization(
            name=legal_name,
            display_name=display_name,
            slug=slug,
            category=cat_val,
            registration_number=registration_number,
            registration_date=registration_date,
            contact_email=official_email,
            contact_phone=official_phone,
            website_url=website_url,
            address_line1=address_line1,
            address_line2=address_line2,
            city=city,
            state_province=state_province,
            postal_code=postal_code,
            country_code=country_code,
            mission_statement=mission_statement,
            operating_areas=operating_areas,
            jurisdiction=jurisdiction,
            status=OrganizationStatus.PENDING.value,
            verification_status=VerificationStatus.PENDING.value,
        )
        self._session.add(org)
        self._session.flush()

        # Initialize WP6-D lifecycle record in pending_activation state
        from app.lifecycle.contracts import EntityLifecycleRecord
        from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository

        lc_repo = SqlAlchemyLifecycleRepository(self._session)
        lc_repo.save_lifecycle_record(
            EntityLifecycleRecord(
                entity_id=org.id,
                is_branch=False,
                organization_id=org.id,
                current_state="pending_activation",
                last_meaningful_activity_at=org.created_at or now,
                updated_at=now,
                created_at=org.created_at or now,
            ),
            sync_core=False,
        )

        # Link initial administrator to the pending organization (operational APIs remain
        # blocked until Platform Admin approves and activates the organization)
        if applicant_user_id is not None:
            from app.governance.models import OrganizationOwner, OwnerStatus
            from app.identity import IdentityService, RoleCode, ScopeType

            id_svc = IdentityService(self._session)
            applicant_user = id_svc.get_user(applicant_user_id)
            if applicant_user is not None:
                user_grants = id_svc.list_role_grants(applicant_user_id)
                has_owner_grant = any(
                    g.role_code == RoleCode.NGO_OWNER
                    and g.scope.scope_type == ScopeType.ORGANIZATION
                    and g.scope.scope_id == org.id
                    for g in user_grants
                )
                if not has_owner_grant:
                    id_svc.grant_role(
                        user_id=applicant_user_id,
                        role_code=RoleCode.NGO_OWNER,
                        scope_type=ScopeType.ORGANIZATION,
                        scope_id=org.id,
                        granted_by_user_id=applicant_user_id,
                    )

                existing_owner = (
                    self._session.query(OrganizationOwner)
                    .filter(
                        OrganizationOwner.organization_id == org.id,
                        OrganizationOwner.user_id == applicant_user_id,
                        OrganizationOwner.status == OwnerStatus.ACTIVE.value,
                    )
                    .first()
                )
                if not existing_owner:
                    owner = OrganizationOwner(
                        organization_id=org.id,
                        user_id=applicant_user_id,
                        is_primary_representative=True,
                        status=OwnerStatus.ACTIVE.value,
                        appointed_by_user_id=applicant_user_id,
                    )
                    self._session.add(owner)
                    self._session.flush()

        return org.id

    def activate_organization(
        self,
        organization_id: UUID,
        *,
        reviewer_user_id: UUID | None = None,
        applicant_user_id: UUID | None = None,
    ) -> None:
        """Activate organization upon administrative approval, provision HQ branch, and grant NGO owner role."""
        org = self._repo.get_by_id(organization_id)
        if org is None:
            raise ValueError(
                f"Canonical organization '{organization_id}' does not exist in Organization Core."
            )

        now = datetime.now(UTC)

        # Synchronize latest approved application details onto canonical Organization record
        from app.onboarding.models import OrganizationApplication

        app_record = (
            self._session.query(OrganizationApplication)
            .filter(OrganizationApplication.organization_id == organization_id)
            .order_by(OrganizationApplication.updated_at.desc())
            .first()
        )
        if app_record is not None:
            org.name = app_record.legal_name
            org.display_name = app_record.display_name or app_record.legal_name
            org.registration_number = app_record.registration_number
            org.registration_date = app_record.registration_date
            org.contact_email = app_record.official_email
            org.contact_phone = app_record.official_phone
            org.website_url = app_record.website_url
            org.address_line1 = app_record.address_line1
            org.address_line2 = app_record.address_line2
            org.city = app_record.city
            org.state_province = app_record.state
            org.postal_code = app_record.postal_code
            org.country_code = "IN"
            if app_record.mission_statement:
                org.mission_statement = app_record.mission_statement
            if app_record.areas_of_operation:
                org.operating_areas = ", ".join(app_record.areas_of_operation)
            if app_record.state and app_record.district:
                org.jurisdiction = f"{app_record.state} / {app_record.district}"

        org.status = OrganizationStatus.ACTIVE.value
        org.verification_status = VerificationStatus.VERIFIED.value
        org.verified_at = now
        org.updated_at = now
        self._session.flush()

        # Provision canonical Headquarters branch if not already present
        hq_branch = self._branch_repo.get_headquarters_branch(organization_id)
        if hq_branch is None:
            hq_code = "HQ"
            if self._branch_repo.get_by_code(organization_id, hq_code) is not None:
                hq_code = "HQ-MAIN"
            hq_branch = OrganizationBranch(
                organization_id=organization_id,
                name=f"{org.display_name or org.name} Headquarters",
                branch_code=hq_code,
                is_headquarters=True,
                operational_status=BranchOperationalStatus.ACTIVE.value,
                contact_email=org.contact_email,
                contact_phone=org.contact_phone,
                address_line1=org.address_line1,
                address_line2=org.address_line2,
                city=org.city,
                state_province=org.state_province,
                postal_code=org.postal_code,
                country_code=org.country_code or "IN",
            )
            self._session.add(hq_branch)
            self._session.flush()
        elif hq_branch.operational_status != BranchOperationalStatus.ACTIVE.value:
            hq_branch.operational_status = BranchOperationalStatus.ACTIVE.value
            self._session.flush()

        # Initialize / activate WP6-D lifecycle states for Organization and HQ branch
        from app.lifecycle.contracts import EntityLifecycleRecord
        from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository

        lc_repo = SqlAlchemyLifecycleRepository(self._session)
        lc_repo.save_lifecycle_record(
            EntityLifecycleRecord(
                entity_id=organization_id,
                is_branch=False,
                organization_id=organization_id,
                current_state="active",
                last_meaningful_activity_at=now,
                updated_at=now,
                created_at=org.created_at or now,
            ),
            sync_core=False,
        )
        lc_repo.save_lifecycle_record(
            EntityLifecycleRecord(
                entity_id=hq_branch.id,
                is_branch=True,
                organization_id=organization_id,
                current_state="active",
                last_meaningful_activity_at=now,
                updated_at=now,
                created_at=hq_branch.created_at or now,
            ),
            sync_core=False,
        )

        if applicant_user_id:
            from app.governance.models import OrganizationOwner, OwnerStatus
            from app.identity import IdentityService, RoleCode, ScopeType

            id_svc = IdentityService(self._session)
            applicant_user = id_svc.get_user(applicant_user_id)
            if applicant_user is not None:
                reviewer_exists = (
                    id_svc.get_user(reviewer_user_id) is not None
                    if reviewer_user_id is not None
                    else False
                )
                effective_granter = reviewer_user_id if reviewer_exists else None

                user_grants = id_svc.list_role_grants(applicant_user_id)
                has_owner_grant = any(
                    g.role_code == RoleCode.NGO_OWNER
                    and g.scope.scope_type == ScopeType.ORGANIZATION
                    and g.scope.scope_id == organization_id
                    for g in user_grants
                )
                if not has_owner_grant:
                    id_svc.grant_role(
                        user_id=applicant_user_id,
                        role_code=RoleCode.NGO_OWNER,
                        scope_type=ScopeType.ORGANIZATION,
                        scope_id=organization_id,
                        granted_by_user_id=effective_granter,
                    )

                existing_owner = (
                    self._session.query(OrganizationOwner)
                    .filter(
                        OrganizationOwner.organization_id == organization_id,
                        OrganizationOwner.user_id == applicant_user_id,
                        OrganizationOwner.status == OwnerStatus.ACTIVE.value,
                    )
                    .first()
                )
                if not existing_owner:
                    owner = OrganizationOwner(
                        organization_id=organization_id,
                        user_id=applicant_user_id,
                        is_primary_representative=True,
                        status=OwnerStatus.ACTIVE.value,
                        appointed_by_user_id=effective_granter,
                    )
                    self._session.add(owner)
                    self._session.flush()

    def get_organization(
        self,
        organization_id: UUID,
    ) -> dict[str, Any] | None:
        """Retrieve organization summary from Organization Core."""
        org = self._repo.get_by_id(organization_id)
        if not org:
            return None
        return {
            "id": str(org.id),
            "name": org.name,
            "display_name": org.display_name,
            "slug": org.slug,
            "category": org.category,
            "status": org.status,
            "verification_status": org.verification_status,
            "registration_number": org.registration_number,
            "contact_email": org.contact_email,
            "contact_phone": org.contact_phone,
        }

    def get_verification_status(self, organization_id: UUID) -> str:
        """Retrieve authoritative verification status."""
        org = self._repo.get_by_id(organization_id)
        if not org:
            return VerificationStatus.UNVERIFIED.value
        return org.verification_status

    def update_verification_state(
        self,
        organization_id: UUID,
        new_status: str,
        reason: str,
    ) -> None:
        """Update verification status with audit history."""
        org = self._repo.get_by_id(organization_id)
        if org:
            org.verification_status = new_status
            self._session.flush()

    def sync_draft_organization_fields(
        self,
        organization_id: UUID,
        updates: dict[str, Any],
    ) -> None:
        """Sync safe draft application edits onto a linked pending Organization.

        Never mutates lifecycle status, verification_status, or verified_at.
        """
        org = self._repo.get_by_id(organization_id)
        if org is None or org.status != OrganizationStatus.PENDING.value:
            return

        field_map = {
            "legal_name": "name",
            "display_name": "display_name",
            "registration_number": "registration_number",
            "registration_date": "registration_date",
            "official_email": "contact_email",
            "official_phone": "contact_phone",
            "website_url": "website_url",
            "address_line1": "address_line1",
            "address_line2": "address_line2",
            "city": "city",
            "state": "state_province",
            "postal_code": "postal_code",
            "mission_statement": "mission_statement",
        }
        changed = False
        for app_key, org_attr in field_map.items():
            if app_key in updates and updates[app_key] is not None:
                val = updates[app_key]
                if isinstance(val, str):
                    val = val.strip()
                    if app_key == "official_email":
                        val = val.lower()
                setattr(org, org_attr, val)
                changed = True

        if "areas_of_operation" in updates and isinstance(
            updates["areas_of_operation"], list
        ):
            org.operating_areas = (
                ", ".join(str(a).strip() for a in updates["areas_of_operation"] if a)
                or None
            )
            changed = True

        if "state" in updates or "district" in updates:
            state_val = (updates.get("state") or org.state_province or "").strip()
            district_val = (updates.get("district") or "").strip()
            if state_val and district_val:
                org.jurisdiction = f"{state_val} / {district_val}"
                changed = True

        if changed:
            org.updated_at = datetime.now(UTC)
            self._session.flush()

    def mark_organization_rejected(
        self,
        organization_id: UUID,
    ) -> None:
        """Mark a pending organization's verification status as rejected."""
        org = self._repo.get_by_id(organization_id)
        if org is not None and org.status == OrganizationStatus.PENDING.value:
            org.verification_status = VerificationStatus.REJECTED.value
            org.updated_at = datetime.now(UTC)
            self._session.flush()

    def has_active_organization_with_registration_number(
        self,
        registration_number: str,
    ) -> bool:
        """Return True if an already verified/active NGO holds this registration number."""
        normalized = registration_number.strip().lower()
        if not normalized:
            return False
        from sqlalchemy import func, select

        match = self._session.execute(
            select(Organization.id)
            .where(func.lower(Organization.registration_number) == normalized)
            .where(Organization.status == OrganizationStatus.ACTIVE.value)
            .where(
                Organization.verification_status == VerificationStatus.VERIFIED.value
            )
            .limit(1)
        ).scalar_one_or_none()
        return match is not None
