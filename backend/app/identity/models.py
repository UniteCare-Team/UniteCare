"""SQLAlchemy ORM models for canonical identity, identifiers, and role grants.

Follows SQLAlchemy 2.x declarative standards with typed mappings (Mapped, mapped_column),
explicit PostgreSQL-friendly types (Uuid, DateTime(timezone=True)), strict foreign key
and uniqueness constraints, and explicit history preservation without cascading deletion.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.identity.enums import AccountStatus, IdentifierType, RoleCode, ScopeType

_ACCOUNT_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in AccountStatus)
_IDENTIFIER_TYPE_VALUES = ", ".join(f"'{t.value}'" for t in IdentifierType)
_ROLE_CODE_VALUES = ", ".join(f"'{r.value}'" for r in RoleCode)
_SCOPE_TYPE_VALUES = ", ".join(f"'{s.value}'" for s in ScopeType)


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class UserAccount(Base):
    """Canonical user identity account table."""

    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_ACCOUNT_STATUS_VALUES})",
            name="status_valid",
        ),
        Index("ix_users_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    full_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AccountStatus.ACTIVE.value,
        server_default=text(f"'{AccountStatus.ACTIVE.value}'"),
    )
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    status_reason: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=_utcnow,
        default=_utcnow,
    )

    # Relationships (no delete cascade to preserve identity history)
    identifiers: Mapped[list[UserIdentifier]] = relationship(
        "UserIdentifier",
        back_populates="user",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    role_grants: Mapped[list[UserRoleGrant]] = relationship(
        "UserRoleGrant",
        back_populates="user",
        foreign_keys="UserRoleGrant.user_id",
        cascade="save-update, merge",
        passive_deletes=True,
    )

    @property
    def account_status(self) -> AccountStatus:
        """Return the account status as a typed AccountStatus enum."""
        return AccountStatus(self.status)

    def __repr__(self) -> str:
        return f"<UserAccount id={self.id} status={self.status}>"


class UserIdentifier(Base):
    """Login identifier record associated with a canonical user account."""

    __tablename__ = "user_identifiers"

    __table_args__ = (
        UniqueConstraint(
            "identifier_type",
            "normalized_value",
            name="uq_user_identifiers_type_value",
        ),
        Index(
            "ix_user_identifiers_primary",
            "user_id",
            "identifier_type",
            unique=True,
            postgresql_where=text("is_primary IS TRUE"),
            sqlite_where=text("is_primary = 1"),
        ),
        CheckConstraint(
            f"identifier_type IN ({_IDENTIFIER_TYPE_VALUES})",
            name="type_valid",
        ),
        CheckConstraint(
            "length(trim(normalized_value)) > 0",
            name="normalized_value_non_empty",
        ),
        CheckConstraint(
            "(NOT is_primary) OR is_verified",
            name="primary_verified",
        ),
        CheckConstraint(
            "(is_verified AND verified_at IS NOT NULL) OR "
            "((NOT is_verified) AND verified_at IS NULL)",
            name="verified_timestamp",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    identifier_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )
    normalized_value: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
    )
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=_utcnow,
        default=_utcnow,
    )

    # Relationships
    user: Mapped[UserAccount] = relationship(
        "UserAccount",
        back_populates="identifiers",
    )

    @property
    def channel(self) -> IdentifierType:
        """Return the identifier type as a typed IdentifierType enum."""
        return IdentifierType(self.identifier_type)

    def __repr__(self) -> str:
        return (
            f"<UserIdentifier id={self.id} user_id={self.user_id} "
            f"type={self.identifier_type} verified={self.is_verified} primary={self.is_primary}>"
        )


class UserRoleGrant(Base):
    """Role capability grant assigned to a canonical user within a boundary."""

    __tablename__ = "user_role_grants"

    __table_args__ = (
        Index(
            "ix_user_role_grants_unique_active",
            "user_id",
            "role_code",
            "scope_key",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
            sqlite_where=text("revoked_at IS NULL"),
        ),
        Index(
            "ix_user_role_grants_scope_lookup",
            "scope_type",
            "scope_id",
            "jurisdiction_code",
        ),
        CheckConstraint(
            f"role_code IN ({_ROLE_CODE_VALUES})",
            name="role_code_valid",
        ),
        CheckConstraint(
            f"scope_type IN ({_SCOPE_TYPE_VALUES})",
            name="scope_type_valid",
        ),
        CheckConstraint(
            "length(trim(scope_key)) > 0",
            name="scope_key_non_empty",
        ),
        CheckConstraint(
            "(scope_type != 'platform') OR "
            "(scope_id IS NULL AND jurisdiction_code IS NULL)",
            name="platform_scope_shape",
        ),
        CheckConstraint(
            "(scope_type NOT IN ('organization', 'branch')) OR "
            "(scope_id IS NOT NULL AND jurisdiction_code IS NULL)",
            name="org_branch_scope_shape",
        ),
        CheckConstraint(
            "(scope_type != 'government_jurisdiction') OR "
            "(scope_id IS NOT NULL OR jurisdiction_code IS NOT NULL)",
            name="gov_scope_shape",
        ),
        CheckConstraint(
            "("
            "(role_code IN ('platform_admin', 'independent_social_worker', 'field_reporter', 'donor') AND scope_type = 'platform') OR "
            "(role_code IN ('ngo_owner', 'ngo_hq_admin') AND scope_type = 'organization') OR "
            "(role_code = 'branch_admin' AND scope_type = 'branch') OR "
            "(role_code IN ('department_operations_manager', 'finance_manager', 'needs_officer', 'field_coordinator') AND scope_type IN ('organization', 'branch')) OR "
            "(role_code = 'volunteer' AND scope_type IN ('platform', 'organization', 'branch')) OR "
            "(role_code IN ('government_district', 'government_state', 'government_central') AND scope_type = 'government_jurisdiction')"
            ")",
            name="role_scope_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    role_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    scope_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )
    scope_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
    )
    jurisdiction_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )
    scope_key: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    granted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    revoked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=_utcnow,
        default=_utcnow,
    )

    # Relationships
    user: Mapped[UserAccount] = relationship(
        "UserAccount",
        back_populates="role_grants",
        foreign_keys=[user_id],
    )

    @property
    def is_active(self) -> bool:
        """Return True if this role grant has not been revoked."""
        return self.revoked_at is None

    def __repr__(self) -> str:
        return (
            f"<UserRoleGrant id={self.id} user_id={self.user_id} "
            f"role={self.role_code} scope={self.scope_key} active={self.is_active}>"
        )
