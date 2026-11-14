"""Application configuration using Pydantic Settings.

Centralizes configuration for the UniteCare backend service.
Supports environment-based configuration with 'UNITECARE_' prefix,
except for DATABASE_URL which is mapped without prefix.
"""

import base64
from functools import lru_cache

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings model."""

    model_config = SettingsConfigDict(
        env_prefix="UNITECARE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Core Application Settings
    app_name: str = "UniteCare"
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Database Settings
    # Mapped directly to DATABASE_URL without the UNITECARE_ prefix
    # Excluded from repr and serialization to avoid leaking credentials
    database_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DATABASE_URL", "UNITECARE_DATABASE_URL"),
        repr=False,
        exclude=True,
    )

    # Auth & Password Policy (WP5-B)
    auth_password_min_length: int = 12
    auth_password_max_length: int = 128

    # Argon2id Hashing Parameters (OWASP Recommended)
    argon2_time_cost: int = 3
    argon2_memory_cost: int = 65536  # 64 MiB
    argon2_parallelism: int = 4
    argon2_hash_len: int = 32
    argon2_salt_len: int = 16

    # MFA & Key Encryption Settings
    mfa_current_key_version: str = "v1"
    mfa_encryption_keys: dict[str, str] = Field(
        default_factory=dict,
        validation_alias=AliasChoices(
            "UNITECARE_MFA_ENCRYPTION_KEYS", "MFA_ENCRYPTION_KEYS"
        ),
        repr=False,
        exclude=True,
    )
    mfa_challenge_ttl_seconds: int = (
        300  # Default challenge TTL: 5 minutes (300 seconds)
    )
    mfa_enrollment_challenge_ttl_seconds: int = (
        600  # Initial enrollment challenge TTL: 10 minutes (600 seconds)
    )
    mfa_login_challenge_ttl_seconds: int = (
        300  # Login challenge TTL: 5 minutes (300 seconds)
    )
    mfa_reauth_window_seconds: int = (
        300  # Recent re-auth window: 5 minutes (300 seconds)
    )
    mfa_challenge_max_attempts: int = 5

    # Token Lifetimes
    password_reset_token_ttl_seconds: int = 900  # 15 minutes
    invitation_token_ttl_seconds: int = 172800  # 48 hours

    # Rate Limiting Settings
    rate_limit_ip_max: int = 25
    rate_limit_ip_window_seconds: int = 900  # 15 minutes
    rate_limit_target_ip_max: int = 5
    rate_limit_target_ip_window_seconds: int = 900  # 15 minutes
    rate_limit_hmac_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_RATE_LIMIT_HMAC_SECRET", "RATE_LIMIT_HMAC_SECRET"
        ),
        repr=False,
        exclude=True,
    )
    trusted_proxies: list[str] = Field(default_factory=list)

    # Email Delivery Backend Selection
    email_backend: str = "console"  # "console", "memory", "smtp"

    @model_validator(mode="after")
    def validate_production_security_configuration(self) -> Settings:
        """Enforce strict production configuration validation."""
        if self.is_production:
            if not self.mfa_encryption_keys:
                raise ValueError(
                    "Production configuration error: MFA encryption keys (MFA_ENCRYPTION_KEYS) "
                    "must be provided."
                )
            if self.mfa_current_key_version not in self.mfa_encryption_keys:
                raise ValueError(
                    f"Production configuration error: Current MFA key version '{self.mfa_current_key_version}' "
                    f"not found in MFA_ENCRYPTION_KEYS."
                )
            for ver, raw_key in self.mfa_encryption_keys.items():
                try:
                    decoded = base64.b64decode(raw_key)
                    if len(decoded) != 32:
                        raise ValueError(
                            f"Key '{ver}' must decode to exactly 32 bytes (got {len(decoded)})."
                        )
                except Exception as exc:
                    raise ValueError(
                        f"Production configuration error: MFA key '{ver}' is not valid 32-byte Base64: {exc}"
                    ) from exc

            if (
                not self.rate_limit_hmac_secret
                or len(self.rate_limit_hmac_secret.strip()) < 32
            ):
                raise ValueError(
                    "Production configuration error: Rate limit HMAC secret (RATE_LIMIT_HMAC_SECRET) "
                    "must be configured with at least 32 characters in production."
                )

            if self.email_backend.strip().lower() in ("console", "memory"):
                raise ValueError(
                    f"Production configuration error: Insecure email backend '{self.email_backend}' "
                    "cannot be used in production."
                )

        return self

    def get_mfa_key_ring(self) -> dict[str, bytes]:
        """Return the decoded 32-byte binary key ring for AES-256-GCM operations."""
        if not self.mfa_encryption_keys:
            # Fallback 32-byte zero key for isolated local development and tests
            return {"v1": b"\x00" * 32}

        ring: dict[str, bytes] = {}
        for ver, key_b64 in self.mfa_encryption_keys.items():
            decoded = base64.b64decode(key_b64)
            if len(decoded) != 32:
                raise ValueError(
                    f"MFA key '{ver}' must be exactly 32 bytes (got {len(decoded)})."
                )
            ring[ver] = decoded
        return ring

    def get_mfa_encryption_key(self, version: str | None = None) -> bytes:
        """Return the active or specified version's 32-byte binary key."""
        target_version = version or self.mfa_current_key_version
        ring = self.get_mfa_key_ring()
        if target_version not in ring:
            raise KeyError(
                f"MFA key version '{target_version}' not found in active key ring."
            )
        return ring[target_version]

    @property
    def is_production(self) -> bool:
        """Return True if the current environment is production."""
        return self.environment.strip().lower() in {"production", "prod"}

    @property
    def is_development(self) -> bool:
        """Return True if the current environment is development."""
        return self.environment.strip().lower() in {"development", "dev"}

    @property
    def docs_url(self) -> str | None:
        """OpenAPI Swagger UI documentation URL (enabled only in development)."""
        return "/docs" if self.is_development else None

    @property
    def redoc_url(self) -> str | None:
        """ReDoc documentation URL (enabled only in development)."""
        return "/redoc" if self.is_development else None

    @property
    def openapi_url(self) -> str | None:
        """OpenAPI schema JSON endpoint URL (enabled only in development)."""
        return "/openapi.json" if self.is_development else None


@lru_cache
def get_settings() -> Settings:
    """Return a cached instance of application settings."""
    return Settings()
