"""Application configuration using Pydantic Settings.

Centralizes configuration for the UniteCare backend service.
Supports environment-based configuration with 'UNITECARE_' prefix,
except for DATABASE_URL which is mapped without prefix.
"""

from functools import lru_cache

from pydantic import AliasChoices, Field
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
