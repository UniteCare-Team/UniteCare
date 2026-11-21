"""Implementation of WP5 InvitationValidator protocol for WP6-C invitations.

Bridges WP5-B initial password setup with authoritative WP6-C invitation storage,
enforcing single-use redemption, identifier verification, and atomic role grant activation.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth.contracts import InvitationTokenData, InvitationValidator
from app.auth.security import hash_token
from app.governance.contracts import OrganizationValidator
from app.governance.enums import InvitationStatus
from app.governance.events import GovernanceEventEmitter
from app.governance.repository import GovernanceRepository
from app.identity import IdentifierType, IdentityService, RoleCode


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


def _as_utc(dt: datetime) -> datetime:
    """Ensure datetime is timezone-aware in UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class WP6InvitationValidator(InvitationValidator):
    """Authoritative validator and redeemer for WP6-C administrator invitations."""

    def __init__(
        self,
        session: Session,
        identity_service: IdentityService,
        *,
        repository: GovernanceRepository | None = None,
        event_emitter: GovernanceEventEmitter | None = None,
        org_validator: OrganizationValidator | None = None,
    ) -> None:
        self._session = session
        self._identity = identity_service
        self._repo = repository or GovernanceRepository(session)
        self._events = event_emitter or GovernanceEventEmitter(self._repo)
        self._org_validator = org_validator

    def validate_invitation(self, raw_token: str) -> InvitationTokenData | None:
        """Validate raw invitation token and return structured InvitationTokenData."""
        token_digest = hash_token(raw_token)
        invitation = self._repo.get_invitation_by_token_hash(token_digest)

        if invitation is None:
            # Backward-compatible fallback for WP5-B legacy invitation tokens
            from app.auth.repository import PasswordResetTokenRepository

            reset_repo = PasswordResetTokenRepository(self._session)
            legacy_token = reset_repo.get_by_hash(token_digest)
            if legacy_token is not None and legacy_token.token_type == "invitation":
                ident = self._identity.repository.get_identifier_by_id(
                    legacy_token.verified_identifier_id
                )
                email = ident.normalized_value if ident else ""
                return InvitationTokenData(
                    user_id=legacy_token.user_id,
                    identifier_id=legacy_token.verified_identifier_id,
                    email=email,
                    is_expired=legacy_token.is_expired,
                    is_consumed=legacy_token.is_consumed,
                    expires_at=legacy_token.expires_at,
                )
            return None

        # Check revocation / rejection
        if invitation.status in (
            InvitationStatus.REVOKED.value,
            InvitationStatus.REJECTED.value,
        ):
            return None

        # Fail-closed organization and branch validation
        if self._org_validator is not None:
            if not self._org_validator.is_organization_active(
                invitation.organization_id
            ):
                return None
            if (
                invitation.branch_id is not None
                and not self._org_validator.validate_branch(
                    invitation.branch_id, invitation.organization_id
                )
            ):
                return None

        now = _utcnow()
        is_expired = (
            now >= _as_utc(invitation.expires_at)
            or invitation.status == InvitationStatus.EXPIRED.value
        )
        is_consumed = invitation.status == InvitationStatus.ACCEPTED.value

        # Resolve exact normalized email identifier binding
        target_user_id = invitation.intended_user_id
        identifier_id: UUID | None = None
        user_id: UUID | None = None

        # 1. Search for existing user owning the exact email identifier
        user_and_ident = self._identity.find_user_by_identifier(
            IdentifierType.EMAIL,
            invitation.recipient_email,
            require_verified=False,
        )

        if user_and_ident is not None:
            found_user, found_ident = user_and_ident
            # If invitation had an intended_user_id, it must match the user owning this email
            if target_user_id is not None and target_user_id != found_user.id:
                # Identifier conflict / hijacking attempt: reject safely
                return None
            user_id = found_user.id
            identifier_id = found_ident.id
        else:
            # No user currently holds this email identifier
            if target_user_id is not None:
                # An intended user was designated; verify they hold this exact email
                user = self._identity.get_user(target_user_id)
                if user is None:
                    return None
                for ident in user.identifiers:
                    if (
                        ident.identifier_type == IdentifierType.EMAIL.value
                        and ident.normalized_value == invitation.recipient_email
                    ):
                        identifier_id = ident.id
                        user_id = user.id
                        break
                # Never fall back to arbitrary first identifier (e.g. phone)
                if identifier_id is None:
                    return None
            else:
                # Provision new unverified user account and email identifier
                user, ident = self._identity.create_user_with_identifier(
                    identifier_type=IdentifierType.EMAIL,
                    raw_identifier=invitation.recipient_email,
                    is_verified=False,
                    is_primary=False,
                )
                user_id = user.id
                identifier_id = ident.id
                invitation.intended_user_id = user_id
                self._session.flush()

        if user_id is None or identifier_id is None:
            return None

        return InvitationTokenData(
            user_id=user_id,
            identifier_id=identifier_id,
            email=invitation.recipient_email,
            is_expired=is_expired,
            is_consumed=is_consumed,
            organization_id=invitation.organization_id,
            branch_id=invitation.branch_id,
            role_code=invitation.intended_role,
            scope_type=invitation.scope_type,
            scope_id=invitation.scope_id,
            expires_at=invitation.expires_at,
            invitation_id=invitation.id,
        )

    def consume_invitation(self, raw_token: str) -> bool:
        """Atomically mark invitation as accepted and activate intended role grant."""
        token_digest = hash_token(raw_token)
        invitation = self._repo.get_invitation_by_token_hash(
            token_digest, for_update=True
        )

        if invitation is None:
            # Backward-compatible fallback for WP5-B legacy invitation tokens
            from app.auth.repository import PasswordResetTokenRepository

            reset_repo = PasswordResetTokenRepository(self._session)
            legacy_token = reset_repo.get_by_hash(token_digest, for_update=True)
            if legacy_token is not None and legacy_token.token_type == "invitation":
                return reset_repo.consume_token(legacy_token)
            return False

        now = _utcnow()
        if invitation.status != InvitationStatus.PENDING.value:
            return False
        if now >= _as_utc(invitation.expires_at):
            return False

        # Fail-closed organization and branch validation
        if self._org_validator is not None:
            if not self._org_validator.is_organization_active(
                invitation.organization_id
            ):
                return False
            if (
                invitation.branch_id is not None
                and not self._org_validator.validate_branch(
                    invitation.branch_id, invitation.organization_id
                )
            ):
                return False

        user_id = invitation.intended_user_id
        if user_id is None:
            user_and_ident = self._identity.find_user_by_identifier(
                IdentifierType.EMAIL,
                invitation.recipient_email,
                require_verified=False,
            )
            if user_and_ident is None:
                return False
            user_id = user_and_ident[0].id
        else:
            # Verify that intended user actually holds the exact email identifier
            user = self._identity.get_user(user_id)
            if user is None:
                return False
            has_matching_email = any(
                ident.identifier_type == IdentifierType.EMAIL.value
                and ident.normalized_value == invitation.recipient_email
                for ident in user.identifiers
            )
            if not has_matching_email:
                return False

        # Mark invitation as accepted
        user_obj = self._identity.get_user(user_id)
        if (
            user_obj is not None
            and not user_obj.full_name
            and invitation.recipient_name
        ):
            user_obj.full_name = invitation.recipient_name

        self._repo.mark_invitation_accepted(
            invitation,
            accepted_by_user_id=user_id,
        )

        # Transactionally activate the intended role grant
        self._identity.grant_role(
            user_id=user_id,
            role_code=invitation.intended_role,
            scope_type=invitation.scope_type,
            scope_id=invitation.scope_id,
            granted_by_user_id=invitation.invited_by_user_id,
        )

        # If role is NGO_OWNER, also record active OrganizationOwner
        if invitation.intended_role == RoleCode.NGO_OWNER.value:
            existing_owner = self._repo.get_owner(invitation.organization_id, user_id)
            if existing_owner is None:
                self._repo.add_owner(
                    organization_id=invitation.organization_id,
                    user_id=user_id,
                    appointed_by_user_id=invitation.invited_by_user_id,
                )

        # Emit audit and outbox event
        self._events.emit_event(
            "organization.admin.invitation_accepted",
            organization_id=invitation.organization_id,
            entity_id=invitation.id,
            actor_user_id=user_id,
            branch_id=invitation.branch_id,
            payload={
                "recipient_email": invitation.recipient_email,
                "role_code": invitation.intended_role,
                "redemption_method": "password_setup",
            },
        )

        self._session.flush()
        return True
