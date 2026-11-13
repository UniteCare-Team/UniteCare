"""Unit tests for WP5-B cryptographic and security primitives."""

import base64
import os
import re

import pytest
from cryptography.exceptions import InvalidTag

from app.auth.security import (
    PasswordHasher,
    SecretCipher,
    TotpManager,
    generate_recovery_code_pairs,
    generate_recovery_codes,
    hash_recovery_code,
    hash_token,
    normalize_recovery_code,
    verify_recovery_code,
)


def test_password_hasher_hash_and_verify() -> None:
    """PasswordHasher produces valid Argon2id hashes and verifies accurately."""
    hasher = PasswordHasher()
    plain = "CorrectHorseBatteryStaple123!"
    p_hash = hasher.hash(plain)

    assert p_hash.startswith("$argon2id$")
    assert hasher.verify(p_hash, plain) is True
    assert hasher.verify(p_hash, "WrongPassword123!") is False
    assert hasher.verify("invalid_hash_format", plain) is False


def test_password_hasher_dummy_verification_returns_false() -> None:
    """PasswordHasher.verify_dummy executes genuinely and always returns False."""
    hasher = PasswordHasher()
    assert hasher.verify_dummy("any_submitted_password_value") is False


def test_password_hasher_rehash_detection() -> None:
    """PasswordHasher detects when hash parameters are current vs obsolete."""
    hasher = PasswordHasher()
    current_hash = hasher.hash("test_password_for_rehash_123")
    assert hasher.needs_rehash(current_hash) is False


def test_secret_cipher_encrypt_and_decrypt_with_aad() -> None:
    """SecretCipher encrypts with AES-256-GCM and decrypts with verified AAD."""
    key_bytes = os.urandom(32)
    key_ring = {"v1": key_bytes}
    plaintext = "JBSWY3DPEHPK3PXP"
    aad = b"user:12345678-1234-5678-1234-567812345678:purpose:mfa_totp_active"

    encrypted = SecretCipher.encrypt(key_bytes, plaintext, aad, key_version="v1")
    assert encrypted.startswith("v1$")

    ver, decrypted = SecretCipher.decrypt(key_ring, encrypted, aad)
    assert ver == "v1"
    assert decrypted == plaintext


def test_secret_cipher_aad_tamper_rejection() -> None:
    """Tampering with AAD or attempting cross-user ciphertext swapping raises InvalidTag."""
    key_bytes = os.urandom(32)
    key_ring = {"v1": key_bytes}
    plaintext = "SECRET_SEED_VAL"
    aad_user_a = b"user:aaaa-aaaa:purpose:mfa_totp_active"
    aad_user_b = b"user:bbbb-bbbb:purpose:mfa_totp_active"

    encrypted = SecretCipher.encrypt(key_bytes, plaintext, aad_user_a, key_version="v1")

    # Decrypting with user B's AAD must fail with InvalidTag
    with pytest.raises(InvalidTag):
        SecretCipher.decrypt(key_ring, encrypted, aad_user_b)


def test_secret_cipher_key_rotation() -> None:
    """SecretCipher decrypts across key versions and re-encrypts under active version."""
    key_v1 = os.urandom(32)
    key_v2 = os.urandom(32)
    key_ring = {"v1": key_v1, "v2": key_v2}

    plaintext = "ROTATING_SECRET_VAL"
    aad = b"user:rot-user:purpose:mfa"

    encrypted_v1 = SecretCipher.encrypt(key_v1, plaintext, aad, key_version="v1")
    assert encrypted_v1.startswith("v1$")

    # Decrypting with key ring containing v1 succeeds
    ver, decrypted = SecretCipher.decrypt(key_ring, encrypted_v1, aad)
    assert ver == "v1"
    assert decrypted == plaintext

    # Re-encrypting under v2 produces v2$ prefix
    encrypted_v2 = SecretCipher.encrypt(key_v2, decrypted, aad, key_version="v2")
    assert encrypted_v2.startswith("v2$")

    ver2, decrypted2 = SecretCipher.decrypt(key_ring, encrypted_v2, aad)
    assert ver2 == "v2"
    assert decrypted2 == plaintext


