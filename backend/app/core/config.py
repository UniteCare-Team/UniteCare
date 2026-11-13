"""Application configuration using Pydantic Settings.

Centralizes configuration for the UniteCare backend service.
Supports environment-based configuration with 'UNITECARE_' prefix,
except for DATABASE_URL which is mapped without prefix.
"""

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

    # WP5-C Mobile OTP Authentication Settings
    otp_length: int = Field(default=6, ge=4, le=10)
    otp_expiry_seconds: int = Field(default=300, ge=60, le=3600)  # 5 minutes
    otp_max_attempts: int = Field(default=5, ge=1, le=10)
    otp_resend_cooldown_seconds: int = Field(default=30, ge=10, le=600)
    otp_rate_limit_per_phone_window: int = Field(default=5, ge=1, le=100)
    otp_rate_limit_window_minutes: int = Field(default=15, ge=1, le=1440)
    otp_rate_limit_daily: int = Field(default=10, ge=1, le=200)
    otp_rate_limit_source_daily: int = Field(default=30, ge=1, le=500)
    otp_delivery_provider: str = Field(default="unavailable")
    otp_delivery_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)
    otp_hmac_secret: str = Field(
        default="unitecare-dev-otp-hmac-secret-change-in-prod-secure-key",
        validation_alias=AliasChoices(
            "OTP_HMAC_SECRET",
            "UNITECARE_OTP_HMAC_SECRET",
        ),
        repr=False,
        exclude=True,
    )

    # WP5-D Session CSRF Protection
    csrf_secret_key: str | None = Field(
        default=None,
        repr=False,
        exclude=True,
    )
    csrf_trusted_origins: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        """Reject insecure default secrets in production."""
        if self.is_production:
            insecure_secret = "unitecare-dev-otp-hmac-secret-change-in-prod-secure-key"
            if (
                not self.otp_hmac_secret
                or self.otp_hmac_secret == insecure_secret
                or len(self.otp_hmac_secret) < 32
            ):
                raise ValueError(
                    "Insecure or missing OTP_HMAC_SECRET in production environment. "
                    "A secure secret of at least 32 characters is required."
                )

            if not self.csrf_secret_key or len(self.csrf_secret_key) < 32:
                raise ValueError(
                    "Missing or insecure CSRF_SECRET_KEY in production. "
                    "A secure secret of at least 32 characters is required."
                )

            if not self.csrf_trusted_origins:
                raise ValueError(
                    "CSRF_TRUSTED_ORIGINS must be configured in production."
                )

        return self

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
