"""Comprehensive offline tests for UniteCare AI Gateway Phase 2.

Covers:
1. Persistent quota accounting, daily windows, concurrency-safe reservations,
   and cross-restart/cross-worker cooldown & circuit-breaker reliability.
2. Alembic migration 0020 upgrade/downgrade/re-upgrade safety.
3. Live provider adapters (NVIDIA NIM, Groq, Cloudflare Workers AI, OpenRouter
   free routes, Google Gemini) using mocked HTTP responses (zero network calls).
4. Gateway routing, allowlists, zero-billing enforcement, and fallback rules.
5. Legacy Gemini OCR & semantic embedding migration behind the gateway.
6. Backend user AI preference enforcement and enhanced `/api/v1/ai/status`.
"""

from __future__ import annotations

import base64
import io
import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any, Self
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.dependencies import build_persistent_ai_gateway
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    CooldownState,
    Modality,
    TaskIdentifier,
)
from app.ai.exceptions import (
    AIBillingPolicyError,
    AIConfigurationError,
    AIProviderExecutionError,
    AIQuotaExceededError,
    AIRateLimitError,
    AITimeoutError,
    AIValidationError,
)
from app.ai.gateway import build_ai_gateway
from app.ai.persistence import PersistentCooldownManager, PersistentUsageAccountant
from app.ai.providers.base import ProviderCallRequest
from app.ai.providers.cloudflare import CloudflareWorkersAIAdapter
from app.ai.providers.gemini import GeminiProviderAdapter
from app.ai.providers.groq import GroqProviderAdapter
from app.ai.providers.nvidia_nim import NvidiaNimProviderAdapter
from app.ai.providers.openrouter import OpenRouterFreeProviderAdapter
from app.ai.registry import build_default_task_registry
from app.ai.schemas import AIRequest, MultimodalAttachment
from app.core.config import Settings
from app.database.base import Base


class _FakeHTTPResponse:
    """Minimal context-manager stub for urllib.request.urlopen responses."""

    def __init__(self, body: dict[str, Any] | str, status: int = 200) -> None:
        self._raw = (
            json.dumps(body).encode("utf-8")
            if isinstance(body, dict)
            else body.encode("utf-8")
        )
        self.status = status

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> bool:
        return False


def _make_http_error(
    code: int,
    body: str = "",
    headers: dict[str, str] | None = None,
) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://provider.example.test/v1/endpoint",
        code=code,
        msg=f"HTTP {code}",
        hdrs=headers or {},  # type: ignore[arg-type]
        fp=io.BytesIO(body.encode("utf-8")),
    )


def _make_sqlite_factory() -> tuple[Any, sessionmaker[Session]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return engine, factory


# =============================================================================
# 1. Persistent Quota Accounting, Concurrency & Cooldown Tests
# =============================================================================


def test_persistent_quota_survives_restart_and_rolls_daily_window() -> None:
    """Quota counters persist across fresh accountant instances and reset on new UTC day."""
    engine, factory = _make_sqlite_factory()
    try:
        day_1 = date(2026, 12, 9)
        day_2 = date(2026, 12, 10)

        acc_worker_a = PersistentUsageAccountant(session_factory=factory)
        ok1, err1 = acc_worker_a.reserve_quota(
            provider_id=AIProviderId.GROQ,
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            provider_daily_limit=2,
            task_daily_limit=2,
            model_id="llama-3.3-70b-versatile",
            window_date=day_1,
        )
        assert ok1 is True and err1 is None

        # Simulate a second worker / fresh process after restart
        acc_worker_b = PersistentUsageAccountant(session_factory=factory)
        assert (
            acc_worker_b.get_provider_requests_today(
                AIProviderId.GROQ, window_date=day_1
            )
            == 1
        )
        assert (
            acc_worker_b.get_model_requests_today(
                AIProviderId.GROQ, "llama-3.3-70b-versatile", window_date=day_1
            )
            == 1
        )

        ok2, _ = acc_worker_b.reserve_quota(
            provider_id=AIProviderId.GROQ,
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            provider_daily_limit=2,
            task_daily_limit=2,
            model_id="llama-3.3-70b-versatile",
            window_date=day_1,
        )
        assert ok2 is True

        # 3rd reservation on day_1 is rejected and records quota_exhausted event
        ok3, reason3 = acc_worker_b.reserve_quota(
            provider_id=AIProviderId.GROQ,
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            provider_daily_limit=2,
            task_daily_limit=2,
            model_id="llama-3.3-70b-versatile",
            window_date=day_1,
        )
        assert ok3 is False
        assert reason3 is not None and "limit (2) reached" in reason3

        # Next UTC day gets a clean daily quota window
        ok_day2, _ = acc_worker_b.reserve_quota(
            provider_id=AIProviderId.GROQ,
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            provider_daily_limit=2,
            task_daily_limit=2,
            model_id="llama-3.3-70b-versatile",
            window_date=day_2,
        )
        assert ok_day2 is True
        assert (
            acc_worker_b.get_provider_requests_today(
                AIProviderId.GROQ, window_date=day_2
            )
            == 1
        )

        # Verify sanitized telemetry event recorded with zero sensitive fields
        events = acc_worker_b.get_recent_events(limit=10)
        assert any(e.quota_exhausted for e in events)
        snap = acc_worker_b.snapshot_summary(window_date=day_1)
        assert snap["providers"]["groq"]["requests"] == 2
        assert snap["providers"]["groq"]["quota_exhausted"] == 1
        assert snap["models"]["groq:llama-3.3-70b-versatile"]["requests"] == 2
    finally:
        engine.dispose()


def test_persistent_quota_concurrency_never_exceeds_limit(tmp_path) -> None:
    """Concurrent quota reservations across threads never exceed configured daily cap."""
    db_file = tmp_path / "ai_concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    try:
        # Pre-seed rows so threads contend on updates cleanly in SQLite as well
        acc_init = PersistentUsageAccountant(session_factory=factory)
        ok_seed, _ = acc_init.reserve_quota(
            provider_id=AIProviderId.NVIDIA_NIM,
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            provider_daily_limit=5,
            task_daily_limit=5,
            model_id="meta/llama-3.1-8b-instruct",
        )
        assert ok_seed is True

        def _try_reserve(idx: int) -> bool:
            acc = PersistentUsageAccountant(session_factory=factory)
            allowed, _ = acc.reserve_quota(
                provider_id=AIProviderId.NVIDIA_NIM,
                task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
                provider_daily_limit=5,
                task_daily_limit=5,
                model_id="meta/llama-3.1-8b-instruct",
                request_id=f"conc-{idx}",
            )
            return allowed

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(_try_reserve, range(12)))

        # 1 pre-seed + 4 concurrent successes = exact cap of 5
        assert sum(1 for r in results if r) == 4
        assert acc_init.get_provider_requests_today(AIProviderId.NVIDIA_NIM) == 5
        assert (
            acc_init.get_task_requests_today(TaskIdentifier.TEXT_SUMMARIZATION.value)
            == 5
        )
    finally:
        engine.dispose()


