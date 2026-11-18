"""Tests for centralized application configuration and production safety validators."""

import base64

import pytest

from app.core.config import Settings


def _valid_production_params() -> dict[str, object]:
    """Return a dictionary of valid production settings parameters."""
    valid_key = base64.b64encode(b"K" * 32).decode("ascii")
    return {
        "environment": "production",
        "otp_hmac_secret": "P" * 32,
        "csrf_secret_key": "C" * 32,
        "csrf_trusted_origins": ["https://app.unitecare.org"],
        "rate_limit_hmac_secret": "R" * 32,
        "mfa_current_key_version": "v1",
        "mfa_encryption_keys": {"v1": valid_key},
        "email_backend": "smtp",
        "otp_delivery_provider": "twilio",
    }


def test_development_default_settings() -> None:
    """Default settings instantiate cleanly in development."""
    settings = Settings()
    assert settings.is_development is True
    assert settings.is_production is False
    assert settings.environment == "development"
    assert settings.docs_url == "/docs"
    assert settings.redoc_url == "/redoc"
    assert settings.openapi_url == "/openapi.json"
    assert settings.get_mfa_key_ring() == {"v1": b"\x00" * 32}


def test_valid_production_settings() -> None:
    """Production settings instantiate successfully when all required parameters are provided."""
    params = _valid_production_params()
    settings = Settings(**params)
    assert settings.is_production is True
    assert settings.is_development is False
    assert settings.docs_url is None
    assert settings.redoc_url is None
    assert settings.openapi_url is None
    ring = settings.get_mfa_key_ring()
    assert "v1" in ring
    assert ring["v1"] == b"K" * 32
    assert settings.get_mfa_encryption_key("v1") == b"K" * 32


def test_production_rejects_default_or_short_otp_secret() -> None:
    """Production rejects default or <32 char OTP HMAC secrets."""
    base_params = _valid_production_params()

    # Default secret
    params = dict(base_params)
    params["otp_hmac_secret"] = (
        "unitecare-dev-otp-hmac-secret-change-in-prod-secure-key"
    )
    with pytest.raises(ValueError, match="Insecure or missing OTP_HMAC_SECRET"):
        Settings(**params)

    # Short secret
    params = dict(base_params)
    params["otp_hmac_secret"] = "short-secret"
    with pytest.raises(ValueError, match="Insecure or missing OTP_HMAC_SECRET"):
        Settings(**params)


def test_production_rejects_missing_or_short_csrf_secret() -> None:
    """Production rejects missing or <32 char CSRF secret."""
    base_params = _valid_production_params()

    params = dict(base_params)
    params["csrf_secret_key"] = None
    with pytest.raises(ValueError, match="CSRF_SECRET_KEY"):
        Settings(**params)

    params = dict(base_params)
    params["csrf_secret_key"] = "short-csrf"
    with pytest.raises(ValueError, match="CSRF_SECRET_KEY"):
        Settings(**params)


def test_production_rejects_empty_csrf_origins() -> None:
    """Production rejects empty CSRF trusted origins."""
    base_params = _valid_production_params()
    params = dict(base_params)
    params["csrf_trusted_origins"] = []
    with pytest.raises(ValueError, match="CSRF_TRUSTED_ORIGINS"):
        Settings(**params)


def test_production_rejects_missing_mfa_keys() -> None:
    """Production rejects missing MFA encryption keys."""
    base_params = _valid_production_params()
    params = dict(base_params)
    params["mfa_encryption_keys"] = {}
    with pytest.raises(ValueError, match="MFA_ENCRYPTION_KEYS"):
        Settings(**params)


def test_production_rejects_missing_active_mfa_version() -> None:
    """Production rejects when active MFA key version is not in keys."""
    base_params = _valid_production_params()
    params = dict(base_params)
    params["mfa_current_key_version"] = "v2"
    with pytest.raises(ValueError, match="not found in MFA_ENCRYPTION_KEYS"):
        Settings(**params)


