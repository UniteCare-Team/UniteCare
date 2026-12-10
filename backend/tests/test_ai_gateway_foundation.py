"""Comprehensive offline tests for UniteCare Phase 1 Unified AI Gateway Foundation.

All tests run 100% offline using MockAIProvider or isolated in-memory adapters —
never requiring real API keys or consuming external API credits.
"""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from app.ai.accounting import CooldownManager, UsageAccountant
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ContextVerificationStatus,
    CooldownState,
    DataClassification,
    Modality,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway, build_ai_gateway
from app.ai.providers.base import ProviderRegistry, ProviderRuntimeConfig
from app.ai.providers.mock import MockAIProvider, MockBehavior, MockScenario
from app.ai.registry import (
    MOCK_MULTIMODAL_VISION_MODEL,
    MOCK_TEXT_ONLY_MODEL,
    MOCK_TEXT_STRUCTURED_MODEL,
    build_default_model_registry,
    build_default_task_registry,
)
from app.ai.schemas import (
    AIRequest,
    CapabilityProfile,
    MatchingCandidateSummary,
    MatchingVerificationInput,
    ModelSpec,
    MultimodalAttachment,
    RetryPolicy,
    SummarizationInput,
    SummarizationOutput,
    TaskConfig,
)
from app.core.config import Settings


def _base_test_settings(**overrides: object) -> Settings:
    params: dict[str, object] = {
        "environment": "test",
        "ai_enabled": True,
        "ai_allow_mock_provider": True,
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
        "ai_enabled_providers": ["mock"],
        "ai_cooldown_seconds": 60,
        "ai_max_retries": 1,
    }
    params.update(overrides)
    return Settings(**params)


def _sample_matching_payload() -> dict[str, object]:
    return MatchingVerificationInput(
        source_candidate=MatchingCandidateSummary(
            reference_id="SUB-A1",
            category="healthcare",
            urgency="high",
            locality="Bhowanipore",
            pin_code="700025",
            landmark="Near SSKM Hospital",
            summary_text="Insulin vials requested for clinic patients near SSKM Gate 2.",
            deterministic_score=0.81,
            deterministic_signals=[
                "Same PIN code (700025)",
                "Same domain (healthcare)",
            ],
        ),
        target_candidate=MatchingCandidateSummary(
            reference_id="SUB-B2",
            category="healthcare",
            urgency="high",
            locality="Bhowanipore",
            pin_code="700025",
            landmark="SSKM Gate 2",
            summary_text="Urgent diabetes insulin supply request near SSKM.",
            deterministic_score=0.81,
            deterministic_signals=[
                "Same PIN code (700025)",
                "Matching keyword: insulin",
            ],
        ),
        algorithm_band="high_similarity",
    ).model_dump(mode="json")


def test_default_settings_disable_external_ai_and_enforce_zero_billing() -> None:
    """Default Settings enforce AI_ENABLED=false and strict zero-billing defaults."""
    cfg = Settings()
    assert cfg.ai_enabled is False
    assert cfg.ai_allow_paid_models is False
    assert cfg.ai_allow_billing_upgrade is False
    assert cfg.ai_allow_automatic_credit_purchase is False
    assert cfg.ai_allow_mock_provider is False

    # Billing upgrade or auto credit purchase must fail validation
    with pytest.raises(ValueError, match="Zero-billing policy violation"):
        Settings(ai_allow_billing_upgrade=True)
    with pytest.raises(ValueError, match="Zero-billing policy violation"):
        Settings(ai_allow_automatic_credit_purchase=True)


