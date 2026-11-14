"""Synchronous SQLAlchemy repository for WP5-B MFA credentials, challenges, and recovery codes.

Strict transaction boundary rules:
- Accepts a caller-supplied synchronous SQLAlchemy Session.
- Never calls commit(), rollback(), or close() on the outer session.
- Uses flush() (and nested savepoints on integrity-sensitive operations)
  so transaction ownership remains strictly with the calling layer.
- Enforces composite ownership constraints, single-use consumption, and step monotonicity.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.exceptions import (
    AuthError,
    MfaChallengeError,
)
from app.auth.models import (
    MfaChallenge,
    UserMfaCredential,
    UserMfaRecoveryCode,
)


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class MfaRepository:
    """Synchronous SQLAlchemy repository for MFA credentials, challenges, and recovery codes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_enrollment_challenge(
        self,
        user_id: UUID,
        verified_identifier_id: UUID,
        token_hash: str,
        pending_encrypted_secret: str,
        expires_at: datetime,
        max_attempts: int = 5,
    ) -> MfaChallenge:
        """Create and flush an initial MFA enrollment challenge."""
        challenge = MfaChallenge(
            user_id=user_id,
            verified_identifier_id=verified_identifier_id,
            mfa_credential_id=None,
            challenge_type="enrollment",
            token_hash=token_hash,
            pending_encrypted_secret=pending_encrypted_secret,
            attempts_count=0,
            max_attempts=max_attempts,
            expires_at=expires_at,
            consumed_at=None,
        )
        try:
            with self._session.begin_nested():
                self._session.add(challenge)
                self._session.flush()
        except IntegrityError as exc:
            msg = str(exc).lower()
            if "unique" in msg or "duplicate" in msg or "23505" in msg:
                raise MfaChallengeError("Challenge token collision.") from exc
            if (
                "verified_identifier_id" in msg
                or "trigger" in msg
                or "ownership" in msg
            ):
                raise AuthError(
                    "MFA challenge identifier does not belong to user or is not verified."
                ) from exc
            raise AuthError(f"Failed to create enrollment challenge: {exc}") from exc

        return challenge

    def create_login_challenge(
        self,
        user_id: UUID,
        verified_identifier_id: UUID,
        mfa_credential_id: UUID,
        token_hash: str,
        expires_at: datetime,
        max_attempts: int = 5,
    ) -> MfaChallenge:
        """Create and flush an active MFA login challenge bound to a verified credential."""
        challenge = MfaChallenge(
            user_id=user_id,
            verified_identifier_id=verified_identifier_id,
            mfa_credential_id=mfa_credential_id,
            challenge_type="login",
            token_hash=token_hash,
            pending_encrypted_secret=None,
            attempts_count=0,
            max_attempts=max_attempts,
            expires_at=expires_at,
            consumed_at=None,
        )
        try:
            with self._session.begin_nested():
                self._session.add(challenge)
                self._session.flush()
        except IntegrityError as exc:
            msg = str(exc).lower()
            if "unique" in msg or "duplicate" in msg or "23505" in msg:
                raise MfaChallengeError("Challenge token collision.") from exc
            if "fk_mfa_challenges_credential_user" in msg or "credential_user" in msg:
                raise AuthError(
                    "MFA credential ownership mismatch: credential does not belong to user."
                ) from exc
            if (
                "verified_identifier_id" in msg
                or "trigger" in msg
                or "ownership" in msg
            ):
                raise AuthError(
                    "MFA challenge identifier does not belong to user or is not verified."
                ) from exc
            raise AuthError(f"Failed to create login challenge: {exc}") from exc

        return challenge

    def get_challenge_by_token_hash(
        self,
        token_hash: str,
        *,
        for_update: bool = False,
    ) -> MfaChallenge | None:
        """Fetch an MFA challenge by its SHA-256 token hash, optionally locking the row."""
        stmt = select(MfaChallenge).where(MfaChallenge.token_hash == token_hash)
        if for_update:
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def increment_challenge_attempts(self, challenge: MfaChallenge) -> int:
        """Increment the failed attempt counter, marking consumed if max attempts reached."""
        challenge.attempts_count += 1
        if challenge.attempts_count >= challenge.max_attempts:
            challenge.consumed_at = _utcnow()
        self._session.flush()
        return challenge.attempts_count

    def consume_challenge(self, challenge: MfaChallenge) -> None:
        """Atomically mark an MFA challenge as consumed."""
        challenge.consumed_at = _utcnow()
        self._session.flush()

    def get_active_mfa_credential(
        self,
        user_id: UUID,
        *,
        for_update: bool = False,
    ) -> UserMfaCredential | None:
        """Fetch the single active (enabled and unrevoked) MFA credential for a user."""
        stmt = select(UserMfaCredential).where(
            UserMfaCredential.user_id == user_id,
            UserMfaCredential.is_enabled.is_(True),
            UserMfaCredential.revoked_at.is_(None),
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def get_mfa_credential_by_id(
        self,
        credential_id: UUID,
        *,
        for_update: bool = False,
    ) -> UserMfaCredential | None:
        """Fetch an MFA credential by UUID primary key, optionally locking the row."""
        stmt = select(UserMfaCredential).where(UserMfaCredential.id == credential_id)
        if for_update:
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def create_mfa_credential(
        self,
        user_id: UUID,
        encrypted_secret: str,
        *,
        mfa_type: str = "totp",
        is_enabled: bool = True,
        last_verified_step: int | None = None,
    ) -> UserMfaCredential:
        """Create and flush an MFA authenticator credential record."""
        cred = UserMfaCredential(
            user_id=user_id,
            mfa_type=mfa_type,
            encrypted_secret=encrypted_secret,
            is_enabled=is_enabled,
            last_verified_step=last_verified_step,
            enrolled_at=_utcnow(),
        )
        try:
            with self._session.begin_nested():
                self._session.add(cred)
                self._session.flush()
        except IntegrityError as exc:
            raise AuthError(f"Failed to create MFA credential: {exc}") from exc
        return cred

    def advance_last_verified_step(self, credential_id: UUID, step: int) -> bool:
        """Atomically advance the replay step for a credential if step is strictly greater.

        Returns True if the step was successfully advanced; False if another transaction
        already advanced it to an equal or greater step.
        """
        now = _utcnow()
        stmt = (
            update(UserMfaCredential)
            .where(UserMfaCredential.id == credential_id)
            .where(
                or_(
                    UserMfaCredential.last_verified_step.is_(None),
                    UserMfaCredential.last_verified_step < step,
                )
            )
            .values(last_verified_step=step, updated_at=now)
        )
        res = self._session.execute(stmt)
        self._session.flush()
        return res.rowcount > 0

    def create_recovery_codes(
        self,
        user_id: UUID,
        mfa_credential_id: UUID,
        code_hashes: list[str],
    ) -> list[UserMfaRecoveryCode]:
        """Create and flush single-use recovery code records."""
        records: list[UserMfaRecoveryCode] = [
            UserMfaRecoveryCode(
                user_id=user_id,
                mfa_credential_id=mfa_credential_id,
                code_hash=h,
            )
            for h in code_hashes
        ]
        try:
            with self._session.begin_nested():
                self._session.add_all(records)
                self._session.flush()
        except IntegrityError as exc:
            msg = str(exc).lower()
            if (
                "fk_user_mfa_recovery_codes_credential_user" in msg
                or "credential_user" in msg
            ):
                raise AuthError(
                    "Recovery code ownership mismatch: credential does not belong to user."
                ) from exc
            raise AuthError(f"Failed to create recovery codes: {exc}") from exc
        return records

    def get_active_recovery_codes(
        self,
        user_id: UUID,
        *,
        mfa_credential_id: UUID | None = None,
        for_update: bool = False,
    ) -> list[UserMfaRecoveryCode]:
        """Retrieve all active (unconsumed and unrevoked) recovery codes for a user and optional credential."""
        stmt = select(UserMfaRecoveryCode).where(
            UserMfaRecoveryCode.user_id == user_id,
            UserMfaRecoveryCode.consumed_at.is_(None),
            UserMfaRecoveryCode.revoked_at.is_(None),
        )
        if mfa_credential_id is not None:
            stmt = stmt.where(
                UserMfaRecoveryCode.mfa_credential_id == mfa_credential_id
            )
        if for_update:
            stmt = stmt.with_for_update()
        return list(self._session.execute(stmt).scalars().all())

    def consume_recovery_code(self, recovery_code: UserMfaRecoveryCode) -> None:
        """Atomically mark a recovery code as consumed."""
        recovery_code.consumed_at = _utcnow()
        self._session.flush()

    def revoke_recovery_codes_for_credential(self, mfa_credential_id: UUID) -> int:
        """Revoke all unconsumed recovery codes associated with an MFA credential."""
        now = _utcnow()
        stmt = (
            update(UserMfaRecoveryCode)
            .where(UserMfaRecoveryCode.mfa_credential_id == mfa_credential_id)
            .where(UserMfaRecoveryCode.consumed_at.is_(None))
            .where(UserMfaRecoveryCode.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        res = self._session.execute(stmt)
        self._session.flush()
        return res.rowcount

    def revoke_mfa_credential(
        self,
        credential_id: UUID,
        *,
        reason: str = "factor_replaced",
    ) -> None:
        """Revoke and deactivate an MFA credential."""
        now = _utcnow()
        stmt = (
            update(UserMfaCredential)
            .where(UserMfaCredential.id == credential_id)
            .where(UserMfaCredential.revoked_at.is_(None))
            .values(
                revoked_at=now,
                revoked_reason=reason,
                is_enabled=False,
                updated_at=now,
            )
        )
        self._session.execute(stmt)
        self._session.flush()

    def invalidate_outstanding_challenges(
        self,
        user_id: UUID,
        *,
        mfa_credential_id: UUID | None = None,
    ) -> int:
        """Invalidate (consume) all unconsumed MFA challenges for a user or credential."""
        now = _utcnow()
        stmt = (
            update(MfaChallenge)
            .where(MfaChallenge.user_id == user_id)
            .where(MfaChallenge.consumed_at.is_(None))
        )
        if mfa_credential_id is not None:
            stmt = stmt.where(MfaChallenge.mfa_credential_id == mfa_credential_id)
        stmt = stmt.values(consumed_at=now)
        res = self._session.execute(stmt)
        self._session.flush()
        return res.rowcount
