"""FastAPI dependency providers for organizations and branches."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.organizations.repository import BranchRepository, OrganizationRepository
from app.organizations.service import OrganizationService


def get_organization_service(
    session: Annotated[Session, Depends(get_db)],
) -> OrganizationService:
    """Dependency providing a configured OrganizationService."""
    return OrganizationService(session)


def get_organization_repo(
    session: Annotated[Session, Depends(get_db)],
) -> OrganizationRepository:
    """Dependency providing a configured OrganizationRepository."""
    return OrganizationRepository(session)


def get_branch_repo(
    session: Annotated[Session, Depends(get_db)],
) -> BranchRepository:
    """Dependency providing a configured BranchRepository."""
    return BranchRepository(session)