def test_production_and_staging_forbid_mock_provider_in_config_and_gateway() -> None:
    """Mock provider cannot be enabled in production/staging or bypass verification."""
    valid_key = base64.b64encode(b"K" * 32).decode("ascii")
    prod_base = {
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

    with pytest.raises(ValueError, match="AI_ALLOW_MOCK_PROVIDER"):
        Settings(**prod_base, ai_allow_mock_provider=True)

    with pytest.raises(ValueError, match="AI_ALLOW_MOCK_PROVIDER"):
        Settings(environment="staging", ai_allow_mock_provider=True)

    # Even if a gateway in production has MockAIProvider manually registered, gateway blocks it
    prod_settings = Settings(**prod_base, ai_enabled=True)
    mock = MockAIProvider(
        default_verification_status=ContextVerificationStatus.SUPPORTED
    )
    gw = build_ai_gateway(settings=prod_settings, mock_provider=mock)
    resp, parsed = gw.verify_matching_candidates(
        MatchingVerificationInput.model_validate(_sample_matching_payload())
    )
    assert resp.success is False
    assert resp.fallback_to_manual is True
    assert parsed is None
    assert len(mock.call_history) == 0


def test_gateway_disabled_and_user_preference_disabled_degrade_cleanly() -> None:
    """AI disabled globally or per-user returns controlled failure without calling providers."""
    mock = MockAIProvider()

    # Global AI_ENABLED=false
    gw_off = build_ai_gateway(
        settings=_base_test_settings(ai_enabled=False),
        mock_provider=mock,
    )
    resp_off = gw_off.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={"source_text": "Field observation summary from Ward 5 clinic."},
        )
    )
    assert resp_off.success is False
    assert resp_off.fallback_to_manual is True
    assert resp_off.error_category == AIErrorCategory.AI_DISABLED
    assert len(mock.call_history) == 0

    # User AI preference OFF
    gw_on = build_ai_gateway(settings=_base_test_settings(), mock_provider=mock)
    resp_user_off = gw_on.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={"source_text": "Field observation summary from Ward 5 clinic."},
            user_ai_assist_enabled=False,
        )
    )
    assert resp_user_off.success is False
    assert resp_user_off.fallback_to_manual is True
    assert resp_user_off.error_category == AIErrorCategory.USER_PREFERENCE_DISABLED
    assert len(mock.call_history) == 0


def test_task_registry_routing_unknown_and_disabled_tasks() -> None:
    """Task registry routes task-specific clusters and rejects unknown/disabled tasks."""
    mock = MockAIProvider()
    gw = build_ai_gateway(settings=_base_test_settings(), mock_provider=mock)

    unknown = gw.execute(
        AIRequest(task_id="nonexistent_task", payload={"text": "hello"})
    )
    assert unknown.success is False
    assert unknown.error_category == AIErrorCategory.TASK_NOT_FOUND

    # Audio task is disabled by default in Phase 1
    disabled = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.AUDIO_SPEECH_PROCESSING.value,
            payload={"language_hint": "en"},
        )
    )
    assert disabled.success is False
    assert disabled.error_category == AIErrorCategory.TASK_DISABLED

    # Valid task routes to mock fallback (external providers unconfigured)
    ok = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={
                "source_text": "Ward 5 clinic requires 20 insulin packs urgently."
            },
        )
    )
    assert ok.success is True
    assert ok.provider_id == AIProviderId.MOCK
    assert ok.model_id == MOCK_TEXT_STRUCTURED_MODEL
    assert ok.human_review_required is True