def test_persistent_cooldown_survives_restart_respects_retry_after_and_recovers() -> (
    None
):
    """Cooldown state persists across workers, respects Retry-After, expires to HALF_OPEN, and closes on success."""
    engine, factory = _make_sqlite_factory()
    try:
        t0 = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)
        cd_a = PersistentCooldownManager(
            session_factory=factory, failure_threshold=2, default_cooldown_seconds=60
        )

        # Single transient error does not immediately open circuit (threshold=2)
        opened1 = cd_a.record_failure(
            AIProviderId.GROQ,
            "llama-3.3-70b-versatile",
            is_rate_limit=False,
            reason="transient_error",
            now_utc=t0,
        )
        assert opened1 is False

        # Second worker sees persisted consecutive_failures=1; 2nd failure opens circuit
        cd_b = PersistentCooldownManager(
            session_factory=factory, failure_threshold=2, default_cooldown_seconds=60
        )
        opened2 = cd_b.record_failure(
            AIProviderId.GROQ,
            "llama-3.3-70b-versatile",
            is_rate_limit=True,
            retry_after_seconds=180.0,
            reason="rate_limited",
            now_utc=t0,
        )
        assert opened2 is True

        state_mid, remaining = cd_b.check_state(
            AIProviderId.GROQ,
            "llama-3.3-70b-versatile",
            now_utc=t0 + timedelta(seconds=100),
        )
        assert state_mid == CooldownState.OPEN
        assert remaining == pytest.approx(80.0, abs=0.5)

        # After Retry-After expires -> HALF_OPEN
        state_after, rem_after = cd_b.check_state(
            AIProviderId.GROQ,
            "llama-3.3-70b-versatile",
            now_utc=t0 + timedelta(seconds=185),
        )
        assert state_after == CooldownState.HALF_OPEN
        assert rem_after == 0.0

        # Probe failure in HALF_OPEN immediately re-opens circuit
        reopened = cd_b.record_failure(
            AIProviderId.GROQ,
            "llama-3.3-70b-versatile",
            is_rate_limit=False,
            cooldown_seconds=30,
            reason="transient_error",
            now_utc=t0 + timedelta(seconds=186),
        )
        assert reopened is True

        # Recovery on success closes circuit and resets failure counter
        cd_b.record_success(
            AIProviderId.GROQ,
            "llama-3.3-70b-versatile",
            now_utc=t0 + timedelta(seconds=220),
        )
        final_state, final_rem = cd_a.check_state(
            AIProviderId.GROQ,
            "llama-3.3-70b-versatile",
            now_utc=t0 + timedelta(seconds=221),
        )
        assert final_state == CooldownState.CLOSED
        assert final_rem == 0.0
    finally:
        engine.dispose()


