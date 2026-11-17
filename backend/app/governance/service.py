"""Domain service orchestrating NGO Governance, Ownership, and Invitations (WP6-C).

Integrates:
- Multiple concurrent ownership and primary representative management.
- Controlled ownership transfer workflows with org and platform approval policies.
- Cryptographically secure invitation issuance, rotation, revocation, and atomic redemption.
- Role and scope capability activation via WP5-A IdentityService.
- Transactional outbox event publishing and observable audit trails.
"""

import secrets
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_token
from app.core.config import Settings, get_settings
from app.governance.contracts import (
    AdministratorDTO,
    ApprovalDTO,
    NotificationDispatcher,
    OrganizationOwnerDTO,
    OrganizationValidator,
    OwnershipTransferDTO,
)
from app.governance.enums import (
    ApprovalDecision,
    ApprovalMode,
    ApprovalType,
    InvitationStatus,
    OwnerStatus,
    TransferStatus,
)
from app.governance.events import ConsoleNotificationDispatcher, GovernanceEventEmitter
from app.governance.exceptions import (
    BranchNotFoundError,
    CannotRemoveSoleOwnerError,
    DuplicateInvitationError,
    GovernanceError,
    InvalidInvitationError,
    InvalidOwnershipTransferError,
    InvalidRoleScopeError,
    InvitationAlreadyConsumedError,
    InvitationExpiredError,
    InvitationNotFoundError,
    InvitationRevokedError,
    OrganizationNotActiveError,
    OrganizationNotFoundError,
    OwnerAlreadyExistsError,
    OwnerNotFoundError,
    UnauthorizedGovernanceActionError,
)
from app.governance.models import (
    OrganizationAdminInvitation,
    OrganizationGovernancePolicy,
    OrganizationOwner,
    OwnershipTransferRequest,
)
from app.governance.org_adapter import DefaultOrganizationValidator
from app.governance.repository import GovernanceRepository
from app.identity import (
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
    normalize_email,
)
from app.identity.enums import ROLE_ALLOWED_SCOPES


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


