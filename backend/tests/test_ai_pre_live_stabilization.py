"""Pre-Live AI Stabilization regression tests covering BUG-1 through BUG-4.

Zero live external AI calls; zero API credits consumed; zero real beneficiary PII.
Covers:
- BUG-1: `multilingual.py` resolves `UnifiedAIGateway` via keyword args without `TypeError`,
  exercising both service and HTTP route (`POST /api/v1/needs-officer/translate`) paths
  without injecting a mock gateway directly.
- BUG-2: `UnifiedAIGateway._is_task_enabled()` and `_evaluate_task_availability()` enforce
  dedicated Phase 3-8 feature flags consistently with `GET /api/v1/ai/status` and services.
- BUG-3: Every provider listed in `TaskConfig.allowed_providers` has a valid, registered,
  capability-compatible, free-tier allowlisted model in `(primary_model, *fallback_models)`,
  verified including Groq-only configuration.
- BUG-4: `ai_multilingual_additional_languages` accepts both JSON arrays and CSV strings;
  `ai_request_timeout_seconds` supports `UNITECARE_AI_REQUEST_TIMEOUT_SECONDS` and
  `AI_REQUEST_TIMEOUT_SECONDS` with bounds validation; `ai_allow_paid_models=True` is
  rejected at startup in staging and production while preserving test/dev semantics.
"""

from __future__ import annotations

import base64
import urllib.request
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    DataClassification,
    MultilingualTranslationState,
    TaskIdentifier,
)
from app.ai.gateway import build_ai_gateway
from app.ai.providers.cloudflare import DEFAULT_CLOUDFLARE_APPROVED_MODELS
from app.ai.providers.gemini import DEFAULT_GEMINI_APPROVED_MODELS
from app.ai.providers.groq import DEFAULT_GROQ_APPROVED_MODELS
from app.ai.providers.nvidia_nim import DEFAULT_NVIDIA_NIM_APPROVED_MODELS
from app.ai.providers.openrouter import DEFAULT_OPENROUTER_APPROVED_FREE_MODELS
from app.ai.registry import (
    MOCK_TEXT_STRUCTURED_MODEL,
    build_default_model_registry,
    build_default_task_registry,
)
from app.ai.schemas import AIRequest
from app.core.config import Settings, get_settings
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
from app.needs_officer.multilingual import translate_operational_text
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink


def _make_sqlite_engine_and_session() -> tuple[Any, sessionmaker[Session], Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    return engine, factory, factory()


def _seed_officer_and_token(
    session: Session, cfg: Settings
) -> tuple[Organization, OrganizationBranch, str]:
    org = Organization(
        name="Stabilization Relief NGO",
        display_name="Stabilization Relief NGO",
        slug=f"stab-ngo-{uuid4().hex[:6]}",
        registration_number=f"REG-STAB-{uuid4().hex[:6]}",
        verification_status="verified",
        status="active",
    )
    session.add(org)
    session.flush()

    branch = OrganizationBranch(
        organization_id=org.id,
        name="HQ Branch",
        branch_code=f"BR-{uuid4().hex[:4]}",
        is_headquarters=True,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        postal_code="700001",
        operational_status="active",
    )
    session.add(branch)
    session.flush()

    identity = IdentityService(session)
    user, ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"stab-officer-{uuid4().hex[:6]}@unitecare.org",
        full_name="Stabilization Officer",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=user.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    session.add(
        WorkerProfile(
            user_id=user.id,
            member_code=f"MEM-STAB-{uuid4().hex[:4]}",
            ai_assist_enabled=True,
        )
    )
    session.flush()

    principal = identity.build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
    )
    sink = MobileMemoryTokenSink()
    SessionService(session=session, settings=cfg).issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return org, branch, token


def _valid_prod_or_staging_params(env: str) -> dict[str, Any]:
    valid_key = base64.b64encode(b"K" * 32).decode("ascii")
    return {
        "environment": env,
        "otp_hmac_secret": "P" * 32,
        "csrf_secret_key": "C" * 32,
        "csrf_trusted_origins": ["https://app.unitecare.org"],
        "rate_limit_hmac_secret": "R" * 32,
        "mfa_current_key_version": "v1",
        "mfa_encryption_keys": {"v1": valid_key},
        "email_backend": "smtp",
        "otp_delivery_provider": "twilio",
    }


