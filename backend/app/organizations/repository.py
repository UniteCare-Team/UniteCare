"""SQLAlchemy repositories for Organization and Branch persistence (WP6-A).

Adheres to UniteCare transaction ownership rules:
Repositories NEVER call session.commit() or session.rollback().
Application services and API route handlers own transaction boundaries.
"""

import logging
from collections.abc import Collection, Sequence
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.exceptions import (
    DuplicateBranchCodeError,
    DuplicateOrganizationSlugError,
    HeadquartersAlreadyExistsError,
)
from app.organizations.models import Organization, OrganizationBranch

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class OrganizationRepository:
    """Synchronous repository managing Organization persistence."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_organization(
        self,
        *,
        name: str,
        slug: str,
        category: OrganizationCategory
        | str = OrganizationCategory.COMMUNITY_DEVELOPMENT,
        display_name: str | None = None,
        description: str | None = None,
        mission_statement: str | None = None,
        registration_number: str | None = None,
        tax_identifier: str | None = None,
        registration_date: date | None = None,
        status: OrganizationStatus | str = OrganizationStatus.ACTIVE,
        verification_status: VerificationStatus | str = VerificationStatus.UNVERIFIED,
        verified_at: datetime | None = None,
        contact_email: str | None = None,
        contact_phone: str | None = None,
        website_url: str | None = None,
        address_line1: str | None = None,
        address_line2: str | None = None,
        city: str | None = None,
        state_province: str | None = None,
        postal_code: str | None = None,
        country_code: str | None = None,
        operating_areas: str | None = None,
        jurisdiction: str | None = None,
    ) -> Organization:
        """Create and stage a new Organization."""
        existing_slug = self.get_by_slug(slug)
        if existing_slug is not None:
            raise DuplicateOrganizationSlugError(
                f"Organization with slug '{slug}' already exists."
            )

        # Advisory duplicate detection: record audit warning without hard rejection or logging PII
        if registration_number:
            existing_reg = self.get_by_registration_number(registration_number)
            if existing_reg is not None:
                logger.warning(
                    "Advisory duplicate registration number detected during organization creation; "
                    "recording notice for compliance review (existing_org_id=%s, new_org_slug=%s)",
                    existing_reg.id,
                    slug,
                )

        org = Organization(
            name=name.strip(),
            display_name=display_name.strip() if display_name else None,
            slug=slug.strip().lower(),
            category=str(category),
            description=description.strip() if description else None,
            mission_statement=mission_statement.strip() if mission_statement else None,
            registration_number=registration_number.strip()
            if registration_number
            else None,
            tax_identifier=tax_identifier.strip() if tax_identifier else None,
            registration_date=registration_date,
            status=str(status),
            verification_status=str(verification_status),
            verified_at=verified_at,
            contact_email=contact_email.strip() if contact_email else None,
            contact_phone=contact_phone.strip() if contact_phone else None,
            website_url=website_url.strip() if website_url else None,
            address_line1=address_line1.strip() if address_line1 else None,
            address_line2=address_line2.strip() if address_line2 else None,
            city=city.strip() if city else None,
            state_province=state_province.strip() if state_province else None,
            postal_code=postal_code.strip() if postal_code else None,
            country_code=country_code.strip().upper() if country_code else None,
            operating_areas=operating_areas.strip() if operating_areas else None,
            jurisdiction=jurisdiction.strip() if jurisdiction else None,
        )
        self._session.add(org)
        try:
            self._session.flush()
        except IntegrityError as exc:
            orig = str(exc.orig) if hasattr(exc, "orig") else str(exc)
            if "uq_organizations_slug" in orig or "ix_organizations_slug" in orig:
                raise DuplicateOrganizationSlugError(
                    f"Organization with slug '{slug}' already exists."
                ) from exc
            raise
        return org

    def get_by_id(self, organization_id: UUID) -> Organization | None:
        """Find an organization by its UUID."""
        return self._session.get(Organization, organization_id)

    def get_by_slug(self, slug: str) -> Organization | None:
        """Find an organization by its unique slug."""
        stmt = select(Organization).where(Organization.slug == slug.strip().lower())
        return self._session.scalars(stmt).first()

    def get_by_registration_number(
        self, registration_number: str
    ) -> Organization | None:
        """Find an organization by its legal registration number."""
        stmt = select(Organization).where(
            Organization.registration_number == registration_number.strip()
        )
        return self._session.scalars(stmt).first()

    def list_organizations(
        self,
        *,
        skip: int = 0,
        limit: int = 50,
        status: str | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> Sequence[Organization]:
        """List organizations with filtering and pagination."""
        stmt = select(Organization)
        if status:
            stmt = stmt.where(Organization.status == status)
        if category:
            stmt = stmt.where(Organization.category == category)
        if search:
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(Organization.name).like(term),
                    func.lower(Organization.display_name).like(term),
                    func.lower(Organization.slug).like(term),
                    func.lower(Organization.city).like(term),
                )
            )
        stmt = stmt.order_by(Organization.created_at.desc()).offset(skip).limit(limit)
        return self._session.scalars(stmt).all()

    def count_organizations(
        self,
        *,
        status: str | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> int:
        """Count total organizations matching criteria."""
        stmt = select(func.count(Organization.id))
        if status:
            stmt = stmt.where(Organization.status == status)
        if category:
            stmt = stmt.where(Organization.category == category)
        if search:
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(Organization.name).like(term),
                    func.lower(Organization.display_name).like(term),
                    func.lower(Organization.slug).like(term),
                    func.lower(Organization.city).like(term),
                )
            )
        return self._session.scalar(stmt) or 0

    def update_organization(
        self,
        organization: Organization,
        **updates: Any,
    ) -> Organization:
        """Update permitted fields on an Organization."""
        for field, value in updates.items():
            if hasattr(organization, field):
                setattr(organization, field, value)
        organization.updated_at = _utcnow()
        self._session.flush()
        return organization


class BranchRepository:
    """Synchronous repository managing OrganizationBranch persistence."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_branch(
        self,
        *,
        organization_id: UUID,
        name: str,
        branch_code: str,
        is_headquarters: bool = False,
        operational_status: BranchOperationalStatus
        | str = BranchOperationalStatus.ACTIVE,
        contact_email: str | None = None,
        contact_phone: str | None = None,
        address_line1: str | None = None,
        address_line2: str | None = None,
        city: str | None = None,
        state_province: str | None = None,
        postal_code: str | None = None,
        country_code: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        coverage_area: str | None = None,
    ) -> OrganizationBranch:
        """Create and stage a new branch for an organization."""
        clean_code = branch_code.strip().upper()
        existing = self.get_by_code(organization_id, clean_code)
        if existing is not None:
            raise DuplicateBranchCodeError(
                f"Branch with code '{clean_code}' already exists in this organization."
            )

        if is_headquarters:
            hq = self.get_headquarters_branch(organization_id)
            if hq is not None:
                raise HeadquartersAlreadyExistsError(
                    f"Organization already has a designated headquarters branch ('{hq.branch_code}')."
                )

        branch = OrganizationBranch(
            organization_id=organization_id,
            name=name.strip(),
            branch_code=clean_code,
            is_headquarters=is_headquarters,
            operational_status=str(operational_status),
            contact_email=contact_email.strip() if contact_email else None,
            contact_phone=contact_phone.strip() if contact_phone else None,
            address_line1=address_line1.strip() if address_line1 else None,
            address_line2=address_line2.strip() if address_line2 else None,
            city=city.strip() if city else None,
            state_province=state_province.strip() if state_province else None,
            postal_code=postal_code.strip() if postal_code else None,
            country_code=country_code.strip().upper() if country_code else None,
            latitude=latitude,
            longitude=longitude,
            coverage_area=coverage_area.strip() if coverage_area else None,
        )
        self._session.add(branch)
        try:
            self._session.flush()
        except IntegrityError as exc:
            orig = str(exc.orig) if hasattr(exc, "orig") else str(exc)
            if "uq_org_branches_one_hq_per_org" in orig:
                raise HeadquartersAlreadyExistsError(
                    "Organization already has a designated headquarters branch."
                ) from exc
            if "uq_organization_branches_org_branch_code" in orig:
                raise DuplicateBranchCodeError(
                    f"Branch with code '{clean_code}' already exists in this organization."
                ) from exc
            raise
        return branch

    def get_by_id(self, branch_id: UUID) -> OrganizationBranch | None:
        """Find a branch by its UUID."""
        return self._session.get(OrganizationBranch, branch_id)

    def get_by_code(
        self, organization_id: UUID, branch_code: str
    ) -> OrganizationBranch | None:
        """Find a branch by code within a specific organization."""
        stmt = select(OrganizationBranch).where(
            OrganizationBranch.organization_id == organization_id,
            OrganizationBranch.branch_code == branch_code.strip().upper(),
        )
        return self._session.scalars(stmt).first()

    def get_headquarters_branch(
        self, organization_id: UUID
    ) -> OrganizationBranch | None:
        """Retrieve the designated headquarters branch for an organization, if any."""
        stmt = select(OrganizationBranch).where(
            OrganizationBranch.organization_id == organization_id,
            OrganizationBranch.is_headquarters.is_(True),
        )
        return self._session.scalars(stmt).first()

    def list_branches_by_organization(
        self,
        organization_id: UUID,
        *,
        skip: int = 0,
        limit: int = 50,
        operational_status: str | None = None,
        search: str | None = None,
        branch_ids: Collection[UUID] | None = None,
    ) -> Sequence[OrganizationBranch]:
        """List branches for an organization with optional filtering and pagination."""
        stmt = select(OrganizationBranch).where(
            OrganizationBranch.organization_id == organization_id
        )
        if branch_ids is not None:
            stmt = stmt.where(OrganizationBranch.id.in_(branch_ids))
        if operational_status:
            stmt = stmt.where(
                OrganizationBranch.operational_status == operational_status
            )
        if search:
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(OrganizationBranch.name).like(term),
                    func.lower(OrganizationBranch.branch_code).like(term),
                    func.lower(OrganizationBranch.city).like(term),
                )
            )
        stmt = (
            stmt.order_by(
                OrganizationBranch.is_headquarters.desc(),
                OrganizationBranch.name.asc(),
            )
            .offset(skip)
            .limit(limit)
        )
        return self._session.scalars(stmt).all()

    def count_branches_by_organization(
        self,
        organization_id: UUID,
        *,
        operational_status: str | None = None,
        search: str | None = None,
        branch_ids: Collection[UUID] | None = None,
    ) -> int:
        """Count branches for an organization matching criteria."""
        stmt = select(func.count(OrganizationBranch.id)).where(
            OrganizationBranch.organization_id == organization_id
        )
        if branch_ids is not None:
            stmt = stmt.where(OrganizationBranch.id.in_(branch_ids))
        if operational_status:
            stmt = stmt.where(
                OrganizationBranch.operational_status == operational_status
            )
        if search:
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(OrganizationBranch.name).like(term),
                    func.lower(OrganizationBranch.branch_code).like(term),
                    func.lower(OrganizationBranch.city).like(term),
                )
            )
        return self._session.scalar(stmt) or 0

    def get_branch_status_summary(
        self,
        organization_id: UUID,
        branch_ids: Collection[UUID] | None = None,
    ) -> dict[str, int]:
        """Get counts of branches grouped by operational status for an organization."""
        stmt = select(
            OrganizationBranch.operational_status,
            func.count(OrganizationBranch.id),
        ).where(OrganizationBranch.organization_id == organization_id)
        if branch_ids is not None:
            stmt = stmt.where(OrganizationBranch.id.in_(branch_ids))
        stmt = stmt.group_by(OrganizationBranch.operational_status)
        results = self._session.execute(stmt).all()
        summary = {
            BranchOperationalStatus.ACTIVE.value: 0,
            BranchOperationalStatus.STANDBY.value: 0,
            BranchOperationalStatus.TEMPORARILY_CLOSED.value: 0,
            BranchOperationalStatus.INACTIVE.value: 0,
        }
        total = 0
        for status_code, count in results:
            summary[status_code] = count
            total += count
        summary["total"] = total
        return summary

    def list_all_branches(
        self,
        *,
        skip: int = 0,
        limit: int = 50,
        operational_status: str | None = None,
        search: str | None = None,
    ) -> Sequence[OrganizationBranch]:
        """List branches across all organizations (Platform Admin capability)."""
        stmt = select(OrganizationBranch)
        if operational_status:
            stmt = stmt.where(
                OrganizationBranch.operational_status == operational_status
            )
        if search:
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(OrganizationBranch.name).like(term),
                    func.lower(OrganizationBranch.branch_code).like(term),
                    func.lower(OrganizationBranch.city).like(term),
                )
            )
        stmt = (
            stmt.order_by(OrganizationBranch.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return self._session.scalars(stmt).all()

    def count_all_branches(
        self,
        *,
        operational_status: str | None = None,
        search: str | None = None,
    ) -> int:
        """Count branches across all organizations."""
        stmt = select(func.count(OrganizationBranch.id))
        if operational_status:
            stmt = stmt.where(
                OrganizationBranch.operational_status == operational_status
            )
        if search:
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(OrganizationBranch.name).like(term),
                    func.lower(OrganizationBranch.branch_code).like(term),
                    func.lower(OrganizationBranch.city).like(term),
                )
            )
        return self._session.scalar(stmt) or 0

    def update_branch(
        self,
        branch: OrganizationBranch,
        **updates: Any,
    ) -> OrganizationBranch:
        """Update permitted fields on an OrganizationBranch."""
        if (
            "is_headquarters" in updates
            and updates["is_headquarters"]
            and not branch.is_headquarters
        ):
            hq = self.get_headquarters_branch(branch.organization_id)
            if hq is not None and hq.id != branch.id:
                raise HeadquartersAlreadyExistsError(
                    f"Organization already has a designated headquarters branch ('{hq.branch_code}')."
                )

        if updates.get("branch_code"):
            new_code = updates["branch_code"].strip().upper()
            if new_code != branch.branch_code:
                existing = self.get_by_code(branch.organization_id, new_code)
                if existing is not None and existing.id != branch.id:
                    raise DuplicateBranchCodeError(
                        f"Branch with code '{new_code}' already exists in this organization."
                    )
                updates["branch_code"] = new_code

        for field, value in updates.items():
            if hasattr(branch, field):
                setattr(branch, field, value)
        branch.updated_at = _utcnow()
        try:
            self._session.flush()
        except IntegrityError as exc:
            orig = str(exc.orig) if hasattr(exc, "orig") else str(exc)
            if "uq_org_branches_one_hq_per_org" in orig:
                raise HeadquartersAlreadyExistsError(
                    "Organization already has a designated headquarters branch."
                ) from exc
            if "uq_organization_branches_org_branch_code" in orig:
                raise DuplicateBranchCodeError(
                    "Branch with this code already exists in this organization."
                ) from exc
            raise
        return branch

    def update_branch_status(
        self,
        branch: OrganizationBranch,
        new_status: BranchOperationalStatus | str,
    ) -> OrganizationBranch:
        """Update operational status of a branch."""
        branch.operational_status = str(new_status)
        branch.updated_at = _utcnow()
        self._session.flush()
        return branch