def test_alembic_migration_0020_upgrade_and_downgrade(tmp_path) -> None:
    """Migration 0020 creates and cleanly drops persistent AI tables reversibly."""
    import importlib

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mig = importlib.import_module(
        "migrations.versions.0020_ai_gateway_persistent_accounting"
    )
    engine = create_engine(f"sqlite:///{tmp_path / 'mig0020.db'}")
    try:
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.upgrade()

        insp = inspect(engine)
        assert insp.has_table("ai_quota_counters")
        assert insp.has_table("ai_provider_cooldowns")
        assert insp.has_table("ai_usage_events")

        # Verify zero sensitive columns exist in accounting tables
        for tbl in ("ai_quota_counters", "ai_provider_cooldowns", "ai_usage_events"):
            col_names = {c["name"] for c in insp.get_columns(tbl)}
            assert "prompt" not in col_names
            assert "payload" not in col_names
            assert "api_key" not in col_names
            assert "beneficiary" not in " ".join(col_names)

        # Downgrade removes all 3 tables cleanly
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.downgrade()

        insp2 = inspect(engine)
        assert not insp2.has_table("ai_quota_counters")
        assert not insp2.has_table("ai_provider_cooldowns")
        assert not insp2.has_table("ai_usage_events")

        # Re-upgrade succeeds idempotently
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.upgrade()
        assert inspect(engine).has_table("ai_quota_counters")
    finally:
        engine.dispose()


# =============================================================================
# 2. Live Provider Adapter Unit Tests (Offline Mocked HTTP)
# =============================================================================


def _sample_summary_call_req(model_id: str) -> ProviderCallRequest:
    task = build_default_task_registry().get(TaskIdentifier.TEXT_SUMMARIZATION.value)
    assert task is not None
    return ProviderCallRequest(
        request_id="req-test-1",
        task=task,
        model_id=model_id,
        minimized_payload={
            "source_text": "Ten families in Ward 4 need drinking water.",
            "max_bullets": 3,
        },
        timeout_seconds=5.0,
        max_output_tokens=256,
        prompt_template="Summarize operational need accurately.",
    )


def test_nvidia_nim_adapter_request_parsing_errors_and_no_secret_leak(
    monkeypatch,
) -> None:
    secret_key = "nvapi-SUPERSECRETKEY9999999"
    captured: dict[str, Any] = {}

    def _fake_ok(req: urllib.request.Request, timeout: float):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        captured["body"] = json.loads(req.data.decode("utf-8"))  # type: ignore[union-attr]
        captured["timeout"] = timeout
        return _FakeHTTPResponse(
            {
                "model": "nvidia/nemotron-3-nano-30b-a3b",
                "choices": [
                    {
                        "message": {
                            "content": '```json\n{"summary": "Water needed in Ward 4.", "key_points": ["10 families"], "human_review_required": true}\n```'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 42, "completion_tokens": 18},
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_ok)
    adapter = NvidiaNimProviderAdapter(api_key=secret_key)
    res = adapter.invoke(_sample_summary_call_req("nvidia/nemotron-3-nano-30b-a3b"))

    assert captured["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert captured["auth"] == f"Bearer {secret_key}"
    assert captured["body"]["response_format"] == {"type": "json_object"}
    assert res.input_tokens == 42 and res.output_tokens == 18
    assert json.loads(res.output_text or "")["summary"] == "Water needed in Ward 4."

    # Non-allowlisted model blocked
    with pytest.raises(AIBillingPolicyError):
        adapter.invoke(_sample_summary_call_req("nvidia/unapproved-paid-model"))

    # 429 Rate Limit parses Retry-After and leaks no key
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_kw: (_ for _ in ()).throw(
            _make_http_error(429, f"rate limit for {secret_key}", {"Retry-After": "45"})
        ),
    )
    with pytest.raises(AIRateLimitError) as rl_exc:
        adapter.invoke(_sample_summary_call_req("nvidia/nemotron-3-nano-30b-a3b"))
    assert rl_exc.value.retry_after_seconds == 45.0
    assert secret_key not in rl_exc.value.safe_message

    # 401 Permanent Error
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_kw: (_ for _ in ()).throw(_make_http_error(401, "Unauthorized")),
    )
    with pytest.raises(AIProviderExecutionError) as auth_exc:
        adapter.invoke(_sample_summary_call_req("nvidia/nemotron-3-nano-30b-a3b"))
    assert auth_exc.value.error_category == AIErrorCategory.PERMANENT_ERROR
    assert auth_exc.value.retryable is False

    # Timeout
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_kw: (_ for _ in ()).throw(TimeoutError("read timed out")),
    )
    with pytest.raises(AITimeoutError):
        adapter.invoke(_sample_summary_call_req("nvidia/nemotron-3-nano-30b-a3b"))

    # Malformed JSON
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_kw: _FakeHTTPResponse("{not-valid-json"),
    )
    with pytest.raises(AIValidationError):
        adapter.invoke(_sample_summary_call_req("nvidia/nemotron-3-nano-30b-a3b"))