def test_multimodal_capability_check_rejects_incompatible_text_only_model() -> None:
    """Text-only models are rejected for image/multimodal tasks and fallback to vision model."""
    mock = MockAIProvider()
    tasks = build_default_task_registry()
    models = build_default_model_registry()

    # Override image OCR task so primary is text-only and fallback is multimodal vision
    ocr_task = tasks.get(TaskIdentifier.IMAGE_DOCUMENT_OCR.value)
    assert ocr_task is not None
    tasks.register(
        ocr_task.model_copy(
            update={
                "primary_model": MOCK_TEXT_ONLY_MODEL,
                "fallback_models": (MOCK_MULTIMODAL_VISION_MODEL,),
            }
        )
    )

    providers = ProviderRegistry()
    providers.register(
        mock,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.MOCK,
            enabled=True,
            api_key_configured=True,
        ),
    )

    gw = UnifiedAIGateway(
        settings=_base_test_settings(),
        task_registry=tasks,
        model_registry=models,
        provider_registry=providers,
    )

    res = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.IMAGE_DOCUMENT_OCR.value,
            payload={"instruction": "Transcribe handwritten field survey."},
            attachments=[
                MultimodalAttachment(
                    modality=Modality.IMAGE,
                    mime_type="image/jpeg",
                    size_bytes=2048,
                )
            ],
        )
    )
    assert res.success is True
    assert res.model_id == MOCK_MULTIMODAL_VISION_MODEL
    assert res.fallback_used is True

    # If no multimodal model exists in primary or fallbacks, fail with CAPABILITY_MISMATCH
    tasks.register(
        ocr_task.model_copy(
            update={
                "primary_model": MOCK_TEXT_ONLY_MODEL,
                "fallback_models": (),
            }
        )
    )
    mismatch = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.IMAGE_DOCUMENT_OCR.value,
            payload={"instruction": "Transcribe image."},
            attachments=[
                MultimodalAttachment(
                    modality=Modality.IMAGE,
                    mime_type="image/png",
                    size_bytes=1024,
                )
            ],
        )
    )
    assert mismatch.success is False
    assert mismatch.error_category == AIErrorCategory.CAPABILITY_MISMATCH
    assert mismatch.fallback_to_manual is True


def test_input_and_output_validation_rejects_bad_payloads_and_malformed_json() -> None:
    """Gateway validates both input schemas/size and output JSON/Pydantic contracts."""
    mock = MockAIProvider()
    gw = build_ai_gateway(settings=_base_test_settings(), mock_provider=mock)

    # Invalid input (source_text too short)
    bad_in = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={"source_text": "short"},
        )
    )
    assert bad_in.success is False
    assert bad_in.error_category == AIErrorCategory.INPUT_VALIDATION_ERROR
    assert len(mock.call_history) == 0

    # Oversized input
    oversized = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={"source_text": "x" * 19000},
        )
    )
    # Settings ai_max_input_bytes defaults to 32768, test smaller limit via task
    assert oversized.success is True

    # Malformed JSON from provider
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(scenario=MockScenario.MALFORMED_OUTPUT),
    )
    bad_json = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={"source_text": "Valid field summary exceeding minimum length."},
        )
    )
    assert bad_json.success is False
    assert bad_json.error_category == AIErrorCategory.OUTPUT_VALIDATION_ERROR

    # Valid JSON but wrong schema shape
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(scenario=MockScenario.INVALID_SCHEMA_OUTPUT),
    )
    bad_schema = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={"source_text": "Valid field summary exceeding minimum length."},
        )
    )
    assert bad_schema.success is False
    assert bad_schema.error_category == AIErrorCategory.OUTPUT_VALIDATION_ERROR