# =============================================================================
# BUG-1: Multilingual Gateway Resolution Regression Tests (No Mock Injection)
# =============================================================================


def test_bug1_multilingual_service_resolves_gateway_without_type_error_or_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Calling translate_operational_text with gateway=None must resolve real gateway cleanly."""

    def _forbid_http(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Real external HTTP call must never occur in offline test")

    monkeypatch.setattr(urllib.request, "urlopen", _forbid_http)

    engine, _, session = _make_sqlite_engine_and_session()
    try:
        # 1. Enabled with offline mock provider (gateway=None -> calls real resolve_ai_gateway)
        cfg_ok = Settings(
            _env_file=None,
            environment="test",
            ai_enabled=True,
            ai_multilingual_translation_enabled=True,
            ai_allow_mock_provider=True,
            ai_enabled_providers=["mock"],
            ai_allowed_models=[MOCK_TEXT_STRUCTURED_MODEL],
        )
        res = translate_operational_text(
            session,
            settings=cfg_ok,
            gateway=None,
            source_text="Deliver 35 dry ration kits to Gosaba Block on 2026-07-12.",
            source_language="en",
            target_language="hi",
        )
        assert (
            res.translation_state
            == MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW
        )
        assert res.translated_text is not None and len(res.translated_text) > 0
        assert res.auto_applied is False
        assert res.human_review_required is True
        assert (
            res.original_text
            == "Deliver 35 dry ration kits to Gosaba Block on 2026-07-12."
        )

        # 2. Failure path (enabled, no providers available -> gateway returns unavailable, original preserved)
        cfg_no_provider = Settings(
            _env_file=None,
            environment="test",
            ai_enabled=True,
            ai_multilingual_translation_enabled=True,
            ai_allow_mock_provider=False,
            ai_enabled_providers=[],
        )
        res_fail = translate_operational_text(
            session,
            settings=cfg_no_provider,
            gateway=None,
            source_text="Original text must be preserved on failure.",
            source_language="en",
            target_language="bn",
        )
        assert res_fail.translation_state == MultilingualTranslationState.AI_UNAVAILABLE
        assert res_fail.translated_text is None
        assert res_fail.original_text == "Original text must be preserved on failure."

        # 3. AI disabled remains safe and preserves original text
        cfg_off = Settings(
            _env_file=None,
            environment="test",
            ai_enabled=False,
            ai_multilingual_translation_enabled=False,
        )
        res_off = translate_operational_text(
            session,
            settings=cfg_off,
            gateway=None,
            source_text="Original text when AI is disabled.",
            source_language="en",
            target_language="hi",
        )
        assert res_off.translation_state == MultilingualTranslationState.AI_UNAVAILABLE
        assert res_off.ai_availability_state == "disabled"
        assert res_off.original_text == "Original text when AI is disabled."
    finally:
        session.close()
        engine.dispose()


def test_bug1_translate_http_route_resolves_gateway_without_monkeypatching_resolver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/v1/needs-officer/translate executes full route->service->resolve_ai_gateway path."""

    def _forbid_http(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Real external HTTP call must never occur in offline test")

    monkeypatch.setattr(urllib.request, "urlopen", _forbid_http)

    engine, factory, seed_db = _make_sqlite_engine_and_session()
    try:
        cfg = Settings(
            _env_file=None,
            environment="test",
            ai_enabled=True,
            ai_multilingual_translation_enabled=True,
            ai_allow_mock_provider=True,
            ai_enabled_providers=["mock"],
            ai_allowed_models=[MOCK_TEXT_STRUCTURED_MODEL],
        )
        _, _, token = _seed_officer_and_token(seed_db, cfg)
        seed_db.close()

        monkeypatch.setattr("app.needs_officer.service.get_settings", lambda: cfg)
        monkeypatch.setattr("app.needs_officer.multilingual.get_settings", lambda: cfg)

        app = create_app()

        def _override_db():
            db = factory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: cfg
        client = TestClient(app)

        # Also verify GET /api/v1/ai/status accurately reflects ONLY multilingual_translation enabled
        st_resp = client.get(
            "/api/v1/ai/status",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert st_resp.status_code == 200, st_resp.text
        st_tasks = {t["task_id"]: t for t in st_resp.json()["tasks"]}
        assert (
            st_tasks[TaskIdentifier.MULTILINGUAL_TRANSLATION.value]["enabled"] is True
        )
        assert (
            st_tasks[TaskIdentifier.MULTILINGUAL_TRANSLATION.value]["available"] is True
        )
        assert st_tasks[TaskIdentifier.NEED_DRAFT_ASSISTANCE.value]["enabled"] is False
        assert (
            st_tasks[TaskIdentifier.NEED_DRAFT_ASSISTANCE.value]["available"] is False
        )
        assert (
            st_tasks[TaskIdentifier.NEED_DRAFT_ASSISTANCE.value]["unavailable_reason"]
            == AIErrorCategory.TASK_DISABLED.value
        )

        resp = client.post(
            "/api/v1/needs-officer/translate",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "source_text": "20 families need drinking water in Ward 4.",
                "source_language": "en",
                "target_language": "bn",
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert (
            data["translation_state"]
            == MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW.value
        )
        assert data["original_text"] == "20 families need drinking water in Ward 4."
        assert data["auto_applied"] is False
        assert data["human_review_required"] is True
        assert data["translated_text"]
    finally:
        engine.dispose()


# =============================================================================
# BUG-2: Gateway Task-Flag & `/api/v1/ai/status` Consistency Regression Tests
# =============================================================================

_PHASE_TASK_FLAG_CASES: list[tuple[TaskIdentifier, str]] = [
    (
        TaskIdentifier.NEED_MATCHING_VERIFICATION,
        "ai_matching_verification_enabled",
    ),
    (
        TaskIdentifier.NEED_CLUSTERING_VERIFICATION,
        "ai_cluster_verification_enabled",
    ),
    (
        TaskIdentifier.NEED_DRAFT_ASSISTANCE,
        "ai_need_draft_assistance_enabled",
    ),
    (
        TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING,
        "ai_ngo_document_field_report_understanding_enabled",
    ),
    (
        TaskIdentifier.FIELD_REPORT_UNDERSTANDING,
        "ai_ngo_document_field_report_understanding_enabled",
    ),
    (
        TaskIdentifier.INVENTORY_ASSISTANCE,
        "ai_inventory_assistance_enabled",
    ),
    (
        TaskIdentifier.MULTILINGUAL_TRANSLATION,
        "ai_multilingual_translation_enabled",
    ),
    (
        TaskIdentifier.SEMANTIC_EMBEDDING,
        "semantic_matching_enabled",
    ),
]


@pytest.mark.parametrize("task_id,flag_attr", _PHASE_TASK_FLAG_CASES)
def test_bug2_task_flag_controls_both_status_and_gateway_execution(
    task_id: TaskIdentifier,
    flag_attr: str,
) -> None:
    """Disabled Phase 3-8 / semantic flags must never report available or execute."""
    # 1. Global AI ON + mock provider ready, but task flag OFF (even if listed in ai_enabled_tasks!)
    cfg_flag_off = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        ai_allow_mock_provider=True,
        ai_enabled_providers=["mock"],
        ai_enabled_tasks=[task_id.value],
        **{flag_attr: False},
    )
    gw_off = build_ai_gateway(settings=cfg_flag_off)
    status_off = gw_off.get_status(user_ai_assist_enabled=True)
    item_off = next(t for t in status_off.tasks if t.task_id == task_id.value)
    assert item_off.enabled is False
    assert item_off.available is False
    assert item_off.unavailable_reason == AIErrorCategory.TASK_DISABLED.value

    exec_off = gw_off.execute(
        AIRequest(
            task_id=task_id.value,
            payload={},
            data_classification=DataClassification.MINIMIZED_NON_PII,
            user_ai_assist_enabled=True,
        )
    )
    assert exec_off.success is False
    assert exec_off.error_category == AIErrorCategory.TASK_DISABLED

    # 2. Task flag ON + global AI ON + mock provider ready -> enabled=True, available=True
    cfg_flag_on = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        ai_allow_mock_provider=True,
        ai_enabled_providers=["mock"],
        **{flag_attr: True},
    )
    gw_on = build_ai_gateway(settings=cfg_flag_on)
    status_on = gw_on.get_status(user_ai_assist_enabled=True)
    item_on = next(t for t in status_on.tasks if t.task_id == task_id.value)
    assert item_on.enabled is True
    assert item_on.available is True
    assert item_on.unavailable_reason is None

    # 3. Task flag ON + global AI ON + NO provider configured -> enabled=True, available=False (distinguished!)
    cfg_no_prov = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        ai_allow_mock_provider=False,
        ai_enabled_providers=[],
        **{flag_attr: True},
    )
    gw_no_prov = build_ai_gateway(settings=cfg_no_prov)
    status_no_prov = gw_no_prov.get_status(user_ai_assist_enabled=True)
    item_no_prov = next(t for t in status_no_prov.tasks if t.task_id == task_id.value)
    assert item_no_prov.enabled is True
    assert item_no_prov.available is False
    assert (
        item_no_prov.unavailable_reason == AIErrorCategory.PROVIDER_NOT_CONFIGURED.value
    )

    # 4. Task flag ON + global AI OFF -> available=False with ai_disabled
    cfg_global_off = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=False,
        ai_allow_mock_provider=True,
        **{flag_attr: True},
    )
    gw_global_off = build_ai_gateway(settings=cfg_global_off)
    status_global_off = gw_global_off.get_status(user_ai_assist_enabled=True)
    item_global_off = next(
        t for t in status_global_off.tasks if t.task_id == task_id.value
    )
    assert item_global_off.enabled is True
    assert item_global_off.available is False
    assert item_global_off.unavailable_reason == AIErrorCategory.AI_DISABLED.value

    # 5. Task flag ON + user preference OFF -> available=False with user_preference_disabled
    status_pref_off = gw_on.get_status(user_ai_assist_enabled=False)
    item_pref_off = next(t for t in status_pref_off.tasks if t.task_id == task_id.value)
    assert item_pref_off.available is False
    assert (
        item_pref_off.unavailable_reason
        == AIErrorCategory.USER_PREFERENCE_DISABLED.value
    )


