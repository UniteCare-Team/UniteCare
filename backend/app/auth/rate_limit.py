"""Persistent database-backed rate limiting for WP5-B authentication.

Implements:
- Sliding-window attempt counting using AuthRateLimitBucket.
- Anonymized HMAC key hashing for IP addresses and target identifiers.
- Independent IP-level and target/IP composite limits.
- Transaction-neutral: never calls commit() or rollback().
"""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.exceptions import RateLimitExceededError
from app.auth.models import AuthRateLimitBucket
from app.core.config import Settings, get_settings


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class RateLimiter:
    """Persistent database-backed sliding-window rate limiter."""

    def __init__(
        self,
        session: Session,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()

    def _hash_bucket_key(self, prefix: str, identifier: str) -> str:
        """Hash sensitive identifiers (IP, email) with HMAC-SHA256 to protect PII."""
        secret = (
            self._settings.rate_limit_hmac_secret or "unitecare_default_rate_limit_key"
        )
        mac = hmac.new(
            secret.encode("utf-8"),
            identifier.strip().lower().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return f"{prefix}:{mac}"[:128]

    def record_and_check(
        self,
        bucket_key: str,
        *,
        max_attempts: int,
        window_seconds: int,
    ) -> bool:
        """Record an attempt in the sliding window and return True if within limit, False if exceeded."""
        now = _utcnow()
        window_cutoff = now - timedelta(seconds=window_seconds)

        stmt = (
            select(AuthRateLimitBucket)
            .where(AuthRateLimitBucket.bucket_key == bucket_key)
            .with_for_update()
        )
        bucket = self._session.execute(stmt).scalar_one_or_none()

        if bucket is None:
            bucket = AuthRateLimitBucket(
                bucket_key=bucket_key,
                window_start=now,
                attempt_count=1,
            )
            self._session.add(bucket)
            self._session.flush()
            return True

        # Check if previous window expired
        window_start = bucket.window_start
        if window_start.tzinfo is None:
            window_start = window_start.replace(tzinfo=UTC)

        if window_start < window_cutoff:
            bucket.window_start = now
            bucket.attempt_count = 1
            bucket.updated_at = now
            self._session.flush()
            return True

        # Within active window
        if bucket.attempt_count >= max_attempts:
            return False

        bucket.attempt_count += 1
        bucket.updated_at = now
        self._session.flush()
        return True

    def check_limits(
        self,
        *,
        action: str,
        client_ip: str | None = None,
        target: str | None = None,
    ) -> None:
        """Enforce rate limits for an authentication action, raising RateLimitExceededError if breached."""
        # 1. IP rate limit
        if client_ip:
            ip_key = self._hash_bucket_key(f"rl:{action}:ip", client_ip)
            if not self.record_and_check(
                ip_key,
                max_attempts=self._settings.rate_limit_ip_max,
                window_seconds=self._settings.rate_limit_ip_window_seconds,
            ):
                raise RateLimitExceededError(
                    "Too many requests from this network. Please try again later."
                )

        # 2. Target/IP composite rate limit
        if target:
            composite = f"{client_ip or 'unknown'}:{target}"
            target_key = self._hash_bucket_key(f"rl:{action}:target", composite)
            if not self.record_and_check(
                target_key,
                max_attempts=self._settings.rate_limit_target_ip_max,
                window_seconds=self._settings.rate_limit_target_ip_window_seconds,
            ):
                raise RateLimitExceededError(
                    "Too many requests for this account. Please try again later."
                )

    def reset_target_limit(
        self,
        *,
        action: str,
        client_ip: str | None = None,
        target: str | None = None,
    ) -> None:
        """Reset target/IP rate-limit counter after successful credential verification."""
        if not target:
            return
        composite = f"{client_ip or 'unknown'}:{target}"
        target_key = self._hash_bucket_key(f"rl:{action}:target", composite)
        bucket = self._session.execute(
            select(AuthRateLimitBucket).where(
                AuthRateLimitBucket.bucket_key == target_key
            )
        ).scalar_one_or_none()
        if bucket is not None:
            bucket.attempt_count = 0
            bucket.updated_at = _utcnow()
            self._session.flush()
