"""FastAPI API routes for Organization lifecycle and management (WP6-A)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.onboarding.dashboard_service import (
    DashboardAuthorizationError,
    DashboardNotFoundError,
    NgoDashboardService,
)
from app.onboarding.dependencies import get_dashboard_service
from app.onboarding.schemas import (
    EligibleOrganizationItem,
    EligibleOrganizationListResponse,
    NgoDashboardResponse,
)
from app.organizations.authorization import (
    OrganizationAccessPolicy,
    enforce_branch_create,
    enforce_organization_read,
    enforce_organization_update,
)
from app.organizations.dependencies import get_organization_service
from app.organizations.enums import (
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.exceptions import (
    DuplicateBranchCodeError,
    DuplicateOrganizationRegistrationError,
    DuplicateOrganizationSlugError,
    HeadquartersAlreadyExistsError,
    OrganizationAccessDeniedError,
    OrganizationNotFoundError,
    RestrictedAccountMutationError,
)
from app.organizations.schemas import (
    BranchCreate,
    BranchListResponse,
    BranchResponse,
    OrganizationCapabilities,
    OrganizationCreate,
    OrganizationListResponse,
    OrganizationResponse,
    OrganizationSummaryResponse,
    OrganizationUpdate,
)
from app.organizations.service import OrganizationService
from app.sessions.dependencies import get_current_principal

router = APIRouter()


@router.get(
    "/eligible",
    response_model=EligibleOrganizationListResponse,
    summary="List Verified Active NGOs Eligible for Membership Applications (Public)",
    description="Public read-only listing of verified, active NGOs exposing only minimal identifying fields for the 'Apply to Join an Existing NGO' searchable dropdown.",
)
def list_eligible_organizations(
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    search: Annotated[str | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> EligibleOrganizationListResponse:
    """Return minimal identifying fields for verified, active NGOs."""
    items, total = service.list_eligible_organizations_for_joining(
        search=search,
        category=category,
        skip=skip,
        limit=limit,
    )
    return EligibleOrganizationListResponse(
        items=[EligibleOrganizationItem(**item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/me",
    response_model=OrganizationResponse,
    summary="Get authenticated administrator's organization",
    description="Retrieve the organization profile associated with the currently authenticated administrator.",
)
def get_my_organization(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> OrganizationResponse:
    """Retrieve caller's primary organization with role-aware data sanitization."""
    if not (
        OrganizationAccessPolicy.is_platform_admin(principal)
        or OrganizationAccessPolicy.get_authorized_organization_ids(principal)
        or OrganizationAccessPolicy.get_authorized_branch_ids(principal)
        or OrganizationAccessPolicy.get_needs_officer_organization_ids(principal)
        or OrganizationAccessPolicy.get_needs_officer_branch_ids(principal)
        or OrganizationAccessPolicy.get_operational_staff_organization_ids(principal)
        or OrganizationAccessPolicy.get_operational_staff_branch_ids(principal)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative role required to access organization management.",
        )

    org = service.get_user_primary_organization(principal)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No organization associated with current user account.",
        )
    if not OrganizationAccessPolicy.is_platform_admin(principal) and (
        org.status == OrganizationStatus.PENDING.value
        or org.verification_status == VerificationStatus.REJECTED.value
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization is pending Platform Admin approval and operational access is not yet active.",
        )
    return service.sanitize_organization_for_principal(org, principal)


