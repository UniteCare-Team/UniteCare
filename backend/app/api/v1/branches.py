"""FastAPI API routes for operational Branch management (WP6-A)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.organizations.authorization import (
    OrganizationAccessPolicy,
    enforce_branch_read,
    enforce_branch_status_update,
    enforce_branch_update,
)
from app.organizations.dependencies import get_organization_service
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.exceptions import (
    BranchAccessDeniedError,
    BranchNotFoundError,
    DuplicateBranchCodeError,
    HeadquartersAlreadyExistsError,
    InvalidBranchOperationalStatusError,
    RestrictedAccountMutationError,
)
from app.organizations.schemas import (
    BranchCapabilities,
    BranchListResponse,
    BranchResponse,
    BranchStatusUpdate,
    BranchUpdate,
)
from app.organizations.service import OrganizationService
from app.sessions.dependencies import get_current_principal

router = APIRouter()


def _enforce_parent_org_operational(
    principal: AuthenticatedPrincipal,
    service: OrganizationService,
    organization_id: UUID,
) -> None:
    """Block operational branch access for non-platform-admin users while parent NGO is pending/rejected."""
    if OrganizationAccessPolicy.is_platform_admin(principal):
        return
    parent_org = service.org_repo.get_by_id(organization_id)
    if parent_org is not None and (
        parent_org.status == OrganizationStatus.PENDING.value
        or parent_org.verification_status == VerificationStatus.REJECTED.value
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization is pending Platform Admin approval and operational access is not yet active.",
        )


@router.get(
    "",
    response_model=BranchListResponse,
    summary="List authorized branches",
    description="Retrieve branches authorized for the current user. Platform Admins see all; NGO Admins see their organization's branches; Branch Admins see their assigned branch.",
)
def list_branches(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    operational_status: Annotated[BranchOperationalStatus | None, Query()] = None,
    organization_id: Annotated[UUID | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
) -> BranchListResponse:
    """List branches accessible to the authenticated principal."""
    is_admin = OrganizationAccessPolicy.is_platform_admin(principal)

    if is_admin:
        if organization_id:
            items, total = service.list_organization_branches(
                organization_id,
                skip=skip,
                limit=limit,
                operational_status=operational_status.value
                if operational_status
                else None,
                search=search,
            )
        else:
            raw_items = service.branch_repo.list_all_branches(
                skip=skip,
                limit=limit,
                operational_status=operational_status.value
                if operational_status
                else None,
                search=search,
            )
            items = list(raw_items)
            total = service.branch_repo.count_all_branches(
                operational_status=operational_status.value
                if operational_status
                else None,
                search=search,
            )
        items_with_caps = []
        for b in items:
            br_resp = BranchResponse.model_validate(b)
            br_resp.capabilities = service.compute_branch_capabilities(b, principal)
            items_with_caps.append(br_resp)
        return BranchListResponse(
            items=items_with_caps,
            total=total,
            skip=skip,
            limit=limit,
        )

    # NGO Admin or Branch Admin
    org_ids = OrganizationAccessPolicy.get_authorized_organization_ids(principal)
    branch_ids = OrganizationAccessPolicy.get_authorized_branch_ids(principal)

    all_branches = []
    # Collect branches from authorized organizations (if caller holds organization-level admin)
    if not organization_id or organization_id in org_ids:
        target_orgs = [organization_id] if organization_id else list(org_ids)
        for o_id in target_orgs:
            org_obj = service.org_repo.get_by_id(o_id)
            if org_obj is None or (
                org_obj.status == OrganizationStatus.PENDING.value
                or org_obj.verification_status == VerificationStatus.REJECTED.value
            ):
                continue
            raw, _ = service.list_organization_branches(
                o_id,
                skip=0,
                limit=1000,
                operational_status=operational_status.value
                if operational_status
                else None,
                search=search,
            )
            all_branches.extend(raw)

    # Collect individually authorized branches if not already included
    existing_ids = {b.id for b in all_branches}
    for b_id in branch_ids:
        if b_id not in existing_ids:
            b = service.branch_repo.get_by_id(b_id)
            if b:
                parent_org = service.org_repo.get_by_id(b.organization_id)
                if parent_org is not None and (
                    parent_org.status == OrganizationStatus.PENDING.value
                    or parent_org.verification_status
                    == VerificationStatus.REJECTED.value
                ):
                    continue
                if organization_id and b.organization_id != organization_id:
                    continue
                if (
                    operational_status
                    and b.operational_status != operational_status.value
                ):
                    continue
                if (
                    search
                    and search.lower() not in b.name.lower()
                    and search.lower() not in b.branch_code.lower()
                ):
                    continue
                all_branches.append(b)

    total = len(all_branches)
    paginated = all_branches[skip : skip + limit]

    paginated_items = []
    for b in paginated:
        br_resp = BranchResponse.model_validate(b)
        br_resp.capabilities = service.compute_branch_capabilities(b, principal)
        paginated_items.append(br_resp)

    return BranchListResponse(
        items=paginated_items,
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{branch_id}",
    response_model=BranchResponse,
    summary="Get branch details",
    description="Retrieve detailed operational information for a specific branch.",
)
def get_branch_details(
    branch_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> BranchResponse:
    """Retrieve branch details enforcing branch and tenant isolation."""
    try:
        branch = service.get_branch(branch_id)
        enforce_branch_read(principal, branch)
        _enforce_parent_org_operational(principal, service, branch.organization_id)
        resp = BranchResponse.model_validate(branch)
        resp.capabilities = service.compute_branch_capabilities(branch, principal)
        return resp
    except BranchNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except BranchAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc


@router.get(
    "/{branch_id}/capabilities",
    response_model=BranchCapabilities,
    summary="Get branch capabilities",
    description="Retrieve server-computed UI capabilities and allowed status transitions for a specific branch.",
)
def get_branch_capabilities(
    branch_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> BranchCapabilities:
    """Retrieve UI capabilities for the target branch."""
    try:
        branch = service.get_branch(branch_id)
        enforce_branch_read(principal, branch)
        _enforce_parent_org_operational(principal, service, branch.organization_id)
        return service.compute_branch_capabilities(branch, principal)
    except BranchNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except BranchAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc


@router.patch(
    "/{branch_id}",
    response_model=BranchResponse,
    summary="Update branch information",
    description="Update permitted operational information for a branch.",
)
def update_branch(
    branch_id: UUID,
    updates: BranchUpdate,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    db: Annotated[Session, Depends(get_db)],
) -> BranchResponse:
    """Update branch fields enforcing tenant and branch isolation."""
    try:
        branch = service.get_branch(branch_id)
        enforce_branch_update(principal, branch)
        _enforce_parent_org_operational(principal, service, branch.organization_id)

        # Enforce field-level authorization: branch admins cannot alter branch_code or is_headquarters
        if (
            updates.branch_code is not None or updates.is_headquarters is not None
        ) and not OrganizationAccessPolicy.can_manage_branch_structural_fields(
            principal, branch.organization_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Branch administrators are not permitted to modify branch codes or headquarters designation.",
            )

        updated = service.update_branch(branch_id, updates)
        db.commit()
        resp = BranchResponse.model_validate(updated)
        resp.capabilities = service.compute_branch_capabilities(updated, principal)
        return resp
    except BranchNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except RestrictedAccountMutationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except BranchAccessDeniedError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except InvalidBranchOperationalStatusError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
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


@router.patch(
    "/{branch_id}/status",
    response_model=BranchResponse,
    summary="Change branch operational status",
    description="Update the operational status of a branch (e.g. active, standby, temporarily_closed, inactive).",
)
def change_branch_status(
    branch_id: UUID,
    status_update: BranchStatusUpdate,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    db: Annotated[Session, Depends(get_db)],
) -> BranchResponse:
    """Change branch operational status."""
    try:
        branch = service.get_branch(branch_id)
        enforce_branch_status_update(
            principal, branch, status_update.operational_status
        )
        _enforce_parent_org_operational(principal, service, branch.organization_id)
        updated = service.update_branch_status(
            branch_id, status_update.operational_status
        )
        db.commit()
        resp = BranchResponse.model_validate(updated)
        resp.capabilities = service.compute_branch_capabilities(updated, principal)
        return resp
    except BranchNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except RestrictedAccountMutationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except BranchAccessDeniedError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except InvalidBranchOperationalStatusError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
