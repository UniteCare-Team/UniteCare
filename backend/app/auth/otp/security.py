"""Cryptographic helpers for WP5-C Mobile OTP Authentication."""

import hashlib
import hmac
import secrets
from uuid import UUID


def generate_otp(length: int = 6) -> str:
    """Generate a cryptographically secure numeric OTP string of specified length.

    Uses secrets.choice to draw digits from '0123456789'.
    """
    if length < 4 or length > 10:
        raise ValueError("OTP length must be between 4 and 10 digits.")
    digits = "0123456789"
    return "".join(secrets.choice(digits) for _ in range(length))


def generate_salt() -> str:
    """Generate a random cryptographic salt for OTP hashing."""
    return secrets.token_hex(16)


def compute_otp_digest(
    challenge_id: UUID | str,
    otp: str,
    salt: str,
    secret: str,
) -> str:
    """Compute an HMAC-SHA256 digest bound to the challenge ID and salt.

    Binding the challenge ID prevents cross-challenge replay attacks.
    """
    message = f"{challenge_id!s}:{salt}:{otp.strip()}".encode()
    return hmac.new(
        secret.encode(),
        message,
        hashlib.sha256,
    ).hexdigest()


def verify_otp_digest(
    challenge_id: UUID | str,
    provided_otp: str,
    salt: str,
    stored_digest: str,
    secret: str,
) -> bool:
    """Verify provided OTP against stored HMAC-SHA256 digest in constant time."""
    if (
        not challenge_id
        or not provided_otp
        or not salt
        or not stored_digest
        or not secret
    ):
        return False
    computed = compute_otp_digest(challenge_id, provided_otp, salt, secret)
    return hmac.compare_digest(stored_digest, computed)