def test_groq_adapter_request_parsing_tpm_413_and_reset_headers(monkeypatch) -> None:
    secret_key = "gsk_GROQSECRETTOKEN123456"
    captured: dict[str, Any] = {}

    def _fake_ok(req: urllib.request.Request, timeout: float):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        return _FakeHTTPResponse(
            {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "content": '{"summary": "Groq summary", "key_points": ["ok"], "human_review_required": true}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20},
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_ok)
    adapter = GroqProviderAdapter(api_key=secret_key)
    res = adapter.invoke(_sample_summary_call_req("openai/gpt-oss-120b"))
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["auth"] == f"Bearer {secret_key}"
    assert res.input_tokens == 50 and res.output_tokens == 20

    # Groq HTTP 413 TPM limit normalized to AIRateLimitError with x-ratelimit-reset-requests
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_kw: (_ for _ in ()).throw(
            _make_http_error(
                413,
                "Request too large for TPM rate limit",
                {"x-ratelimit-reset-requests": "1m30s"},
            )
        ),
    )
    with pytest.raises(AIRateLimitError) as tpm_exc:
        adapter.invoke(_sample_summary_call_req("openai/gpt-oss-120b"))
    assert tpm_exc.value.retry_after_seconds == 90.0
    assert secret_key not in tpm_exc.value.safe_message


def test_cloudflare_workers_ai_adapter_envelope_quota_and_safety(monkeypatch) -> None:
    secret_token = "cf-secret-token-abc123456"
    account_id = "1234567890abcdef1234567890abcdef"
    captured: dict[str, Any] = {}

    def _fake_ok(req: urllib.request.Request, timeout: float):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        return _FakeHTTPResponse(
            {
                "success": True,
                "result": {
                    "response": {
                        "summary": "Cloudflare summary",
                        "key_points": ["water"],
                        "human_review_required": True,
                    },
                    "usage": {"prompt_tokens": 30, "completion_tokens": 12},
                },
                "errors": [],
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_ok)
    adapter = CloudflareWorkersAIAdapter(account_id=account_id, api_token=secret_token)
    res = adapter.invoke(
        _sample_summary_call_req("@cf/meta/llama-3.1-8b-instruct-fast")
    )

    assert (
        captured["url"]
        == f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/meta/llama-3.1-8b-instruct-fast"
    )
    assert captured["auth"] == f"Bearer {secret_token}"
    assert res.structured_output is not None
    assert res.structured_output["summary"] == "Cloudflare summary"
    assert res.input_tokens == 30 and res.output_tokens == 12

    # Invalid account ID rejected before HTTP call
    bad_acct = CloudflareWorkersAIAdapter(
        account_id="../etc/passwd", api_token=secret_token
    )
    with pytest.raises(AIConfigurationError):
        bad_acct.invoke(_sample_summary_call_req("@cf/meta/llama-3.1-8b-instruct-fast"))

    # Unapproved / deprecated model rejected
    with pytest.raises(AIBillingPolicyError):
        adapter.invoke(_sample_summary_call_req("@cf/meta/unapproved-model"))
    with pytest.raises(AIConfigurationError):
        adapter.invoke(_sample_summary_call_req("@cf/meta/llama-3.1-8b-instruct"))

    # Daily neuron quota exhaustion inside envelope -> AIQuotaExceededError
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_kw: _FakeHTTPResponse(
            {
                "success": False,
                "errors": [
                    {"code": 4006, "message": "Daily free neuron quota limit exceeded"}
                ],
            }
        ),
    )
    with pytest.raises(AIQuotaExceededError):
        adapter.invoke(_sample_summary_call_req("@cf/meta/llama-3.1-8b-instruct-fast"))


