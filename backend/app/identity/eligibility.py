"""Shared eligibility rules for unverified-email password authentication and sessions.

Keeps applicant account creation, authentication, email ownership verification, and
NGO application approval cleanly separated without weakening verification requirements
for Platform Administrators, invited administrators, or sensitive recovery flows.
"""

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.identity.enums import IdentifierType, RoleCode
from app.identity.models import UserAccount, UserIdentifier

_ELIGIBLE_APPROVED_APPLICANT_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.FINANCE_MANAGER,
    }
)


def is_unverified_email_login_eligible(
    session: Session,
    user: UserAccount,
    identifier: UserIdentifier,
    user_roles: frozenset[RoleCode],
) -> bool:
    """Return True strictly when an unverified email identifier may authenticate via password.

    Permitted cases:
    1. Role-less self-registered NGO onboarding applicant (ACTIVE/RESTRICTED, zero active
       role grants, no pending administrator invitation).
    2. Self-registered applicant whose NGO application was formally approved by a Platform
       Administrator (granting eligible non-Platform-Admin NGO roles such as NGO_OWNER)
       while their email ownership remains accurately recorded as unverified.

    Strictly denied cases:
    - Non-email identifiers (mobile OTP always requires verified phone).
    - Blocked account statuses (SUSPENDED, DEACTIVATED, BANNED).
    - Any account holding PLATFORM_ADMIN (always requires verified email + AAL2 MFA).
    - Non-password roles (VOLUNTEER, DONOR, FIELD_REPORTER, etc.).
    - Unverified seeded/invited NGO administrators who do not have an approved onboarding
      application (or who still have a pending invitation).
    """
    if identifier.is_verified:
        return True

    if identifier.identifier_type != IdentifierType.EMAIL.value:
        return False

    if not user.account_status.allows_authentication:
        return False

    if RoleCode.PLATFORM_ADMIN in user_roles:
        return False

    bind = session.get_bind()
    inspector = sa_inspect(bind) if bind is not None else None

    if not user_roles:
        if inspector is None or inspector.has_table("password_reset_tokens"):
            from app.auth.models import PasswordResetToken

            has_pending_invite_token = (
                session.execute(
                    select(PasswordResetToken.id)
                    .where(PasswordResetToken.user_id == user.id)
                    .where(PasswordResetToken.token_type == "invitation")
                    .where(PasswordResetToken.consumed_at.is_(None))
                    .limit(1)
                ).scalar_one_or_none()
                is not None
            )
            if has_pending_invite_token:
                return False

        if inspector is None or inspector.has_table("organization_admin_invitations"):
            from app.governance.enums import InvitationStatus
            from app.governance.models import OrganizationAdminInvitation

            has_pending_admin_invite = (
                session.execute(
                    select(OrganizationAdminInvitation.id)
                    .where(
                        OrganizationAdminInvitation.status
                        == InvitationStatus.PENDING.value
                    )
                    .where(
                        or_(
                            OrganizationAdminInvitation.intended_user_id == user.id,
                            OrganizationAdminInvitation.recipient_email
                            == identifier.normalized_value,
                        )
                    )
                    .limit(1)
                ).scalar_one_or_none()
                is not None
            )
            if has_pending_admin_invite:
                return False

        return True

    if not (user_roles <= _ELIGIBLE_APPROVED_APPLICANT_ROLES):
        return False

    if inspector is not None and not inspector.has_table("organization_applications"):
        return False

    from app.onboarding.enums import ApplicationStatus
    from app.onboarding.models import OrganizationApplication

    has_approved_application = (
        session.execute(
            select(OrganizationApplication.id)
            .where(OrganizationApplication.applicant_user_id == user.id)
            .where(OrganizationApplication.status == ApplicationStatus.APPROVED.value)
            .limit(1)
        ).scalar_one_or_none()
        is not None
    )
    return has_approved_application