def test_secret_cipher_invalid_inputs() -> None:
    """SecretCipher validates key lengths, formats, and truncated payloads."""
    key_ring = {"v1": os.urandom(32)}
    aad = b"purpose:test"

    # Key must be 32 bytes
    with pytest.raises(ValueError, match="exactly 32 bytes"):
        SecretCipher.encrypt(b"short_key", "secret", aad)

    # Missing version prefix
    with pytest.raises(ValueError, match="missing version prefix"):
        SecretCipher.decrypt(key_ring, "no_dollar_payload", aad)

    # Unknown key version
    with pytest.raises(KeyError, match="not found in active key ring"):
        SecretCipher.decrypt(key_ring, "v99$dGVzdA==", aad)

    # Truncated payload
    short_payload = base64.urlsafe_b64encode(b"too_short").decode("ascii")
    with pytest.raises(ValueError, match="too short"):
        SecretCipher.decrypt(key_ring, f"v1${short_payload}", aad)


# ==============================================================================
# RFC 6238 Test Vectors & TOTP Verification Tests
# ==============================================================================

# RFC 6238 Appendix B published test vectors:
# Shared secret: ASCII "12345678901234567890" (20 bytes)
# Base32: "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
# Algorithm: HMAC-SHA1, Period: 30 seconds (X=30, T0=0)
RFC_6238_SECRET_BASE32 = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"

RFC_6238_TEST_VECTORS = [
    # (timestamp_sec, expected_step, expected_8_digit, expected_6_digit)
    (59, 1, "94287082", "287082"),
    (1111111109, 37037036, "07081804", "081804"),
    (1111111111, 37037037, "14050471", "050471"),
    (1234567890, 41152263, "89005924", "005924"),
    (2000000000, 66666666, "69279037", "279037"),
    (20000000000, 666666666, "65353130", "353130"),
]


def test_totp_rfc6238_published_test_vectors() -> None:
    """Verify all published RFC 6238 test vectors for both 8-digit and 6-digit codes."""
    for t_sec, expected_step, expected_8, expected_6 in RFC_6238_TEST_VECTORS:
        # 1. Verify 8-digit published RFC 6238 vector
        code_8 = TotpManager.generate_code(
            RFC_6238_SECRET_BASE32,
            timestamp=float(t_sec),
            digits=8,
        )
        assert code_8 == expected_8, (
            f"Failed RFC 6238 8-digit vector at t={t_sec}: expected {expected_8}, got {code_8}"
        )

        # 2. Verify 6-digit standard code (last 6 digits of dynamic truncation)
        code_6 = TotpManager.generate_code(
            RFC_6238_SECRET_BASE32,
            timestamp=float(t_sec),
            digits=6,
        )
        assert code_6 == expected_6, (
            f"Failed RFC 6238 6-digit vector at t={t_sec}: expected {expected_6}, got {code_6}"
        )

        # 3. Verify TotpManager.verify_code succeeds with exact step
        verified_step = TotpManager.verify_code(
            RFC_6238_SECRET_BASE32,
            expected_6,
            timestamp=float(t_sec),
        )
        assert verified_step == expected_step


def test_totp_six_digit_leading_zeros_handling() -> None:
    """TotpManager correctly preserves single and multiple leading zeros in 6-digit codes."""
    # At t=1234567890, RFC vector produces "005924" (two leading zeros)
    code_two_zeros = TotpManager.generate_code(
        RFC_6238_SECRET_BASE32, timestamp=1234567890.0
    )
    assert code_two_zeros == "005924"
    assert len(code_two_zeros) == 6
    assert code_two_zeros.startswith("00")
    assert (
        TotpManager.verify_code(
            RFC_6238_SECRET_BASE32, "005924", timestamp=1234567890.0
        )
        == 41152263
    )

    # At t=1111111109, RFC vector produces "081804" (one leading zero)
    code_one_zero = TotpManager.generate_code(
        RFC_6238_SECRET_BASE32, timestamp=1111111109.0
    )
    assert code_one_zero == "081804"
    assert len(code_one_zero) == 6
    assert code_one_zero.startswith("0")
    assert (
        TotpManager.verify_code(
            RFC_6238_SECRET_BASE32, "081804", timestamp=1111111109.0
        )
        == 37037036
    )


