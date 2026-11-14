"""Cryptographic and security primitives for WP5-B authentication.

Implements:
- Argon2id password hashing and verification with dummy constant-time mitigation.
- Authenticated AES-256-GCM secret encryption with Authenticated Additional Data (AAD)
  and canonical key versioning.
- RFC 6238 TOTP computation, verification, drift tolerance, and replay prevention.
- Crockford's Base32 single-use recovery code generation and normalization.
"""

import base64
import binascii
import hashlib
import hmac
import os
import secrets
import struct
import time
from typing import Final
from urllib.parse import quote

import argon2
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.auth.exceptions import PasswordPolicyViolationError
from app.core.config import Settings, get_settings

CROCKFORD_BASE32: Final[str] = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


class PasswordHasher:
    """Argon2id password hasher and verifier conforming to OWASP specifications."""

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        self._hasher = argon2.PasswordHasher(
            time_cost=cfg.argon2_time_cost,
            memory_cost=cfg.argon2_memory_cost,
            parallelism=cfg.argon2_parallelism,
            hash_len=cfg.argon2_hash_len,
            salt_len=cfg.argon2_salt_len,
            type=argon2.Type.ID,
        )
        # Precompute dummy hash for constant-time failure paths
        self._dummy_hash: Final[str] = self._hasher.hash(
            "dummy_constant_password_unitecare"
        )

    def hash(self, password: str) -> str:
        """Hash a plaintext password using Argon2id."""
        return self._hasher.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        """Verify password against an Argon2id hash with constant-time safety."""
        try:
            return self._hasher.verify(password_hash, password)
        except VerifyMismatchError, InvalidHashError:
            return False

    def verify_dummy(self, password: str) -> bool:
        """Execute genuine Argon2id verification against dummy hash for timing mitigation."""
        try:
            self._hasher.verify(self._dummy_hash, password)
        except VerifyMismatchError, InvalidHashError:
            pass
        return False

    def needs_rehash(self, password_hash: str) -> bool:
        """Check whether password hash requires re-hashing due to parameter updates."""
        return self._hasher.check_needs_rehash(password_hash)


class SecretCipher:
    """Authenticated AES-256-GCM cipher for sensitive secrets at rest with AAD binding."""

    @staticmethod
    def encrypt(
        key_bytes: bytes,
        plaintext: str,
        aad: bytes,
        *,
        key_version: str = "v1",
    ) -> str:
        """Encrypt plaintext using AES-256-GCM and return versioned serialized string.

        Format:
            key_version$base64_urlsafe(nonce_12B + ciphertext + tag_16B)
        """
        if len(key_bytes) != 32:
            raise ValueError(
                f"AES-256 key must be exactly 32 bytes (got {len(key_bytes)})."
            )

        aesgcm = AESGCM(key_bytes)
        nonce = os.urandom(12)
        ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad)
        payload_b64 = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
        return f"{key_version}${payload_b64}"

    @staticmethod
    def decrypt(
        key_ring: dict[str, bytes],
        serialized: str,
        aad: bytes,
    ) -> tuple[str, str]:
        """Decrypt serialized ciphertext using the specified key ring and verified AAD.

        Returns:
            Tuple of (key_version, decrypted_plaintext).
        """
        if "$" not in serialized:
            raise ValueError("Malformed ciphertext: missing version prefix.")

        key_version, _, payload_b64 = serialized.partition("$")
        if key_version not in key_ring:
            raise KeyError(
                f"Encryption key version '{key_version}' not found in active key ring."
            )

        key_bytes = key_ring[key_version]
        if len(key_bytes) != 32:
            raise ValueError(
                f"AES-256 key for '{key_version}' must be exactly 32 bytes."
            )

        try:
            raw = base64.urlsafe_b64decode(payload_b64.encode("ascii"))
        except Exception as exc:
            raise ValueError(f"Malformed ciphertext payload encoding: {exc}") from exc

        if len(raw) < 28:  # 12 bytes nonce + 16 bytes auth tag minimum
            raise ValueError("Ciphertext payload is too short to be valid AES-GCM.")

        nonce = raw[:12]
        ciphertext = raw[12:]
        aesgcm = AESGCM(key_bytes)

        # AESGCM.decrypt raises InvalidTag if ciphertext or AAD has been tampered with
        decrypted_bytes = aesgcm.decrypt(nonce, ciphertext, aad)
        return key_version, decrypted_bytes.decode("utf-8")


