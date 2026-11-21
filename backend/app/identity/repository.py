"""Repository layer for WP5-A canonical identity persistence.

Strict transaction boundary rule:
- Accepts a caller-supplied synchronous SQLAlchemy Session.
- Never calls commit(), rollback(), or close() on the outer session.
- Uses flush() (and nested savepoints on duplicate-sensitive inserts) so
  transaction ownership remains strictly in the application/service layer.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.identity.enums import AccountStatus, IdentifierType, RoleCode, ScopeType
from app.identity.exceptions import (
    DuplicateIdentifierError,
    DuplicateRoleGrantError,
    IdentifierNotVerifiedError,
)
from app.identity.models import UserAccount, UserIdentifier, UserRoleGrant


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def _is_unique_violation(
    exc: IntegrityError,
    expected_targets: tuple[str, ...] = (),
) -> bool:
    """Determine whether an IntegrityError is a recognized uniqueness violation.

    Safely differentiates unique constraint / index violations from foreign key,
    check constraint, and not-null violations across supported drivers (Psycopg 3
    for PostgreSQL, sqlite3 for tests).
    """
    orig = getattr(exc, "orig", None)
    if orig is not None:
        # 1. PostgreSQL / Psycopg 3 via SQLSTATE
        sqlstate = getattr(orig, "sqlstate", None)
        if sqlstate is not None:
            # 23505 is PostgreSQL unique_violation
            if sqlstate != "23505":
                return False
            if expected_targets:
                diag = getattr(orig, "diag", None)
                c_name = getattr(diag, "constraint_name", None) if diag else None
                if c_name is not None and not any(
                    target in c_name for target in expected_targets
                ):
                    return False
            return True

        # 2. SQLite via sqlite_errorname / sqlite_errorcode
        sqlite_name = getattr(orig, "sqlite_errorname", None)
        if sqlite_name is not None:
            # SQLITE_CONSTRAINT_UNIQUE corresponds to uniqueness violations
            if sqlite_name != "SQLITE_CONSTRAINT_UNIQUE":
                return False
            if expected_targets:
                msg = str(orig)
                return any(target in msg for target in expected_targets)
            return True

    # 3. String-based fallback for generic / wrapped DBAPI exceptions
    msg = str(exc).lower()
    if any(
        k in msg for k in ("foreign key", "foreignkey", "check constraint", "not null")
    ):
        return False
    if "unique" in msg or "duplicate" in msg:
        if expected_targets:
            return any(target.lower() in msg for target in expected_targets)
        return True
    return False


class IdentityRepository:
    """Synchronous SQLAlchemy repository for identity-owned tables."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # User Account Operations
    # ------------------------------------------------------------------

    def create_user(
        self,
        *,
        status: AccountStatus = AccountStatus.ACTIVE,
        status_reason: str | None = None,
        full_name: str | None = None,
        now: datetime | None = None,
    ) -> UserAccount:
        """Create and flush a new canonical UserAccount row."""
        timestamp = now or _utcnow()
        cleaned_name = full_name.strip() if full_name and full_name.strip() else None
        user = UserAccount(
            full_name=cleaned_name,
            status=status.value,
            status_changed_at=timestamp,
            status_reason=status_reason,
            created_at=timestamp,
            updated_at=timestamp,
        )
        self._session.add(user)
        self._session.flush()
        return user

    def get_user_by_id(
        self,
        user_id: UUID,
        *,
        include_identifiers: bool = False,
        include_grants: bool = False,
    ) -> UserAccount | None:
        """Fetch a canonical UserAccount by internal UUID."""
        stmt = select(UserAccount).where(UserAccount.id == user_id)
        if include_identifiers:
            stmt = stmt.options(selectinload(UserAccount.identifiers))
        if include_grants:
            stmt = stmt.options(selectinload(UserAccount.role_grants))
        return self._session.scalars(stmt).first()

    def update_user_status(
        self,
        user: UserAccount,
        new_status: AccountStatus,
        *,
        changed_at: datetime | None = None,
        reason: str | None = None,
    ) -> UserAccount:
        """Update an account's lifecycle status while preserving history timestamps."""
        timestamp = changed_at or _utcnow()
        user.status = new_status.value
        user.status_changed_at = timestamp
        user.status_reason = reason
        user.updated_at = timestamp
        self._session.flush()
        return user

    # ------------------------------------------------------------------
    # Login Identifier Operations
    # ------------------------------------------------------------------

    def get_identifier(
        self,
        identifier_type: IdentifierType,
        normalized_value: str,
    ) -> UserIdentifier | None:
        """Look up a UserIdentifier by normalized (type, value)."""
        stmt = (
            select(UserIdentifier)
            .where(
                UserIdentifier.identifier_type == identifier_type.value,
                UserIdentifier.normalized_value == normalized_value,
            )
            .options(selectinload(UserIdentifier.user))
        )
        return self._session.scalars(stmt).first()

    def get_identifier_by_id(self, identifier_id: UUID) -> UserIdentifier | None:
        """Look up a UserIdentifier by its UUID primary key."""
        stmt = (
            select(UserIdentifier)
            .where(UserIdentifier.id == identifier_id)
            .options(selectinload(UserIdentifier.user))
        )
        return self._session.scalars(stmt).first()

    def get_user_by_identifier(
        self,
        identifier_type: IdentifierType,
        normalized_value: str,
        *,
        verified_only: bool = False,
    ) -> UserAccount | None:
        """Look up a canonical UserAccount by normalized login identifier."""
        stmt = (
            select(UserAccount)
            .join(UserIdentifier, UserIdentifier.user_id == UserAccount.id)
            .where(
                UserIdentifier.identifier_type == identifier_type.value,
                UserIdentifier.normalized_value == normalized_value,
            )
        )
        if verified_only:
            stmt = stmt.where(UserIdentifier.is_verified.is_(True))
        return self._session.scalars(stmt).first()

    def list_user_identifiers(
        self,
        user_id: UUID,
        *,
        identifier_type: IdentifierType | None = None,
        verified_only: bool = False,
    ) -> list[UserIdentifier]:
        """List login identifiers associated with a user."""
        stmt = select(UserIdentifier).where(UserIdentifier.user_id == user_id)
        if identifier_type is not None:
            stmt = stmt.where(UserIdentifier.identifier_type == identifier_type.value)
        if verified_only:
            stmt = stmt.where(UserIdentifier.is_verified.is_(True))
        stmt = stmt.order_by(
            UserIdentifier.is_primary.desc(),
            UserIdentifier.created_at.asc(),
        )
        return list(self._session.scalars(stmt).all())

    def add_identifier(
        self,
        user_id: UUID,
        identifier_type: IdentifierType,
        normalized_value: str,
        *,
        is_verified: bool = False,
        verified_at: datetime | None = None,
        is_primary: bool = False,
        now: datetime | None = None,
    ) -> UserIdentifier:
        """Attach a normalized login identifier to a user account.

        Raises:
            IdentifierNotVerifiedError: If is_primary is True while unverified.
            DuplicateIdentifierError: If (identifier_type, normalized_value) is already claimed.
        """
        if is_primary and not is_verified:
            raise IdentifierNotVerifiedError(
                "An unverified identifier cannot be marked as primary."
            )

        timestamp = now or _utcnow()
        resolved_verified_at = (verified_at or timestamp) if is_verified else None

        identifier = UserIdentifier(
            user_id=user_id,
            identifier_type=identifier_type.value,
            normalized_value=normalized_value,
            is_verified=is_verified,
            verified_at=resolved_verified_at,
            is_primary=is_primary,
            created_at=timestamp,
            updated_at=timestamp,
        )
        try:
            with self._session.begin_nested():
                if is_primary:
                    self._clear_primary_for_type(
                        user_id, identifier_type, now=timestamp
                    )
                self._session.add(identifier)
                self._session.flush()
        except IntegrityError as exc:
            if _is_unique_violation(
                exc,
                (
                    "uq_user_identifiers_type_value",
                    "ix_user_identifiers_primary",
                    "user_identifiers.identifier_type, user_identifiers.normalized_value",
                    "user_identifiers.user_id, user_identifiers.identifier_type",
                ),
            ):
                raise DuplicateIdentifierError(
                    f"Login identifier of type '{identifier_type.value}' is already registered."
                ) from exc
            raise
        return identifier

    def mark_identifier_verified(
        self,
        identifier: UserIdentifier,
        *,
        verified_at: datetime | None = None,
        make_primary: bool = False,
    ) -> UserIdentifier:
        """Mark an identifier as verified and optionally promote it to primary."""
        timestamp = verified_at or _utcnow()
        if not identifier.is_verified:
            identifier.is_verified = True
            identifier.verified_at = timestamp
        elif identifier.verified_at is None:
            identifier.verified_at = timestamp

        if make_primary and not identifier.is_primary:
            self._clear_primary_for_type(
                identifier.user_id,
                IdentifierType(identifier.identifier_type),
                now=timestamp,
            )
            identifier.is_primary = True

        identifier.updated_at = timestamp
        self._session.flush()
        return identifier

    def set_primary_identifier(
        self,
        user_id: UUID,
        identifier: UserIdentifier,
        *,
        now: datetime | None = None,
    ) -> UserIdentifier:
        """Set a verified identifier as primary for its user and channel."""
        if identifier.user_id != user_id:
            raise ValueError("Identifier does not belong to the specified user.")
        if not identifier.is_verified:
            raise IdentifierNotVerifiedError(
                "Only verified identifiers can be set as primary."
            )

        timestamp = now or _utcnow()
        if not identifier.is_primary:
            self._clear_primary_for_type(
                user_id,
                IdentifierType(identifier.identifier_type),
                now=timestamp,
            )
            identifier.is_primary = True
            identifier.updated_at = timestamp
            self._session.flush()
        return identifier

    def remove_unverified_identifier(self, identifier: UserIdentifier) -> None:
        """Delete a pending unverified identifier (never deletes verified history)."""
        if identifier.is_verified:
            raise IdentifierNotVerifiedError(
                "Verified identifiers cannot be deleted; use a verified replacement flow."
            )
        self._session.delete(identifier)
        self._session.flush()

    def _clear_primary_for_type(
        self,
        user_id: UUID,
        identifier_type: IdentifierType,
        *,
        now: datetime,
    ) -> None:
        """Demote any current primary identifier for (user_id, identifier_type)."""
        stmt = (
            update(UserIdentifier)
            .where(
                UserIdentifier.user_id == user_id,
                UserIdentifier.identifier_type == identifier_type.value,
                UserIdentifier.is_primary.is_(True),
            )
            .values(is_primary=False, updated_at=now)
        )
        self._session.execute(stmt)
        self._session.flush()

    # ------------------------------------------------------------------
    # Role Grant Operations
    # ------------------------------------------------------------------

    def list_active_role_grants(
        self,
        user_id: UUID,
        *,
        scope_type: ScopeType | None = None,
        scope_id: UUID | None = None,
        jurisdiction_code: str | None = None,
    ) -> list[UserRoleGrant]:
        """Return active (non-revoked) role grants for a user."""
        stmt = select(UserRoleGrant).where(
            UserRoleGrant.user_id == user_id,
            UserRoleGrant.revoked_at.is_(None),
        )
        if scope_type is not None:
            stmt = stmt.where(UserRoleGrant.scope_type == scope_type.value)
        if scope_id is not None:
            stmt = stmt.where(UserRoleGrant.scope_id == scope_id)
        if jurisdiction_code is not None:
            stmt = stmt.where(UserRoleGrant.jurisdiction_code == jurisdiction_code)
        stmt = stmt.order_by(UserRoleGrant.granted_at.asc())
        return list(self._session.scalars(stmt).all())

    def get_active_role_grant(
        self,
        user_id: UUID,
        role_code: RoleCode,
        scope_key: str,
    ) -> UserRoleGrant | None:
        """Fetch an active role grant matching (user_id, role_code, scope_key)."""
        stmt = select(UserRoleGrant).where(
            UserRoleGrant.user_id == user_id,
            UserRoleGrant.role_code == role_code.value,
            UserRoleGrant.scope_key == scope_key,
            UserRoleGrant.revoked_at.is_(None),
        )
        return self._session.scalars(stmt).first()

    def add_role_grant(
        self,
        user_id: UUID,
        role_code: RoleCode,
        scope_type: ScopeType,
        *,
        scope_id: UUID | None = None,
        jurisdiction_code: str | None = None,
        scope_key: str,
        granted_by_user_id: UUID | None = None,
        granted_at: datetime | None = None,
    ) -> UserRoleGrant:
        """Persist a new active role grant for a user.

        Raises:
            DuplicateRoleGrantError: If an active grant with the same
                (user_id, role_code, scope_key) already exists.
        """
        timestamp = granted_at or _utcnow()
        grant = UserRoleGrant(
            user_id=user_id,
            role_code=role_code.value,
            scope_type=scope_type.value,
            scope_id=scope_id,
            jurisdiction_code=jurisdiction_code,
            scope_key=scope_key,
            granted_at=timestamp,
            granted_by_user_id=granted_by_user_id,
            revoked_at=None,
            revoked_by_user_id=None,
            created_at=timestamp,
            updated_at=timestamp,
        )
        try:
            with self._session.begin_nested():
                self._session.add(grant)
                self._session.flush()
        except IntegrityError as exc:
            if _is_unique_violation(
                exc,
                (
                    "ix_user_role_grants_unique_active",
                    "user_role_grants.user_id, user_role_grants.role_code, user_role_grants.scope_key",
                ),
            ):
                raise DuplicateRoleGrantError(
                    f"Active role grant '{role_code.value}' already exists for scope '{scope_key}'."
                ) from exc
            raise
        return grant

    def revoke_role_grant(
        self,
        grant: UserRoleGrant,
        *,
        revoked_by_user_id: UUID | None = None,
        revoked_at: datetime | None = None,
    ) -> UserRoleGrant:
        """Soft-revoke an active role grant while preserving audit history."""
        if grant.revoked_at is not None:
            return grant
        timestamp = revoked_at or _utcnow()
        grant.revoked_at = timestamp
        grant.revoked_by_user_id = revoked_by_user_id
        grant.updated_at = timestamp
        self._session.flush()
        return grant