def test_totp_clock_boundary_and_drift_windows() -> None:
    """TotpManager evaluates clock boundaries exactly at 30-second epoch thresholds."""
    secret = TotpManager.generate_secret()

    # Boundary 1: t=29.999 is step 0, t=30.000 is step 1
    code_step_0 = TotpManager.generate_code(secret, timestamp=29.999)
    code_step_1 = TotpManager.generate_code(secret, timestamp=30.000)
    assert code_step_0 == TotpManager.generate_code(secret, step=0)
    assert code_step_1 == TotpManager.generate_code(secret, step=1)

    # Boundary 2: t=59.999 is step 1, t=60.000 is step 2
    assert TotpManager.generate_code(secret, timestamp=59.999) == code_step_1
    code_step_2 = TotpManager.generate_code(secret, timestamp=60.000)
    assert code_step_2 == TotpManager.generate_code(secret, step=2)

    # Drift tests at t=60.000 (current step = 2):
    # With drift_window = 0: strictly step 2 only
    assert (
        TotpManager.verify_code(secret, code_step_2, drift_window=0, timestamp=60.0)
        == 2
    )
    assert (
        TotpManager.verify_code(secret, code_step_1, drift_window=0, timestamp=60.0)
        is None
    )

    # With drift_window = 1: accepts step 1, 2, 3; rejects step 0 and step 4
    code_step_3 = TotpManager.generate_code(secret, step=3)
    code_step_4 = TotpManager.generate_code(secret, step=4)
    assert (
        TotpManager.verify_code(secret, code_step_1, drift_window=1, timestamp=60.0)
        == 1
    )
    assert (
        TotpManager.verify_code(secret, code_step_2, drift_window=1, timestamp=60.0)
        == 2
    )
    assert (
        TotpManager.verify_code(secret, code_step_3, drift_window=1, timestamp=60.0)
        == 3
    )
    assert (
        TotpManager.verify_code(secret, code_step_0, drift_window=1, timestamp=60.0)
        is None
    )
    assert (
        TotpManager.verify_code(secret, code_step_4, drift_window=1, timestamp=60.0)
        is None
    )


def test_totp_replay_prevention_exhaustive() -> None:
    """TotpManager rejects replays of last_verified_step and any older step."""
    secret = TotpManager.generate_secret()
    base_t = 1700000000.0
    current_step = int(base_t) // 30

    code_prev = TotpManager.generate_code(secret, step=current_step - 1)
    code_current = TotpManager.generate_code(secret, step=current_step)
    code_next = TotpManager.generate_code(secret, step=current_step + 1)

    # 1. Fresh verification of current code succeeds
    v_step = TotpManager.verify_code(
        secret, code_current, last_verified_step=None, timestamp=base_t
    )
    assert v_step == current_step

    # 2. Replay of same code at same step fails
    assert (
        TotpManager.verify_code(
            secret, code_current, last_verified_step=current_step, timestamp=base_t
        )
        is None
    )

    # 3. Attempting older code (step - 1) when current step was verified fails
    assert (
        TotpManager.verify_code(
            secret, code_prev, last_verified_step=current_step, timestamp=base_t
        )
        is None
    )

    # 4. Next code (step + 1) succeeds and advances last_verified_step
    next_step = TotpManager.verify_code(
        secret, code_next, last_verified_step=current_step, timestamp=base_t
    )
    assert next_step == current_step + 1

    # 5. Replaying next code again fails
    assert (
        TotpManager.verify_code(
            secret, code_next, last_verified_step=current_step + 1, timestamp=base_t
        )
        is None
    )


def test_totp_invalid_secret_and_malformed_codes() -> None:
    """TotpManager safely handles malformed inputs and invalid Base32 secrets without unhandled exceptions."""
    secret = TotpManager.generate_secret()
    base_t = 1700000000.0

    # Malformed codes: wrong length, non-digit, empty, whitespace
    malformed_codes = [
        "",
        "   ",
        "12345",  # 5 digits
        "1234567",  # 7 digits
        "abcdef",  # non-digits
        "12345a",  # alphanumeric
        "------",
        "12 345",
    ]
    for bad_code in malformed_codes:
        assert TotpManager.verify_code(secret, bad_code, timestamp=base_t) is None

    # Invalid secrets
    invalid_secrets = [
        "not-base32!",
        "???",
        "123",
        "898989",  # '8' and '9' are not in standard Base32 alphabet
    ]
    for bad_secret in invalid_secrets:
        # generate_code raises ValueError on invalid Base32
        with pytest.raises(ValueError, match="Invalid Base32"):
            TotpManager.generate_code(bad_secret, timestamp=base_t)

        # verify_code catches ValueError/binascii.Error and returns None safely
        assert TotpManager.verify_code(bad_secret, "123456", timestamp=base_t) is None