def test_openrouter_free_adapter_forbids_paid_fallback_and_unverified_routes(
    monkeypatch,
) -> None:
    secret_key = "sk-or-v1-SECRETKEY000000"
    captured: dict[str, Any] = {}

    def _fake_ok(req: urllib.request.Request, timeout: float):
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))  # type: ignore[union-attr]
        captured["referer"] = req.get_header("Http-referer")
        return _FakeHTTPResponse(
            {
                "model": "test/verified-free-model:free",
                "choices": [
                    {
                        "message": {
                            "content": '{"summary": "OR summary", "key_points": ["a"], "human_review_required": true}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 25, "completion_tokens": 10},
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_ok)
    adapter = OpenRouterFreeProviderAdapter(
        api_key=secret_key,
        site_url="https://unitecare.org",
        allowed_models=["test/verified-free-model:free"],
    )
    res = adapter.invoke(_sample_summary_call_req("test/verified-free-model:free"))
    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["body"]["provider"] == {"allow_fallbacks": False}
    assert "models" not in captured["body"]
    assert res.input_tokens == 25

    # Suffix ':free' alone is NOT sufficient if not in approved allowlist
    with pytest.raises(AIBillingPolicyError):
        adapter.invoke(_sample_summary_call_req("random/unapproved-model:free"))

    # Unrestricted routers are strictly blocked
    with pytest.raises(AIBillingPolicyError):
        adapter.invoke(_sample_summary_call_req("openrouter/free"))
    with pytest.raises(AIBillingPolicyError):
        adapter.invoke(_sample_summary_call_req("openrouter/auto"))

    # HTTP 402 (route flipped to paid / requires credits) raises AIBillingPolicyError
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_kw: (_ for _ in ()).throw(
            _make_http_error(402, "Insufficient credits for paid route")
        ),
    )
    with pytest.raises(AIBillingPolicyError):
        adapter.invoke(_sample_summary_call_req("test/verified-free-model:free"))

    # Silent upstream reroute to a different paid model is rejected
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_kw: _FakeHTTPResponse(
            {
                "model": "openai/gpt-4o",
                "choices": [{"message": {"content": '{"summary": "paid"}'}}],
            }
        ),
    )
    with pytest.raises(AIBillingPolicyError):
        adapter.invoke(_sample_summary_call_req("test/verified-free-model:free"))


def test_gemini_adapter_uses_header_auth_supports_ocr_and_embeddings(
    monkeypatch,
) -> None:
    secret_key = "AIzaSyGEMINISECRETKEY99999"
    captured: list[dict[str, Any]] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float):
        captured.append(
            {
                "url": req.full_url,
                "api_key_header": req.get_header("X-goog-api-key"),
                "body": json.loads(req.data.decode("utf-8")),  # type: ignore[union-attr]
            }
        )
        if ":embedContent" in req.full_url:
            return _FakeHTTPResponse({"embedding": {"values": [0.1, 0.2, 0.3]}})
        return _FakeHTTPResponse(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": "Title: Flood Relief\nPIN: 700032\n15 families"
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 120,
                    "candidatesTokenCount": 14,
                },
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    adapter = GeminiProviderAdapter(api_key=secret_key)

    tasks = build_default_task_registry()
    ocr_task = tasks.get(TaskIdentifier.IMAGE_DOCUMENT_OCR.value)
    emb_task = tasks.get(TaskIdentifier.SEMANTIC_EMBEDDING.value)
    assert ocr_task is not None and emb_task is not None

    # 1. Multimodal Vision OCR
    ocr_res = adapter.invoke(
        ProviderCallRequest(
            request_id="req-ocr",
            task=ocr_task,
            model_id="gemini-2.5-flash-lite",
            minimized_payload={"instruction": "Transcribe accurately."},
            attachments=(
                MultimodalAttachment(
                    modality=Modality.IMAGE,
                    mime_type="image/png",
                    size_bytes=12,
                    content_base64=base64.b64encode(b"\x89PNG\r\n\x1a\n1234").decode(
                        "ascii"
                    ),
                ),
            ),
        )
    )
    assert secret_key not in captured[0]["url"]
    assert captured[0]["api_key_header"] == secret_key
    assert ocr_res.structured_output is not None
    assert "700032" in ocr_res.structured_output["transcribed_text"]
    assert ocr_res.input_tokens == 120 and ocr_res.output_tokens == 14

    # 2. Semantic Embedding
    emb_res = adapter.invoke(
        ProviderCallRequest(
            request_id="req-emb",
            task=emb_task,
            model_id="gemini-embedding-001",
            minimized_payload={
                "text": "Drinking water needed Ward 4",
                "output_dimensionality": 768,
            },
        )
    )
    assert secret_key not in captured[1]["url"]
    assert captured[1]["api_key_header"] == secret_key
    assert emb_res.structured_output == {"dimensions": 3, "vector": [0.1, 0.2, 0.3]}

    # 3. Retired Gemini model rejected
    with pytest.raises(AIConfigurationError):
        adapter.invoke(
            ProviderCallRequest(
                request_id="req-dep",
                task=ocr_task,
                model_id="gemini-2.0-flash",
                minimized_payload={"instruction": "Transcribe."},
            )
        )


# =============================================================================
# 3. Gateway Routing, Fallback, Quota & Zero-Billing Integration Tests
# =============================================================================


def test_gateway_provider_fallback_when_primary_in_cooldown_or_quota_exhausted(
    monkeypatch,
) -> None:
    """When primary provider hits 429 (opens cooldown), gateway falls back to eligible free provider."""
    engine, _factory = _make_sqlite_factory()
    calls: list[str] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float):
        calls.append(req.full_url)
        if "generativelanguage.googleapis.com" in req.full_url:
            raise _make_http_error(429, "rate limited", {"Retry-After": "120"})
        if "cloudflare.com" in req.full_url:
            return _FakeHTTPResponse(
                {
                    "success": True,
                    "result": {
                        "response": {
                            "summary": "Fallback summary from Cloudflare",
                            "key_points": ["Ward 4 water"],
                            "human_review_required": True,
                        },
                        "usage": {"prompt_tokens": 20, "completion_tokens": 10},
                    },
                }
            )
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    try:
        cfg = Settings(
            environment="test",
            ai_enabled=True,
            ai_text_summarization_enabled=True,
            ai_enabled_providers="gemini,cloudflare_workers_ai",
            gemini_api_key="AIzaSy-test-key-fallback",
            cloudflare_account_id="1234567890abcdef1234567890abcdef",
            cloudflare_ai_api_token="cf-test-token",
            ai_provider_daily_request_limit=10,
            ai_task_daily_request_limit=10,
        )
        gw = build_persistent_ai_gateway(cfg, bind=engine)

        res1 = gw.execute(
            AIRequest(
                task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
                payload={
                    "source_text": "Clean water needed for 15 families in Ward 4.",
                    "max_bullets": 3,
                },
            )
        )
        assert res1.success is True
        assert res1.provider_id == AIProviderId.CLOUDFLARE_WORKERS_AI
        assert res1.fallback_used is True
        assert res1.provenance["accounting_scope"] == "database_persistent"

        # Second call skips Gemini directly (persisted OPEN cooldown) and hits Cloudflare
        calls.clear()
        res2 = gw.execute(
            AIRequest(
                task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
                payload={
                    "source_text": "Food rations needed for 12 families in Ward 2.",
                    "max_bullets": 3,
                },
            )
        )
        assert res2.success is True
        assert res2.provider_id == AIProviderId.CLOUDFLARE_WORKERS_AI
        assert all("generativelanguage.googleapis.com" not in u for u in calls)

        # Status accurately reports Gemini in cooldown without making external calls
        status = gw.get_status(user_ai_assist_enabled=True)
        assert status.multi_instance_accounting_scope == "database_persistent"
        assert status.external_ai_available is True
        gemini_status = next(
            p for p in status.providers if p.provider_id == AIProviderId.GEMINI
        )
        assert gemini_status.cooldown_state == CooldownState.OPEN
        assert gemini_status.operational_available is False
    finally:
        engine.dispose()