class TotpManager:
    """RFC 6238 Time-Based One-Time Password (TOTP) generator and validator."""

    @staticmethod
    def generate_secret() -> str:
        """Generate a cryptographically secure 160-bit (20-byte) Base32 secret."""
        raw_bytes = os.urandom(20)
        return base64.b32encode(raw_bytes).decode("ascii")

    @staticmethod
    def build_totp_uri(
        secret_base32: str,
        email: str,
        *,
        issuer: str = "UniteCare",
    ) -> str:
        """Construct canonical otpauth:// URI for authenticator enrollment."""
        clean_issuer = quote(issuer.strip())
        clean_email = quote(email.strip().lower())
        clean_secret = secret_base32.strip().replace(" ", "").upper()
        return (
            f"otpauth://totp/{clean_issuer}:{clean_email}"
            f"?secret={clean_secret}&issuer={clean_issuer}&algorithm=SHA1&digits=6&period=30"
        )

    @classmethod
    def generate_code(
        cls,
        secret_base32: str,
        *,
        step: int | None = None,
        timestamp: float | None = None,
        digits: int = 6,
    ) -> str:
        """Generate a TOTP code for the specified time step (defaults to 6 digits)."""
        if step is None:
            now = timestamp if timestamp is not None else time.time()
            step = int(now) // 30

        clean_secret = secret_base32.strip().replace(" ", "").upper()
        # Add required Base32 padding if missing
        missing_padding = len(clean_secret) % 8
        if missing_padding:
            clean_secret += "=" * (8 - missing_padding)

        try:
            secret_bytes = base64.b32decode(clean_secret, casefold=True)
        except Exception as exc:
            raise ValueError(f"Invalid Base32 TOTP secret: {exc}") from exc

        if not secret_bytes:
            raise ValueError("Base32 TOTP secret cannot be empty.")

        msg = struct.pack(">Q", step)
        digest = hmac.new(secret_bytes, msg, hashlib.sha1).digest()

        # Dynamic truncation (RFC 4226 Section 5.4 / RFC 6238)
        offset = digest[-1] & 0x0F
        code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
        modulo = 10**digits
        return str(code_int % modulo).zfill(digits)

    @classmethod
    def verify_code(
        cls,
        secret_base32: str,
        code: str,
        *,
        last_verified_step: int | None = None,
        drift_window: int = 1,
        timestamp: float | None = None,
    ) -> int | None:
        """Verify a 6-digit TOTP code against drift window, returning verified step or None.

        Enforces replay protection: returns None if the matching step is <= last_verified_step.
        Returns None safely if secret is invalid Base32 or code is malformed.
        """
        cleaned_code = code.strip()
        if len(cleaned_code) != 6 or not cleaned_code.isdigit():
            return None

        now = timestamp if timestamp is not None else time.time()
        current_step = int(now) // 30

        try:
            # Scan allowed drift steps [current_step - drift, current_step + drift]
            for s in range(
                current_step - drift_window, current_step + drift_window + 1
            ):
                expected = cls.generate_code(secret_base32, step=s, digits=6)
                if secrets.compare_digest(cleaned_code, expected):
                    if last_verified_step is not None and s <= last_verified_step:
                        # Code matches an already-verified step: rejected as replay
                        return None
                    return s
        except ValueError, binascii.Error:
            return None

        return None


def generate_recovery_codes(count: int = 10) -> list[str]:
    """Generate single-use backup recovery codes using Crockford Base32.

    Format: XXXX-XXXX-XXXX-XXXX (16 chars, 80 bits entropy).
    """
    codes: list[str] = []
    for _ in range(count):
        chars = [secrets.choice(CROCKFORD_BASE32) for _ in range(16)]
        formatted = f"{''.join(chars[0:4])}-{''.join(chars[4:8])}-{''.join(chars[8:12])}-{''.join(chars[12:16])}"
        codes.append(formatted)
    return codes


def normalize_recovery_code(raw_code: str) -> str:
    """Normalize a recovery code by upper-casing and stripping whitespace/hyphens."""
    return raw_code.strip().upper().replace("-", "").replace(" ", "")


def hash_recovery_code(raw_code: str, hasher: PasswordHasher | None = None) -> str:
    """Hash a normalized recovery code using Argon2id.

    Enforces Argon2id storage policy for recovery codes.
    """
    normalized = normalize_recovery_code(raw_code)
    active_hasher = hasher or PasswordHasher()
    return active_hasher.hash(normalized)


def verify_recovery_code(
    code_hash: str,
    raw_code: str,
    hasher: PasswordHasher | None = None,
) -> bool:
    """Safely verify a user-supplied recovery code against an Argon2id hash."""
    normalized = normalize_recovery_code(raw_code)
    active_hasher = hasher or PasswordHasher()
    return active_hasher.verify(code_hash, normalized)


def generate_recovery_code_pairs(
    count: int = 10,
    hasher: PasswordHasher | None = None,
) -> list[tuple[str, str]]:
    """Generate plaintext recovery codes and their Argon2id hashes.

    Returns a list of (plaintext_display_code, argon2id_hash) tuples.
    Preserves one-time display of plaintext codes formatted as XXXX-XXXX-XXXX-XXXX.
    """
    plaintexts = generate_recovery_codes(count)
    active_hasher = hasher or PasswordHasher()
    return [
        (code, hash_recovery_code(code, hasher=active_hasher)) for code in plaintexts
    ]


def hash_token(raw_token: str) -> str:
    """Compute standard SHA-256 hex digest for opaque random tokens.

    Used strictly for cryptographically random tokens (MFA challenge, reset, invite).
    """
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def validate_password_policy(
    password: str,
    *,
    min_length: int = 12,
    max_length: int = 128,
) -> None:
    """Validate password conforms to minimum 12, maximum 128 character policy.

    Spaces and passphrases allowed. No silent trimming or truncation.
    Raises PasswordPolicyViolationError on failure.
    """
    if not isinstance(password, str):
        raise PasswordPolicyViolationError("Password must be a valid string.")
    if len(password) < min_length:
        raise PasswordPolicyViolationError(
            f"Password must be at least {min_length} characters in length."
        )
    if len(password) > max_length:
        raise PasswordPolicyViolationError(
            f"Password cannot exceed {max_length} characters in length."
        )