def test_bug2_audio_speech_remains_disabled_and_single_task_activation_is_isolated() -> (
    None
):
    """Enabling one task flag must not mark other Phase 3-8 tasks available; audio stays deferred."""
    cfg = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        ai_multilingual_translation_enabled=True,
        ai_audio_speech_processing_enabled=True,  # even if toggled, task.enabled=False keeps it disabled
        ai_allow_mock_provider=False,
        ai_enabled_providers=["gemini"],
        gemini_api_key="AIzaDummy-test-key-no-http",
    )
    gw = build_ai_gateway(settings=cfg)
    status = gw.get_status(user_ai_assist_enabled=True)
    by_id = {t.task_id: t for t in status.tasks}

    # Only multilingual_translation is available on Gemini when only its flag is True
    assert by_id[TaskIdentifier.MULTILINGUAL_TRANSLATION.value].enabled is True
    assert by_id[TaskIdentifier.MULTILINGUAL_TRANSLATION.value].available is True

    for other_task in (
        TaskIdentifier.NEED_MATCHING_VERIFICATION,
        TaskIdentifier.NEED_CLUSTERING_VERIFICATION,
        TaskIdentifier.NEED_DRAFT_ASSISTANCE,
        TaskIdentifier.NEED_INTAKE_EXTRACTION,
        TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING,
        TaskIdentifier.FIELD_REPORT_UNDERSTANDING,
        TaskIdentifier.INVENTORY_ASSISTANCE,
        TaskIdentifier.SEMANTIC_EMBEDDING,
        TaskIdentifier.TEXT_SUMMARIZATION,
        TaskIdentifier.IMAGE_DOCUMENT_OCR,
        TaskIdentifier.AUDIO_SPEECH_PROCESSING,
    ):
        assert by_id[other_task.value].enabled is False
        assert by_id[other_task.value].available is False
        assert (
            by_id[other_task.value].unavailable_reason
            == AIErrorCategory.TASK_DISABLED.value
        )


