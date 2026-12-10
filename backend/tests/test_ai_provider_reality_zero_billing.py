"""Regression tests for AI Provider Reality Repair, Task Safety & Zero-Billing Controls."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Self
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ModelAvailabilityStatus,
    PricingStatus,
    TaskIdentifier,
)
from app.ai.exceptions import (
    AIConfigurationError,
    AIValidationError,
)
from app.ai.gateway import _TASK_SETTINGS_FLAGS, build_ai_gateway
from app.ai.providers.base import ProviderCallRequest, ProviderCallResult
from app.ai.providers.cloudflare import CloudflareWorkersAIAdapter
from app.ai.providers.gemini import GeminiProviderAdapter
from app.ai.providers.groq import GroqProviderAdapter
from app.ai.providers.nvidia_nim import NvidiaNimProviderAdapter
from app.ai.providers.openrouter import OpenRouterFreeProviderAdapter
from app.ai.registry import (
    MOCK_TEXT_STRUCTURED_MODEL,
    build_default_model_registry,
    build_default_task_registry,
)
from app.ai.schemas import (
    AIRequest,
    SummarizationInput,
    SummarizationOutput,
    TaskConfig,
)
from app.ai.smoke_test import SmokeTestRequest, run_controlled_provider_smoke_test
from app.api.v1.ai import STAGING_SMOKE_TEST_ALLOWLIST, StagingAISmokeTestRequest
from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import (
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.main import create_app
from app.sessions.enums import ClientType
from app.sessions.service import SessionService


def test_every_task_identifier_mapped_and_missing_task_flags_fail_closed() -> None:
    """All TaskIdentifiers have explicit flags; unmapped/unknown/false tasks fail closed."""
    for tid in TaskIdentifier:
        assert tid.value in _TASK_SETTINGS_FLAGS, (
            f"TaskIdentifier.{tid.name} missing from _TASK_SETTINGS_FLAGS"
        )

    cfg_default = Settings(_env_file=None)
    assert cfg_default.ai_enabled is False
    assert cfg_default.ai_text_summarization_enabled is False
    assert cfg_default.ai_image_document_ocr_enabled is False

    # Even with AI_ENABLED=true and ai_enabled_tasks populated, unflagged tasks stay disabled
    cfg_global_only = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        ai_allow_mock_provider=True,
        ai_enabled_providers=["mock"],
        ai_enabled_tasks=[
            TaskIdentifier.TEXT_SUMMARIZATION.value,
            TaskIdentifier.IMAGE_DOCUMENT_OCR.value,
            "unmapped_custom_task",
        ],
    )
    tasks = build_default_task_registry()
    tasks.register(
        TaskConfig(
            task_id="unmapped_custom_task",
            purpose="Custom unmapped task must fail closed.",
            input_schema=SummarizationInput,
            output_schema=SummarizationOutput,
            primary_model=MOCK_TEXT_STRUCTURED_MODEL,
            allowed_providers=(AIProviderId.MOCK,),
            enabled=True,
        )
    )
    gw = build_ai_gateway(settings=cfg_global_only)
    gw._tasks = tasks

    for tid_val in (
        TaskIdentifier.TEXT_SUMMARIZATION.value,
        TaskIdentifier.IMAGE_DOCUMENT_OCR.value,
        "unmapped_custom_task",
    ):
        resp = gw.execute(
            AIRequest(
                task_id=tid_val,
                payload={"source_text": "Clean water request in Ward 1."},
            )
        )
        assert resp.success is False
        assert resp.error_category == AIErrorCategory.TASK_DISABLED

    unknown = gw.execute(AIRequest(task_id="does_not_exist", payload={}))
    assert unknown.success is False
    assert unknown.error_category == AIErrorCategory.TASK_NOT_FOUND


def test_retired_trial_and_unknown_models_blocked_at_gateway_and_adapters() -> None:
    """Deprecated, trial-only, and unknown-pricing external models cannot execute under zero-billing."""
    retired_models = (
        (AIProviderId.GROQ, "llama-3.3-70b-versatile"),
        (AIProviderId.GROQ, "llama-3.1-8b-instant"),
        (AIProviderId.NVIDIA_NIM, "meta/llama-3.1-8b-instruct"),
        (AIProviderId.NVIDIA_NIM, "meta/llama-3.3-70b-instruct"),
        (AIProviderId.NVIDIA_NIM, "deepseek-ai/deepseek-v4-flash"),
        (AIProviderId.CLOUDFLARE_WORKERS_AI, "@cf/meta/llama-3.1-8b-instruct"),
        (AIProviderId.GEMINI, "gemini-2.5-flash"),
        (AIProviderId.GEMINI, "gemini-2.0-flash"),
        (AIProviderId.GEMINI, "text-embedding-004"),
        (AIProviderId.OPENROUTER, "nvidia/nemotron-3-super-120b-a12b:free"),
        (AIProviderId.OPENROUTER, "meta-llama/llama-3.3-70b-instruct:free"),
    )
    mr = build_default_model_registry()
    for prov_id, mid in retired_models:
        spec = mr.get(mid, provider_id=prov_id)
        assert spec is not None
        assert spec.is_deprecated is True
        assert spec.availability_status == ModelAvailabilityStatus.DEPRECATED
        assert spec.pricing_status == PricingStatus.NOT_AVAILABLE
        assert spec.is_free_tier_approved is False

    # NVIDIA finite-trial models must be TRIAL_ONLY & REQUIRES_VERIFICATION
    for trial_mid in (
        "nvidia/nemotron-3-nano-30b-a3b",
        "nvidia/nemotron-3-super-120b-a12b",
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    ):
        spec = mr.get(trial_mid, provider_id=AIProviderId.NVIDIA_NIM)
        assert spec is not None
        assert spec.pricing_status == PricingStatus.TRIAL_ONLY
        assert spec.availability_status == ModelAvailabilityStatus.REQUIRES_VERIFICATION
        assert spec.is_free_tier_approved is False

    # Groq openai/gpt-oss-120b & Gemini rolling alias stay unverified/blocked from zero-billing defaults
    groq_oss = mr.get("openai/gpt-oss-120b", provider_id=AIProviderId.GROQ)
    assert groq_oss is not None
    assert groq_oss.availability_status == ModelAvailabilityStatus.REQUIRES_VERIFICATION
    assert groq_oss.pricing_status == PricingStatus.UNKNOWN
    assert groq_oss.is_free_tier_approved is False

    gemini_latest = mr.get("gemini-flash-latest", provider_id=AIProviderId.GEMINI)
    assert gemini_latest is not None
    assert (
        gemini_latest.availability_status
        == ModelAvailabilityStatus.REQUIRES_VERIFICATION
    )
    assert gemini_latest.pricing_status == PricingStatus.UNKNOWN

    # Every active VERIFIED_FREE model has an adapter in build_ai_gateway
    cfg = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        ai_text_summarization_enabled=True,
        ai_allow_mock_provider=True,
        groq_enabled=True,
        groq_api_key="gsk-test",
        nvidia_enabled=True,
        nvidia_nim_api_key="nvapi-test",
        cloudflare_enabled=True,
        cloudflare_account_id="1234567890abcdef1234567890abcdef",
        cloudflare_ai_api_token="cf-test",
        gemini_enabled=True,
        gemini_api_key="AIza-test",
        openrouter_enabled=True,
        openrouter_api_key="sk-or-test",
    )
    gw = build_ai_gateway(settings=cfg)
    for spec in mr.list_models():
        if (
            spec.pricing_status == PricingStatus.VERIFIED_FREE
            and spec.availability_status == ModelAvailabilityStatus.AVAILABLE
        ):
            assert gw.provider_registry.get_adapter(spec.provider_id) is not None

    # Task defaults & fallbacks contain ONLY active verified_free models
    tr = build_default_task_registry()
    for task in tr.list_tasks():
        for mid in (task.primary_model, *task.fallback_models):
            s = mr.get(mid)
            assert s is not None
            assert not s.is_deprecated
            assert s.availability_status == ModelAvailabilityStatus.AVAILABLE
            assert s.pricing_status == PricingStatus.VERIFIED_FREE

    # Adapter-level retired blocks reject direct invocations too
    groq_adapter = GroqProviderAdapter(api_key="gsk-test")
    cf_adapter = CloudflareWorkersAIAdapter(
        account_id="1234567890abcdef1234567890abcdef", api_token="cf-test"
    )
    nim_adapter = NvidiaNimProviderAdapter(api_key="nvapi-test")
    or_adapter = OpenRouterFreeProviderAdapter(api_key="sk-or-test")
    gem_adapter = GeminiProviderAdapter(api_key="AIza-test")

    sum_task = tr.get(TaskIdentifier.TEXT_SUMMARIZATION.value)
    assert sum_task is not None
    for adapter, bad_model in (
        (groq_adapter, "llama-3.3-70b-versatile"),
        (groq_adapter, "llama-3.1-8b-instant"),
        (cf_adapter, "@cf/meta/llama-3.1-8b-instruct"),
        (nim_adapter, "meta/llama-3.1-8b-instruct"),
        (nim_adapter, "meta/llama-3.3-70b-instruct"),
        (or_adapter, "meta-llama/llama-3.3-70b-instruct:free"),
        (or_adapter, "nvidia/nemotron-3-super-120b-a12b:free"),
        (gem_adapter, "gemini-2.5-flash"),
    ):
        with pytest.raises(AIConfigurationError):
            adapter.invoke(
                ProviderCallRequest(
                    request_id="req-dep",
                    task=sum_task,
                    model_id=bad_model,
                    minimized_payload={"source_text": "Water needed in Ward 1."},
                )
            )


def test_cloudflare_enabled_setting_isolated_from_secret_presence() -> None:
    """Cloudflare stays disabled until CLOUDFLARE_ENABLED=true or AI_ENABLED_PROVIDERS includes it."""
    cfg_secret_only = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        cloudflare_account_id="1234567890abcdef1234567890abcdef",
        cloudflare_ai_api_token="cf-secret-only",
    )
    assert cfg_secret_only.cloudflare_enabled is False
    gw_off = build_ai_gateway(settings=cfg_secret_only)
    cf_st_off = next(
        p
        for p in gw_off.get_status().providers
        if p.provider_id == AIProviderId.CLOUDFLARE_WORKERS_AI
    )
    assert cf_st_off.enabled is False
    assert cf_st_off.configured is True
    assert cf_st_off.operational_available is False

    cfg_enabled = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        cloudflare_enabled=True,
        cloudflare_account_id="1234567890abcdef1234567890abcdef",
        cloudflare_ai_api_token="cf-secret-enabled",
    )
    gw_on = build_ai_gateway(settings=cfg_enabled)
    cf_st_on = next(
        p
        for p in gw_on.get_status().providers
        if p.provider_id == AIProviderId.CLOUDFLARE_WORKERS_AI
    )
    assert cf_st_on.enabled is True
    assert cf_st_on.operational_available is True


def test_gemini_bounded_thinking_budget_and_empty_vs_valid_classification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gemini applies model-compatible minimal thinking (3.5 thinkingLevel, 2.5 thinkingBudget) and detects MAX_TOKENS."""
    sum_task = build_default_task_registry().get(
        TaskIdentifier.TEXT_SUMMARIZATION.value
    )
    assert sum_task is not None
    plain_task = sum_task.model_copy(update={"requires_structured_json": False})
    mr = build_default_model_registry()
    flash_lite_35_spec = mr.get(
        "gemini-3.5-flash-lite", provider_id=AIProviderId.GEMINI
    )
    flash_lite_25_spec = mr.get(
        "gemini-2.5-flash-lite", provider_id=AIProviderId.GEMINI
    )
    assert flash_lite_35_spec is not None
    assert flash_lite_25_spec is not None

    # 1. SDK path sends thinkingLevel=MINIMAL for bounded gemini-3.5-flash-lite calls
    sdk_35_bodies: list[dict[str, Any]] = []

    def sdk_35_ok(req: httpx2.Request) -> httpx2.Response:
        sdk_35_bodies.append(json.loads(req.content.decode("utf-8")))
        return httpx2.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "brief reasoning", "thought": True},
                                {"text": "OK"},
                            ]
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 12,
                    "candidatesTokenCount": 2,
                    "thoughtsTokenCount": 1,
                },
            },
        )

    sdk_35_adapter = GeminiProviderAdapter(
        api_key="AIzaSySDK35Bounded",
        http_client=httpx2.Client(transport=httpx2.MockTransport(sdk_35_ok)),
    )
    res_35_ok = sdk_35_adapter.invoke(
        ProviderCallRequest(
            request_id="req-sdk-35-bounded",
            task=plain_task,
            model_id="gemini-3.5-flash-lite",
            minimized_payload={"source_text": "Respond OK"},
            max_output_tokens=16,
            model_spec=flash_lite_35_spec,
        )
    )
    assert res_35_ok.output_text == "OK"
    tc_35 = sdk_35_bodies[0]["generationConfig"]["thinkingConfig"]
    assert (
        str(tc_35.get("thinkingLevel") or tc_35.get("thinking_level")).upper()
        == "MINIMAL"
    )

    # 1b. Backward-compatible SDK path sends thinkingBudget=0 for bounded gemini-2.5-flash-lite calls
    sdk_bodies: list[dict[str, Any]] = []

    def sdk_ok(req: httpx2.Request) -> httpx2.Response:
        sdk_bodies.append(json.loads(req.content.decode("utf-8")))
        return httpx2.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "brief reasoning", "thought": True},
                                {"text": "OK"},
                            ]
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 12,
                    "candidatesTokenCount": 2,
                    "thoughtsTokenCount": 1,
                },
            },
        )

    sdk_adapter = GeminiProviderAdapter(
        api_key="AIzaSySDKBounded",
        http_client=httpx2.Client(transport=httpx2.MockTransport(sdk_ok)),
    )
    res_ok = sdk_adapter.invoke(
        ProviderCallRequest(
            request_id="req-sdk-bounded",
            task=plain_task,
            model_id="gemini-2.5-flash-lite",
            minimized_payload={"source_text": "Respond OK"},
            max_output_tokens=16,
            model_spec=flash_lite_25_spec,
        )
    )
    assert res_ok.output_text == "OK"
    assert sdk_bodies[0]["generationConfig"]["thinkingConfig"] in (
        {"thinkingBudget": 0},
        {"thinking_budget": 0},
    )

    # 2. Unsupported model does NOT receive thinkingConfig even when explicitly allowlisted
    alias_bodies: list[dict[str, Any]] = []

    def alias_ok(req: httpx2.Request) -> httpx2.Response:
        alias_bodies.append(json.loads(req.content.decode("utf-8")))
        return httpx2.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"parts": [{"text": "Valid non-empty text"}]},
                        "finishReason": "MAX_TOKENS",
                    }
                ],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 16},
            },
        )

    alias_adapter = GeminiProviderAdapter(
        api_key="AIzaSySDKAlias",
        allowed_models=["gemini-flash-latest"],
        http_client=httpx2.Client(transport=httpx2.MockTransport(alias_ok)),
    )
    res_valid_max = alias_adapter.invoke(
        ProviderCallRequest(
            request_id="req-sdk-valid-max",
            task=plain_task,
            model_id="gemini-flash-latest",
            minimized_payload={"source_text": "Respond concise"},
            max_output_tokens=16,
        )
    )
    # Valid visible text even under MAX_TOKENS must NOT be rejected as empty
    assert res_valid_max.output_text == "Valid non-empty text"
    assert "thinkingConfig" not in alias_bodies[0]["generationConfig"]

    # 3. Urllib path also sends thinkingBudget=0 and classifies token exhaustion cleanly
    urllib_bodies: list[dict[str, Any]] = []

    class _FakeResp:
        def __init__(self, body: dict[str, Any]) -> None:
            self._raw = json.dumps(body).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_a: object) -> bool:
            return False

    def urllib_exhaust(req: urllib.request.Request, timeout: float):
        urllib_bodies.append(json.loads(req.data.decode("utf-8")))  # type: ignore[union-attr]
        return _FakeResp(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "all tokens spent thinking", "thought": True}
                            ]
                        },
                        "finishReason": "MAX_TOKENS",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 20,
                    "candidatesTokenCount": 0,
                    "thoughtsTokenCount": 16,
                },
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", urllib_exhaust)
    with pytest.raises(AIValidationError) as exc_info:
        GeminiProviderAdapter(api_key="AIzaSyUrllibExhaust").invoke(
            ProviderCallRequest(
                request_id="req-urllib-exhaust",
                task=plain_task,
                model_id="gemini-2.5-flash-lite",
                minimized_payload={"source_text": "Respond OK"},
                max_output_tokens=16,
                model_spec=flash_lite_25_spec,
            )
        )
    assert urllib_bodies[0]["generationConfig"]["thinkingConfig"] == {
        "thinkingBudget": 0
    }
    assert "exhausted output token budget" in exc_info.value.safe_message


