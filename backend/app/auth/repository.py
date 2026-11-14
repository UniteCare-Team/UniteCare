"""Synchronous SQLAlchemy repository for WP5-B password credentials.

Strict transaction boundary rules:
- Accepts a caller-supplied synchronous SQLAlchemy Session.
- Never calls commit(), rollback(), or close() on the outer session.
- Uses flush() (and nested savepoints on duplicate-sensitive operations)
  so transaction ownership remains strictly with the calling layer.
- Accepts only already-generated password hashes; never handles raw passwords.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.exceptions import CredentialNotFoundError, DuplicateCredentialError
from app.auth.models import PasswordResetToken, UserPasswordCredential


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
        # 1. PostgreSQL / Psycopg 3 via SQLSTATE 23505
        sqlstate = getattr(orig, "sqlstate", None)
        if sqlstate is not None:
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

        # 2. SQLite via sqlite_errorname
        sqlite_name = getattr(orig, "sqlite_errorname", None)
        if sqlite_name is not None:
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


class PasswordCredentialRepository:
    """Synchronous SQLAlchemy repository for password credential persistence."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_password_credential(self, user_id: UUID) -> UserPasswordCredential | None:
        """Fetch the single password credential for a canonical user, or None if absent."""
        stmt = select(UserPasswordCredential).where(
            UserPasswordCredential.user_id == user_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def create_password_credential(
        self,
        user_id: UUID,
        password_hash: str,
        *,
        algorithm: str = "argon2id",
    ) -> UserPasswordCredential:
        """Create and flush a password credential for a canonical user.

        Enforces strictly one password credential record per user.
        Raises DuplicateCredentialError on conflict without breaking caller transactions.
        Preserves database foreign key constraints if user does not exist.
        """
        # Pre-check to provide immediate domain error before touching the database
        existing = self.get_password_credential(user_id)
        if existing is not None:
            raise DuplicateCredentialError(
                f"Password credential already exists for user {user_id}"
            )

        cred = UserPasswordCredential(
            user_id=user_id,
            password_hash=password_hash,
            algorithm=algorithm,
        )

        try:
            with self._session.begin_nested():
                self._session.add(cred)
                self._session.flush()
        except IntegrityError as exc:
            if _is_unique_violation(
                exc,
                (
                    "uq_user_password_credentials_user_id",
                    "user_password_credentials.user_id",
                    "user_id",
                ),
            ):
                raise DuplicateCredentialError(
                    f"Password credential already exists for user {user_id}"
                ) from exc
            raise

        return cred

    def update_password_hash(
        self,
        user_id: UUID,
        password_hash: str,
    ) -> UserPasswordCredential:
        """Update the password hash for an existing user credential and refresh updated_at."""
        cred = self.get_password_credential(user_id)
        if cred is None:
            raise CredentialNotFoundError(
                f"Password credential not found for user {user_id}"
            )

        cred.password_hash = password_hash
        cred.updated_at = _utcnow()
        self._session.flush()
        return cred

    def update_password_timestamp(
        self,
        user_id: UUID,
        *,
        timestamp: datetime | None = None,
    ) -> UserPasswordCredential:
        """Update the updated_at timestamp on an existing user credential record."""
        cred = self.get_password_credential(user_id)
        if cred is None:
            raise CredentialNotFoundError(
                f"Password credential not found for user {user_id}"
            )

        cred.updated_at = timestamp or _utcnow()
        self._session.flush()
        return cred


class PasswordResetTokenRepository:
    """Synchronous SQLAlchemy repository for password reset and invitation token persistence."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_token(
        self,
        user_id: UUID,
        verified_identifier_id: UUID,
        token_hash: str,
        expires_at: datetime,
        token_type: str = "reset",
    ) -> PasswordResetToken:
        """Create and flush an unconsumed password reset or invitation token.

        Accepts only an already-hashed token; never accepts or persists raw tokens.
        Preserves caller-provided expiration timestamp and timezone.
        """
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)

        token = PasswordResetToken(
            user_id=user_id,
            verified_identifier_id=verified_identifier_id,
            token_type=token_type,
            token_hash=token_hash,
            expires_at=expires_at,
            consumed_at=None,
        )

        try:
            with self._session.begin_nested():
                self._session.add(token)
                self._session.flush()
        except IntegrityError as exc:
            if _is_unique_violation(
                exc,
                (
                    "uq_password_reset_tokens_token_hash",
                    "password_reset_tokens.token_hash",
                    "token_hash",
                ),
            ):
                raise DuplicateCredentialError(
                    "Password reset token hash already exists."
                ) from exc
            raise

        return token

    def get_by_hash(
        self,
        token_hash: str,
        for_update: bool = False,
    ) -> PasswordResetToken | None:
        """Retrieve a token by its SHA-256 hash, optionally locking the row."""
        stmt = select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def consume_token(
        self,
        token: PasswordResetToken | str,
    ) -> bool:
        """Atomically consume a token only when it is unused, unrevoked, and unexpired.

        Prevents concurrent reuse via atomic conditional update.
        Returns True if consumption succeeded, False otherwise.
        """
        now = _utcnow()
        if isinstance(token, PasswordResetToken):
            if token.is_consumed or token.is_expired:
                return False
            stmt = (
                update(PasswordResetToken)
                .where(
                    PasswordResetToken.id == token.id,
                    PasswordResetToken.consumed_at.is_(None),
                    PasswordResetToken.expires_at > now,
                )
                .values(consumed_at=now)
                .execution_options(synchronize_session=False)
            )
        else:
            stmt = (
                update(PasswordResetToken)
                .where(
                    PasswordResetToken.token_hash == token,
                    PasswordResetToken.consumed_at.is_(None),
                    PasswordResetToken.expires_at > now,
                )
                .values(consumed_at=now)
                .execution_options(synchronize_session=False)
            )

        res = self._session.execute(stmt)
        self._session.flush()

        if res.rowcount > 0:
            if isinstance(token, PasswordResetToken):
                token.consumed_at = now
            return True
        return False

    def revoke_user_tokens(
        self,
        user_id: UUID,
        *,
        token_type: str | None = None,
    ) -> int:
        """Revoke outstanding (unconsumed) tokens for the specified user.

        Does not affect other users.
        Does not overwrite already-consumed token timestamps.
        Returns the count of tokens revoked.
        """
        now = _utcnow()
        stmt = (
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.consumed_at.is_(None),
            )
            .execution_options(synchronize_session=False)
        )
        if token_type is not None:
            stmt = stmt.where(PasswordResetToken.token_type == token_type)

        stmt = stmt.values(consumed_at=now)
        res = self._session.execute(stmt)
        self._session.flush()
        return res.rowcount
