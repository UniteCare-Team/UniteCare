"""FastAPI dependencies and authorization guards for NGO Governance (WP6-C)."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_identity_service
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.governance.contracts import NotificationDispatcher, OrganizationValidator
from app.governance.events import (
    ConsoleNotificationDispatcher,
    FailClosedNotificationDispatcher,
    GovernanceEventEmitter,
)
from app.governance.org_adapter import (
    AuthoritativeOrganizationValidator,
)
from app.governance.repository import GovernanceRepository
from app.governance.service import GovernanceService
from app.identity import AuthenticatedPrincipal, IdentityService, RoleCode, ScopeType
from app.identity.contracts import ScopeContext
from app.sessions.dependencies import (
    require_active_account,
)

# Global overrides for test harness
_org_validator_instance: OrganizationValidator | None = None
_notification_dispatcher_instance: NotificationDispatcher | None = None


def get_org_validator(
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrganizationValidator:
    """Dependency injecting authoritative organization and branch validator."""
    if _org_validator_instance is not None:
        return _org_validator_instance
    return AuthoritativeOrganizationValidator(session=session, settings=settings)


def get_gov_notification_dispatcher(
    settings: Annotated[Settings, Depends(get_settings)],
) -> NotificationDispatcher:
    """Dependency injecting notification delivery dispatcher."""
    if _notification_dispatcher_instance is not None:
        return _notification_dispatcher_instance
    if settings.is_production:
        return FailClosedNotificationDispatcher()
    return ConsoleNotificationDispatcher()


def get_governance_service(
    session: Annotated[Session, Depends(get_db)],
    identity_service: Annotated[IdentityService, Depends(get_identity_service)],
    org_validator: Annotated[OrganizationValidator, Depends(get_org_validator)],
    notification_dispatcher: Annotated[
        NotificationDispatcher, Depends(get_gov_notification_dispatcher)
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GovernanceService:
    """FastAPI dependency injecting configured GovernanceService."""
    repo = GovernanceRepository(session)
    events = GovernanceEventEmitter(repo)
    return GovernanceService(
        session=session,
        identity_service=identity_service,
        repository=repo,
        org_validator=org_validator,
        notification_dispatcher=notification_dispatcher,
        event_emitter=events,
        settings=settings,
    )


# =============================================================================
# Authorization Guards
# =============================================================================


def require_org_owner_or_platform_admin(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> AuthenticatedPrincipal:
    """Enforce that the caller is an active owner of the target organization or a platform admin."""
    # Platform admins bypass org-specific checks
    if principal.has_role(RoleCode.PLATFORM_ADMIN):
        return principal

    org_scope = ScopeContext(
        scope_type=ScopeType.ORGANIZATION, scope_id=organization_id
    )
    if not principal.has_role(RoleCode.NGO_OWNER, scope=org_scope):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Actor does not possess owner authority for organization '{organization_id}'.",
        )
    return principal


def require_org_admin_or_owner(
    organization_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> AuthenticatedPrincipal:
    """Enforce that the caller is an owner, HQ admin, or platform admin for the organization."""
    if principal.has_role(RoleCode.PLATFORM_ADMIN):
        return principal

    org_scope = ScopeContext(
        scope_type=ScopeType.ORGANIZATION, scope_id=organization_id
    )
    is_owner = principal.has_role(RoleCode.NGO_OWNER, scope=org_scope)
    is_hq_admin = principal.has_role(RoleCode.NGO_HQ_ADMIN, scope=org_scope)

    if not (is_owner or is_hq_admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Actor lacks administrative privileges for organization '{organization_id}'.",
        )
    return principal


def require_platform_admin_role(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_active_account)],
) -> AuthenticatedPrincipal:
    """Enforce that the caller is strictly a Platform Administrator."""
    if not principal.has_role(RoleCode.PLATFORM_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Administrator authority required for this action.",
        )
    return principal