@router.get(
    "",
    response_model=OrganizationListResponse,
    summary="List organizations",
    description="List organizations with pagination and filtering. Platform Admins see all organizations; other administrators see their assigned organization(s).",
)
def list_organizations(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    status_filter: Annotated[OrganizationStatus | None, Query(alias="status")] = None,
    category: Annotated[OrganizationCategory | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
) -> OrganizationListResponse:
    """List organizations permitted for the current principal with role-aware sanitization."""
    is_admin = OrganizationAccessPolicy.is_platform_admin(principal)

    if not is_admin:
        org_ids = OrganizationAccessPolicy.get_authorized_organization_ids(principal)
        branch_ids = OrganizationAccessPolicy.get_authorized_branch_ids(principal)
        for b_id in branch_ids:
            branch = service.branch_repo.get_by_id(b_id)
            if branch:
                org_ids.add(branch.organization_id)

        if not org_ids:
            return OrganizationListResponse(items=[], total=0, skip=skip, limit=limit)

        # Retrieve authorized organizations (excluding unapproved pending/rejected organizations for non-platform-admin)
        orgs = []
        for o_id in sorted(org_ids):
            o = service.org_repo.get_by_id(o_id)
            if o:
                if (
                    o.status == OrganizationStatus.PENDING.value
                    or o.verification_status == VerificationStatus.REJECTED.value
                ):
                    continue
                if status_filter and o.status != status_filter.value:
                    continue
                if category and o.category != category.value:
                    continue
                if search and search.lower() not in o.name.lower():
                    continue
                orgs.append(service.sanitize_organization_for_principal(o, principal))
        return OrganizationListResponse(
            items=orgs[skip : skip + limit],
            total=len(orgs),
            skip=skip,
            limit=limit,
        )

    items, total = service.list_organizations(
        skip=skip,
        limit=limit,
        status=status_filter.value if status_filter else None,
        category=category.value if category else None,
        search=search,
    )
    return OrganizationListResponse(
        items=[
            service.sanitize_organization_for_principal(o, principal) for o in items
        ],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post(
    "",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create organization",
    description="Create a new organization record. Restricted to Platform Administrators.",
)
def create_organization(
    data: OrganizationCreate,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    db: Annotated[Session, Depends(get_db)],
) -> OrganizationResponse:
    """Create a new organization record."""
    if not OrganizationAccessPolicy.is_platform_admin(principal):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Administrator privileges required to create organizations directly.",
        )
    if principal.is_restricted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is under restricted standing.",
        )

    try:
        org = service.create_organization(data)
        db.commit()
        return OrganizationResponse.model_validate(org)
    except DuplicateOrganizationSlugError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except DuplicateOrganizationRegistrationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.get(
    "/{organization_id}",
    response_model=OrganizationResponse,
    summary="Get organization profile",
    description="Retrieve detailed profile information for a specific organization.",
)
def get_organization_profile(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> OrganizationResponse:
    """Retrieve organization profile with tenant isolation check."""
    try:
        branch_parent_orgs: set[UUID] = set()
        for b_id in OrganizationAccessPolicy.get_authorized_branch_ids(principal):
            branch = service.branch_repo.get_by_id(b_id)
            if branch:
                branch_parent_orgs.add(branch.organization_id)

        enforce_organization_read(principal, organization_id, branch_parent_orgs)
        org = service.get_organization(organization_id)
        if not OrganizationAccessPolicy.is_platform_admin(principal) and (
            org.status == OrganizationStatus.PENDING.value
            or org.verification_status == VerificationStatus.REJECTED.value
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization is pending Platform Admin approval and operational access is not yet active.",
            )
        return service.sanitize_organization_for_principal(org, principal)
    except OrganizationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except OrganizationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.patch(
    "/{organization_id}",
    response_model=OrganizationResponse,
    summary="Update organization profile",
    description="Update permitted organization profile fields. Protected verification and status fields cannot be modified.",
)
def update_organization_profile(
    organization_id: UUID,
    updates: OrganizationUpdate,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    db: Annotated[Session, Depends(get_db)],
) -> OrganizationResponse:
    """Update permitted organization fields with tenant authorization enforcement."""
    try:
        enforce_organization_update(principal, organization_id)
        existing_org = service.get_organization(organization_id)
        if not OrganizationAccessPolicy.is_platform_admin(principal) and (
            existing_org.status == OrganizationStatus.PENDING.value
            or existing_org.verification_status == VerificationStatus.REJECTED.value
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization is pending Platform Admin approval and operational access is not yet active.",
            )
        org = service.update_organization(organization_id, updates)
        db.commit()
        return service.sanitize_organization_for_principal(org, principal)
    except RestrictedAccountMutationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except OrganizationAccessDeniedError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except OrganizationNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.get(
    "/{organization_id}/dashboard",
    response_model=NgoDashboardResponse,
    summary="Get organization-scoped individual NGO dashboard",
    description="Retrieve the strictly tenant-isolated dashboard for a specific NGO (pending application status dashboard or verified operational & achievement dashboard).",
)
def get_organization_dashboard(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    dashboard_service: Annotated[NgoDashboardService, Depends(get_dashboard_service)],
) -> NgoDashboardResponse:
    """Retrieve strictly organization-scoped dashboard enforcing cross-NGO isolation."""
    try:
        return dashboard_service.get_dashboard(
            principal,
            organization_id=organization_id,
        )
    except DashboardAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except DashboardNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.get(
    "/{organization_id}/summary",
    response_model=OrganizationSummaryResponse,
    summary="Get organization summary",
    description="Retrieve an organizational summary with operational branch metrics and HQ status.",
)
def get_organization_summary(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> OrganizationSummaryResponse:
    """Retrieve operational metrics summary for an organization with role-scoped metrics."""
    try:
        user_branch_ids = OrganizationAccessPolicy.get_authorized_branch_ids(principal)
        branch_parent_map: dict[UUID, UUID] = {}
        for b_id in user_branch_ids:
            b = service.branch_repo.get_by_id(b_id)
            if b:
                branch_parent_map[b_id] = b.organization_id

        is_auth, allowed_branch_ids = (
            OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
                principal, organization_id, branch_parent_map
            )
        )
        if not is_auth:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User does not have permission to view summary for this organization.",
            )

        target_org = service.get_organization(organization_id)
        if not OrganizationAccessPolicy.is_platform_admin(principal) and (
            target_org.status == OrganizationStatus.PENDING.value
            or target_org.verification_status == VerificationStatus.REJECTED.value
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization is pending Platform Admin approval and operational access is not yet active.",
            )

        summary = service.get_organization_summary(
            organization_id, allowed_branch_ids=allowed_branch_ids
        )
        sanitized_org = service.sanitize_organization_for_principal(
            service.get_organization(organization_id), principal
        )
        return OrganizationSummaryResponse(
            organization=sanitized_org,
            branch_counts=summary.branch_counts,
            has_headquarters=summary.has_headquarters,
            headquarters_city=summary.headquarters_city,
        )
    except HTTPException:
        raise
    except OrganizationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.get(
    "/{organization_id}/branches",
    response_model=BranchListResponse,
    summary="List organization branches",
    description="Retrieve branches belonging to a specific organization.",
)
def list_organization_branches(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    operational_status: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
) -> BranchListResponse:
    """List branches for an organization enforcing tenant and branch isolation."""
    try:
        user_branch_ids = OrganizationAccessPolicy.get_authorized_branch_ids(principal)
        branch_parent_map: dict[UUID, UUID] = {}
        for b_id in user_branch_ids:
            b = service.branch_repo.get_by_id(b_id)
            if b:
                branch_parent_map[b_id] = b.organization_id

        is_auth, allowed_branch_ids = (
            OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
                principal, organization_id, branch_parent_map
            )
        )
        if not is_auth:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User does not have permission to view branches for this organization.",
            )

        target_org = service.get_organization(organization_id)
        if not OrganizationAccessPolicy.is_platform_admin(principal) and (
            target_org.status == OrganizationStatus.PENDING.value
            or target_org.verification_status == VerificationStatus.REJECTED.value
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization is pending Platform Admin approval and operational access is not yet active.",
            )

        items, total = service.list_organization_branches(
            organization_id,
            skip=skip,
            limit=limit,
            operational_status=operational_status,
            search=search,
            branch_ids=allowed_branch_ids,
        )
        branch_items = []
        for b in items:
            br_resp = BranchResponse.model_validate(b)
            br_resp.capabilities = service.compute_branch_capabilities(b, principal)
            branch_items.append(br_resp)
        return BranchListResponse(
            items=branch_items,
            total=total,
            skip=skip,
            limit=limit,
        )
    except HTTPException:
        raise
    except OrganizationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.get(
    "/{organization_id}/capabilities",
    response_model=OrganizationCapabilities,
    summary="Get organization capabilities",
    description="Retrieve server-computed UI capabilities for an organization context.",
)
def get_organization_capabilities(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> OrganizationCapabilities:
    """Retrieve UI capabilities for the target organization."""
    return service.compute_organization_capabilities(organization_id, principal)


@router.post(
    "/{organization_id}/branches",
    response_model=BranchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create branch",
    description="Create a new operational branch for an organization.",
)
def create_branch(
    organization_id: UUID,
    data: BranchCreate,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    db: Annotated[Session, Depends(get_db)],
) -> BranchResponse:
    """Create a new branch for an organization."""
    try:
        enforce_branch_create(principal, organization_id)
        target_org = service.get_organization(organization_id)
        if not OrganizationAccessPolicy.is_platform_admin(principal) and (
            target_org.status == OrganizationStatus.PENDING.value
            or target_org.verification_status == VerificationStatus.REJECTED.value
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization is pending Platform Admin approval and operational access is not yet active.",
            )
        branch = service.create_branch(organization_id, data)
        db.commit()
        resp = BranchResponse.model_validate(branch)
        resp.capabilities = service.compute_branch_capabilities(branch, principal)
        return resp
    except RestrictedAccountMutationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except OrganizationAccessDeniedError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except OrganizationNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except DuplicateBranchCodeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except HeadquartersAlreadyExistsError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