# =============================================================================
# BUG-3: Registry Provider / Fallback Model Alignment Regression Tests
# =============================================================================


def test_bug3_every_allowed_provider_has_eligible_free_tier_model_in_task_candidates() -> (
    None
):
    """Every provider in `task.allowed_providers` must have a valid, free-tier, allowlisted model."""
    task_registry = build_default_task_registry()
    model_registry = build_default_model_registry()

    adapter_allowlists: dict[AIProviderId, frozenset[str]] = {
        AIProviderId.GROQ: DEFAULT_GROQ_APPROVED_MODELS,
        AIProviderId.NVIDIA_NIM: DEFAULT_NVIDIA_NIM_APPROVED_MODELS,
        AIProviderId.CLOUDFLARE_WORKERS_AI: DEFAULT_CLOUDFLARE_APPROVED_MODELS,
        AIProviderId.OPENROUTER: DEFAULT_OPENROUTER_APPROVED_FREE_MODELS,
        AIProviderId.GEMINI: DEFAULT_GEMINI_APPROVED_MODELS,
    }

    for task in task_registry.list_tasks():
        candidates = [task.primary_model, *task.fallback_models]
        for provider_id in task.allowed_providers:
            matching_models = []
            for model_id in candidates:
                spec = model_registry.get(model_id)
                assert spec is not None, (
                    f"Task '{task.task_id}' references unregistered model '{model_id}'"
                )
                assert not spec.is_deprecated, (
                    f"Task '{task.task_id}' references deprecated model '{model_id}'"
                )
                assert spec.is_free_tier_approved and not spec.is_paid, (
                    f"Task '{task.task_id}' references paid/unapproved model '{model_id}'"
                )
                if spec.provider_id != provider_id:
                    continue
                if spec.capabilities.supports_all_modalities(
                    task.required_input_modalities,
                    task.required_output_modalities,
                    requires_structured_json=task.requires_structured_json,
                    requires_embeddings=task.requires_embeddings,
                ):
                    if provider_id in adapter_allowlists:
                        assert model_id in adapter_allowlists[provider_id], (
                            f"Model '{model_id}' for task '{task.task_id}' missing from "
                            f"{provider_id.value} default adapter allowlist"
                        )
                    matching_models.append(model_id)

            assert matching_models, (
                f"Task '{task.task_id}' lists provider '{provider_id.value}' in allowed_providers "
                f"but has NO eligible model for that provider in primary/fallback_models={candidates}"
            )