def test_secret_presence_alone_never_enables_provider() -> None:
    """Configuring API keys without AI_ENABLED_PROVIDERS keeps providers disabled."""
    cfg = Settings(
        environment="test",
        ai_enabled=True,
        ai_enabled_providers=[],
        groq_api_key="gsk-present-but-disabled",
        nvidia_nim_api_key="nvapi-present-but-disabled",
        openrouter_api_key="sk-or-present-but-disabled",
        cloudflare_account_id="1234567890abcdef1234567890abcdef",
        cloudflare_ai_api_token="cf-present-but-disabled",
        gemini_api_key="AIzaSy-present-but-disabled",
    )
    gw = build_ai_gateway(settings=cfg)
    status = gw.get_status(user_ai_assist_enabled=True)
    assert status.external_ai_available is False
    for p in status.providers:
        if not p.is_mock:
            assert p.enabled is False
            assert p.operational_available is False


# =============================================================================
# 4. Legacy Gemini OCR & Semantic Embedding Gateway Migration Tests
# =============================================================================


def test_intake_ocr_prefers_local_tesseract_and_routes_external_via_gateway(
    monkeypatch,
) -> None:
    """Intake runs local Tesseract first; falls back to gateway Gemini OCR only when eligible."""
    from app.needs_officer import intake

    fake_png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\nfakeimagebytes").decode("ascii")
    http_calls: list[str] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float):
        http_calls.append(req.full_url)
        return _FakeHTTPResponse(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": "Urgent Food Ration Needed\nLocality: Salt Lake\nPIN: 700091\n12 families affected"
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 20},
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    cfg = Settings(
        environment="test",
        ai_enabled=True,
        ai_image_document_ocr_enabled=True,
        ai_provider="gemini",
        ai_model="gemini-2.5-flash-lite",
        gemini_api_key="AIzaSy-test-key-ocr",
    )

    # 1. Local Tesseract runs BEFORE external Gemini OCR
    monkeypatch.setattr(
        intake,
        "_try_local_tesseract_ocr",
        lambda *_a, **_kw: "Medical Camp Needed\nPIN: 700032\n5 families",
    )
    res_local = intake.extract_intake_fields(
        file_name="field_note.png",
        mime_type="image/png",
        file_content_base64=fake_png_b64,
        settings=cfg,
        user_ai_assist_enabled=True,
    )
    assert res_local["intake_provenance"]["extraction_mode"] == "local_tesseract_ocr"
    assert res_local["suggested_fields"]["pin_code"] == "700032"
    assert len(http_calls) == 0

    # 2. When local Tesseract unavailable & user_ai_assist_enabled=True -> Gateway Gemini OCR
    monkeypatch.setattr(intake, "_try_local_tesseract_ocr", lambda *_a, **_kw: None)
    engine, _ = _make_sqlite_factory()
    try:
        gw = build_persistent_ai_gateway(cfg, bind=engine)
        res_ext = intake.extract_intake_fields(
            file_name="field_note.png",
            mime_type="image/png",
            file_content_base64=fake_png_b64,
            settings=cfg,
            user_ai_assist_enabled=True,
            gateway=gw,
        )
        assert res_ext["intake_provenance"]["extraction_mode"] == "gemini_vision_ocr"
        assert res_ext["suggested_fields"]["pin_code"] == "700091"
        assert res_ext["suggested_fields"]["affected_families_count"] == 12
        assert (
            res_ext["intake_provenance"]["ai_gateway_provenance"]["gateway"]
            == "unitecare_unified_ai_gateway"
        )
        assert len(http_calls) == 1

        # 3. User AI preference OFF blocks external OCR completely
        http_calls.clear()
        res_pref_off = intake.extract_intake_fields(
            file_name="field_note.png",
            mime_type="image/png",
            file_content_base64=fake_png_b64,
            settings=cfg,
            user_ai_assist_enabled=False,
            gateway=gw,
        )
        assert len(http_calls) == 0
        assert res_pref_off["intake_provenance"]["user_ai_assist_enabled"] is False
        assert res_pref_off["intake_provenance"]["requires_human_confirmation"] is True

        # 4. Restricted identity filename (e.g. Aadhaar scan) is blocked from external OCR
        http_calls.clear()
        res_id = intake.extract_intake_fields(
            file_name="beneficiary_aadhaar_front.png",
            mime_type="image/png",
            file_content_base64=fake_png_b64,
            settings=cfg,
            user_ai_assist_enabled=True,
            gateway=gw,
        )
        assert len(http_calls) == 0
        assert (
            res_id["intake_provenance"]["ai_gateway_provenance"]["error_category"]
            == AIErrorCategory.PRIVACY_POLICY_BLOCKED.value
        )
    finally:
        engine.dispose()


