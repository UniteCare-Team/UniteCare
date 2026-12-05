"""Domain service for WP5-B email/password authentication.

Orchestrates:
- Email normalization via WP5-A normalizers.
- Identifier resolution, verification checks, and account status checks via WP5-A IdentityService.
- Password-login role eligibility enforcement.
- Scope validation against active role grants.
- Constant-time Argon2id password verification and dummy hash verification on failed paths.
- Automatic Argon2id rehashing on parameter updates.
- Outcome determination: AAL1 AuthenticatedPrincipal for NGO Admins vs MfaRequired for Platform Admins.
- Zero session or transaction management: transactions remain caller-owned.
"""

from typing import Final

from sqlalchemy.orm import Session

from app.auth.contracts import MfaRequired, PasswordAuthCompleted, PasswordAuthResult
from app.auth.exceptions import InvalidCredentialsError
from app.auth.repository import PasswordCredentialRepository
from app.auth.security import PasswordHasher
from app.identity import (
    AccountStatusBlockedError,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    IdentityService,
    InvalidIdentifierError,
    RoleCode,
    ScopeContext,
    normalize_email,
)
from app.identity.eligibility import (
    has_approved_membership_password_role,
    is_unverified_email_login_eligible,
)

PASSWORD_LOGIN_ALLOWED_ROLES: Final[frozenset[RoleCode]] = frozenset(
    {
        RoleCode.PLATFORM_ADMIN,
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.FINANCE_MANAGER,
        RoleCode.NEEDS_OFFICER,
        RoleCode.FIELD_COORDINATOR,
    }
)


class PasswordAuthService:
    """Orchestrates email/password authentication, eligibility, and outcome determination."""

    def __init__(
        self,
        session: Session,
        identity_service: IdentityService,
        password_repo: PasswordCredentialRepository,
        password_hasher: PasswordHasher,
    ) -> None:
        self._session = session
        self._identity_service = identity_service
        self._password_repo = password_repo
        self._password_hasher = password_hasher

    def authenticate_with_password(
        self,
        email: str,
        password: str,
        *,
        requested_scope: ScopeContext | None = None,
    ) -> PasswordAuthResult:
        """Authenticate user by email and password, returning internal outcome.

        Raises:
            InvalidCredentialsError: On any failure (invalid format, unknown, unverified,
                blocked, ineligible role, missing credential, invalid scope, wrong password)
                with constant-time dummy verification executed on unverified paths.
        """
        # 1. Normalize email
        try:
            cleaned_email = normalize_email(email)
        except InvalidIdentifierError:
            self._password_hasher.verify_dummy(password)
            raise InvalidCredentialsError(internal_reason="invalid_email_format")

        # 2. Find email identifier (verified required for privileged accounts; unverified
        # self-registered NGO applicants are permitted when eligible below)
        user_ident = self._identity_service.find_user_by_identifier(
            IdentifierType.EMAIL,
            cleaned_email,
            require_verified=False,
        )
        if user_ident is None:
            self._password_hasher.verify_dummy(password)
            raise InvalidCredentialsError(
                internal_reason="email_not_found_or_unverified"
            )

        user, identifier = user_ident

        # 3. Check account eligibility (blocked accounts cannot authenticate)
        try:
            self._identity_service.ensure_account_can_authenticate(user)
        except AccountStatusBlockedError:
            self._password_hasher.verify_dummy(password)
            raise InvalidCredentialsError(internal_reason="account_blocked")

        # 4. Retrieve active role grants
        grants = self._identity_service.list_role_grants(user.id)
        user_roles = frozenset(g.role_code for g in grants)

        # 4b. Enforce verified-email requirement for privileged / invited accounts while
        # permitting self-registered NGO applicants (and approved onboarding NGO owners)
        # to authenticate without falsifying email verification state.
        if not identifier.is_verified and not is_unverified_email_login_eligible(
            self._session, user, identifier, user_roles
        ):
            self._password_hasher.verify_dummy(password)
            raise InvalidCredentialsError(
                internal_reason="email_not_found_or_unverified"
            )

        # 5. Check password-login role eligibility
        # Users possessing role grants must hold at least one administrative password role
        # or an approved NGO membership role from Path A.
        # Role-less authenticated accounts (e.g. newly registered NGO onboarding applicants)
        # are permitted to authenticate to access the onboarding portal.
        if (
            user_roles
            and not (user_roles & PASSWORD_LOGIN_ALLOWED_ROLES)
            and not has_approved_membership_password_role(
                self._session, user.id, user_roles
            )
        ):
            self._password_hasher.verify_dummy(password)
            raise InvalidCredentialsError(internal_reason="ineligible_role")

        # 6. Validate supplied requested scopes against active role grants
        if requested_scope is not None:
            # The requested scope must match an active grant holding an eligible password role
            matching_scope = any(
                g.scope == requested_scope
                and g.role_code in PASSWORD_LOGIN_ALLOWED_ROLES
                for g in grants
            )
            if not matching_scope:
                self._password_hasher.verify_dummy(password)
                raise InvalidCredentialsError(internal_reason="invalid_requested_scope")

        # 7. Retrieve the stored password credential
        cred = self._password_repo.get_password_credential(user.id)
        if cred is None:
            self._password_hasher.verify_dummy(password)
            raise InvalidCredentialsError(internal_reason="missing_password_credential")

        # 8. Verify the supplied password
        if not self._password_hasher.verify(cred.password_hash, password):
            raise InvalidCredentialsError(internal_reason="password_mismatch")

        # 9. Rehash if parameters have evolved
        if self._password_hasher.needs_rehash(cred.password_hash):
            new_hash = self._password_hasher.hash(password)
            self._password_repo.update_password_hash(user.id, new_hash)

        # 10. Produce appropriate authentication outcome
        # If user holds ANY active PLATFORM_ADMIN grant, mandatory MFA is triggered
        if RoleCode.PLATFORM_ADMIN in user_roles:
            return MfaRequired(
                user_id=user.id,
                verified_identifier_id=identifier.id,
            )

        # For eligible non-Platform-Admin NGO administrators and applicants, construct AuthenticatedPrincipal
        principal = self._identity_service.build_authenticated_principal(
            user_id=user.id,
            auth_method=AuthMethod.PASSWORD,
            assurance_level=AuthAssuranceLevel.AAL1,
            mfa_verified=False,
            verified_identifier=identifier,
            active_scope=requested_scope,
            allow_unverified_identifier=not identifier.is_verified,
        )
        return PasswordAuthCompleted(principal=principal)
