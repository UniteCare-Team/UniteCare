"""API tests for the temporary staging-only AI smoke-test endpoint."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.ai.dependencies import get_ai_gateway
from app.ai.smoke_test import SmokeTestResult
from app.api.v1 import ai as ai_api
from app.auth.dependencies import get_audit_logger
from app.core.config import Settings
from app.database.session import get_db
from app.identity.enums import AuthAssuranceLevel, RoleCode
from app.main import app
from app.sessions.dependencies import get_current_principal


class FakeAuditLogger:
    def __init__(self) -> None:
        self.events = []

    def log_auth_event(self, event_name, *, user_id=None, details=None) -> None:
        self.events.append((event_name, user_id, details))


def _principal(role: RoleCode, aal: AuthAssuranceLevel):
    return type(
        "Principal",
        (),
        {
            "user_id": uuid4(),
            "is_active": True,
            "mfa_verified": aal == AuthAssuranceLevel.AAL2,
            "assurance_level": aal,
            "has_role": lambda self, requested: requested == role,
        },
    )()


def test_staging_smoke_test_requires_platform_admin_and_aal2(monkeypatch) -> None:
    monkeypatch.setattr(
        ai_api,
        "get_settings",
        lambda: Settings(environment="staging", ai_enabled=False),
    )
    app.dependency_overrides[get_ai_gateway] = lambda: object()
    app.dependency_overrides[get_audit_logger] = lambda: FakeAuditLogger()
    app.dependency_overrides[get_db] = lambda: iter([None])
    try:
        client = TestClient(app)
        app.dependency_overrides.pop(get_current_principal, None)
        response = client.post(
            "/api/v1/ai/smoke-test",
            json={"provider_id": "groq", "model_id": "llama-3.3-70b-versatile"},
        )
        assert response.status_code == 401

        app.dependency_overrides[get_current_principal] = lambda: _principal(
            RoleCode.VOLUNTEER, AuthAssuranceLevel.AAL1
        )
        response = client.post(
            "/api/v1/ai/smoke-test",
            json={"provider_id": "groq", "model_id": "llama-3.3-70b-versatile"},
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("env_name", ["development", "test", "production"])
def test_staging_smoke_test_rejects_non_staging(monkeypatch, env_name: str) -> None:
    monkeypatch.setattr(
        ai_api,
        "get_settings",
        lambda: SimpleNamespace(
            is_staging=False, environment=env_name, ai_enabled=False
        ),
    )
    app.dependency_overrides[get_current_principal] = lambda: _principal(
        RoleCode.PLATFORM_ADMIN, AuthAssuranceLevel.AAL2
    )
    app.dependency_overrides[get_ai_gateway] = lambda: object()
    app.dependency_overrides[get_audit_logger] = lambda: FakeAuditLogger()
    try:
        response = TestClient(app).post(
            "/api/v1/ai/smoke-test",
            json={"provider_id": "groq", "model_id": "llama-3.3-70b-versatile"},
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_staging_smoke_test_rejects_non_allowlisted_model(monkeypatch) -> None:
    monkeypatch.setattr(
        ai_api,
        "get_settings",
        lambda: Settings(environment="staging", ai_enabled=False),
    )
    app.dependency_overrides[get_current_principal] = lambda: _principal(
        RoleCode.PLATFORM_ADMIN, AuthAssuranceLevel.AAL2
    )
    app.dependency_overrides[get_ai_gateway] = lambda: object()
    app.dependency_overrides[get_audit_logger] = lambda: FakeAuditLogger()
    try:
        response = TestClient(app).post(
            "/api/v1/ai/smoke-test",
            json={"provider_id": "groq", "model_id": "gemini-2.5-flash"},
        )
        assert response.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_staging_smoke_test_uses_fixed_synthetic_prompt_and_existing_safe_runner(
    monkeypatch,
) -> None:
    settings = Settings(environment="staging", ai_enabled=False)
    monkeypatch.setattr(ai_api, "get_settings", lambda: settings)
    captured = {}

    def fake_runner(request, *, settings, gateway):
        captured["request"] = request
        captured["settings"] = settings
        captured["gateway"] = gateway
        return SmokeTestResult(
            success=True,
            provider_id="gemini",
            model_id="gemini-2.5-flash-lite",
            error_category=None,
        )

    monkeypatch.setattr(ai_api, "run_controlled_provider_smoke_test", fake_runner)
    audit = FakeAuditLogger()
    gateway = object()
    app.dependency_overrides[get_current_principal] = lambda: _principal(
        RoleCode.PLATFORM_ADMIN, AuthAssuranceLevel.AAL2
    )
    app.dependency_overrides[get_ai_gateway] = lambda: gateway
    app.dependency_overrides[get_audit_logger] = lambda: audit
    try:
        response = TestClient(app).post(
            "/api/v1/ai/smoke-test",
            json={"provider_id": "gemini", "model_id": "gemini-2.5-flash-lite"},
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert captured["request"].synthetic_prompt == "Respond with exactly: OK"
        assert captured["request"].timeout_seconds == 8.0
        assert captured["request"].max_output_tokens == 16
        assert captured["request"].synthetic_data_confirmed is True
        assert captured["settings"].ai_enabled is False
        assert captured["gateway"] is gateway
        assert audit.events[0][0] == "ai.smoke_test"
        assert audit.events[0][2]["outcome"] == "ok"
    finally:
        app.dependency_overrides.clear()