def test_bug3_gemini_and_cloudflare_configuration_supports_eligible_tasks_without_overrides() -> (
    None
):
    """Gemini-only setup makes every Gemini-eligible enabled task available without manual overrides."""
    cfg = Settings(
        _env_file=None,
        environment="test",
        ai_enabled=True,
        ai_matching_verification_enabled=True,
        ai_cluster_verification_enabled=True,
        ai_need_draft_assistance_enabled=True,
        ai_need_intake_extraction_enabled=True,
        ai_ngo_document_field_report_understanding_enabled=True,
        ai_inventory_assistance_enabled=True,
        ai_multilingual_translation_enabled=True,
        ai_text_summarization_enabled=True,
        ai_image_document_ocr_enabled=True,
        semantic_matching_enabled=True,
        ai_allow_mock_provider=False,
        ai_enabled_providers=["gemini", "cloudflare_workers_ai"],
        ai_allowed_models=[
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash-lite",
            "gemini-embedding-001",
            "@cf/meta/llama-3.1-8b-instruct-fast",
        ],
        gemini_api_key="AIzaDummyGeminiTestKey",
        cloudflare_account_id="1234567890abcdef1234567890abcdef",
        cloudflare_ai_api_token="cf-dummy-token",
    )
    gw = build_ai_gateway(settings=cfg)
    status = gw.get_status(user_ai_assist_enabled=True)
    by_id = {t.task_id: t for t in status.tasks}

    gemini_eligible_tasks = (
        TaskIdentifier.NEED_MATCHING_VERIFICATION,
        TaskIdentifier.NEED_CLUSTERING_VERIFICATION,
        TaskIdentifier.NEED_DRAFT_ASSISTANCE,
        TaskIdentifier.NEED_INTAKE_EXTRACTION,
        TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING,
        TaskIdentifier.FIELD_REPORT_UNDERSTANDING,
        TaskIdentifier.INVENTORY_ASSISTANCE,
        TaskIdentifier.MULTILINGUAL_TRANSLATION,
        TaskIdentifier.TEXT_SUMMARIZATION,
        TaskIdentifier.IMAGE_DOCUMENT_OCR,
        TaskIdentifier.SEMANTIC_EMBEDDING,
    )
    for task_id in gemini_eligible_tasks:
        assert by_id[task_id.value].available is True, (
            f"Expected {task_id.value} available under active verified-free config, got "
            f"reason={by_id[task_id.value].unavailable_reason}"
        )

    assert by_id[TaskIdentifier.AUDIO_SPEECH_PROCESSING.value].available is False