def test_totp_manager_build_uri() -> None:
    """TotpManager constructs valid otpauth:// URI."""
    secret = "JBSWY3DPEHPK3PXP"
    uri = TotpManager.build_totp_uri(secret, "admin@unitecare.org", issuer="UniteCare")
    assert uri.startswith("otpauth://totp/UniteCare:admin%40unitecare.org?")
    assert "secret=JBSWY3DPEHPK3PXP" in uri
    assert "issuer=UniteCare" in uri
    assert "period=30" in uri


# ==============================================================================
# Recovery-Code Hashing (Argon2id) vs Opaque Token Hashing (SHA-256) Policies
# ==============================================================================


def test_recovery_code_generation_and_normalization() -> None:
    """generate_recovery_codes outputs 10 codes formatted XXXX-XXXX-XXXX-XXXX with 80-bit entropy."""
    codes = generate_recovery_codes(10)
    assert len(codes) == 10
    assert len(set(codes)) == 10  # Distinct

    for c in codes:
        parts = c.split("-")
        assert len(parts) == 4
        for part in parts:
            assert len(part) == 4
            assert all(ch in "0123456789ABCDEFGHJKMNPQRSTVWXYZ" for ch in part)

        normalized = normalize_recovery_code(c)
        assert len(normalized) == 16
        assert "-" not in normalized


def test_recovery_code_argon2id_hashing_policy() -> None:
    """MFA Recovery Codes follow the Argon2id hashing policy and support safe verification."""
    hasher = PasswordHasher()
    raw_code = "ABCD-EFGH-JKMN-PQRT"

    # 1. Hashing produces genuine Argon2id hash string
    code_hash = hash_recovery_code(raw_code, hasher=hasher)
    assert code_hash.startswith("$argon2id$")
    assert "$m=65536,t=3,p=4$" in code_hash

    # 2. Verification succeeds on matching code
    assert verify_recovery_code(code_hash, raw_code, hasher=hasher) is True

    # 3. Case and hyphen insensitivity: normalized matching
    assert verify_recovery_code(code_hash, "abcd-efgh-jkmn-pqrt", hasher=hasher) is True
    assert verify_recovery_code(code_hash, "ABCDEFGHJKMNPQRT", hasher=hasher) is True
    assert (
        verify_recovery_code(code_hash, "  abcd efgh jkmn pqrt  ", hasher=hasher)
        is True
    )

    # 4. Incorrect recovery code fails
    assert (
        verify_recovery_code(code_hash, "WXYZ-1234-5678-90AB", hasher=hasher) is False
    )

    # 5. One-time display pairs generator preserves plaintext display and Argon2id hash
    pairs = generate_recovery_code_pairs(count=10, hasher=hasher)
    assert len(pairs) == 10
    plaintexts = [p[0] for p in pairs]
    hashes = [p[1] for p in pairs]

    # Verify uniqueness of 10 codes
    assert len(set(plaintexts)) == 10
    assert len(set(hashes)) == 10

    for plain, h in pairs:
        # Plaintext format: XXXX-XXXX-XXXX-XXXX (ready for one-time display to user)
        parts = plain.split("-")
        assert len(parts) == 4
        assert all(len(part) == 4 for part in parts)
        # Hash format: Argon2id
        assert h.startswith("$argon2id$")
        # Self-verifies
        assert verify_recovery_code(h, plain, hasher=hasher) is True


def test_opaque_tokens_sha256_hashing_policy() -> None:
    """MFA challenges, password resets, and invitations follow SHA-256 policy (distinct from Argon2id)."""
    token_val = "unitecare_opaque_cryptographic_random_token_9999"

    # 1. Computes deterministic SHA-256 hex digest
    digest = hash_token(token_val)
    assert len(digest) == 64
    assert re.match(r"^[0-9a-f]{64}$", digest) is not None

    # 2. Distinct from Argon2id (never starts with $argon2id$)
    assert not digest.startswith("$argon2id$")

    # 3. Fast and deterministic for exact database lookups
    assert hash_token(token_val) == digest
    assert hash_token("different_token_123") != digest