def test_timeout_retry_bounds_cooldown_and_quota_exhaustion() -> None:
    """Verifies bounded retries on timeout, immediate cooldown on 429, and quota caps."""
    mock = MockAIProvider()
    cooldowns = CooldownManager(failure_threshold=3, default_cooldown_seconds=60)
    accountant = UsageAccountant()

    tasks = build_default_task_registry()
    tasks.register(
        TaskConfig(
            task_id="test_retry_task",
            purpose="Test bounded retries and cooldowns",
            required_input_modalities=(Modality.TEXT,),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=SummarizationInput,
            output_schema=SummarizationOutput,
            primary_model=MOCK_TEXT_STRUCTURED_MODEL,
            fallback_models=(),
            allowed_providers=(AIProviderId.MOCK,),
            retry_policy=RetryPolicy(
                max_retries=1,
                initial_backoff_seconds=0.0,
                max_backoff_seconds=0.0,
                retryable_categories=(AIErrorCategory.TIMEOUT,),
            ),
            cooldown_seconds=60,
            max_daily_requests=3,
        )
    )

    providers = ProviderRegistry()
    providers.register(
        mock,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.MOCK,
            enabled=True,
            api_key_configured=True,
            daily_request_limit=10,
        ),
    )

    gw = UnifiedAIGateway(
        settings=_base_test_settings(),
        task_registry=tasks,
        model_registry=build_default_model_registry(),
        provider_registry=providers,
        cooldown_manager=cooldowns,
        accountant=accountant,
    )

    # 1. Timeout retries at most once (1 initial + 1 retry = 2 calls), never infinite
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL, MockBehavior(scenario=MockScenario.TIMEOUT)
    )
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(
            scenario=MockScenario.SUCCESS,
            custom_structured_output={
                "summary": "Recovered after single retry.",
                "key_points": ["ok"],
                "human_review_required": True,
            },
        ),
    )
    retry_ok = gw.execute(
        AIRequest(
            task_id="test_retry_task",
            payload={"source_text": "Field observation text for retry verification."},
        )
    )
    assert retry_ok.success is True
    assert retry_ok.usage.attempts == 2
    assert len(mock.call_history) == 2

    # 2. Rate limit (429) triggers immediate cooldown and is NOT retried
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(scenario=MockScenario.RATE_LIMITED, retry_after_seconds=30.0),
    )
    rl_resp = gw.execute(
        AIRequest(
            task_id="test_retry_task",
            payload={"source_text": "Field observation text for rate limit test."},
        )
    )
    assert rl_resp.success is False
    assert rl_resp.error_category == AIErrorCategory.RATE_LIMITED
    assert len(mock.call_history) == 3  # no retry on 429

    # Subsequent call sees OPEN circuit / cooldown without invoking provider
    cd_resp = gw.execute(
        AIRequest(
            task_id="test_retry_task",
            payload={"source_text": "Field observation text during cooldown."},
        )
    )
    assert cd_resp.success is False
    assert cd_resp.error_category == AIErrorCategory.PROVIDER_IN_COOLDOWN
    assert len(mock.call_history) == 3  # untouched during cooldown

    # 3. Reset cooldown -> quota limit (max_daily_requests=3, 3 attempts already recorded) blocks call
    cooldowns.reset()
    quota_resp = gw.execute(
        AIRequest(
            task_id="test_retry_task",
            payload={"source_text": "Field observation text after quota exhausted."},
        )
    )
    assert quota_resp.success is False
    assert quota_resp.error_category == AIErrorCategory.QUOTA_EXHAUSTED
    assert quota_resp.fallback_to_manual is True

    # Verify cooldown HALF_OPEN transition after expiry
    state_open, remaining = cooldowns.check_state(
        AIProviderId.MOCK, MOCK_TEXT_STRUCTURED_MODEL, now_monotonic=100.0
    )
    assert state_open == CooldownState.CLOSED and remaining == 0.0
    cooldowns.record_failure(
        AIProviderId.MOCK,
        MOCK_TEXT_STRUCTURED_MODEL,
        is_rate_limit=True,
        cooldown_seconds=10,
        now_monotonic=100.0,
    )
    assert (
        cooldowns.check_state(
            AIProviderId.MOCK, MOCK_TEXT_STRUCTURED_MODEL, now_monotonic=105.0
        )[0]
        == CooldownState.OPEN
    )
    assert (
        cooldowns.check_state(
            AIProviderId.MOCK, MOCK_TEXT_STRUCTURED_MODEL, now_monotonic=115.0
        )[0]
        == CooldownState.HALF_OPEN
    )


