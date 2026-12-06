"""Domain service orchestrating organization and branch lifecycle (WP6-A).

Coordinates repository persistence, slug generation, uniqueness checks,
operational summaries, and caller-owned transactions.
"""

import re
from collections.abc import Collection
from uuid import UUID

from sqlalchemy.orm import Session

from app.identity.contracts import AuthenticatedPrincipal
from app.organizations.authorization import OrganizationAccessPolicy
from app.organizations.enums import (
    BranchOperationalStatus,
)
from app.organizations.exceptions import (
    BranchNotFoundError,
    InvalidBranchOperationalStatusError,
    OrganizationNotFoundError,
)
from app.organizations.models import Organization, OrganizationBranch
from app.organizations.repository import BranchRepository, OrganizationRepository
from app.organizations.schemas import (
    BranchCapabilities,
    BranchCreate,
    BranchStatusBreakdown,
    BranchUpdate,
    OrganizationCapabilities,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationSummaryResponse,
    OrganizationUpdate,
)


def _slugify(text: str) -> str:
    """Generate a clean URL slug from text."""
    clean = re.sub(r"[^\w\s-]", "", text.lower())
    clean = re.sub(r"[-\s]+", "-", clean).strip("-")
    return clean or "organization"


class OrganizationService:
    """Organization domain service."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._org_repo = OrganizationRepository(session)
        self._branch_repo = BranchRepository(session)

    @property
    def org_repo(self) -> OrganizationRepository:
        return self._org_repo

    @property
    def branch_repo(self) -> BranchRepository:
        return self._branch_repo

    # ------------------------------------------------------------------
    # Organization Lifecycle
    # ------------------------------------------------------------------

    def create_organization(self, data: OrganizationCreate) -> Organization:
        """Create a new organization with slug resolution."""
        slug = data.slug or _slugify(data.name)

        # Handle duplicate slug collision by appending suffix if not explicitly provided
        if not data.slug and self._org_repo.get_by_slug(slug) is not None:
            counter = 1
            while self._org_repo.get_by_slug(f"{slug}-{counter}") is not None:
                counter += 1
            slug = f"{slug}-{counter}"

        org = self._org_repo.create_organization(
            name=data.name,
            slug=slug,
            category=data.category,
            display_name=data.display_name,
            description=data.description,
            mission_statement=data.mission_statement,
            registration_number=data.registration_number,
            tax_identifier=data.tax_identifier,
            registration_date=data.registration_date,
            contact_email=data.contact_email,
            contact_phone=data.contact_phone,
            website_url=data.website_url,
            address_line1=data.address_line1,
            address_line2=data.address_line2,
            city=data.city,
            state_province=data.state_province,
            postal_code=data.postal_code,
            country_code=data.country_code,
            operating_areas=data.operating_areas,
            jurisdiction=data.jurisdiction,
        )
        self._sync_org_lifecycle_state(org)
        return org

    def _sync_org_lifecycle_state(self, org: Organization) -> None:
        """Ensure WP6-D lifecycle state record is initialized and aligned with Organization status."""
        try:
            from datetime import UTC, datetime

            from app.lifecycle.contracts import EntityLifecycleRecord
            from app.lifecycle.sql_repository import (
                SqlAlchemyLifecycleRepository,
                map_org_status_to_lifecycle_state,
            )

            now = datetime.now(UTC)
            lc_repo = SqlAlchemyLifecycleRepository(self._session)
            existing = lc_repo.get_lifecycle_record(org.id, auto_init=False)
            target_state = map_org_status_to_lifecycle_state(org.status)
            lc_repo.save_lifecycle_record(
                EntityLifecycleRecord(
                    entity_id=org.id,
                    is_branch=False,
                    organization_id=org.id,
                    current_state=target_state,
                    last_meaningful_activity_at=(
                        existing.last_meaningful_activity_at
                        if existing
                        else (org.created_at or now)
                    ),
                    updated_at=now,
                    created_at=existing.created_at
                    if existing
                    else (org.created_at or now),
                ),
                sync_core=False,
            )
        except Exception:  # noqa: BLE001, S110
            pass

    def get_organization(self, organization_id: UUID) -> Organization:
        """Retrieve organization by UUID or raise OrganizationNotFoundError."""
        org = self._org_repo.get_by_id(organization_id)
        if org is None:
            raise OrganizationNotFoundError(
                f"Organization '{organization_id}' does not exist."
            )
        return org

    def get_organization_by_slug(self, slug: str) -> Organization:
        """Retrieve organization by slug or raise OrganizationNotFoundError."""
        org = self._org_repo.get_by_slug(slug)
        if org is None:
            raise OrganizationNotFoundError(f"Organization '{slug}' does not exist.")
        return org

    def update_organization(
        self,
        organization_id: UUID,
        updates: OrganizationUpdate,
    ) -> Organization:
        """Update permitted profile fields on an organization."""
        org = self.get_organization(organization_id)
        update_dict = updates.model_dump(exclude_unset=True)
        if not update_dict:
            return org
        return self._org_repo.update_organization(org, **update_dict)

    def list_organizations(
        self,
        *,
        skip: int = 0,
        limit: int = 50,
        status: str | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> tuple[list[Organization], int]:
        """List organizations with total count."""
        items = list(
            self._org_repo.list_organizations(
                skip=skip,
                limit=limit,
                status=status,
                category=category,
                search=search,
            )
        )
        total = self._org_repo.count_organizations(
            status=status,
            category=category,
            search=search,
        )
        return items, total

    def get_organization_summary(
        self,
        organization_id: UUID,
        allowed_branch_ids: Collection[UUID] | None = None,
    ) -> OrganizationSummaryResponse:
        """Compile an organizational summary including operational branch metrics and HQ context.

        If allowed_branch_ids is specified, branch metrics and HQ context are strictly scoped
        to those authorized branches, ensuring sibling operational metrics are not exposed.
        """
        org = self.get_organization(organization_id)
        status_counts = self._branch_repo.get_branch_status_summary(
            organization_id, branch_ids=allowed_branch_ids
        )
        hq = self._branch_repo.get_headquarters_branch(organization_id)

        if allowed_branch_ids is not None:
            has_hq = hq is not None and hq.id in allowed_branch_ids
            hq_city = hq.city if (hq and hq.id in allowed_branch_ids) else None
        else:
            has_hq = hq is not None or bool(org.city and org.address_line1)
            hq_city = hq.city if hq else org.city

        active = status_counts.get(BranchOperationalStatus.ACTIVE.value, 0)
        standby = status_counts.get(BranchOperationalStatus.STANDBY.value, 0)
        temporarily_closed = status_counts.get(
            BranchOperationalStatus.TEMPORARILY_CLOSED.value, 0
        )
        inactive = status_counts.get(BranchOperationalStatus.INACTIVE.value, 0)
        total = active + standby + temporarily_closed + inactive

        return OrganizationSummaryResponse(
            organization=OrganizationResponse.model_validate(org),
            branch_counts=BranchStatusBreakdown(
                active=active,
                standby=standby,
                temporarily_closed=temporarily_closed,
                inactive=inactive,
                total=total,
            ),
            has_headquarters=has_hq,
            headquarters_city=hq_city,
        )

    def get_user_primary_organization(
        self,
        principal: AuthenticatedPrincipal,
    ) -> Organization | None:
        """Resolve the primary organization for an authenticated principal based on grants.

        Prefers active/operational organizations over pending-review organizations.
        """
        from app.organizations.enums import OrganizationStatus, VerificationStatus

        # 1. Check if user holds an organization admin grant
        org_ids = OrganizationAccessPolicy.get_authorized_organization_ids(principal)
        fallback_org: Organization | None = None
        for oid in sorted(org_ids):
            candidate = self._org_repo.get_by_id(oid)
            if candidate is None:
                continue
            if (
                candidate.status != OrganizationStatus.PENDING.value
                and candidate.verification_status != VerificationStatus.REJECTED.value
            ):
                return candidate
            if fallback_org is None:
                fallback_org = candidate

        # 2. Check if user holds a branch admin grant and find its parent organization
        branch_ids = OrganizationAccessPolicy.get_authorized_branch_ids(principal)
        for bid in sorted(branch_ids):
            branch = self._branch_repo.get_by_id(bid)
            if branch:
                candidate = self._org_repo.get_by_id(branch.organization_id)
                if candidate is None:
                    continue
                if (
                    candidate.status != OrganizationStatus.PENDING.value
                    and candidate.verification_status
                    != VerificationStatus.REJECTED.value
                ):
                    return candidate
                if fallback_org is None:
                    fallback_org = candidate

        # 3. Check if user holds a non-admin operational org/branch role (e.g. operations/finance manager)
        from app.identity.enums import RoleCode, ScopeType

        for grant in principal.grants:
            if grant.role_code in (
                RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
                RoleCode.FINANCE_MANAGER,
                RoleCode.NEEDS_OFFICER,
                RoleCode.FIELD_COORDINATOR,
            ):
                if (
                    grant.scope.scope_type == ScopeType.ORGANIZATION
                    and grant.scope.scope_id is not None
                ):
                    candidate = self._org_repo.get_by_id(grant.scope.scope_id)
                    if (
                        candidate is not None
                        and candidate.status != OrganizationStatus.PENDING.value
                        and candidate.verification_status
                        != VerificationStatus.REJECTED.value
                    ):
                        return candidate
                elif (
                    grant.scope.scope_type == ScopeType.BRANCH
                    and grant.scope.scope_id is not None
                ):
                    branch = self._branch_repo.get_by_id(grant.scope.scope_id)
                    if branch:
                        candidate = self._org_repo.get_by_id(branch.organization_id)
                        if (
                            candidate is not None
                            and candidate.status != OrganizationStatus.PENDING.value
                            and candidate.verification_status
                            != VerificationStatus.REJECTED.value
                        ):
                            return candidate

        return fallback_org

    def list_eligible_organizations_for_joining(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[dict[str, str | None]], int]:
        """List verified, active NGOs eligible for Path A membership applications.

        Refinement #4: Exposes only minimum necessary identifying fields (id, name,
        display_name, category, city, district, state_province). Excludes pending,
        unverified, rejected, suspended, inactive, or closed organizations and never
        exposes internal branch records or private contact/tax data.
        """
        from sqlalchemy import func, or_, select
        from sqlalchemy import inspect as sa_inspect

        from app.organizations.enums import OrganizationStatus, VerificationStatus

        stmt = select(Organization).where(
            Organization.status == OrganizationStatus.ACTIVE.value,
            Organization.verification_status == VerificationStatus.VERIFIED.value,
        )

        bind = self._session.get_bind()
        inspector = sa_inspect(bind) if bind is not None else None
        if inspector is None or inspector.has_table("lifecycle_entity_states"):
            from app.lifecycle.models import LifecycleEntityState

            non_active_org_ids = select(LifecycleEntityState.organization_id).where(
                LifecycleEntityState.branch_id.is_(None),
                LifecycleEntityState.current_state.in_(
                    [
                        "pending_activation",
                        "suspended",
                        "inactive",
                        "closure_pending",
                        "closed",
                    ]
                ),
            )
            stmt = stmt.where(Organization.id.not_in(non_active_org_ids))

        if category and category.strip():
            stmt = stmt.where(Organization.category == category.strip().lower())

        if search and search.strip():
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(Organization.name).like(term),
                    func.lower(func.coalesce(Organization.display_name, "")).like(term),
                    func.lower(func.coalesce(Organization.city, "")).like(term),
                    func.lower(func.coalesce(Organization.state_province, "")).like(
                        term
                    ),
                    func.lower(func.coalesce(Organization.jurisdiction, "")).like(term),
                )
            )

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = int(self._session.scalar(count_stmt) or 0)

        rows = list(
            self._session.scalars(
                stmt.order_by(Organization.name.asc()).offset(skip).limit(limit)
            ).all()
        )

        results: list[dict[str, str | None]] = []
        for org in rows:
            district = org.city
            if org.jurisdiction and "/" in org.jurisdiction:
                parts = [p.strip() for p in org.jurisdiction.split("/") if p.strip()]
                if len(parts) >= 2:
                    district = parts[-1]
            results.append(
                {
                    "id": str(org.id),
                    "name": org.name,
                    "display_name": org.display_name or org.name,
                    "category": org.category,
                    "city": org.city,
                    "district": district,
                    "state_province": org.state_province,
                }
            )

        return results, total

    def compute_organization_capabilities(
        self,
        organization_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> OrganizationCapabilities:
        """Derive server-computed organization capabilities for principal."""
        user_branch_ids = OrganizationAccessPolicy.get_authorized_branch_ids(principal)
        branch_parent_map: dict[UUID, UUID] = {}
        for b_id in user_branch_ids:
            b = self._branch_repo.get_by_id(b_id)
            if b:
                branch_parent_map[b_id] = b.organization_id

        can_view, _ = OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
            principal, organization_id, branch_parent_map
        )
        can_create = OrganizationAccessPolicy.can_manage_branches(
            principal, organization_id
        )
        can_update = OrganizationAccessPolicy.can_update_organization(
            principal, organization_id
        )
        is_admin = OrganizationAccessPolicy.is_platform_admin(principal)
        is_hq = (
            organization_id
            in OrganizationAccessPolicy.get_authorized_organization_ids(principal)
        )
        can_view_full = (is_admin or is_hq) and not principal.is_restricted

        return OrganizationCapabilities(
            can_view_branches=can_view,
            can_create_branches=can_create,
            can_update_profile=can_update,
            can_view_full_summary=can_view_full,
        )

    def compute_branch_capabilities(
        self,
        branch: OrganizationBranch,
        principal: AuthenticatedPrincipal,
    ) -> BranchCapabilities:
        """Derive server-computed branch capabilities and allowed status transitions."""
        can_update = OrganizationAccessPolicy.can_update_branch(principal, branch)
        can_structural = OrganizationAccessPolicy.can_manage_branch_structural_fields(
            principal, branch.organization_id
        )

        all_statuses = [
            BranchOperationalStatus.ACTIVE,
            BranchOperationalStatus.STANDBY,
            BranchOperationalStatus.TEMPORARILY_CLOSED,
            BranchOperationalStatus.INACTIVE,
        ]
        curr_status = branch.operational_status
        allowed_transitions = [
            s.value
            for s in all_statuses
            if s.value != curr_status
            and OrganizationAccessPolicy.can_change_branch_status(principal, branch, s)
        ]

        return BranchCapabilities(
            can_update=can_update,
            can_manage_structural_fields=can_structural,
            allowed_status_transitions=allowed_transitions,
        )

    def sanitize_organization_for_principal(
        self,
        org: Organization,
        principal: AuthenticatedPrincipal,
    ) -> OrganizationResponse:
        """Produce a role-aware OrganizationResponse model with server-computed capabilities."""
        caps = self.compute_organization_capabilities(org.id, principal)

        if OrganizationAccessPolicy.can_access_legal_profile(principal, org.id):
            resp = OrganizationResponse.model_validate(org)
            resp.capabilities = caps
            return resp

        data = OrganizationResponse.model_validate(org).model_dump()
        data["registration_number"] = None
        data["tax_identifier"] = None
        data["registration_date"] = None
        data["verified_at"] = None
        data["capabilities"] = caps
        return OrganizationResponse.model_validate(data)

    # ------------------------------------------------------------------
    # Branch Lifecycle
    # ------------------------------------------------------------------

    def create_branch(
        self,
        organization_id: UUID,
        data: BranchCreate,
    ) -> OrganizationBranch:
        """Create a new branch for an existing organization."""
        # Verify parent organization exists
        self.get_organization(organization_id)

        branch = self._branch_repo.create_branch(
            organization_id=organization_id,
            name=data.name,
            branch_code=data.branch_code,
            is_headquarters=data.is_headquarters,
            operational_status=data.operational_status,
            contact_email=data.contact_email,
            contact_phone=data.contact_phone,
            address_line1=data.address_line1,
            address_line2=data.address_line2,
            city=data.city,
            state_province=data.state_province,
            postal_code=data.postal_code,
            country_code=data.country_code,
            latitude=data.latitude,
            longitude=data.longitude,
            coverage_area=data.coverage_area,
        )
        self._sync_branch_lifecycle_state(branch)
        return branch

    def _sync_branch_lifecycle_state(self, branch: OrganizationBranch) -> None:
        """Ensure WP6-D lifecycle state record is initialized and aligned with Branch operational_status."""
        try:
            from datetime import UTC, datetime

            from app.lifecycle.contracts import EntityLifecycleRecord
            from app.lifecycle.sql_repository import (
                SqlAlchemyLifecycleRepository,
                map_branch_operational_status_to_lifecycle_state,
            )

            now = datetime.now(UTC)
            lc_repo = SqlAlchemyLifecycleRepository(self._session)
            existing = lc_repo.get_lifecycle_record(branch.id, auto_init=False)
            target_state = map_branch_operational_status_to_lifecycle_state(
                branch.operational_status
            )
            lc_repo.save_lifecycle_record(
                EntityLifecycleRecord(
                    entity_id=branch.id,
                    is_branch=True,
                    organization_id=branch.organization_id,
                    current_state=target_state,
                    last_meaningful_activity_at=(
                        existing.last_meaningful_activity_at
                        if existing
                        else (branch.created_at or now)
                    ),
                    updated_at=now,
                    created_at=(
                        existing.created_at if existing else (branch.created_at or now)
                    ),
                ),
                sync_core=False,
            )
        except Exception:  # noqa: BLE001, S110
            pass

    def get_branch(self, branch_id: UUID) -> OrganizationBranch:
        """Retrieve branch by UUID or raise BranchNotFoundError."""
        branch = self._branch_repo.get_by_id(branch_id)
        if branch is None:
            raise BranchNotFoundError(f"Branch '{branch_id}' does not exist.")
        return branch

    def list_organization_branches(
        self,
        organization_id: UUID,
        *,
        skip: int = 0,
        limit: int = 50,
        operational_status: str | None = None,
        search: str | None = None,
        branch_ids: Collection[UUID] | None = None,
    ) -> tuple[list[OrganizationBranch], int]:
        """List branches for an organization with total count, optionally scoped to allowed branch_ids."""
        # Verify parent organization exists
        self.get_organization(organization_id)

        items = list(
            self._branch_repo.list_branches_by_organization(
                organization_id,
                skip=skip,
                limit=limit,
                operational_status=operational_status,
                search=search,
                branch_ids=branch_ids,
            )
        )
        total = self._branch_repo.count_branches_by_organization(
            organization_id,
            operational_status=operational_status,
            search=search,
            branch_ids=branch_ids,
        )
        return items, total

    def update_branch(
        self,
        branch_id: UUID,
        updates: BranchUpdate,
    ) -> OrganizationBranch:
        """Update permitted fields on a branch."""
        branch = self.get_branch(branch_id)
        update_dict = updates.model_dump(exclude_unset=True)
        if not update_dict:
            return branch
        return self._branch_repo.update_branch(branch, **update_dict)

    def update_branch_status(
        self,
        branch_id: UUID,
        new_status: BranchOperationalStatus | str,
    ) -> OrganizationBranch:
        """Change operational status of a branch."""
        branch = self.get_branch(branch_id)
        try:
            from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository

            lc_repo = SqlAlchemyLifecycleRepository(self._session)
            existing_lc = lc_repo.get_lifecycle_record(branch.id, auto_init=False)
            if existing_lc is not None and existing_lc.current_state == "closed":
                raise InvalidBranchOperationalStatusError(
                    f"Branch '{branch_id}' is permanently closed and cannot change operational status."
                )
        except InvalidBranchOperationalStatusError:
            raise
        except Exception:  # noqa: BLE001, S110
            pass

        updated = self._branch_repo.update_branch_status(branch, new_status)
        self._sync_branch_lifecycle_state(updated)
        return updated
