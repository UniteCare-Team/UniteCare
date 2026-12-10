"""Unit and API tests for the temporary staging-only AI provider smoke test."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.ai.dependencies import get_ai_gateway
from app.ai.enums import AIErrorCategory, AIProviderId
from app.ai.exceptions import AIGatewayError
from app.ai.providers.base import (
    AIProviderAdapter,
    ProviderCallRequest,
    ProviderCallResult,
    ProviderRegistry,
    ProviderRuntimeConfig,
)
from app.ai.registry import ModelRegistry, build_default_model_registry
from app.ai.schemas import ModelSpec
from app.ai.smoke_test import (
    SMOKE_TEST_ALLOWLIST,
    SmokeTestRejectedError,
    run_provider_smoke_test,
)
from app.auth.dependencies import get_audit_logger
from app.core.config import Settings
from app.database.session import get_db
from app.identity.enums import AuthAssuranceLevel, RoleCode
from app.main import app
from app.sessions.dependencies import get_current_principal


class _FakeAdapter(AIProviderAdapter):
    is_mock = False
    is_external = True

    def __init__(self, provider_id: AIProviderId, *, fail_with: Exception | None = None) -> None:
        self.provider_id = provider_id
        self.fail_with = fail_with
        self.calls: list[ProviderCallRequest] = []

    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        self.calls.append(request)
        if self.fail_with is not None:
            raise self.fail_with
        return ProviderCallResult(
            output_text="OK",
            input_tokens=5,
            output_tokens=1,
            raw_model_id=request.model_id,
        )


class _FakeAuditLogger:
    def __init__(self) -> None:
        self.events: list[tuple[str, object, dict[str, object] | None]] = []

    def log_auth_event(
        self,
        event_name: str,
        *,
        user_id=None,
        details: dict[str, object] | None = None,
    ) -> None:
        self.events.append((event_name, user_id, details))


def _make_settings(**overrides) -> Settings:
    defaults = {
        "environment": "staging",
        "ai_enabled": False,
        "ai_allow_paid_models": False,
        "ai_allowed_models": [],
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _make_registry(
    provider_id: AIProviderId,
    *,
    adapter: AIProviderAdapter | None = None,
    enabled: bool = True,
    api_key_configured: bool = True,
) -> ProviderRegistry:
    reg = ProviderRegistry()
    reg.register(
        adapter or _FakeAdapter(provider_id),
        ProviderRuntimeConfig(
            provider_id=provider_id,
            enabled=enabled,
            api_key_configured=api_key_configured,
        ),
    )
    return reg


@pytest.mark.parametrize("provider_id,model_id", list(SMOKE_TEST_ALLOWLIST.items()))
def test_smoke_test_succeeds_for_each_allowlisted_provider_with_ai_disabled(
    provider_id: AIProviderId,
    model_id: str,
) -> None:
    settings = _make_settings(environment="staging", ai_enabled=False)
    adapter = _FakeAdapter(provider_id)
    reg = _make_registry(provider_id, adapter=adapter)

    result = run_provider_smoke_test(
        provider_id=provider_id,
        model_id=model_id,
        settings=settings,
        provider_registry=reg,
    )

    assert result.status == "ok"
    assert result.ai_enabled is False
    assert settings.ai_enabled is False
    assert result.provider_id == provider_id
    assert result.model_id == model_id
    assert len(adapter.calls) == 1
    assert adapter.calls[0].task.retry_policy.max_retries == 0
    assert adapter.calls[0].task.fallback_models == ()
    assert adapter.calls[0].max_output_tokens == 16
    assert adapter.calls[0].timeout_seconds == 8.0


@pytest.mark.parametrize("env_name", ["development", "test", "production"])
def test_smoke_test_rejects_non_staging_environments(env_name: str) -> None:
    settings = SimpleNamespace(is_staging=False, environment=env_name)
    reg = _make_registry(AIProviderId.GROQ)

    with pytest.raises(SmokeTestRejectedError) as exc_info:
        run_provider_smoke_test(
            provider_id=AIProviderId.GROQ,
            model_id="llama-3.3-70b-versatile",
            settings=settings,
            provider_registry=reg,
        )

    assert exc_info.value.status_code == 403


def test_smoke_test_rejects_invalid_provider_model_pair() -> None:
    settings = _make_settings(environment="staging")
    reg = _make_registry(AIProviderId.GROQ)

    with pytest.raises(SmokeTestRejectedError) as exc_info:
        run_provider_smoke_test(
            provider_id=AIProviderId.GROQ,
            model_id="gemini-2.5-flash",
            settings=settings,
            provider_registry=reg,
        )

    assert exc_info.value.status_code == 400


def test_smoke_test_rejects_paid_or_unknown_model() -> None:
    settings = _make_settings(environment="staging")
    reg = _make_registry(AIProviderId.GROQ)

    # Unknown model
    with pytest.raises(SmokeTestRejectedError):
        run_provider_smoke_test(
            provider_id=AIProviderId.GROQ,
            model_id="gpt-4o",
            settings=settings,
            provider_registry=reg,
        )

    # Paid model even if allowlist check were bypassed via custom registry
    default_spec = build_default_model_registry().get("llama-3.3-70b-versatile")
    assert default_spec is not None
    paid_registry = ModelRegistry()
    paid_registry.register(
        ModelSpec(
            model_id="llama-3.3-70b-versatile",
            provider_id=AIProviderId.GROQ,
            display_name="Paid Test",
            capabilities=default_spec.capabilities,
            is_paid=True,
            is_free_tier_approved=False,
        )
    )
    with pytest.raises(SmokeTestRejectedError, match="Zero-billing"):
        run_provider_smoke_test(
            provider_id=AIProviderId.GROQ,
            model_id="llama-3.3-70b-versatile",
            settings=settings,
            provider_registry=reg,
            model_registry=paid_registry,
        )


def test_smoke_test_rejects_missing_provider_credentials() -> None:
    settings = _make_settings(environment="staging")
    reg = _make_registry(AIProviderId.GROQ, api_key_configured=False)

    with pytest.raises(SmokeTestRejectedError):
        run_provider_smoke_test(
            provider_id=AIProviderId.GROQ,
            model_id="llama-3.3-70b-versatile",
            settings=settings,
            provider_registry=reg,
        )


def test_smoke_test_no_retries_and_no_fallback_on_provider_error() -> None:
    settings = _make_settings(environment="staging")
    adapter = _FakeAdapter(
        AIProviderId.GROQ,
        fail_with=AIGatewayError(
            "Upstream rate limit",
            error_category=AIErrorCategory.RATE_LIMITED,
        ),
    )
    other_adapter = _FakeAdapter(AIProviderId.GEMINI)
    reg = _make_registry(AIProviderId.GROQ, adapter=adapter)
    reg.register(
        other_adapter,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.GEMINI,
            enabled=True,
            api_key_configured=True,
        ),
    )

    result = run_provider_smoke_test(
        provider_id=AIProviderId.GROQ,
        model_id="llama-3.3-70b-versatile",
        settings=settings,
        provider_registry=reg,
    )

    assert result.status == "failed"
    assert result.error_category is not None
    assert len(adapter.calls) == 1
    assert len(other_adapter.calls) == 0


def test_smoke_test_api_requires_platform_admin_and_audits(monkeypatch) -> None:
    settings = _make_settings(environment="staging", ai_enabled=False)
    monkeypatch.setattr("app.api.v1.ai.get_settings", lambda: settings)

    adapter = _FakeAdapter(AIProviderId.GROQ)
    reg = _make_registry(AIProviderId.GROQ, adapter=adapter)
    fake_gateway = SimpleNamespace(providers=reg)
    audit_logger = _FakeAuditLogger()

    admin_principal = SimpleNamespace(
        user_id=uuid4(),
        is_active=True,
        mfa_verified=True,
        assurance_level=AuthAssuranceLevel.AAL2,
        has_role=lambda r: r == RoleCode.PLATFORM_ADMIN,
    )
    non_admin_principal = SimpleNamespace(
        user_id=uuid4(),
        is_active=True,
        mfa_verified=True,
        assurance_level=AuthAssuranceLevel.AAL1,
        has_role=lambda r: r == RoleCode.VOLUNTEER,
    )

    app.dependency_overrides[get_ai_gateway] = lambda: fake_gateway
    app.dependency_overrides[get_audit_logger] = lambda: audit_logger
    app.dependency_overrides[get_db] = lambda: iter([None])

    try:
        client = TestClient(app)

        # Unauthenticated -> 401
        app.dependency_overrides.pop(get_current_principal, None)
        unauth_resp = client.post(
            "/api/v1/ai/smoke-test",
            json={"provider_id": "groq", "model_id": "llama-3.3-70b-versatile"},
        )
        assert unauth_resp.status_code == 401

        # Non-Platform Admin -> 403
        app.dependency_overrides[get_current_principal] = lambda: non_admin_principal
        forbidden_resp = client.post(
            "/api/v1/ai/smoke-test",
            json={"provider_id": "groq", "model_id": "llama-3.3-70b-versatile"},
        )
        assert forbidden_resp.status_code == 403

        # Platform Admin -> 200
        app.dependency_overrides[get_current_principal] = lambda: admin_principal
        ok_resp = client.post(
            "/api/v1/ai/smoke-test",
            json={"provider_id": "groq", "model_id": "llama-3.3-70b-versatile"},
        )
        assert ok_resp.status_code == 200
        body = ok_resp.json()
        assert body["status"] == "ok"
        assert body["ai_enabled"] is False
        assert "api_key" not in str(body).lower()
        assert "authorization" not in str(body).lower()
        assert len(audit_logger.events) == 1
        event_name, user_id, details = audit_logger.events[0]
        assert event_name == "ai.smoke_test"
        assert user_id == admin_principal.user_id
        assert details is not None
        assert details["provider_id"] == "groq"
        assert details["outcome"] == "ok"
    finally:
        app.dependency_overrides.clear()