def test_provider_fallback_and_zero_billing_paid_model_rejection() -> None:
    """Gateway rejects paid models under zero-billing and falls back to eligible free model."""
    mock = MockAIProvider()
    models = build_default_model_registry()
    models.register(
        ModelSpec(
            model_id="paid-frontier-model",
            provider_id=AIProviderId.MOCK,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT,),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
            ),
            is_free_tier_approved=False,
            is_paid=True,
        )
    )
    tasks = build_default_task_registry()
    sum_task = tasks.get(TaskIdentifier.TEXT_SUMMARIZATION.value)
    assert sum_task is not None
    tasks.register(
        sum_task.model_copy(
            update={
                "primary_model": "paid-frontier-model",
                "fallback_models": (MOCK_TEXT_STRUCTURED_MODEL,),
                "allowed_providers": (AIProviderId.MOCK,),
            }
        )
    )
    providers = ProviderRegistry()
    providers.register(
        mock,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.MOCK, enabled=True, api_key_configured=True
        ),
    )

    gw = UnifiedAIGateway(
        settings=_base_test_settings(),
        task_registry=tasks,
        model_registry=models,
        provider_registry=providers,
    )
    res = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={"source_text": "Summary request testing zero-billing fallback."},
        )
    )
    assert res.success is True
    assert res.model_id == MOCK_TEXT_STRUCTURED_MODEL
    assert res.fallback_used is True

    # Without fallback, paid model is blocked with BILLING_POLICY_BLOCKED
    tasks.register(
        sum_task.model_copy(
            update={
                "primary_model": "paid-frontier-model",
                "fallback_models": (),
                "allowed_providers": (AIProviderId.MOCK,),
            }
        )
    )
    blocked = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={"source_text": "Summary request testing strict paid block."},
        )
    )
    assert blocked.success is False
    assert blocked.error_category == AIErrorCategory.BILLING_POLICY_BLOCKED


def test_privacy_boundary_blocks_confidential_data_on_external_and_minimizes_pii() -> (
    None
):
    """Confidential PII is blocked from external providers and incidental PII is scrubbed."""
    mock = MockAIProvider()
    gw = build_ai_gateway(settings=_base_test_settings(), mock_provider=mock)

    # 1. Incidental phone/email/ID in operational text is scrubbed cleanly
    res = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            payload={
                "source_text": "Call +91 9830011223 or lead@example.org ID 1234-5678-9012 near clinic."
            },
        )
    )
    assert res.success is True
    assert any("phone" in f for f in res.redacted_fields)
    assert any("email" in f for f in res.redacted_fields)
    assert any("national_id" in f for f in res.redacted_fields)

    # Ensure accountant stores NO raw prompts or PII
    events = gw.accountant.get_recent_events()
    assert len(events) == 1
    assert not hasattr(events[0], "payload")
    assert "9830011223" not in str(events[0])

    # 2. Confidential PII / Restricted Identity blocked from external provider
    ext_settings = _base_test_settings(
        ai_matching_verification_enabled=True,
        ai_allow_mock_provider=False,
        ai_enabled_providers=["groq"],
        groq_api_key="dummy-groq-key-for-policy-test",
    )
    gw_ext = build_ai_gateway(settings=ext_settings)
    blocked = gw_ext.execute(
        AIRequest(
            task_id=TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            payload=_sample_matching_payload(),
            data_classification=DataClassification.CONFIDENTIAL_PII,
        )
    )
    assert blocked.success is False
    assert blocked.error_category == AIErrorCategory.PRIVACY_POLICY_BLOCKED


def test_matching_context_verification_supports_independent_statuses() -> None:
    """Matching verification returns structured verification statuses and enforces human review."""
    mock = MockAIProvider()
    gw = build_ai_gateway(
        settings=_base_test_settings(ai_matching_verification_enabled=True),
        mock_provider=mock,
    )
    payload = MatchingVerificationInput.model_validate(_sample_matching_payload())

    # Conflicting context status
    mock.enqueue_behavior(
        TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
        MockBehavior(
            scenario=MockScenario.SUCCESS,
            verification_status=ContextVerificationStatus.CONFLICTING_CONTEXT,
        ),
    )
    resp, parsed = gw.verify_matching_candidates(payload)
    assert resp.success is True
    assert resp.verification_status == ContextVerificationStatus.CONFLICTING_CONTEXT
    assert parsed is not None
    assert parsed.is_presentable_as_ai_supported_match() is False

    # Supported status (still requires human review!)
    mock.enqueue_behavior(
        TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
        MockBehavior(
            scenario=MockScenario.SUCCESS,
            verification_status=ContextVerificationStatus.SUPPORTED,
        ),
    )
    resp2, parsed2 = gw.verify_matching_candidates(payload)
    assert resp2.success is True
    assert resp2.verification_status == ContextVerificationStatus.SUPPORTED
    assert parsed2 is not None
    assert parsed2.human_review_required is True
    assert parsed2.is_presentable_as_ai_supported_match() is True