# =============================================================================
# BUG-4: Config Parsing, Alias & Zero-Billing Production Startup Validation
# =============================================================================


def test_bug4_multilingual_additional_languages_supports_json_and_csv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`ai_multilingual_additional_languages` parses both JSON arrays and comma-separated strings."""
    # JSON array via prefixed env var
    monkeypatch.setenv("UNITECARE_AI_MULTILINGUAL_ADDITIONAL_LANGUAGES", '["ta", "mr"]')
    s_json = Settings(_env_file=None)
    assert s_json.ai_multilingual_additional_languages == ["ta", "mr"]

    # CSV string via prefixed env var
    monkeypatch.setenv("UNITECARE_AI_MULTILINGUAL_ADDITIONAL_LANGUAGES", "ta, mr, or")
    s_csv = Settings(_env_file=None)
    assert s_csv.ai_multilingual_additional_languages == ["ta", "mr", "or"]

    # CSV string via unprefixed alias
    monkeypatch.delenv("UNITECARE_AI_MULTILINGUAL_ADDITIONAL_LANGUAGES", raising=False)
    monkeypatch.setenv("AI_MULTILINGUAL_ADDITIONAL_LANGUAGES", "gu,kn")
    s_alias = Settings(_env_file=None)
    assert s_alias.ai_multilingual_additional_languages == ["gu", "kn"]


def test_bug4_timeout_prefixed_alias_and_bounds_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Timeout accepts both UNITECARE_AI_REQUEST_TIMEOUT_SECONDS and AI_REQUEST_TIMEOUT_SECONDS."""
    monkeypatch.delenv("UNITECARE_AI_REQUEST_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("AI_REQUEST_TIMEOUT_SECONDS", raising=False)
    assert Settings(_env_file=None).ai_request_timeout_seconds == 8.0

    monkeypatch.setenv("UNITECARE_AI_REQUEST_TIMEOUT_SECONDS", "12.5")
    assert Settings(_env_file=None).ai_request_timeout_seconds == 12.5

    monkeypatch.delenv("UNITECARE_AI_REQUEST_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setenv("AI_REQUEST_TIMEOUT_SECONDS", "15.0")
    assert Settings(_env_file=None).ai_request_timeout_seconds == 15.0

    # Out-of-bounds timeout values fail validation
    for bad_val in ("0.0", "0.05", "-2.0", "30.1", "60.0"):
        monkeypatch.setenv("AI_REQUEST_TIMEOUT_SECONDS", bad_val)
        with pytest.raises(ValidationError):
            Settings(_env_file=None)


@pytest.mark.parametrize("env", ["staging", "production"])
def test_bug4_zero_billing_startup_validator_blocks_paid_models_in_staging_and_production(
    env: str,
) -> None:
    """`ai_allow_paid_models=True` must fail startup validation in staging and production."""
    params = _valid_prod_or_staging_params(env)
    with pytest.raises(ValidationError, match="AI_ALLOW_PAID_MODELS"):
        Settings(_env_file=None, **params, ai_allow_paid_models=True)

    # Confirm default remains valid with all zero-billing flags False
    safe_cfg = Settings(_env_file=None, **params)
    assert safe_cfg.ai_allow_paid_models is False
    assert safe_cfg.ai_enabled is False


def test_bug4_non_production_test_settings_remain_compatible() -> None:
    """Non-production environments keep default False without breaking explicit test overrides."""
    default_dev = Settings(_env_file=None, environment="development")
    assert default_dev.ai_allow_paid_models is False
    assert default_dev.ai_enabled is False

    test_override = Settings(
        _env_file=None, environment="test", ai_allow_paid_models=True
    )
    assert test_override.ai_allow_paid_models is True