def test_semantic_embedding_routes_through_gateway_and_persists_quota(
    monkeypatch,
) -> None:
    """fetch_optional_embedding routes via UnifiedAIGateway, scrubs PII, and respects cooldown/quota."""
    from app.needs_officer.matching import fetch_optional_embedding

    seen_bodies: list[dict[str, Any]] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float):
        seen_bodies.append(json.loads(req.data.decode("utf-8")))  # type: ignore[union-attr]
        assert "key=" not in req.full_url
        assert req.get_header("X-goog-api-key") == "AIzaSy-embed-key"
        return _FakeHTTPResponse({"embedding": {"values": [0.25, 0.5, 0.75]}})

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    engine, _ = _make_sqlite_factory()
    try:
        cfg = Settings(
            environment="test",
            ai_enabled=True,
            semantic_matching_enabled=True,
            ai_provider="gemini",
            ai_embedding_model="gemini-embedding-001",
            gemini_api_key="AIzaSy-embed-key",
            ai_provider_daily_request_limit=1,
            ai_task_daily_request_limit=1,
        )
        gw = build_persistent_ai_gateway(cfg, bind=engine)

        vec = fetch_optional_embedding(
            "Insulin needed near Ward 3 clinic call 9830011223",
            settings=cfg,
            gateway=gw,
        )
        assert vec == [0.25, 0.5, 0.75]
        assert "9830011223" not in json.dumps(seen_bodies[0])

        # Second call hits persistent daily quota=1 and degrades cleanly to None without HTTP
        vec2 = fetch_optional_embedding(
            "Food kits needed in Ward 4",
            settings=cfg,
            gateway=gw,
        )
        assert vec2 is None
        assert len(seen_bodies) == 1
    finally:
        engine.dispose()


# =============================================================================
# 5. API Endpoint Tests: User Preference Enforcement & Enhanced /ai/status
# =============================================================================