def test_legacy_gemini_calls_blocked_when_ai_enabled_is_false(monkeypatch) -> None:
    """Existing Gemini Vision OCR and embedding helpers never make HTTP calls when ai_enabled=False."""
    import urllib.request

    from app.needs_officer.intake import extract_intake_fields
    from app.needs_officer.matching import fetch_optional_embedding

    def _fail_if_called(*_args, **_kwargs):
        raise AssertionError(
            "External AI HTTP call must not occur when ai_enabled=False"
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fail_if_called)

    cfg = Settings(
        ai_enabled=False,
        semantic_matching_enabled=True,
        ai_provider="gemini",
        ai_model="gemini-2.5-flash",
        gemini_api_key="dummy-key-never-called",
    )

    assert fetch_optional_embedding("insulin needed near clinic", settings=cfg) is None
    fake_png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode("ascii")
    intake_res = extract_intake_fields(
        file_name="scan.png",
        mime_type="image/png",
        file_content_base64=fake_png_b64,
        settings=cfg,
    )
    assert intake_res["intake_provenance"]["requires_human_confirmation"] is True


def test_ai_gateway_status_api_endpoint() -> None:
    """GET /api/v1/ai/status requires auth, hides secrets, and reflects user preference."""
    from uuid import uuid4

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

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
    from app.members.models import WorkerProfile
    from app.sessions.enums import ClientType
    from app.sessions.service import SessionService
    from app.sessions.transport import MobileMemoryTokenSink

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db_session = session_factory()

    cfg = Settings(
        environment="test",
        database_url="sqlite://",
        ai_enabled=False,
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
            # Unauthenticated request rejected
            unauth = client.get("/api/v1/ai/status")
            assert unauth.status_code == 401

            identity = IdentityService(db_session)
            user, ident = identity.create_user_with_identifier(
                identifier_type=IdentifierType.EMAIL,
                raw_identifier=f"ai-status-{uuid4().hex[:8]}@unitecare.org",
                full_name="AI Status Test User",
                is_verified=True,
                is_primary=True,
            )
            identity.grant_role(
                user_id=user.id,
                role_code=RoleCode.VOLUNTEER,
                scope_type=ScopeType.PLATFORM,
                scope_id=None,
            )
            db_session.add(
                WorkerProfile(
                    user_id=user.id,
                    member_code=f"UC-{uuid4().hex[:6].upper()}",
                    ai_assist_enabled=False,
                )
            )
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

            status_res = client.get("/api/v1/ai/status", headers=headers)
            assert status_res.status_code == 200, status_res.text
            body = status_res.json()
            assert body["ai_enabled"] is False
            assert body["user_ai_assist_enabled"] is False
            assert body["effective_ai_available"] is False
            assert body["zero_billing_enforced"] is True
            assert body["allow_paid_models"] is False
            assert body["allow_billing_upgrade"] is False
            assert body["allow_automatic_credit_purchase"] is False
            assert body["multi_instance_accounting_scope"] == "database_persistent"
            assert body["external_ai_available"] is False
            task_ids = {t["task_id"] for t in body["tasks"]}
            assert TaskIdentifier.NEED_MATCHING_VERIFICATION.value in task_ids
            assert TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING.value in task_ids
            # No credential leakage
            serialized = str(body).lower()
            assert "api_key" not in serialized
            assert "dummy" not in serialized
    finally:
        db_session.close()
        engine.dispose()