def test_smoke_test_production_block_accounting_and_csrf_enforcement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Smoke runner forbids production, tracks usage accounting, and endpoint enforces CSRF + AAL2."""
    # 1. Direct runner forbids production even without route layer
    cfg_prod = Settings(
        _env_file=None,
        environment="production",
        otp_hmac_secret="P" * 32,
        csrf_secret_key="C" * 32,
        csrf_trusted_origins=["https://app.unitecare.org"],
        rate_limit_hmac_secret="R" * 32,
        mfa_current_key_version="v1",
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        email_backend="smtp",
        otp_delivery_provider="twilio",
        gov_id_encryption_secret="G" * 32,
    )
    prod_res = run_controlled_provider_smoke_test(
        SmokeTestRequest(provider="gemini", model="gemini-3.5-flash-lite"),
        settings=cfg_prod,
    )
    assert prod_res.success is False
    assert "production" in (prod_res.error_message or "").lower()

    # 2. Smoke-test allowlist matches ONLY active verified-free entries
    assert STAGING_SMOKE_TEST_ALLOWLIST == {
        AIProviderId.GEMINI: "gemini-3.5-flash-lite",
        AIProviderId.CLOUDFLARE_WORKERS_AI: "@cf/meta/llama-3.1-8b-instruct-fast",
    }
    assert "synthetic_prompt" not in StagingAISmokeTestRequest.model_fields

    # 3. Smoke test records sanitized usage event and counter cleanly when executed
    monkeypatch.setattr(
        GeminiProviderAdapter,
        "invoke",
        lambda _self, req: ProviderCallResult(
            output_text="OK", input_tokens=7, output_tokens=1, raw_model_id=req.model_id
        ),
    )
    cfg_staging = Settings(
        _env_file=None,
        environment="staging",
        ai_enabled=False,
        gemini_enabled=True,
        gemini_api_key="AIzaSyStagingSmokeTest",
        otp_hmac_secret="P" * 32,
        csrf_secret_key="C" * 32,
        csrf_trusted_origins=["https://admin.unitecare.org"],
        rate_limit_hmac_secret="R" * 32,
        mfa_current_key_version="v1",
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        email_backend="smtp",
        otp_delivery_provider="twilio",
        gov_id_encryption_secret="G" * 32,
    )
    gw = build_ai_gateway(settings=cfg_staging)
    ok = run_controlled_provider_smoke_test(
        SmokeTestRequest(provider="gemini", model="gemini-3.5-flash-lite"),
        settings=cfg_staging,
        gateway=gw,
    )
    assert ok.success is True
    assert gw.accountant.get_provider_requests_today(AIProviderId.GEMINI) == 1
    assert len(gw.accountant.get_recent_events()) == 1
    assert cfg_staging.ai_enabled is False

    # 4. Cookie-authenticated POST to /api/v1/ai/smoke-test rejects missing CSRF token
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = create_app(settings=cfg_staging)

    def _override_db():
        db = db_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    db = db_factory()
    try:
        identity = IdentityService(db)
        user, ident = identity.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier=f"admin-csrf-{uuid4().hex[:6]}@unitecare.org",
            full_name="CSRF Smoke Admin",
            is_verified=True,
            is_primary=True,
        )
        identity.grant_role(
            user_id=user.id,
            role_code=RoleCode.PLATFORM_ADMIN,
            scope_type=ScopeType.PLATFORM,
            scope_id=None,
        )
        db.commit()
        principal = identity.build_authenticated_principal(
            user.id,
            verified_identifier=ident,
            assurance_level=AuthAssuranceLevel.AAL2,
            mfa_verified=True,
        )
        from app.sessions.models import UserSession
        from app.sessions.tokens import generate_csrf_token
        from app.sessions.transport import TestingTokenSink

        sink = TestingTokenSink()
        SessionService(session=db, settings=cfg_staging).issue_session(
            principal, client_type=ClientType.WEB, transport_sink=sink
        )
        db.commit()
        sink.publish_after_commit()
        raw_tok = sink.published_token
        assert raw_tok is not None

        sess = db.query(UserSession).filter(UserSession.user_id == user.id).first()
        assert sess is not None

        with TestClient(app) as client:
            unauth = client.post(
                "/api/v1/ai/smoke-test",
                json={"provider_id": "gemini", "model_id": "gemini-3.5-flash-lite"},
            )
            assert unauth.status_code == 401

        from app.core.config import get_settings as _get_settings

        app.dependency_overrides[_get_settings] = lambda: cfg_staging
        monkeypatch.setattr("app.api.v1.ai.get_settings", lambda: cfg_staging)

        with TestClient(app) as client:
            client.cookies.set("uc_session", raw_tok)
            no_csrf = client.post(
                "/api/v1/ai/smoke-test",
                headers={"Origin": "https://admin.unitecare.org"},
                json={"provider_id": "gemini", "model_id": "gemini-3.5-flash-lite"},
            )
            assert no_csrf.status_code == 403

            csrf_tok = generate_csrf_token(sess.id, cfg_staging.csrf_secret_key)
            client.cookies.set("uc_csrf_token", csrf_tok)
            with_csrf = client.post(
                "/api/v1/ai/smoke-test",
                headers={
                    "Origin": "https://admin.unitecare.org",
                    "X-CSRF-Token": csrf_tok,
                },
                json={"provider_id": "gemini", "model_id": "gemini-3.5-flash-lite"},
            )
            assert with_csrf.status_code == 200
            assert with_csrf.json()["success"] is True
    finally:
        db.close()
        app.dependency_overrides.clear()
        engine.dispose()