def test_production_rejects_invalid_mfa_key_encoding_or_length() -> None:
    """Production rejects MFA keys that are not valid 32-byte Base64."""
    base_params = _valid_production_params()

    # Invalid base64
    params = dict(base_params)
    params["mfa_encryption_keys"] = {"v1": "not-valid-base64!!!"}
    with pytest.raises(ValueError, match="MFA key.*not valid 32-byte Base64"):
        Settings(**params)

    # Valid base64 but 16 bytes instead of 32 bytes
    short_key = base64.b64encode(b"K" * 16).decode("ascii")
    params = dict(base_params)
    params["mfa_encryption_keys"] = {"v1": short_key}
    with pytest.raises(ValueError, match="must decode to exactly 32 bytes"):
        Settings(**params)


def test_production_rejects_missing_or_short_rate_limit_secret() -> None:
    """Production rejects missing or <32 char rate limit secret."""
    base_params = _valid_production_params()

    params = dict(base_params)
    params["rate_limit_hmac_secret"] = None
    with pytest.raises(ValueError, match="RATE_LIMIT_HMAC_SECRET"):
        Settings(**params)

    params = dict(base_params)
    params["rate_limit_hmac_secret"] = "short-rate-limit"
    with pytest.raises(ValueError, match="RATE_LIMIT_HMAC_SECRET"):
        Settings(**params)


def test_production_rejects_insecure_email_backend() -> None:
    """Production rejects console and memory email backends."""
    base_params = _valid_production_params()

    for backend in ("console", "memory"):
        params = dict(base_params)
        params["email_backend"] = backend
        with pytest.raises(ValueError, match="Insecure email backend"):
            Settings(**params)


def test_production_rejects_unavailable_otp_delivery_provider() -> None:
    """Production rejects unavailable or mock OTP delivery providers."""
    base_params = _valid_production_params()

    for provider in ("unavailable", "mock", "test", ""):
        params = dict(base_params)
        params["otp_delivery_provider"] = provider
        with pytest.raises(ValueError, match="Real OTP delivery provider required"):
            Settings(**params)


def test_secret_exclusion_from_repr_and_dump() -> None:
    """Secrets and credentials must not appear in repr or model_dump."""
    params = _valid_production_params()
    settings = Settings(**params)
    dumped = settings.model_dump()
    repr_str = repr(settings)

    for field in (
        "database_url",
        "migration_database_url",
        "otp_hmac_secret",
        "csrf_secret_key",
        "mfa_encryption_keys",
        "rate_limit_hmac_secret",
    ):
        assert field not in dumped, f"Field {field} unexpectedly in model_dump"
        # Verify secret values are not in repr
        val = params.get(field)
        if isinstance(val, str):
            assert val not in repr_str, f"Secret value for {field} leaked in repr"


def test_migration_database_url_configuration_and_precedence(monkeypatch) -> None:
    """Verify migration_database_url aliases and precedence in Alembic env.py."""
    from migrations.env import get_migration_url

    # 1. Fallback to DATABASE_URL when MIGRATION_DATABASE_URL is absent
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://app_user:app_pass@ep-pooler.neon.tech/unitecare"
    )
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.delenv("UNITECARE_MIGRATION_DATABASE_URL", raising=False)

    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    assert settings.migration_database_url is None
    url = get_migration_url()
    assert url.host == "ep-pooler.neon.tech"

    # 2. Preference for MIGRATION_DATABASE_URL when present
    monkeypatch.setenv(
        "MIGRATION_DATABASE_URL",
        "postgresql://mig_user:mig_pass@ep-direct.neon.tech/unitecare",
    )
    get_settings.cache_clear()
    settings2 = get_settings()
    assert (
        settings2.migration_database_url
        == "postgresql://mig_user:mig_pass@ep-direct.neon.tech/unitecare"
    )
    mig_url = get_migration_url()
    assert mig_url.host == "ep-direct.neon.tech"
    assert mig_url.username == "mig_user"

    # 3. UniteCare prefixed alias
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.setenv(
        "UNITECARE_MIGRATION_DATABASE_URL",
        "postgresql://prefixed_user:prefixed_pass@ep-direct-prefix.neon.tech/unitecare",
    )
    get_settings.cache_clear()
    settings3 = get_settings()
    assert (
        settings3.migration_database_url
        == "postgresql://prefixed_user:prefixed_pass@ep-direct-prefix.neon.tech/unitecare"
    )
    mig_url3 = get_migration_url()
    assert mig_url3.host == "ep-direct-prefix.neon.tech"

    get_settings.cache_clear()