def _as_utc(dt: datetime) -> datetime:
    """Ensure datetime is timezone-aware in UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class GovernanceService:
    """Core domain service for NGO governance, ownership, and administrator management."""

    def __init__(
        self,
        session: Session,
        identity_service: IdentityService,
        *,
        repository: GovernanceRepository | None = None,
        org_validator: OrganizationValidator | None = None,
        notification_dispatcher: NotificationDispatcher | None = None,
        event_emitter: GovernanceEventEmitter | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._identity = identity_service
        self._repo = repository or GovernanceRepository(session)
        self._org_validator = org_validator or DefaultOrganizationValidator()
        self._notification_dispatcher = (
            notification_dispatcher or ConsoleNotificationDispatcher()
        )
        self._events = event_emitter or GovernanceEventEmitter(self._repo)
        self._settings = settings or get_settings()

    @property
    def repository(self) -> GovernanceRepository:
        """Access the underlying GovernanceRepository."""
        return self._repo

    # =========================================================================
    # Validation Helpers
    # =========================================================================

    def _ensure_org_active(self, organization_id: UUID) -> None:
        """Ensure organization exists and is active."""
        if not self._org_validator.validate_organization(organization_id):
            raise OrganizationNotFoundError(
                f"Organization '{organization_id}' does not exist."
            )
        if not self._org_validator.is_organization_active(organization_id):
            raise OrganizationNotActiveError(
                f"Organization '{organization_id}' is inactive or suspended."
            )

    def _ensure_branch_valid(
        self, branch_id: UUID | None, organization_id: UUID
    ) -> None:
        """Ensure branch belongs to organization if provided."""
        if branch_id is not None and not self._org_validator.validate_branch(
            branch_id, organization_id
        ):
            raise BranchNotFoundError(
                f"Branch '{branch_id}' does not belong to organization '{organization_id}'."
            )

    def _validate_role_and_scope(
        self,
        role_code: RoleCode | str,
        scope_type: ScopeType | str,
        scope_id: UUID | None,
        organization_id: UUID,
        branch_id: UUID | None,
    ) -> tuple[RoleCode, ScopeType, UUID]:
        """Validate role code against permitted scope type and scope ID."""
        try:
            resolved_role = RoleCode(role_code)
        except ValueError as exc:
            raise InvalidRoleScopeError(f"Invalid role code '{role_code}'.") from exc

        try:
            resolved_scope = ScopeType(scope_type)
        except ValueError as exc:
            raise InvalidRoleScopeError(f"Invalid scope type '{scope_type}'.") from exc

        allowed_scopes = ROLE_ALLOWED_SCOPES.get(resolved_role, frozenset())
        if resolved_scope not in allowed_scopes:
            raise InvalidRoleScopeError(
                f"Role '{resolved_role.value}' is not permitted with scope '{resolved_scope.value}'."
            )

        target_scope_id: UUID
        if resolved_scope == ScopeType.ORGANIZATION:
            target_scope_id = organization_id
        elif resolved_scope == ScopeType.BRANCH:
            if branch_id is None:
                raise InvalidRoleScopeError(
                    f"Branch scope requires branch_id for role '{resolved_role.value}'."
                )
            target_scope_id = branch_id
        else:
            raise InvalidRoleScopeError(
                f"Scope '{resolved_scope.value}' is unsupported for NGO administration."
            )

        return resolved_role, resolved_scope, target_scope_id

    # =========================================================================
    # Organization Ownership
    # =========================================================================

    def list_owners(
        self,
        organization_id: UUID,
        *,
        include_historical: bool = False,
    ) -> Sequence[OrganizationOwnerDTO]:
        """List active or all owners for an organization."""
        self._ensure_org_active(organization_id)
        if include_historical:
            owners = self._repo.get_all_owners(organization_id)
        else:
            owners = self._repo.get_active_owners(organization_id)

        dtos: list[OrganizationOwnerDTO] = []
        for o in owners:
            user = self._identity.get_user(o.user_id)
            email: str | None = None
            if user:
                for ident in user.identifiers:
                    if (
                        ident.identifier_type == IdentifierType.EMAIL.value
                        and ident.is_primary
                    ):
                        email = ident.normalized_value
                        break
                if not email and user.identifiers:
                    email = user.identifiers[0].normalized_value

            dtos.append(
                OrganizationOwnerDTO(
                    id=o.id,
                    organization_id=o.organization_id,
                    user_id=o.user_id,
                    email=email,
                    is_primary_representative=o.is_primary_representative,
                    status=OwnerStatus(o.status),
                    appointed_at=o.appointed_at,
                    appointed_by_user_id=o.appointed_by_user_id,
                    removed_at=o.removed_at,
                    removed_by_user_id=o.removed_by_user_id,
                    removal_reason=o.removal_reason,
                )
            )
        return dtos

    def appoint_owner(
        self,
        *,
        organization_id: UUID,
        target_user_id: UUID,
        appointed_by_user_id: UUID,
        is_primary_representative: bool = False,
    ) -> OrganizationOwner:
        """Appoint a new owner and activate their NGO_OWNER role grant."""
        self._ensure_org_active(organization_id)

        # Check existing owner
        existing = self._repo.get_owner(organization_id, target_user_id)
        if existing is not None:
            raise OwnerAlreadyExistsError(
                f"User '{target_user_id}' is already an active owner."
            )

        # If designated as primary, clear any existing primary
        if is_primary_representative:
            self._repo.set_primary_representative(organization_id, target_user_id)

        owner = self._repo.add_owner(
            organization_id=organization_id,
            user_id=target_user_id,
            is_primary_representative=is_primary_representative,
            appointed_by_user_id=appointed_by_user_id,
        )

        # Transactionally grant NGO_OWNER role if not already active
        existing_grants = self._identity.list_role_grants(target_user_id)
        already_has_role = any(
            g.role_code == RoleCode.NGO_OWNER
            and g.scope.scope_type == ScopeType.ORGANIZATION
            and g.scope.scope_id == organization_id
            for g in existing_grants
        )
        if not already_has_role:
            self._identity.grant_role(
                user_id=target_user_id,
                role_code=RoleCode.NGO_OWNER,
                scope_type=ScopeType.ORGANIZATION,
                scope_id=organization_id,
                granted_by_user_id=appointed_by_user_id,
            )

        self._events.emit_event(
            "organization.owner.added",
            organization_id=organization_id,
            entity_id=owner.id,
            actor_user_id=appointed_by_user_id,
            payload={
                "target_user_id": str(target_user_id),
                "is_primary": is_primary_representative,
            },
        )

        return owner

    def remove_owner(
        self,
        *,
        organization_id: UUID,
        target_user_id: UUID,
        removed_by_user_id: UUID,
        reason: str | None = None,
    ) -> OrganizationOwner:
        """Remove an organization owner, preventing removal of the sole owner."""
        self._ensure_org_active(organization_id)

        owner = self._repo.get_owner(organization_id, target_user_id)
        if owner is None:
            raise OwnerNotFoundError(
                f"User '{target_user_id}' is not an active owner of '{organization_id}'."
            )

        active_count = self._repo.count_active_owners(organization_id)
        if active_count <= 1:
            raise CannotRemoveSoleOwnerError(
                "Cannot remove the sole owner of an organization. Initiate an ownership transfer instead."
            )

        # Soft-remove owner
        self._repo.remove_owner(
            owner,
            removed_by_user_id=removed_by_user_id,
            reason=reason,
            status=OwnerStatus.REMOVED,
        )

        # Revoke NGO_OWNER role
        self._identity.revoke_role(
            user_id=target_user_id,
            role_code=RoleCode.NGO_OWNER,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=organization_id,
            revoked_by_user_id=removed_by_user_id,
        )

        self._events.emit_event(
            "organization.owner.removed",
            organization_id=organization_id,
            entity_id=owner.id,
            actor_user_id=removed_by_user_id,
            payload={
                "target_user_id": str(target_user_id),
                "reason": reason,
            },
        )

        return owner

    def set_primary_representative(
        self,
        organization_id: UUID,
        user_id: UUID,
        actor_user_id: UUID,
    ) -> OrganizationOwner:
        """Designate an active owner as the primary representative."""
        self._ensure_org_active(organization_id)
        owner = self._repo.get_owner(organization_id, user_id)
        if owner is None:
            raise OwnerNotFoundError(f"User '{user_id}' is not an active owner.")

        updated = self._repo.set_primary_representative(organization_id, user_id)
        assert updated is not None

        self._events.emit_event(
            "organization.owner.primary_designated",
            organization_id=organization_id,
            entity_id=updated.id,
            actor_user_id=actor_user_id,
            payload={"primary_owner_user_id": str(user_id)},
        )
        return updated

    # =========================================================================
    # Administrator Management
    # =========================================================================

    def list_administrators(
        self,
        organization_id: UUID,
        *,
        branch_id: UUID | None = None,
    ) -> Sequence[AdministratorDTO]:
        """List active administrators for an organization or branch."""
        self._ensure_org_active(organization_id)
        self._ensure_branch_valid(branch_id, organization_id)

        # Inspect all role grants under organization or branch
        active_owners = {
            o.user_id: o for o in self._repo.get_active_owners(organization_id)
        }

        # Role grants to consider
        target_roles = (
            RoleCode.NGO_OWNER,
            RoleCode.NGO_HQ_ADMIN,
            RoleCode.BRANCH_ADMIN,
            RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
            RoleCode.FINANCE_MANAGER,
        )

        admin_dtos: list[AdministratorDTO] = []
        seen_user_roles: set[tuple[UUID, str, str]] = set()

        from app.identity.models import UserRoleGrant

        if branch_id is not None:
            stmt = select(UserRoleGrant).where(
                UserRoleGrant.scope_type == ScopeType.BRANCH.value,
                UserRoleGrant.scope_id == branch_id,
                UserRoleGrant.revoked_at.is_(None),
            )
            all_grants = list(self._session.scalars(stmt).all())
        else:
            stmt = select(UserRoleGrant).where(
                UserRoleGrant.scope_type == ScopeType.ORGANIZATION.value,
                UserRoleGrant.scope_id == organization_id,
                UserRoleGrant.revoked_at.is_(None),
            )
            all_grants = list(self._session.scalars(stmt).all())
            # Also include branch grants for branches belonging to this organization
            branch_ids: list[UUID] = []
            if hasattr(self._org_validator, "_known_branches"):
                branch_ids.extend(
                    bid
                    for bid, oid in self._org_validator._known_branches.items()
                    if oid == organization_id
                )
            try:
                from app.organizations.models import OrganizationBranch

                db_branch_ids = self._session.scalars(
                    select(OrganizationBranch.id).where(
                        OrganizationBranch.organization_id == organization_id
                    )
                ).all()
                for bid in db_branch_ids:
                    if bid not in branch_ids:
                        branch_ids.append(bid)
            except Exception:  # noqa: BLE001, S110
                pass

            if branch_ids:
                branch_stmt = select(UserRoleGrant).where(
                    UserRoleGrant.scope_type == ScopeType.BRANCH.value,
                    UserRoleGrant.scope_id.in_(branch_ids),
                    UserRoleGrant.revoked_at.is_(None),
                )
                all_grants.extend(self._session.scalars(branch_stmt).all())

        for grant in all_grants:
            try:
                r_code = RoleCode(grant.role_code)
            except ValueError:
                continue

            if r_code not in target_roles:
                continue

            dedup_key = (grant.user_id, grant.role_code, grant.scope_key)
            if dedup_key in seen_user_roles:
                continue
            seen_user_roles.add(dedup_key)

            user = self._identity.get_user(grant.user_id)
            if not user or user.status != "active":
                continue

            email = "unknown@unitecare.org"
            for ident in user.identifiers:
                if (
                    ident.identifier_type == IdentifierType.EMAIL.value
                    and ident.is_primary
                ):
                    email = ident.normalized_value
                    break
            if email == "unknown@unitecare.org" and user.identifiers:
                email = user.identifiers[0].normalized_value

            is_owner = grant.user_id in active_owners
            is_primary = False
            if is_owner:
                is_primary = active_owners[grant.user_id].is_primary_representative

            admin_dtos.append(
                AdministratorDTO(
                    user_id=grant.user_id,
                    email=email,
                    role_code=grant.role_code,
                    scope_type=grant.scope_type,
                    scope_id=grant.scope_id,
                    branch_id=grant.scope_id
                    if grant.scope_type == ScopeType.BRANCH.value
                    else None,
                    appointed_at=grant.granted_at,
                    is_owner=is_owner,
                    is_primary_representative=is_primary,
                    status="active",
                )
            )

        return admin_dtos

    def revoke_administrator(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        revoked_by_user_id: UUID,
        branch_id: UUID | None = None,
        reason: str | None = None,
    ) -> None:
        """Revoke all administrative capabilities for a user within an organization or branch."""
        self._ensure_org_active(organization_id)
        self._ensure_branch_valid(branch_id, organization_id)

        # If user is owner, ensure they are not sole owner
        owner = self._repo.get_owner(organization_id, user_id)
        if owner is not None:
            active_count = self._repo.count_active_owners(organization_id)
            if active_count <= 1:
                raise CannotRemoveSoleOwnerError(
                    "Cannot revoke access for the sole organization owner. Transfer ownership first."
                )
            self._repo.remove_owner(
                owner,
                removed_by_user_id=revoked_by_user_id,
                reason=reason,
            )

        # Revoke organization-scoped roles
        for role in (
            RoleCode.NGO_OWNER,
            RoleCode.NGO_HQ_ADMIN,
            RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
            RoleCode.FINANCE_MANAGER,
        ):
            self._identity.revoke_role(
                user_id=user_id,
                role_code=role,
                scope_type=ScopeType.ORGANIZATION,
                scope_id=organization_id,
                revoked_by_user_id=revoked_by_user_id,
            )

        # Revoke branch-scoped roles if branch specified or across all org branches
        target_branch_ids: list[UUID] = []
        if branch_id is not None:
            target_branch_ids.append(branch_id)
        else:
            if hasattr(self._org_validator, "_known_branches"):
                target_branch_ids.extend(
                    bid
                    for bid, oid in self._org_validator._known_branches.items()
                    if oid == organization_id
                )
            try:
                from app.organizations.models import OrganizationBranch

                db_branch_ids = self._session.scalars(
                    select(OrganizationBranch.id).where(
                        OrganizationBranch.organization_id == organization_id
                    )
                ).all()
                for bid in db_branch_ids:
                    if bid not in target_branch_ids:
                        target_branch_ids.append(bid)
            except Exception:  # noqa: BLE001, S110
                pass

        for target_bid in target_branch_ids:
            for role in (
                RoleCode.BRANCH_ADMIN,
                RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
                RoleCode.FINANCE_MANAGER,
            ):
                self._identity.revoke_role(
                    user_id=user_id,
                    role_code=role,
                    scope_type=ScopeType.BRANCH,
                    scope_id=target_bid,
                    revoked_by_user_id=revoked_by_user_id,
                )

        self._events.emit_event(
            "organization.admin.revoked",
            organization_id=organization_id,
            entity_id=user_id,
            actor_user_id=revoked_by_user_id,
            branch_id=branch_id,
            payload={
                "revoked_user_id": str(user_id),
                "reason": reason,
            },
        )

    # =========================================================================
    # Invitations
    # =========================================================================

    def issue_invitation(
        self,
        *,
        organization_id: UUID,
        recipient_email: str,
        intended_role: RoleCode | str | None = None,
        role_code: RoleCode | str | None = None,
        scope_type: ScopeType | str = ScopeType.ORGANIZATION,
        scope_id: UUID | None = None,
        branch_id: UUID | None = None,
        invited_by_user_id: UUID | None = None,
        personal_message: str | None = None,
        expiration_hours: int | None = None,
    ) -> tuple[OrganizationAdminInvitation, str, bool]:
        """Issue a new cryptographically secured administrator invitation.

        Returns:
            Tuple of (invitation_record, raw_token, delivery_success).
        """
        effective_role = intended_role or role_code
        if effective_role is None:
            raise InvalidRoleScopeError(
                "Either role_code or intended_role is required."
            )

        self._ensure_org_active(organization_id)
        self._ensure_branch_valid(branch_id, organization_id)

        clean_role, clean_scope, target_scope_id = self._validate_role_and_scope(
            effective_role,
            scope_type,
            scope_id,
            organization_id,
            branch_id,
        )

        norm_email = normalize_email(recipient_email)

        # Check for active pending invitation
        existing_invite = self._repo.get_active_invitation_by_email(
            organization_id, norm_email
        )
        if existing_invite is not None:
            raise DuplicateInvitationError(
                f"An active invitation for '{norm_email}' already exists in this organization."
            )

        # Determine user existence
        intended_user_id: UUID | None = None
        user_and_ident = self._identity.find_user_by_identifier(
            IdentifierType.EMAIL,
            norm_email,
            require_verified=False,
        )

        if user_and_ident is not None:
            existing_user, _ = user_and_ident
            intended_user_id = existing_user.id
            # Check if user already holds this exact role grant
            active_grants = self._identity.list_role_grants(existing_user.id)
            for g in active_grants:
                if (
                    g.role_code == clean_role
                    and g.scope.scope_type == clean_scope
                    and g.scope.scope_id == target_scope_id
                ):
                    raise GovernanceError(
                        f"User '{norm_email}' already holds role '{clean_role.value}' in this scope."
                    )
        else:
            # Provision unverified user account and identifier
            new_user, _ = self._identity.create_user_with_identifier(
                identifier_type=IdentifierType.EMAIL,
                raw_identifier=norm_email,
                is_verified=False,
                is_primary=False,
            )
            intended_user_id = new_user.id

        # Generate high-entropy token and hash
        raw_token = secrets.token_urlsafe(32)
        token_digest = hash_token(raw_token)

        ttl_seconds = (
            expiration_hours * 3600
            if expiration_hours
            else self._settings.invitation_token_ttl_seconds
        )
        expires_at = _utcnow() + timedelta(seconds=ttl_seconds)

        invitation = self._repo.create_invitation(
            organization_id=organization_id,
            branch_id=branch_id,
            recipient_email=norm_email,
            intended_user_id=intended_user_id,
            intended_role=clean_role.value,
            scope_type=clean_scope.value,
            scope_id=target_scope_id,
            invited_by_user_id=invited_by_user_id,
            token_hash=token_digest,
            expires_at=expires_at,
            personal_message=personal_message,
        )

        # Deliver notification
        delivery_ok = self._notification_dispatcher.send_invitation_email(
            recipient_email=norm_email,
            raw_token=raw_token,
            organization_id=organization_id,
            role_code=clean_role.value,
            branch_id=branch_id,
            personal_message=personal_message,
            expires_at=expires_at,
        )

        self._events.emit_event(
            "organization.admin.invitation_issued",
            organization_id=organization_id,
            entity_id=invitation.id,
            actor_user_id=invited_by_user_id,
            branch_id=branch_id,
            payload={
                "recipient_email": norm_email,
                "intended_role": clean_role.value,
                "scope_type": clean_scope.value,
                "delivery_success": delivery_ok,
            },
        )

        return invitation, raw_token, delivery_ok

    def resend_invitation(
        self,
        *,
        invitation_id: UUID,
        actor_user_id: UUID,
    ) -> tuple[OrganizationAdminInvitation, str, bool]:
        """Rotate token, extend expiration, and dispatch new invitation notification."""
        invitation = self._repo.get_invitation_by_id(invitation_id)
        if invitation is None:
            raise InvitationNotFoundError(f"Invitation '{invitation_id}' not found.")

        if invitation.status != InvitationStatus.PENDING.value:
            raise InvalidInvitationError(
                f"Cannot resend invitation in '{invitation.status}' status."
            )

        self._ensure_org_active(invitation.organization_id)

        raw_token = secrets.token_urlsafe(32)
        new_token_hash = hash_token(raw_token)
        new_expires_at = _utcnow() + timedelta(
            seconds=self._settings.invitation_token_ttl_seconds
        )

        updated = self._repo.update_invitation_token(
            invitation,
            new_token_hash=new_token_hash,
            new_expires_at=new_expires_at,
        )

        delivery_ok = self._notification_dispatcher.send_invitation_email(
            recipient_email=updated.recipient_email,
            raw_token=raw_token,
            organization_id=updated.organization_id,
            role_code=updated.intended_role,
            branch_id=updated.branch_id,
            personal_message=updated.personal_message,
            expires_at=new_expires_at,
        )

        self._events.emit_event(
            "organization.admin.invitation_resent",
            organization_id=updated.organization_id,
            entity_id=updated.id,
            actor_user_id=actor_user_id,
            branch_id=updated.branch_id,
            payload={
                "recipient_email": updated.recipient_email,
                "resend_count": updated.resend_count,
                "delivery_success": delivery_ok,
            },
        )

        return updated, raw_token, delivery_ok

    def revoke_invitation(
        self,
        *,
        invitation_id: UUID,
        revoked_by_user_id: UUID,
        reason: str | None = None,
    ) -> OrganizationAdminInvitation:
        """Revoke an active invitation."""
        invitation = self._repo.get_invitation_by_id(invitation_id)
        if invitation is None:
            raise InvitationNotFoundError(f"Invitation '{invitation_id}' not found.")

        self._ensure_org_active(invitation.organization_id)

        if invitation.status != InvitationStatus.PENDING.value:
            raise InvalidInvitationError(
                f"Cannot revoke invitation in '{invitation.status}' status."
            )

        revoked = self._repo.revoke_invitation(
            invitation,
            revoked_by_user_id=revoked_by_user_id,
            reason=reason,
        )

        self._events.emit_event(
            "organization.admin.invitation_revoked",
            organization_id=revoked.organization_id,
            entity_id=revoked.id,
            actor_user_id=revoked_by_user_id,
            branch_id=revoked.branch_id,
            payload={
                "recipient_email": revoked.recipient_email,
                "reason": reason,
            },
        )

        return revoked

    def get_invitation_details(
        self,
        raw_token: str,
    ) -> dict[str, object]:
        """Inspect invitation metadata for public landing screen."""
        token_digest = hash_token(raw_token)
        invitation = self._repo.get_invitation_by_token_hash(token_digest)

        if invitation is None:
            return {
                "is_valid": False,
                "reason": "not_found",
                "message": "Invitation not found.",
            }

        now = _utcnow()
        if invitation.status == InvitationStatus.ACCEPTED.value:
            return {
                "is_valid": False,
                "reason": "already_consumed",
                "message": "This invitation has already been accepted.",
                "organization_id": str(invitation.organization_id),
            }
        if invitation.status == InvitationStatus.REVOKED.value:
            return {
                "is_valid": False,
                "reason": "revoked",
                "message": "This invitation has been revoked.",
                "organization_id": str(invitation.organization_id),
            }
        if now >= _as_utc(invitation.expires_at):
            return {
                "is_valid": False,
                "reason": "expired",
                "message": "This invitation has expired.",
                "organization_id": str(invitation.organization_id),
            }

        if not self._org_validator.validate_organization(invitation.organization_id):
            return {
                "is_valid": False,
                "reason": "organization_not_found",
                "message": "Organization not found.",
                "organization_id": str(invitation.organization_id),
            }
        if not self._org_validator.is_organization_active(invitation.organization_id):
            return {
                "is_valid": False,
                "reason": "organization_inactive",
                "message": "Organization is inactive or suspended.",
                "organization_id": str(invitation.organization_id),
            }
        if invitation.branch_id is not None and not self._org_validator.validate_branch(
            invitation.branch_id, invitation.organization_id
        ):
            return {
                "is_valid": False,
                "reason": "branch_invalid",
                "message": "Branch is invalid or non-operational.",
                "organization_id": str(invitation.organization_id),
            }

        # Check if recipient already has an active verified account
        user_and_ident = self._identity.find_user_by_identifier(
            IdentifierType.EMAIL,
            invitation.recipient_email,
            require_verified=True,
        )
        has_existing_account = user_and_ident is not None

        return {
            "is_valid": True,
            "invitation_id": str(invitation.id),
            "organization_id": str(invitation.organization_id),
            "branch_id": str(invitation.branch_id) if invitation.branch_id else None,
            "recipient_email": invitation.recipient_email,
            "intended_role": invitation.intended_role,
            "scope_type": invitation.scope_type,
            "scope_id": str(invitation.scope_id) if invitation.scope_id else None,
            "expires_at": invitation.expires_at.isoformat(),
            "has_existing_account": has_existing_account,
            "personal_message": invitation.personal_message,
        }

    def accept_invitation_for_existing_account(
        self,
        *,
        raw_token: str,
        authenticated_user_id: UUID,
    ) -> AdministratorDTO:
        """Accept an invitation by an authenticated user who already owns the account."""
        token_digest = hash_token(raw_token)
        invitation = self._repo.get_invitation_by_token_hash(
            token_digest, for_update=True
        )

        if invitation is None:
            raise InvitationNotFoundError("Invitation token not found.")

        self._ensure_org_active(invitation.organization_id)
        if invitation.branch_id is not None:
            self._ensure_branch_valid(invitation.branch_id, invitation.organization_id)

        now = _utcnow()
        if invitation.status == InvitationStatus.ACCEPTED.value:
            raise InvitationAlreadyConsumedError("Invitation already consumed.")
        if invitation.status == InvitationStatus.REVOKED.value:
            raise InvitationRevokedError("Invitation has been revoked.")
        if now >= _as_utc(invitation.expires_at):
            raise InvitationExpiredError("Invitation has expired.")

        # Verify that authenticated user owns the email of the invitation
        user = self._identity.get_user(authenticated_user_id, raise_if_missing=True)
        assert user is not None

        user_emails = [
            i.normalized_value
            for i in user.identifiers
            if i.identifier_type == IdentifierType.EMAIL.value and i.is_verified
        ]
        if invitation.recipient_email not in user_emails:
            raise UnauthorizedGovernanceActionError(
                f"Authenticated account does not own the verified email '{invitation.recipient_email}'."
            )

        # Mark invitation accepted
        self._repo.mark_invitation_accepted(
            invitation,
            accepted_by_user_id=authenticated_user_id,
        )

        # Transactionally activate role grant
        self._identity.grant_role(
            user_id=authenticated_user_id,
            role_code=invitation.intended_role,
            scope_type=invitation.scope_type,
            scope_id=invitation.scope_id,
            granted_by_user_id=invitation.invited_by_user_id,
        )

        # If role is NGO_OWNER, also record active OrganizationOwner
        if invitation.intended_role == RoleCode.NGO_OWNER.value:
            existing_owner = self._repo.get_owner(
                invitation.organization_id, authenticated_user_id
            )
            if existing_owner is None:
                self._repo.add_owner(
                    organization_id=invitation.organization_id,
                    user_id=authenticated_user_id,
                    appointed_by_user_id=invitation.invited_by_user_id,
                )

        self._events.emit_event(
            "organization.admin.invitation_accepted",
            organization_id=invitation.organization_id,
            entity_id=invitation.id,
            actor_user_id=authenticated_user_id,
            branch_id=invitation.branch_id,
            payload={
                "recipient_email": invitation.recipient_email,
                "role_code": invitation.intended_role,
            },
        )

        return AdministratorDTO(
            user_id=authenticated_user_id,
            email=invitation.recipient_email,
            role_code=invitation.intended_role,
            scope_type=invitation.scope_type,
            scope_id=invitation.scope_id,
            branch_id=invitation.branch_id,
            appointed_at=_utcnow(),
            is_owner=invitation.intended_role == RoleCode.NGO_OWNER.value,
            is_primary_representative=False,
            status="active",
        )

    # =========================================================================
    # Ownership Transfers & Governance Workflows
    # =========================================================================

    def initiate_ownership_transfer(
        self,
        *,
        organization_id: UUID,
        current_owner_id: UUID,
        proposed_owner_id: UUID,
        reason: str,
    ) -> OwnershipTransferRequest:
        """Initiate an ownership transfer workflow governed by organizational policy."""
        self._ensure_org_active(organization_id)

        # Validate initiator is active owner
        owner = self._repo.get_owner(organization_id, current_owner_id)
        if owner is None:
            raise UnauthorizedGovernanceActionError(
                "Only an active owner may initiate an ownership transfer."
            )

        # Validate proposed owner exists and is eligible
        if current_owner_id == proposed_owner_id:
            raise InvalidOwnershipTransferError(
                "Cannot initiate ownership transfer to yourself."
            )

        proposed_user = self._identity.get_user(
            proposed_owner_id, raise_if_missing=True
        )
        assert proposed_user is not None
        if proposed_user.status != "active":
            raise InvalidOwnershipTransferError(
                "Proposed owner account is not in active standing."
            )

        # Load active policy
        policy = self._repo.get_active_policy(organization_id)
        if policy is None:
            # Create default policy
            policy = self._repo.upsert_policy(
                organization_id=organization_id,
                approval_mode=ApprovalMode.SINGLE_APPROVER,
                min_approvers=1,
                require_platform_admin_approval=True,
            )

        approval_mode = ApprovalMode(policy.approval_mode)
        total_owners = self._repo.count_active_owners(organization_id)

        # Compute required approvals based on policy mode
        required_approvals = 1
        if approval_mode == ApprovalMode.QUORUM:
            pct = policy.quorum_percentage or 50
            required_approvals = max(1, (total_owners * pct + 99) // 100)
        elif approval_mode == ApprovalMode.PARALLEL:
            required_approvals = max(1, policy.min_approvers)

        # Initial state: if initiator is sole owner and single_approver, advance to PLATFORM_APPROVAL_PENDING
        initial_status = TransferStatus.ORGANIZATION_APPROVAL_PENDING
        if total_owners == 1:
            initial_status = TransferStatus.PLATFORM_APPROVAL_PENDING

        req = self._repo.create_transfer_request(
            organization_id=organization_id,
            current_owner_id=current_owner_id,
            proposed_owner_id=proposed_owner_id,
            reason=reason,
            policy_version=policy.policy_version,
            approval_mode=approval_mode,
            required_approvals=required_approvals,
            initial_status=initial_status,
        )

        # Automatically record initiator's approval
        self._repo.add_approval(
            transfer_request_id=req.id,
            approval_type=ApprovalType.ORGANIZATION_OWNER,
            approver_user_id=current_owner_id,
            decision=ApprovalDecision.APPROVED,
            comments="Transfer initiated.",
        )
        req.current_approval_count = 1

        self._events.emit_event(
            "organization.owner.transfer_requested",
            organization_id=organization_id,
            entity_id=req.id,
            actor_user_id=current_owner_id,
            payload={
                "proposed_owner_id": str(proposed_owner_id),
                "reason": reason,
                "status": req.status,
            },
        )

        return req

    def record_transfer_approval(
        self,
        *,
        transfer_id: UUID,
        approver_user_id: UUID,
        decision: ApprovalDecision,
        comments: str | None = None,
        is_platform_admin: bool = False,
    ) -> OwnershipTransferRequest:
        """Record an organizational or platform admin decision on an ownership transfer."""
        req = self._repo.get_transfer_request_by_id(transfer_id)
        if req is None:
            raise InvalidOwnershipTransferError(
                f"Transfer request '{transfer_id}' not found."
            )

        if TransferStatus(req.status).is_terminal:
            raise InvalidOwnershipTransferError(
                f"Transfer request is already in terminal state '{req.status}'."
            )

        # Platform Admin Decision
        if is_platform_admin:
            if req.status != TransferStatus.PLATFORM_APPROVAL_PENDING.value:
                raise InvalidOwnershipTransferError(
                    f"Platform approval requires status 'platform_approval_pending', currently '{req.status}'."
                )

            self._repo.add_approval(
                transfer_request_id=req.id,
                approval_type=ApprovalType.PLATFORM_ADMIN,
                approver_user_id=approver_user_id,
                decision=decision,
                comments=comments,
            )

            if decision == ApprovalDecision.APPROVED:
                # Execute ownership change transactionally
                self._execute_ownership_transfer(req, approver_user_id)
            else:
                self._repo.update_transfer_status(
                    req,
                    TransferStatus.REJECTED,
                    rejection_reason=comments or "Rejected by Platform Admin.",
                )
                self._events.emit_event(
                    "organization.owner.transfer_rejected",
                    organization_id=req.organization_id,
                    entity_id=req.id,
                    actor_user_id=approver_user_id,
                    payload={"rejected_by": "platform_admin", "reason": comments},
                )
            return req

        # Organizational Owner Decision
        if req.status != TransferStatus.ORGANIZATION_APPROVAL_PENDING.value:
            raise InvalidOwnershipTransferError(
                f"Organization approval not accepted in status '{req.status}'."
            )

        # Approver must be an active owner
        owner = self._repo.get_owner(req.organization_id, approver_user_id)
        if owner is None:
            raise UnauthorizedGovernanceActionError(
                "Only active organization owners may approve ownership transfers."
            )

        existing_approval = self._repo.get_approval_by_request_and_user(
            req.id, approver_user_id
        )
        if existing_approval is not None:
            raise InvalidOwnershipTransferError(
                "Approver has already recorded a decision on this transfer request."
            )

        self._repo.add_approval(
            transfer_request_id=req.id,
            approval_type=ApprovalType.ORGANIZATION_OWNER,
            approver_user_id=approver_user_id,
            decision=decision,
            comments=comments,
        )

        if decision == ApprovalDecision.REJECTED:
            self._repo.update_transfer_status(
                req,
                TransferStatus.REJECTED,
                rejection_reason=comments or f"Rejected by owner {approver_user_id}.",
            )
            self._events.emit_event(
                "organization.owner.transfer_rejected",
                organization_id=req.organization_id,
                entity_id=req.id,
                actor_user_id=approver_user_id,
                payload={"rejected_by": "organization_owner", "reason": comments},
            )
            return req

        req.current_approval_count += 1
        if req.current_approval_count >= req.required_approvals:
            req.status = TransferStatus.PLATFORM_APPROVAL_PENDING.value
            self._events.emit_event(
                "organization.governance.approval_completed",
                organization_id=req.organization_id,
                entity_id=req.id,
                actor_user_id=approver_user_id,
                payload={
                    "status": req.status,
                    "approvals": req.current_approval_count,
                },
            )

        self._session.flush()
        return req

    def _execute_ownership_transfer(
        self,
        req: OwnershipTransferRequest,
        platform_admin_user_id: UUID,
    ) -> None:
        """Transactionally execute the approved ownership transfer."""
        org_id = req.organization_id
        current_owner_id = req.current_owner_id
        proposed_owner_id = req.proposed_owner_id

        # 1. Appoint proposed owner as OrganizationOwner
        existing_target_owner = self._repo.get_owner(org_id, proposed_owner_id)
        if existing_target_owner is None:
            self._repo.add_owner(
                organization_id=org_id,
                user_id=proposed_owner_id,
                appointed_by_user_id=platform_admin_user_id,
            )

        # 2. Grant NGO_OWNER role to proposed owner
        self._identity.grant_role(
            user_id=proposed_owner_id,
            role_code=RoleCode.NGO_OWNER,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=org_id,
            granted_by_user_id=platform_admin_user_id,
        )

        # 3. Soft-remove or transfer previous owner
        current_owner = self._repo.get_owner(org_id, current_owner_id)
        if current_owner is not None:
            self._repo.remove_owner(
                current_owner,
                removed_by_user_id=platform_admin_user_id,
                reason=f"Ownership transferred via request {req.id}.",
                status=OwnerStatus.TRANSFERRED,
            )
            self._identity.revoke_role(
                user_id=current_owner_id,
                role_code=RoleCode.NGO_OWNER,
                scope_type=ScopeType.ORGANIZATION,
                scope_id=org_id,
                revoked_by_user_id=platform_admin_user_id,
            )

        # 4. Mark transfer completed
        self._repo.update_transfer_status(req, TransferStatus.COMPLETED)

        # 5. Emit transfer completed event
        self._events.emit_event(
            "organization.owner.transferred",
            organization_id=org_id,
            entity_id=req.id,
            actor_user_id=platform_admin_user_id,
            payload={
                "previous_owner_id": str(current_owner_id),
                "new_owner_id": str(proposed_owner_id),
            },
        )

    def get_transfer_request_details(
        self,
        transfer_id: UUID,
    ) -> OwnershipTransferDTO:
        """Fetch detailed status and approvals for a transfer request."""
        req = self._repo.get_transfer_request_by_id(transfer_id)
        if req is None:
            raise InvalidOwnershipTransferError(
                f"Transfer request '{transfer_id}' not found."
            )

        approvals = self._repo.get_approvals_for_request(transfer_id)
        approval_dtos = tuple(
            ApprovalDTO(
                id=a.id,
                transfer_request_id=a.transfer_request_id,
                approval_type=ApprovalType(a.approval_type),
                approver_user_id=a.approver_user_id,
                decision=ApprovalDecision(a.decision),
                comments=a.comments,
                decided_at=a.decided_at,
                created_at=a.created_at,
            )
            for a in approvals
        )

        return OwnershipTransferDTO(
            id=req.id,
            organization_id=req.organization_id,
            current_owner_id=req.current_owner_id,
            proposed_owner_id=req.proposed_owner_id,
            reason=req.reason,
            status=TransferStatus(req.status),
            policy_version=req.policy_version,
            approval_mode=ApprovalMode(req.approval_mode),
            required_approvals=req.required_approvals,
            current_approval_count=req.current_approval_count,
            submitted_at=req.submitted_at,
            completed_at=req.completed_at,
            rejected_at=req.rejected_at,
            rejection_reason=req.rejection_reason,
            approvals=approval_dtos,
        )

    # =========================================================================
    # Governance Policy
    # =========================================================================

    def get_governance_policy(
        self, organization_id: UUID
    ) -> OrganizationGovernancePolicy:
        """Fetch or create active governance policy for an organization."""
        self._ensure_org_active(organization_id)
        policy = self._repo.get_active_policy(organization_id)
        if policy is None:
            policy = self._repo.upsert_policy(
                organization_id=organization_id,
                approval_mode=ApprovalMode.SINGLE_APPROVER,
                min_approvers=1,
                require_platform_admin_approval=True,
            )
        return policy

    def update_governance_policy(
        self,
        organization_id: UUID,
        *,
        approval_mode: ApprovalMode | str,
        quorum_percentage: int | None = None,
        min_approvers: int = 1,
        require_platform_admin_approval: bool = True,
        actor_user_id: UUID | None = None,
    ) -> OrganizationGovernancePolicy:
        """Update governance policy creating a new version."""
        self._ensure_org_active(organization_id)
        mode = (
            approval_mode
            if isinstance(approval_mode, ApprovalMode)
            else ApprovalMode(approval_mode)
        )
        policy = self._repo.upsert_policy(
            organization_id=organization_id,
            approval_mode=mode,
            quorum_percentage=quorum_percentage,
            min_approvers=min_approvers,
            require_platform_admin_approval=require_platform_admin_approval,
        )
        self._events.emit_event(
            "organization.governance.policy_updated",
            organization_id=organization_id,
            entity_id=policy.id,
            actor_user_id=actor_user_id,
            payload={
                "policy_version": policy.policy_version,
                "approval_mode": policy.approval_mode,
            },
        )
        return policy
