"""Shared eligibility rules for unverified-email password authentication and sessions.

Keeps account creation, authentication, email ownership verification, NGO organization
approval, and NGO membership approval cleanly separated without weakening verification
requirements for Platform Administrators, invited administrators, or sensitive recovery flows.
"""

from uuid import UUID

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.identity.enums import IdentifierType, RoleCode
from app.identity.models import UserAccount, UserIdentifier

_STRICTLY_VERIFIED_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.PLATFORM_ADMIN,
        RoleCode.GOVERNMENT_DISTRICT,
        RoleCode.GOVERNMENT_STATE,
        RoleCode.GOVERNMENT_CENTRAL,
    }
)

_ELIGIBLE_APPROVED_APPLICANT_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.FINANCE_MANAGER,
        RoleCode.NEEDS_OFFICER,
        RoleCode.FIELD_COORDINATOR,
    }
)

_ELIGIBLE_MEMBERSHIP_ROLES: frozenset[RoleCode] = (
    _ELIGIBLE_APPROVED_APPLICANT_ROLES | frozenset({RoleCode.VOLUNTEER})
)


def _has_pending_invitation(
    session: Session,
    inspector,
    user_id: UUID,
    normalized_email: str,
) -> bool:
    """Return True if user or email has an unconsumed pending administrator invitation."""
    if inspector is None or inspector.has_table("password_reset_tokens"):
        from app.auth.models import PasswordResetToken

        has_pending_invite_token = (
            session.execute(
                select(PasswordResetToken.id)
                .where(PasswordResetToken.user_id == user_id)
                .where(PasswordResetToken.token_type == "invitation")
                .where(PasswordResetToken.consumed_at.is_(None))
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        if has_pending_invite_token:
            return True

    if inspector is None or inspector.has_table("organization_admin_invitations"):
        from app.governance.enums import InvitationStatus
        from app.governance.models import OrganizationAdminInvitation

        has_pending_admin_invite = (
            session.execute(
                select(OrganizationAdminInvitation.id)
                .where(
                    OrganizationAdminInvitation.status == InvitationStatus.PENDING.value
                )
                .where(
                    or_(
                        OrganizationAdminInvitation.intended_user_id == user_id,
                        OrganizationAdminInvitation.recipient_email == normalized_email,
                    )
                )
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        if has_pending_admin_invite:
            return True

    return False


def has_approved_membership_password_role(
    session: Session,
    user_id: UUID,
    user_roles: frozenset[RoleCode],
) -> bool:
    """Return True when a user holding NGO membership roles (e.g. NEEDS_OFFICER,
    FIELD_COORDINATOR, VOLUNTEER, or NGO staff roles) was approved via an NGO
    membership request (Path A) and is eligible for password login."""
    if (
        not user_roles
        or bool(user_roles & _STRICTLY_VERIFIED_ROLES)
        or not (user_roles & _ELIGIBLE_MEMBERSHIP_ROLES)
    ):
        return False

    inspector = sa_inspect(session.connection())
    if not inspector.has_table("organization_membership_requests"):
        return False

    from app.governance.enums import MembershipRequestStatus
    from app.governance.models import OrganizationMembershipRequest

    return (
        session.execute(
            select(OrganizationMembershipRequest.id)
            .where(OrganizationMembershipRequest.applicant_user_id == user_id)
            .where(
                OrganizationMembershipRequest.status
                == MembershipRequestStatus.APPROVED.value
            )
            .limit(1)
        ).scalar_one_or_none()
        is not None
    )


def is_unverified_email_login_eligible(
    session: Session,
    user: UserAccount,
    identifier: UserIdentifier,
    user_roles: frozenset[RoleCode],
) -> bool:
    """Return True strictly when an unverified email identifier may authenticate via password.

    Permitted cases:
    1. Role-less self-registered account (ACTIVE/RESTRICTED, zero active role grants,
       no pending administrator invitation) — e.g. applicant or pending Path A requester.
    2. Self-registered initial administrator / founder of an NGO onboarding application
       (OrganizationApplication exists for applicant_user_id == user.id in pending,
       correction_requested, approved, or rejected state) holding eligible NGO roles.
    3. Self-registered Path A member whose OrganizationMembershipRequest was approved by
       an NGO administrator while their email ownership remains accurately unverified.

    Strictly denied cases:
    - Non-email identifiers (mobile OTP always requires verified phone).
    - Blocked account statuses (SUSPENDED, DEACTIVATED, BANNED).
    - Any account holding PLATFORM_ADMIN (always requires verified email + AAL2 MFA).
    - Unverified seeded/invited NGO administrators who do not have an onboarding
      application or approved membership request (or who still have a pending invitation).
    """
    if identifier.is_verified:
        return True

    if identifier.identifier_type != IdentifierType.EMAIL.value:
        return False

    if not user.account_status.allows_authentication:
        return False

    if user_roles & _STRICTLY_VERIFIED_ROLES:
        return False

    inspector = sa_inspect(session.connection())

    if _has_pending_invitation(
        session, inspector, user.id, identifier.normalized_value
    ):
        return False

    if not user_roles:
        return True

    if not (user_roles & _ELIGIBLE_MEMBERSHIP_ROLES):
        return False

    # Case 2: Initial administrator / applicant of an NGO onboarding application (Path B)
    if bool(user_roles & _ELIGIBLE_APPROVED_APPLICANT_ROLES) and (
        inspector is None or inspector.has_table("organization_applications")
    ):
        from app.onboarding.models import OrganizationApplication

        has_onboarding_application = (
            session.execute(
                select(OrganizationApplication.id)
                .where(OrganizationApplication.applicant_user_id == user.id)
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        if has_onboarding_application:
            return True

        if inspector is None or (
            inspector.has_table("organization_owners")
            and inspector.has_table("organizations")
        ):
            from app.governance.enums import OwnerStatus
            from app.governance.models import OrganizationOwner

            has_linked_application_owner = (
                session.execute(
                    select(OrganizationOwner.id)
                    .join(
                        OrganizationApplication,
                        OrganizationApplication.organization_id
                        == OrganizationOwner.organization_id,
                    )
                    .where(OrganizationOwner.user_id == user.id)
                    .where(OrganizationOwner.status == OwnerStatus.ACTIVE.value)
                    .limit(1)
                ).scalar_one_or_none()
                is not None
            )
            if has_linked_application_owner:
                return True

    # Case 3: Approved Path A membership applicant
    return has_approved_membership_password_role(session, user.id, user_roles)
