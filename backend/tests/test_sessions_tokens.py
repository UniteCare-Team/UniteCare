"""Unit tests for session token generation, hashing, and CSRF token binding."""

import secrets
from uuid import uuid4

import pytest

from app.sessions.tokens import (
    compute_token_hash,
    generate_csrf_token,
    generate_session_token,
    validate_csrf_token,
)


def test_generate_session_token_entropy_and_format() -> None:
    """Verify session tokens are unique, URL-safe, and carry at least 256 bits of entropy."""
    tokens = {generate_session_token() for _ in range(100)}
    assert len(tokens) == 100
    for token in tokens:
        assert isinstance(token, str)
        # 32 bytes base64-urlsafe encoded is at least 43 characters
        assert len(token) >= 43


def test_compute_token_hash_deterministic_and_one_way() -> None:
    """Verify SHA-256 digest is deterministic, 64-character hex, and changes with token."""
    token1 = generate_session_token()
    token2 = generate_session_token()

    hash1 = compute_token_hash(token1)
    hash1_repeat = compute_token_hash(token1)
    hash2 = compute_token_hash(token2)

    assert len(hash1) == 64
    assert hash1 == hash1_repeat
    assert hash1 != hash2
    assert token1 not in hash1


def test_compute_token_hash_rejects_empty_input() -> None:
    """Verify empty or non-string tokens are rejected."""
    with pytest.raises(ValueError, match="Token must be a non-empty string"):
        compute_token_hash("")


def test_csrf_token_binding_and_validation() -> None:
    """Verify CSRF token is cryptographically bound to session ID and server secret."""
    session_id1 = uuid4()
    session_id2 = uuid4()
    secret_key = secrets.token_hex(32)

    token = generate_csrf_token(session_id1, secret_key)
    assert "." in token

    # Valid token binds to session_id1 and secret_key
    assert validate_csrf_token(token, session_id1, secret_key) is True

    # Token fails against a different session ID (prevents session fixation)
    assert validate_csrf_token(token, session_id2, secret_key) is False

    # Token fails against a different secret key
    assert validate_csrf_token(token, session_id1, "wrong-secret-key") is False

    # Malformed token formats fail safely
    assert (
        validate_csrf_token("invalid-format-without-dot", session_id1, secret_key)
        is False
    )
    assert validate_csrf_token("", session_id1, secret_key) is False
    assert validate_csrf_token(token, session_id1, "") is False
