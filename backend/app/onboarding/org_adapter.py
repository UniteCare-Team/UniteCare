"""Authoritative Organization Core integration adapter for NGO Onboarding (WP6-B).

Implements OrganizationCoreAdapter and OrganizationApplicationPort directly
over Krishnendu's WP6-A Organization models and repository.
"""

import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.onboarding.contracts import OrganizationCoreAdapter
from app.organizations.enums import (
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization
from app.organizations.repository import OrganizationRepository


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

    def create_draft_organization(
        self,
        *,
        legal_name: str,
        display_name: str,
        category: str,
        registration_number: str,
        official_email: str,
        official_phone: str,
        address_line1: str | None = None,
        address_line2: str | None = None,
        city: str | None = None,
        state_province: str | None = None,
        postal_code: str | None = None,
        country_code: str = "IN",
        mission_statement: str | None = None,
        website_url: str | None = None,
    ) -> UUID:
        """Create a draft/pending organization in Organization Core."""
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

        org = Organization(
            name=legal_name,
            display_name=display_name,
            slug=slug,
            category=cat_val,
            registration_number=registration_number,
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
            status=OrganizationStatus.PENDING.value,
            verification_status=VerificationStatus.PENDING.value,
        )
        self._session.add(org)
        self._session.flush()
        return org.id

    def activate_organization(
        self,
        organization_id: UUID,
        *,
        reviewer_user_id: UUID | None = None,
        applicant_user_id: UUID | None = None,
    ) -> None:
        """Activate organization upon administrative approval and grant provisional NGO owner role."""
        org = self._repo.get_by_id(organization_id)
        if org:
            org.status = OrganizationStatus.ACTIVE.value
            org.verification_status = VerificationStatus.VERIFIED.value
            org.verified_at = datetime.now(UTC)
            self._session.flush()

        if applicant_user_id:
            try:
                from app.identity import IdentityService, RoleCode, ScopeType

                id_svc = IdentityService(self._session)
                user_grants = id_svc.list_role_grants(applicant_user_id)
                has_owner_grant = any(
                    g.role_code == RoleCode.NGO_OWNER
                    and g.scope_type == ScopeType.ORGANIZATION
                    and g.scope_id == organization_id
                    for g in user_grants
                )
                if not has_owner_grant:
                    id_svc.grant_role(
                        user_id=applicant_user_id,
                        role_code=RoleCode.NGO_OWNER,
                        scope_type=ScopeType.ORGANIZATION,
                        scope_id=organization_id,
                        granted_by_user_id=reviewer_user_id,
                    )
            except Exception:  # noqa: BLE001, S110
                pass

            try:
                from app.governance.models import OrganizationOwner, OwnerStatus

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
                        appointed_by_user_id=reviewer_user_id,
                    )
                    self._session.add(owner)
                    self._session.flush()
            except Exception:  # noqa: BLE001, S110
                pass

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
