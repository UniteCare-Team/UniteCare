"""Repository layer for NGO Governance, Ownership, and Invitations (WP6-C).

Follows the UniteCare repository pattern: synchronous SQLAlchemy 2.0 select() queries,
explicit flush() for identity generation, and transaction boundaries owned by the caller.
Never calls session.commit() or session.rollback().
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.governance.enums import (
    ApprovalDecision,
    ApprovalMode,
    ApprovalType,
    InvitationStatus,
    MembershipRequestStatus,
    OwnerStatus,
    TransferStatus,
)
from app.governance.models import (
    GovernanceApproval,
    OrganizationAdminInvitation,
    OrganizationGovernanceHistory,
    OrganizationGovernancePolicy,
    OrganizationMembershipRequest,
    OrganizationOutboxEvent,
    OrganizationOwner,
    OwnershipTransferRequest,
)


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class GovernanceRepository:
    """Synchronous repository managing governance persistence operations."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # =========================================================================
    # Organization Owners
    # =========================================================================

    def add_owner(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        is_primary_representative: bool = False,
        appointed_by_user_id: UUID | None = None,
    ) -> OrganizationOwner:
        """Add an owner to the organization."""
        owner = OrganizationOwner(
            organization_id=organization_id,
            user_id=user_id,
            is_primary_representative=is_primary_representative,
            status=OwnerStatus.ACTIVE.value,
            appointed_at=_utcnow(),
            appointed_by_user_id=appointed_by_user_id,
        )
        self._session.add(owner)
        self._session.flush()
        return owner

    def get_owner(
        self,
        organization_id: UUID,
        user_id: UUID,
        *,
        active_only: bool = True,
    ) -> OrganizationOwner | None:
        """Fetch an owner by organization and user UUID."""
        stmt = select(OrganizationOwner).where(
            OrganizationOwner.organization_id == organization_id,
            OrganizationOwner.user_id == user_id,
        )
        if active_only:
            stmt = stmt.where(
                OrganizationOwner.status == OwnerStatus.ACTIVE.value,
                OrganizationOwner.removed_at.is_(None),
            )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_active_owners(
        self,
        organization_id: UUID,
    ) -> Sequence[OrganizationOwner]:
        """Return all active owners for an organization."""
        stmt = (
            select(OrganizationOwner)
            .where(
                OrganizationOwner.organization_id == organization_id,
                OrganizationOwner.status == OwnerStatus.ACTIVE.value,
                OrganizationOwner.removed_at.is_(None),
            )
            .order_by(OrganizationOwner.appointed_at.asc())
        )
        return self._session.execute(stmt).scalars().all()

    def get_all_owners(
        self,
        organization_id: UUID,
    ) -> Sequence[OrganizationOwner]:
        """Return all owners for an organization including historical."""
        stmt = (
            select(OrganizationOwner)
            .where(OrganizationOwner.organization_id == organization_id)
            .order_by(OrganizationOwner.appointed_at.desc())
        )
        return self._session.execute(stmt).scalars().all()

    def count_active_owners(self, organization_id: UUID) -> int:
        """Count active owners for an organization."""
        stmt = (
            select(func.count())
            .select_from(OrganizationOwner)
            .where(
                OrganizationOwner.organization_id == organization_id,
                OrganizationOwner.status == OwnerStatus.ACTIVE.value,
                OrganizationOwner.removed_at.is_(None),
            )
        )
        return self._session.execute(stmt).scalar_one()

    def get_primary_representative(
        self,
        organization_id: UUID,
    ) -> OrganizationOwner | None:
        """Return the current primary representative for an organization."""
        stmt = select(OrganizationOwner).where(
            OrganizationOwner.organization_id == organization_id,
            OrganizationOwner.status == OwnerStatus.ACTIVE.value,
            OrganizationOwner.is_primary_representative.is_(True),
            OrganizationOwner.removed_at.is_(None),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def set_primary_representative(
        self,
        organization_id: UUID,
        user_id: UUID,
    ) -> OrganizationOwner | None:
        """Promote an owner to primary representative, clearing previous primary."""
        owners = self.get_active_owners(organization_id)
        target: OrganizationOwner | None = None
        for o in owners:
            if o.user_id == user_id:
                o.is_primary_representative = True
                target = o
            else:
                o.is_primary_representative = False
        self._session.flush()
        return target

    def remove_owner(
        self,
        owner: OrganizationOwner,
        *,
        removed_by_user_id: UUID | None = None,
        reason: str | None = None,
        status: OwnerStatus = OwnerStatus.REMOVED,
    ) -> OrganizationOwner:
        """Soft-remove or mark transferred an organization owner."""
        owner.status = status.value
        owner.removed_at = _utcnow()
        owner.removed_by_user_id = removed_by_user_id
        owner.removal_reason = reason
        owner.is_primary_representative = False
        self._session.flush()
        return owner

    # =========================================================================
    # Administrator Invitations
    # =========================================================================

    def create_invitation(
        self,
        *,
        organization_id: UUID,
        branch_id: UUID | None,
        recipient_email: str,
        recipient_name: str | None = None,
        intended_user_id: UUID | None,
        intended_role: str,
        scope_type: str,
        scope_id: UUID | None,
        invited_by_user_id: UUID,
        token_hash: str,
        expires_at: datetime,
        personal_message: str | None = None,
    ) -> OrganizationAdminInvitation:
        """Create a new administrator invitation record."""
        invitation = OrganizationAdminInvitation(
            organization_id=organization_id,
            branch_id=branch_id,
            recipient_name=recipient_name.strip()
            if recipient_name and recipient_name.strip()
            else None,
            recipient_email=recipient_email,
            intended_user_id=intended_user_id,
            intended_role=intended_role,
            scope_type=scope_type,
            scope_id=scope_id,
            invited_by_user_id=invited_by_user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            personal_message=personal_message,
            status=InvitationStatus.PENDING.value,
        )
        self._session.add(invitation)
        self._session.flush()
        return invitation

    def get_invitation_by_id(
        self,
        invitation_id: UUID,
    ) -> OrganizationAdminInvitation | None:
        """Look up an invitation by its primary key UUID."""
        stmt = select(OrganizationAdminInvitation).where(
            OrganizationAdminInvitation.id == invitation_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_invitation_by_token_hash(
        self,
        token_hash: str,
        *,
        for_update: bool = False,
    ) -> OrganizationAdminInvitation | None:
        """Look up an invitation by cryptographic token digest."""
        stmt = select(OrganizationAdminInvitation).where(
            OrganizationAdminInvitation.token_hash == token_hash
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def get_active_invitation_by_email(
        self,
        organization_id: UUID,
        recipient_email: str,
    ) -> OrganizationAdminInvitation | None:
        """Look up pending non-expired invitation for an email in an organization."""
        stmt = select(OrganizationAdminInvitation).where(
            OrganizationAdminInvitation.organization_id == organization_id,
            OrganizationAdminInvitation.recipient_email == recipient_email,
            OrganizationAdminInvitation.status == InvitationStatus.PENDING.value,
            OrganizationAdminInvitation.expires_at > _utcnow(),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_invitations(
        self,
        organization_id: UUID,
        *,
        status: InvitationStatus | str | None = None,
        branch_id: UUID | None = None,
    ) -> Sequence[OrganizationAdminInvitation]:
        """List invitations with optional status and branch filtering."""
        stmt = select(OrganizationAdminInvitation).where(
            OrganizationAdminInvitation.organization_id == organization_id
        )
        if status is not None:
            status_val = (
                status.value if isinstance(status, InvitationStatus) else status
            )
            stmt = stmt.where(OrganizationAdminInvitation.status == status_val)
        if branch_id is not None:
            stmt = stmt.where(OrganizationAdminInvitation.branch_id == branch_id)
        stmt = stmt.order_by(OrganizationAdminInvitation.created_at.desc())
        return self._session.execute(stmt).scalars().all()

    def update_invitation_token(
        self,
        invitation: OrganizationAdminInvitation,
        *,
        new_token_hash: str,
        new_expires_at: datetime,
    ) -> OrganizationAdminInvitation:
        """Rotate token and refresh expiration for invitation resend."""
        invitation.token_hash = new_token_hash
        invitation.expires_at = new_expires_at
        invitation.status = InvitationStatus.PENDING.value
        invitation.resend_count += 1
        invitation.last_resent_at = _utcnow()
        self._session.flush()
        return invitation

    def mark_invitation_accepted(
        self,
        invitation: OrganizationAdminInvitation,
        *,
        accepted_by_user_id: UUID,
    ) -> OrganizationAdminInvitation:
        """Atomically mark an invitation as accepted."""
        invitation.status = InvitationStatus.ACCEPTED.value
        invitation.accepted_at = _utcnow()
        invitation.accepted_by_user_id = accepted_by_user_id
        self._session.flush()
        return invitation

    def revoke_invitation(
        self,
        invitation: OrganizationAdminInvitation,
        *,
        revoked_by_user_id: UUID,
        reason: str | None = None,
    ) -> OrganizationAdminInvitation:
        """Mark an invitation as revoked."""
        invitation.status = InvitationStatus.REVOKED.value
        invitation.revoked_at = _utcnow()
        invitation.revoked_by_user_id = revoked_by_user_id
        invitation.revocation_reason = reason
        self._session.flush()
        return invitation

    def reject_invitation(
        self,
        invitation: OrganizationAdminInvitation,
    ) -> OrganizationAdminInvitation:
        """Mark an invitation as rejected/declined by the recipient."""
        invitation.status = InvitationStatus.REJECTED.value
        invitation.rejected_at = _utcnow()
        self._session.flush()
        return invitation

    # =========================================================================
    # Organization Membership Requests (Path A)
    # =========================================================================

    def create_membership_request(
        self,
        *,
        organization_id: UUID,
        applicant_user_id: UUID,
        applicant_full_name: str,
        applicant_email: str,
        applicant_phone: str | None = None,
        requested_role: str = "volunteer",
        branch_id: UUID | None = None,
        scope_type: str = "organization",
        scope_id: UUID | None = None,
        message: str | None = None,
    ) -> OrganizationMembershipRequest:
        """Persist a new pending membership request for an existing NGO."""
        req = OrganizationMembershipRequest(
            organization_id=organization_id,
            applicant_user_id=applicant_user_id,
            branch_id=branch_id,
            applicant_full_name=applicant_full_name.strip(),
            applicant_email=applicant_email.strip().lower(),
            applicant_phone=applicant_phone.strip()
            if applicant_phone and applicant_phone.strip()
            else None,
            requested_role=requested_role,
            scope_type=scope_type,
            scope_id=scope_id or organization_id,
            message=message.strip() if message and message.strip() else None,
            status=MembershipRequestStatus.PENDING.value,
        )
        self._session.add(req)
        self._session.flush()
        return req

    def get_membership_request_by_id(
        self,
        request_id: UUID,
        *,
        for_update: bool = False,
    ) -> OrganizationMembershipRequest | None:
        """Look up a membership request by its UUID."""
        stmt = select(OrganizationMembershipRequest).where(
            OrganizationMembershipRequest.id == request_id
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def get_pending_membership_request(
        self,
        organization_id: UUID,
        applicant_user_id: UUID,
    ) -> OrganizationMembershipRequest | None:
        """Look up an active pending membership request for (organization_id, applicant_user_id)."""
        stmt = select(OrganizationMembershipRequest).where(
            OrganizationMembershipRequest.organization_id == organization_id,
            OrganizationMembershipRequest.applicant_user_id == applicant_user_id,
            OrganizationMembershipRequest.status
            == MembershipRequestStatus.PENDING.value,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_membership_requests_by_organization(
        self,
        organization_id: UUID,
        *,
        status: str | None = None,
    ) -> Sequence[OrganizationMembershipRequest]:
        """List membership requests for an organization ordered newest first."""
        stmt = select(OrganizationMembershipRequest).where(
            OrganizationMembershipRequest.organization_id == organization_id
        )
        if status is not None and status.strip():
            stmt = stmt.where(
                OrganizationMembershipRequest.status == status.strip().lower()
            )
        stmt = stmt.order_by(OrganizationMembershipRequest.created_at.desc())
        return self._session.execute(stmt).scalars().all()

    def list_membership_requests_by_user(
        self,
        applicant_user_id: UUID,
    ) -> Sequence[OrganizationMembershipRequest]:
        """List all membership requests submitted by a user ordered newest first."""
        stmt = (
            select(OrganizationMembershipRequest)
            .where(OrganizationMembershipRequest.applicant_user_id == applicant_user_id)
            .order_by(OrganizationMembershipRequest.created_at.desc())
        )
        return self._session.execute(stmt).scalars().all()

    # =========================================================================
    # Ownership Transfers & Approvals
    # =========================================================================

    def create_transfer_request(
        self,
        *,
        organization_id: UUID,
        current_owner_id: UUID,
        proposed_owner_id: UUID,
        reason: str,
        policy_version: int,
        approval_mode: ApprovalMode,
        required_approvals: int,
        initial_status: TransferStatus = TransferStatus.SUBMITTED,
    ) -> OwnershipTransferRequest:
        """Create an ownership transfer request workflow."""
        req = OwnershipTransferRequest(
            organization_id=organization_id,
            current_owner_id=current_owner_id,
            proposed_owner_id=proposed_owner_id,
            reason=reason,
            policy_version=policy_version,
            approval_mode=approval_mode.value,
            required_approvals=required_approvals,
            current_approval_count=0,
            status=initial_status.value,
        )
        self._session.add(req)
        self._session.flush()
        return req

    def get_transfer_request_by_id(
        self,
        transfer_id: UUID,
    ) -> OwnershipTransferRequest | None:
        """Fetch transfer request by UUID."""
        stmt = select(OwnershipTransferRequest).where(
            OwnershipTransferRequest.id == transfer_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_transfer_requests(
        self,
        organization_id: UUID,
        *,
        status: TransferStatus | str | None = None,
    ) -> Sequence[OwnershipTransferRequest]:
        """List transfer requests for an organization."""
        stmt = select(OwnershipTransferRequest).where(
            OwnershipTransferRequest.organization_id == organization_id
        )
        if status is not None:
            status_val = status.value if isinstance(status, TransferStatus) else status
            stmt = stmt.where(OwnershipTransferRequest.status == status_val)
        stmt = stmt.order_by(OwnershipTransferRequest.created_at.desc())
        return self._session.execute(stmt).scalars().all()

    def add_approval(
        self,
        *,
        transfer_request_id: UUID,
        approval_type: ApprovalType,
        approver_user_id: UUID,
        decision: ApprovalDecision = ApprovalDecision.PENDING,
        comments: str | None = None,
    ) -> GovernanceApproval:
        """Create an approval record attached to a transfer request."""
        approval = GovernanceApproval(
            transfer_request_id=transfer_request_id,
            approval_type=approval_type.value,
            approver_user_id=approver_user_id,
            decision=decision.value,
            comments=comments,
            decided_at=_utcnow() if decision != ApprovalDecision.PENDING else None,
        )
        self._session.add(approval)
        self._session.flush()
        return approval

    def get_approvals_for_request(
        self,
        transfer_request_id: UUID,
    ) -> Sequence[GovernanceApproval]:
        """Return all approval decisions recorded for a transfer request."""
        stmt = (
            select(GovernanceApproval)
            .where(GovernanceApproval.transfer_request_id == transfer_request_id)
            .order_by(GovernanceApproval.created_at.asc())
        )
        return self._session.execute(stmt).scalars().all()

    def get_approval_by_request_and_user(
        self,
        transfer_request_id: UUID,
        approver_user_id: UUID,
    ) -> GovernanceApproval | None:
        """Look up existing approval entry for an approver."""
        stmt = select(GovernanceApproval).where(
            GovernanceApproval.transfer_request_id == transfer_request_id,
            GovernanceApproval.approver_user_id == approver_user_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def update_transfer_status(
        self,
        transfer: OwnershipTransferRequest,
        new_status: TransferStatus,
        *,
        rejection_reason: str | None = None,
    ) -> OwnershipTransferRequest:
        """Update transfer lifecycle status."""
        transfer.status = new_status.value
        if new_status == TransferStatus.COMPLETED:
            transfer.completed_at = _utcnow()
        elif new_status == TransferStatus.REJECTED:
            transfer.rejected_at = _utcnow()
            transfer.rejection_reason = rejection_reason
        self._session.flush()
        return transfer

    # =========================================================================
    # Governance Policies
    # =========================================================================

    def get_active_policy(
        self,
        organization_id: UUID,
    ) -> OrganizationGovernancePolicy | None:
        """Fetch the active governance policy for an organization."""
        stmt = select(OrganizationGovernancePolicy).where(
            OrganizationGovernancePolicy.organization_id == organization_id,
            OrganizationGovernancePolicy.is_active.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def upsert_policy(
        self,
        *,
        organization_id: UUID,
        approval_mode: ApprovalMode = ApprovalMode.SINGLE_APPROVER,
        quorum_percentage: int | None = None,
        min_approvers: int = 1,
        require_platform_admin_approval: bool = True,
    ) -> OrganizationGovernancePolicy:
        """Create or update governance policy with incremented version."""
        current = self.get_active_policy(organization_id)
        next_version = 1
        if current is not None:
            current.is_active = False
            next_version = current.policy_version + 1
            self._session.flush()

        policy = OrganizationGovernancePolicy(
            organization_id=organization_id,
            policy_version=next_version,
            approval_mode=approval_mode.value,
            quorum_percentage=quorum_percentage,
            min_approvers=min_approvers,
            require_platform_admin_approval=require_platform_admin_approval,
            is_active=True,
        )
        self._session.add(policy)
        self._session.flush()
        return policy

    # =========================================================================
    # Audit History & Outbox
    # =========================================================================

    def record_history(
        self,
        *,
        organization_id: UUID,
        event_type: str,
        actor_user_id: UUID | None = None,
        target_user_id: UUID | None = None,
        details: dict[str, object] | None = None,
    ) -> OrganizationGovernanceHistory:
        """Append an immutable audit entry."""
        entry = OrganizationGovernanceHistory(
            organization_id=organization_id,
            event_type=event_type,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            details=json.dumps(details, default=str) if details else None,
        )
        self._session.add(entry)
        self._session.flush()
        return entry

    def list_history(
        self,
        organization_id: UUID,
        *,
        limit: int = 50,
    ) -> Sequence[OrganizationGovernanceHistory]:
        """Fetch chronological governance history for an organization."""
        stmt = (
            select(OrganizationGovernanceHistory)
            .where(OrganizationGovernanceHistory.organization_id == organization_id)
            .order_by(OrganizationGovernanceHistory.created_at.desc())
            .limit(limit)
        )
        return self._session.execute(stmt).scalars().all()

    def enqueue_outbox_event(
        self,
        *,
        event_name: str,
        organization_id: UUID,
        entity_id: UUID,
        payload: dict[str, object],
        schema_version: str = "1.0",
        branch_id: UUID | None = None,
        actor_user_id: UUID | None = None,
        correlation_id: str | None = None,
    ) -> OrganizationOutboxEvent:
        """Enqueue an event in the transactional outbox table."""
        event = OrganizationOutboxEvent(
            event_name=event_name,
            schema_version=schema_version,
            organization_id=organization_id,
            branch_id=branch_id,
            entity_id=entity_id,
            actor_user_id=actor_user_id,
            correlation_id=correlation_id,
            payload=json.dumps(payload, default=str),
            status="pending",
        )
        self._session.add(event)
        self._session.flush()
        return event

    def list_pending_outbox_events(
        self,
        *,
        limit: int = 50,
    ) -> Sequence[OrganizationOutboxEvent]:
        """Return pending outbox events for delivery."""
        stmt = (
            select(OrganizationOutboxEvent)
            .where(OrganizationOutboxEvent.status == "pending")
            .order_by(OrganizationOutboxEvent.created_at.asc())
            .limit(limit)
        )
        return self._session.execute(stmt).scalars().all()

    def mark_outbox_event_delivered(
        self,
        event_id: UUID,
    ) -> None:
        """Mark an outbox event as delivered."""
        stmt = select(OrganizationOutboxEvent).where(
            OrganizationOutboxEvent.id == event_id
        )
        event = self._session.execute(stmt).scalar_one_or_none()
        if event is not None:
            event.status = "delivered"
            event.delivered_at = _utcnow()
            self._session.flush()
