"""Cryptographic token generation, hashing, and CSRF binding utilities."""

import hashlib
import hmac
import secrets
from uuid import UUID


def generate_session_token() -> str:
    """Generate a high-entropy, opaque URL-safe session token (>= 256 bits of entropy)."""
    return secrets.token_urlsafe(32)


def compute_token_hash(token: str) -> str:
    """Compute the SHA-256 hexadecimal digest of an opaque session token.

    Only this one-way cryptographic digest is stored in PostgreSQL.
    """
    if not isinstance(token, str) or not token:
        raise ValueError("Token must be a non-empty string.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token(session_id: UUID, secret_key: str) -> str:
    """Generate a cryptographically bound CSRF token for a specific session ID.

    Structure: <nonce>.<hmac_signature>
    Binding the CSRF token to the session ID prevents cross-session fixation attacks.
    """
    if not secret_key:
        raise ValueError("Secret key is required for CSRF token generation.")
    nonce = secrets.token_urlsafe(24)
    message = f"{session_id}:{nonce}".encode()
    signature = hmac.new(
        secret_key.encode("utf-8"), message, hashlib.sha256
    ).hexdigest()
    return f"{nonce}.{signature}"


def validate_csrf_token(csrf_token: str, session_id: UUID, secret_key: str) -> bool:
    """Verify that a CSRF token has a valid format, correct signature, and binds to session_id."""
    if not isinstance(csrf_token, str) or not csrf_token or not secret_key:
        return False

    parts = csrf_token.split(".", 1)
    if len(parts) != 2:
        return False

    nonce, provided_sig = parts
    message = f"{session_id}:{nonce}".encode()
    expected_sig = hmac.new(
        secret_key.encode("utf-8"), message, hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(provided_sig, expected_sig)