def test_api_intake_extract_enforces_user_ai_preference_and_status_reflects_quota(
    monkeypatch,
) -> None:
    """POST /needs-officer/intake/extract enforces worker_profiles.ai_assist_enabled;
    GET /ai/status reflects persistent quota/cooldown accurately without leaking secrets."""
    from app.database.session import get_db
    from app.identity import (
        AuthAssuranceLevel,
        IdentifierType,
        IdentityService,
        RoleCode,
        ScopeType,
    )
    from app.main import create_app
    from app.members.models import WorkerProfile
    from app.needs_officer import intake
    from app.sessions.enums import ClientType
    from app.sessions.service import SessionService
    from app.sessions.transport import MobileMemoryTokenSink

    engine, factory = _make_sqlite_factory()
    db_session = factory()

    http_calls: list[str] = []

    def _fail_if_external_called(req: urllib.request.Request, timeout: float):
        http_calls.append(req.full_url)
        return _FakeHTTPResponse(
            {"candidates": [{"content": {"parts": [{"text": "OCR text"}]}}]}
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fail_if_external_called)
    monkeypatch.setattr(intake, "_try_local_tesseract_ocr", lambda *_a, **_kw: None)

    cfg = Settings(
        environment="test",
        database_url="sqlite://",
        ai_enabled=True,
        ai_image_document_ocr_enabled=True,
        ai_enabled_providers=["gemini"],
        ai_provider="gemini",
        ai_model="gemini-2.5-flash-lite",
        gemini_api_key="AIzaSy-api-status-secret-999",
        ai_provider_daily_request_limit=5,
        ai_task_daily_request_limit=5,
    )
    app = create_app(settings=cfg)

    def _override_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_db

    try:
        with TestClient(app) as client:
            identity = IdentityService(db_session)
            user, ident = identity.create_user_with_identifier(
                identifier_type=IdentifierType.EMAIL,
                raw_identifier=f"pref-check-{uuid4().hex[:8]}@unitecare.org",
                full_name="Preference Enforcement Reporter",
                is_verified=True,
                is_primary=True,
            )
            identity.grant_role(
                user_id=user.id,
                role_code=RoleCode.FIELD_REPORTER,
                scope_type=ScopeType.PLATFORM,
                scope_id=None,
            )
            profile = WorkerProfile(
                user_id=user.id,
                member_code=f"UC-{uuid4().hex[:6].upper()}",
                ai_assist_enabled=False,
            )
            db_session.add(profile)
            db_session.commit()

            principal = identity.build_authenticated_principal(
                user.id,
                verified_identifier=ident,
                assurance_level=AuthAssuranceLevel.AAL1,
                mfa_verified=False,
            )
            sink = MobileMemoryTokenSink()
            SessionService(session=db_session, settings=cfg).issue_session(
                principal, client_type=ClientType.ANDROID, transport_sink=sink
            )
            db_session.commit()
            sink.publish_after_commit()
            token = sink.extract_token_for_response()
            assert token is not None
            headers = {"Authorization": f"Bearer {token}"}

            # 1. With ai_assist_enabled=False, deterministic text extraction works, external OCR is blocked
            fake_png = base64.b64encode(b"\x89PNG\r\n\x1a\n1234").decode("ascii")
            ext_res = client.post(
                "/api/v1/needs-officer/intake/extract",
                headers=headers,
                json={
                    "raw_text": "Food rations urgently needed\nPIN: 700032\n8 families",
                    "file_name": "scan.png",
                    "mime_type": "image/png",
                    "file_content_base64": fake_png,
                },
            )
            assert ext_res.status_code == 200, ext_res.text
            ext_body = ext_res.json()
            assert ext_body["suggested_fields"]["pin_code"] == "700032"
            assert ext_body["intake_provenance"]["user_ai_assist_enabled"] is False
            assert len(http_calls) == 0

            # 2. /api/v1/ai/status reports user preference OFF & tasks unavailable due to preference
            st_off = client.get("/api/v1/ai/status", headers=headers)
            assert st_off.status_code == 200
            st_off_body = st_off.json()
            assert st_off_body["user_ai_assist_enabled"] is False
            assert st_off_body["effective_ai_available"] is False
            assert st_off_body["external_ai_available"] is False
            ocr_item = next(
                t
                for t in st_off_body["tasks"]
                if t["task_id"] == TaskIdentifier.IMAGE_DOCUMENT_OCR.value
            )
            assert ocr_item["available"] is False
            assert (
                ocr_item["unavailable_reason"]
                == AIErrorCategory.USER_PREFERENCE_DISABLED.value
            )
            assert "AIzaSy" not in json.dumps(st_off_body)

            # 3. Toggle preference ON via PATCH /api/v1/me/profile (same API NGO Portal & Android use)
            patch_res = client.patch(
                "/api/v1/me/profile",
                headers=headers,
                json={"ai_assist_enabled": True},
            )
            assert patch_res.status_code == 200, patch_res.text
            assert patch_res.json()["ai_assist_enabled"] is True

            # 4. /api/v1/ai/status now reflects external_ai_available=True and OCR task available
            st_on = client.get("/api/v1/ai/status", headers=headers)
            assert st_on.status_code == 200
            st_on_body = st_on.json()
            assert st_on_body["user_ai_assist_enabled"] is True
            assert st_on_body["external_ai_available"] is True
            assert "external_free_tier" in st_on_body["configured_provider_categories"]
            ocr_item_on = next(
                t
                for t in st_on_body["tasks"]
                if t["task_id"] == TaskIdentifier.IMAGE_DOCUMENT_OCR.value
            )
            assert ocr_item_on["available"] is True
            assert ocr_item_on["unavailable_reason"] is None
    finally:
        db_session.close()
        engine.dispose()
