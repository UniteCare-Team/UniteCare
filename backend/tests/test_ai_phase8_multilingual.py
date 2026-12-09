"""Phase 8 comprehensive offline tests for Multilingual & Multimodal Task Expansion.

Zero live external AI calls; zero API credits consumed; zero real beneficiary PII.
Covers:
- Supported language validation (`en`, `hi`, `bn`, plus configured regional codes)
- Unsupported language rejection without calling external AI
- English, Hindi, and Bengali translation via `UnifiedAIGateway`
- Quantity, Indic numeral (`०-९` / `০-৯`), and date preservation + mismatch warnings
- Ambiguous input, empty/insufficient input, and malformed AI output handling
- Provider disabled, task disabled, user AI preference OFF, quota exhausted, cooldown active
- Privacy boundary blocking restricted identity/medical content & PII redaction
- Strict authorization, NGO isolation, and cross-branch scoping
- Zero-billing safeguards & production mock-provider rejection
- Original text preservation, human-review requirement, zero auto-mutation
- Provenance, audit logging, and proactive + live-read staleness invalidation
- Explicit `audio_speech_processing` deferral (disabled by policy, zero fake provider)
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.accounting import CooldownManager, UsageAccountant
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    MultilingualTranslationState,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway
from app.ai.providers.base import (
    ProviderCallResult,
    ProviderRegistry,
    ProviderRuntimeConfig,
)
from app.ai.providers.mock import MockAIProvider, MockBehavior, MockScenario
from app.ai.registry import (
    MOCK_TEXT_STRUCTURED_MODEL,
    build_default_model_registry,
    build_default_task_registry,
)
from app.ai.schemas import AIRequest, TranslationOutput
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
from app.members.models import WorkerProfile
from app.needs.enums import (
    NeedCategory,
    NeedDistributionMode,
    NeedOccupancyStatus,
    NeedSourceType,
    NeedStatus,
    NeedUrgency,
    NeedVerificationStatus,
    NeedVisibilityScope,
    NeedWorkflowStatus,
)
from app.needs.models import CommunityNeed
from app.needs_officer.enums import FieldSubmissionStatus
from app.needs_officer.models import (
    FieldSubmission,
    NeedsOfficerAuditLog,
    NeedSourceSubmission,
)
from app.needs_officer.multilingual import (
    SUBMISSION_TRANSLATION_META_KEY,
    TRANSLATION_PROVENANCE_KEY,
    get_multilingual_capabilities_summary,
    is_translation_stale,
    translate_operational_text,
)
from app.organizations.enums import OrganizationStatus, VerificationStatus
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink


def _make_sqlite_session() -> tuple[Any, Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine, factory()


def _phase8_settings(**overrides: object) -> Settings:
    params: dict[str, object] = {
        "environment": "test",
        "database_url": "sqlite://",
        "ai_enabled": True,
        "ai_multilingual_translation_enabled": True,
        "ai_audio_speech_processing_enabled": False,
        "ai_allow_mock_provider": True,
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
        "ai_enabled_providers": ["mock"],
        "ai_multilingual_translation_regeneration_cooldown_seconds": 0,
    }
    params.update(overrides)
    return Settings(**params)


def _mock_gateway(
    settings: Settings,
    mock: MockAIProvider,
    *,
    cooldowns: CooldownManager | None = None,
    accountant: UsageAccountant | None = None,
) -> UnifiedAIGateway:
    tasks = build_default_task_registry()
    task = tasks.get(TaskIdentifier.MULTILINGUAL_TRANSLATION.value)
    assert task is not None
    tasks.register(
        task.model_copy(
            update={
                "primary_model": MOCK_TEXT_STRUCTURED_MODEL,
                "fallback_models": (),
                "allowed_providers": (AIProviderId.MOCK,),
            }
        )
    )
    providers = ProviderRegistry()
    providers.register(
        mock,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.MOCK,
            enabled=bool(settings.ai_allow_mock_provider),
            api_key_configured=True,
            daily_request_limit=settings.ai_provider_daily_request_limit,
        ),
    )
    return UnifiedAIGateway(
        settings=settings,
        task_registry=tasks,
        model_registry=build_default_model_registry(),
        provider_registry=providers,
        cooldown_manager=cooldowns or CooldownManager(),
        accountant=accountant or UsageAccountant(),
    )


def _seed_workspace(db: Session, cfg: Settings) -> dict[str, Any]:
    org = Organization(
        name="Sundarban Humanitarian Foundation",
        display_name="Sundarban Relief",
        slug=f"sundarban-{uuid4().hex[:6]}",
        registration_number=f"REG-{uuid4().hex[:6]}",
        category="disaster_relief",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email="ops@sundarban.org",
        contact_phone="+919830000001",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    other_org = Organization(
        name="External Aid Trust",
        display_name="External Aid",
        slug=f"external-{uuid4().hex[:6]}",
        registration_number=f"REG-{uuid4().hex[:6]}",
        category="healthcare",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email="ops@externalaid.org",
        contact_phone="+919830000002",
        city="Howrah",
        state_province="West Bengal",
        country_code="IN",
    )
    db.add_all([org, other_org])
    db.flush()

    branch_a = OrganizationBranch(
        organization_id=org.id,
        name="Gosaba Branch",
        branch_code="GOS",
        city="Gosaba",
        state_province="West Bengal",
        country_code="IN",
        is_headquarters=True,
    )
    branch_b = OrganizationBranch(
        organization_id=org.id,
        name="Kakdwip Branch",
        branch_code="KAK",
        city="Kakdwip",
        state_province="West Bengal",
        country_code="IN",
        is_headquarters=False,
    )
    db.add_all([branch_a, branch_b])
    db.flush()

    identity = IdentityService(db)

    def _make_user(
        email_prefix: str,
        role: RoleCode,
        scope_type: ScopeType,
        scope_id: UUID | None,
        *,
        ai_assist_enabled: bool = True,
    ) -> tuple[UUID, dict[str, str]]:
        user, ident = identity.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier=f"{email_prefix}-{uuid4().hex[:6]}@unitecare.org",
            full_name=email_prefix.replace("-", " ").title(),
            is_verified=True,
            is_primary=True,
        )
        identity.grant_role(
            user_id=user.id,
            role_code=role,
            scope_type=scope_type,
            scope_id=scope_id,
        )
        db.add(
            WorkerProfile(
                user_id=user.id,
                member_code=f"UC-{uuid4().hex[:6].upper()}",
                ai_assist_enabled=ai_assist_enabled,
            )
        )
        db.flush()
        principal = identity.build_authenticated_principal(
            user.id,
            verified_identifier=ident,
            assurance_level=AuthAssuranceLevel.AAL1,
            mfa_verified=False,
        )
        sink = MobileMemoryTokenSink()
        SessionService(session=db, settings=cfg).issue_session(
            principal, client_type=ClientType.ANDROID, transport_sink=sink
        )
        db.flush()
        sink.publish_after_commit()
        token = sink.extract_token_for_response()
        assert token is not None
        return user.id, {"Authorization": f"Bearer {token}"}

    officer_id, officer_headers = _make_user(
        "officer-org", RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org.id
    )
    _, branch_officer_headers = _make_user(
        "officer-branch-a", RoleCode.NEEDS_OFFICER, ScopeType.BRANCH, branch_a.id
    )
    volunteer_id, volunteer_headers = _make_user(
        "volunteer", RoleCode.VOLUNTEER, ScopeType.ORGANIZATION, org.id
    )
    _, other_officer_headers = _make_user(
        "other-officer", RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, other_org.id
    )
    _, disabled_pref_headers = _make_user(
        "officer-pref-off",
        RoleCode.NEEDS_OFFICER,
        ScopeType.ORGANIZATION,
        org.id,
        ai_assist_enabled=False,
    )

    draft_a = CommunityNeed(
        title="Gosaba Flood Support Draft",
        description="गोसाबा वार्ड 2 में 45 परिवारों को 2026-12-15 तक सूखे राशन पैकेट की आवश्यकता है।",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        locality="Gosaba Ward 2",
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        affected_families_count=45,
        affected_people_count=180,
        status=NeedStatus.OPEN.value,
        source_type=NeedSourceType.NGO.value,
        submitted_by_user_id=officer_id,
        submitting_organization_id=org.id,
        branch_id=branch_a.id,
        visibility_scope=NeedVisibilityScope.NGO_INTERNAL.value,
        workflow_status=NeedWorkflowStatus.DRAFT.value,
        distribution_mode=NeedDistributionMode.NGO_DIRECT.value,
        verification_status=NeedVerificationStatus.VERIFIED.value,
        occupancy_status=NeedOccupancyStatus.UNCLAIMED.value,
    )
    draft_b = CommunityNeed(
        title="Kakdwip Relief Draft",
        description="ककद्वीप केंद्र के लिए 20 तिरपाल और 40 कंबल आवश्यक हैं।",
        category=NeedCategory.HOUSING_AND_SHELTER.value,
        urgency=NeedUrgency.MEDIUM.value,
        locality="Kakdwip",
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        affected_families_count=20,
        status=NeedStatus.OPEN.value,
        source_type=NeedSourceType.NGO.value,
        submitted_by_user_id=officer_id,
        submitting_organization_id=org.id,
        branch_id=branch_b.id,
        visibility_scope=NeedVisibilityScope.NGO_INTERNAL.value,
        workflow_status=NeedWorkflowStatus.DRAFT.value,
        distribution_mode=NeedDistributionMode.NGO_DIRECT.value,
        verification_status=NeedVerificationStatus.VERIFIED.value,
        occupancy_status=NeedOccupancyStatus.UNCLAIMED.value,
    )
    db.add_all([draft_a, draft_b])
    db.flush()

    submission_bn = FieldSubmission(
        title="বন্যার জরুরি ত্রাণ প্রয়োজন",
        description="গোসাবা ব্লকে 60 টি পরিবার 2026-12-12 তারিখের মধ্যে 120 লিটার পরিষ্কার পানীয় জল চাইছে।",
        submitted_by_user_id=volunteer_id,
        submitter_role="volunteer",
        organization_id=org.id,
        branch_id=branch_a.id,
        locality="Gosaba",
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        address_line="Private Lane 42, Riverbank Colony",
        beneficiary_contact_name="Private Beneficiary Name",
        beneficiary_contact_phone="+919876543210",
        category=NeedCategory.DISASTER_RELIEF.value,
        urgency=NeedUrgency.CRITICAL.value,
        affected_families_count=60,
        status=FieldSubmissionStatus.UNDER_REVIEW.value,
    )
    db.add(submission_bn)
    db.flush()
    db.add(
        NeedSourceSubmission(
            need_id=draft_a.id,
            submission_id=submission_bn.id,
            link_type="source_evidence",
            linked_by_user_id=officer_id,
        )
    )
    db.flush()

    return {
        "org": org,
        "other_org": other_org,
        "branch_a": branch_a,
        "branch_b": branch_b,
        "draft_a": draft_a,
        "draft_b": draft_b,
        "submission_bn": submission_bn,
        "officer_headers": officer_headers,
        "branch_officer_headers": branch_officer_headers,
        "volunteer_headers": volunteer_headers,
        "other_officer_headers": other_officer_headers,
        "disabled_pref_headers": disabled_pref_headers,
    }


def _make_client(db: Session, cfg: Settings, gateway: UnifiedAIGateway) -> TestClient:
    from app.ai import dependencies as ai_deps
    from app.core import config as core_config

    app = create_app(cfg)

    def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[core_config.get_settings] = lambda: cfg
    app.dependency_overrides[ai_deps.get_ai_gateway] = lambda: gateway

    orig_resolve = ai_deps.resolve_ai_gateway
    orig_get_settings = core_config.get_settings
    import app.needs_officer.multilingual as ml_mod
    import app.needs_officer.service as svc_mod

    ai_deps.resolve_ai_gateway = lambda *_args, **_kwargs: gateway  # type: ignore[assignment]
    ml_mod.resolve_ai_gateway = lambda *_args, **_kwargs: gateway  # type: ignore[assignment]
    svc_mod.get_settings = lambda: cfg  # type: ignore[assignment]

    client = TestClient(app)
    client._cleanup = lambda: (  # type: ignore[attr-defined]
        setattr(ai_deps, "resolve_ai_gateway", orig_resolve),
        setattr(ml_mod, "resolve_ai_gateway", orig_resolve),
        setattr(svc_mod, "get_settings", orig_get_settings),
        setattr(core_config, "get_settings", orig_get_settings),
    )
    return client


def test_multilingual_translation_gateway_en_hi_bn_and_indic_numeral_preservation() -> (
    None
):
    """Supports en/hi/bn translation through UnifiedAIGateway with preserved Indic digits."""
    engine, db = _make_sqlite_session()
    try:
        cfg = _phase8_settings()
        seen_payloads: list[dict[str, Any]] = []

        def _handler(req):
            seen_payloads.append(dict(req.minimized_payload))
            tgt = req.minimized_payload["target_language"]
            if tgt == "hi":
                payload = {
                    "translated_text": "गोसाबा केंद्र में ५० खाद्य पैकेट 2026-12-12 तक आवश्यक हैं।",
                    "detected_source_language": "en",
                    "target_language": "hi",
                    "translation_state": "translated_for_human_review",
                    "confidence_level": "high",
                    "preserved_tokens": ["50", "2026-12-12"],
                    "warnings": [],
                    "human_review_required": True,
                }
            elif tgt == "bn":
                payload = {
                    "translated_text": "গোসাবা কেন্দ্রে ৫০ টি খাবারের প্যাকেট 2026-12-12 এর মধ্যে প্রয়োজন।",
                    "detected_source_language": "en",
                    "target_language": "bn",
                    "translation_state": "translated_for_human_review",
                    "confidence_level": "high",
                    "preserved_tokens": ["50", "2026-12-12"],
                    "warnings": [],
                    "human_review_required": True,
                }
            else:
                payload = {
                    "translated_text": "50 dry ration packs required at Gosaba camp by 2026-12-12.",
                    "detected_source_language": "bn",
                    "target_language": "en",
                    "translation_state": "translated_for_human_review",
                    "confidence_level": "high",
                    "preserved_tokens": ["50", "2026-12-12"],
                    "warnings": [],
                    "human_review_required": True,
                }
            return ProviderCallResult(structured_output=payload)

        gw = _mock_gateway(cfg, MockAIProvider(custom_handler=_handler))
        en_source = "Gosaba center needs 50 food packs by 2026-12-12."

        hi_res = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw,
            source_text=en_source,
            source_language="en",
            target_language="hi",
        )
        assert (
            hi_res.translation_state
            == MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW
        )
        assert hi_res.detected_source_language == "en"
        assert hi_res.target_language == "hi"
        assert hi_res.original_text == en_source
        assert hi_res.human_review_required is True
        assert hi_res.auto_applied is False
        # Indic numerals ५० must satisfy numeric preservation without false mismatch warning!
        assert not any("differ from source" in w for w in hi_res.warnings)

        bn_res = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw,
            source_text=en_source,
            target_language="Bengali",
        )
        assert bn_res.target_language == "bn"
        assert bn_res.translated_text is not None and "গোসাবা" in bn_res.translated_text

        en_res = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw,
            source_text="গোসাবা ক্যাম্পে ৫০ টি শুকনো রেশন প্যাকেট 2026-12-12 তারিখে লাগবে।",
            target_language="en",
        )
        assert (
            en_res.translation_state
            == MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW
        )
        assert "50 dry ration packs" in (en_res.translated_text or "")
        assert len(seen_payloads) == 3
    finally:
        db.close()
        engine.dispose()


def test_multilingual_numeric_mismatch_and_ambiguous_input_warnings() -> None:
    """Warns explicitly when quantities/dates diverge or source text is flagged ambiguous."""
    engine, db = _make_sqlite_session()
    try:
        cfg = _phase8_settings()

        def _drifted_handler(_req):
            return ProviderCallResult(
                structured_output={
                    "translated_text": "Need 500 blankets instead of earlier supply.",
                    "detected_source_language": "en",
                    "target_language": "hi",
                    "translation_state": "translated_for_human_review",
                    "confidence_level": "medium",
                    "warnings": [],
                    "human_review_required": True,
                }
            )

        gw = _mock_gateway(cfg, MockAIProvider(custom_handler=_drifted_handler))
        res = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw,
            source_text="Need 25 blankets at relief shelter by 2026-12-15.",
            target_language="hi",
        )
        assert any(
            "Numeric quantities or dates in translation differ" in w
            for w in res.warnings
        )

        def _ambiguous_handler(_req):
            return ProviderCallResult(
                structured_output={
                    "translated_text": "Unclear location term; literal note: shelter needed.",
                    "detected_source_language": "hi",
                    "target_language": "en",
                    "translation_state": "ambiguous_input",
                    "confidence_level": "low",
                    "missing_context": ["clarify_location_token"],
                    "warnings": ["Source acronym could refer to multiple wards."],
                    "human_review_required": True,
                }
            )

        gw2 = _mock_gateway(cfg, MockAIProvider(custom_handler=_ambiguous_handler))
        amb = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw2,
            source_text="शायद कैंप के पास सामान चाहिए",
            target_language="en",
        )
        assert amb.translation_state == MultilingualTranslationState.AMBIGUOUS_INPUT
        assert amb.human_review_required is True
    finally:
        db.close()
        engine.dispose()


def test_unsupported_language_and_configured_regional_language() -> None:
    """Unsupported languages return unsupported_language without calling AI; configured regional works."""
    engine, db = _make_sqlite_session()
    try:
        calls = 0

        def _handler(req):
            nonlocal calls
            calls += 1
            tgt = req.minimized_payload["target_language"]
            return ProviderCallResult(
                structured_output={
                    "translated_text": f"[{tgt}] Relief camp requires 15 water cans.",
                    "detected_source_language": "en",
                    "target_language": tgt,
                    "translation_state": "translated_for_human_review",
                    "human_review_required": True,
                }
            )

        cfg = _phase8_settings()
        gw = _mock_gateway(cfg, MockAIProvider(custom_handler=_handler))

        unsupported = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw,
            source_text="Relief camp requires 15 water cans.",
            target_language="fr",
        )
        assert (
            unsupported.translation_state
            == MultilingualTranslationState.UNSUPPORTED_LANGUAGE
        )
        assert unsupported.external_ai_used is False
        assert calls == 0

        unsupported_src = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw,
            source_text="Relief camp requires 15 water cans.",
            source_language="xx",
            target_language="en",
        )
        assert (
            unsupported_src.translation_state
            == MultilingualTranslationState.UNSUPPORTED_LANGUAGE
        )
        assert calls == 0

        # When explicit regional language ('ta') is configured, it becomes eligible
        cfg_ta = _phase8_settings(ai_multilingual_additional_languages=["ta"])
        gw_ta = _mock_gateway(cfg_ta, MockAIProvider(custom_handler=_handler))
        ta_res = translate_operational_text(
            db,
            settings=cfg_ta,
            gateway=gw_ta,
            source_text="Relief camp requires 15 water cans.",
            target_language="ta",
        )
        assert (
            ta_res.translation_state
            == MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW
        )
        assert calls == 1
    finally:
        db.close()
        engine.dispose()


def test_empty_input_and_malformed_or_prohibited_ai_output() -> None:
    """Empty input fails cleanly; malformed or prohibited-authority AI outputs are rejected."""
    engine, db = _make_sqlite_session()
    try:
        cfg = _phase8_settings()
        gw_empty = _mock_gateway(cfg, MockAIProvider())
        empty = translate_operational_text(
            db, settings=cfg, gateway=gw_empty, source_text="  ", target_language="hi"
        )
        assert (
            empty.translation_state == MultilingualTranslationState.INSUFFICIENT_CONTEXT
        )
        assert empty.translated_text is None

        # Malformed JSON from provider
        mal_mock = MockAIProvider()
        mal_mock.enqueue_behavior(
            "*", MockBehavior(scenario=MockScenario.MALFORMED_OUTPUT)
        )
        gw_malformed = _mock_gateway(cfg, mal_mock)
        mal = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw_malformed,
            source_text="Deliver 10 shelter tarps to Gosaba.",
            target_language="hi",
        )
        assert mal.translation_state == MultilingualTranslationState.AI_UNAVAILABLE
        assert mal.translated_text is None

        # Prohibited authority assertion inside TranslationOutput
        with pytest.raises(ValidationError) as exc_info:
            TranslationOutput(
                translated_text="This NGO request is already approved for disbursement.",
                detected_source_language="en",
                human_review_required=True,
            )
        assert (
            "autonomous administrative" in str(exc_info.value).lower()
            or "approval" in str(exc_info.value).lower()
        )

        with pytest.raises(ValidationError) as exc_info_2:
            TranslationOutput(
                translated_text="Safe text",
                detected_source_language="en",
                human_review_required=False,
            )
        assert "human_review_required" in str(exc_info_2.value)
    finally:
        db.close()
        engine.dispose()


def test_privacy_blocking_and_pii_redaction_before_gateway() -> None:
    """Restricted identity/medical inputs block gateway calls; incidental emails/phones redact cleanly."""
    engine, db = _make_sqlite_session()
    try:
        cfg = _phase8_settings()
        captured_prompts: list[str] = []

        def _handler(req):
            captured_prompts.append(str(req.minimized_payload.get("source_text") or ""))
            return ProviderCallResult(
                structured_output={
                    "translated_text": "[hi] Need water support [REDACTED_PHONE].",
                    "detected_source_language": "en",
                    "target_language": "hi",
                    "translation_state": "translated_for_human_review",
                    "human_review_required": True,
                }
            )

        gw = _mock_gateway(cfg, MockAIProvider(custom_handler=_handler))

        blocked = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw,
            source_text="Patient Aadhaar 1234-5678-9012 needs HIV positive antiretroviral treatment.",
            target_language="hi",
        )
        assert blocked.translation_state == MultilingualTranslationState.PRIVACY_BLOCKED
        assert blocked.external_ai_used is False
        assert len(captured_prompts) == 0

        # Incidental phone/email is redacted locally before reaching gateway
        redacted_res = translate_operational_text(
            db,
            settings=cfg,
            gateway=gw,
            source_text="Deliver 20 hygiene kits; contact ops@example.com or 9876543210.",
            target_language="hi",
        )
        assert (
            redacted_res.translation_state
            == MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW
        )
        assert len(captured_prompts) == 1
        assert "ops@example.com" not in captured_prompts[0]
        assert "9876543210" not in captured_prompts[0]
        assert "email" in redacted_res.redacted_fields
        assert "phone" in redacted_res.redacted_fields
        assert any("redacted locally" in w for w in redacted_res.warnings)
    finally:
        db.close()
        engine.dispose()


def test_disabled_flags_quota_exhaustion_cooldown_and_zero_billing_safeguards() -> None:
    """AI defaults to OFF; disabled flags, quota exhaustion, cooldown, and production mock block cleanly."""
    defaults = Settings(environment="test", database_url="sqlite://")
    assert defaults.ai_enabled is False
    assert defaults.ai_multilingual_translation_enabled is False
    assert defaults.ai_audio_speech_processing_enabled is False
    assert defaults.ai_allow_paid_models is False
    assert defaults.ai_allow_billing_upgrade is False
    assert defaults.ai_allow_automatic_credit_purchase is False

    engine, db = _make_sqlite_session()
    try:
        # 1. Phase 8 flag disabled
        cfg_off = _phase8_settings(ai_multilingual_translation_enabled=False)
        gw_off = _mock_gateway(cfg_off, MockAIProvider())
        disabled = translate_operational_text(
            db,
            settings=cfg_off,
            gateway=gw_off,
            source_text="Deliver 20 food kits to Gosaba.",
            target_language="hi",
        )
        assert disabled.translation_state == MultilingualTranslationState.AI_UNAVAILABLE
        assert disabled.ai_availability_state == "disabled"
        assert disabled.translated_text is None
        assert disabled.original_text == "Deliver 20 food kits to Gosaba."

        # 2. Quota exhausted
        cfg_quota = _phase8_settings(ai_task_daily_request_limit=1)
        acc = UsageAccountant()
        gw_quota = _mock_gateway(cfg_quota, MockAIProvider(), accountant=acc)
        first = translate_operational_text(
            db,
            settings=cfg_quota,
            gateway=gw_quota,
            source_text="First operational text for quota test.",
            target_language="hi",
        )
        assert (
            first.translation_state
            == MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW
        )
        second = translate_operational_text(
            db,
            settings=cfg_quota,
            gateway=gw_quota,
            source_text="Second operational text hits quota.",
            target_language="hi",
        )
        assert second.translation_state == MultilingualTranslationState.AI_UNAVAILABLE
        assert second.ai_availability_state == "quota_exhausted"

        # 3. Cooldown active after rate limit
        cfg_cd = _phase8_settings()
        rate_mock = MockAIProvider()
        rate_mock.enqueue_behavior(
            "*",
            MockBehavior(scenario=MockScenario.RATE_LIMITED, retry_after_seconds=60),
        )
        gw_rate = _mock_gateway(cfg_cd, rate_mock)
        cd_res = translate_operational_text(
            db,
            settings=cfg_cd,
            gateway=gw_rate,
            source_text="Operational text hitting rate limit.",
            target_language="bn",
        )
        assert cd_res.translation_state == MultilingualTranslationState.AI_UNAVAILABLE
        assert cd_res.ai_availability_state in ("cooldown_active", "unavailable")

        # 4. Production never allows mock provider
        try:
            Settings(
                environment="production",
                database_url="sqlite://",
                jwt_secret="x" * 64,
                otp_hmac_secret="y" * 64,
                ai_allow_mock_provider=True,
            )
            raise AssertionError("Expected ValueError for mock in production")
        except ValueError as exc:
            assert "AI_ALLOW_MOCK_PROVIDER" in str(exc)
    finally:
        db.close()
        engine.dispose()


def test_api_endpoint_authz_branch_scope_provenance_audit_and_staleness() -> None:
    """Tests HTTP API authorization, NGO/branch scope, user pref OFF, provenance, audit & staleness."""
    engine, db = _make_sqlite_session()
    try:
        cfg = _phase8_settings(
            ai_multilingual_translation_regeneration_cooldown_seconds=10
        )
        data = _seed_workspace(db, cfg)
        db.commit()

        seen_payloads: list[dict[str, Any]] = []

        def _handler(req):
            seen_payloads.append(dict(req.minimized_payload))
            return ProviderCallResult(
                structured_output={
                    "translated_text": "60 families in Gosaba block need 120 liters of clean drinking water by 2026-12-12.",
                    "detected_source_language": "bn",
                    "target_language": req.minimized_payload["target_language"],
                    "translation_state": "translated_for_human_review",
                    "confidence_level": "high",
                    "preserved_tokens": ["60", "120", "2026-12-12"],
                    "warnings": [],
                    "human_review_required": True,
                }
            )

        gw = _mock_gateway(cfg, MockAIProvider(custom_handler=_handler))
        client = _make_client(db, cfg, gw)
        try:
            draft_a: CommunityNeed = data["draft_a"]
            draft_b: CommunityNeed = data["draft_b"]
            submission_bn: FieldSubmission = data["submission_bn"]

            # Unauthenticated rejected
            assert (
                client.get(
                    "/api/v1/needs-officer/reference/translation-languages"
                ).status_code
                == 401
            )
            assert (
                client.post(
                    "/api/v1/needs-officer/translate",
                    json={
                        "submission_id": str(submission_bn.id),
                        "target_language": "en",
                    },
                ).status_code
                == 401
            )

            # Language catalog & explicit audio deferral metadata
            caps = client.get(
                "/api/v1/needs-officer/reference/translation-languages",
                headers=data["officer_headers"],
            )
            assert caps.status_code == 200
            caps_body = caps.json()
            codes = [item["code"] for item in caps_body["supported_languages"]]
            assert codes == ["en", "hi", "bn"]
            assert caps_body["audio_speech_enabled"] is False
            assert (
                caps_body["audio_speech_status"]
                == "deferred_no_approved_free_tier_provider"
            )

            # Volunteer / non-officer forbidden
            vol_res = client.post(
                "/api/v1/needs-officer/translate",
                headers=data["volunteer_headers"],
                json={"submission_id": str(submission_bn.id), "target_language": "en"},
            )
            assert vol_res.status_code == 403

            # Cross-NGO rejected
            other_res = client.post(
                "/api/v1/needs-officer/translate",
                headers=data["other_officer_headers"],
                json={"submission_id": str(submission_bn.id), "target_language": "en"},
            )
            assert other_res.status_code == 403

            # Cross-branch restricted officer rejected on branch B draft
            cross_branch_res = client.post(
                "/api/v1/needs-officer/translate",
                headers=data["branch_officer_headers"],
                json={"need_id": str(draft_b.id), "target_language": "en"},
            )
            assert cross_branch_res.status_code == 403

            # User AI preference OFF degrades gracefully with 0 external calls
            pref_off_res = client.post(
                "/api/v1/needs-officer/translate",
                headers=data["disabled_pref_headers"],
                json={"submission_id": str(submission_bn.id), "target_language": "en"},
            )
            assert pref_off_res.status_code == 200
            pref_off_body = pref_off_res.json()
            assert pref_off_body["translation_state"] == "ai_unavailable"
            assert pref_off_body["ai_availability_state"] == "user_preference_disabled"
            assert len(seen_payloads) == 0

            # Authorized branch officer translates Bengali FieldSubmission into English
            ok_res = client.post(
                "/api/v1/needs-officer/translate",
                headers=data["branch_officer_headers"],
                json={"submission_id": str(submission_bn.id), "target_language": "en"},
            )
            assert ok_res.status_code == 200
            ok_body = ok_res.json()
            assert ok_body["translation_state"] == "translated_for_human_review"
            assert ok_body["human_review_required"] is True
            assert ok_body["auto_applied"] is False
            assert ok_body["original_text"] == submission_bn.description
            assert "60 families in Gosaba block" in ok_body["translated_text"]

            # Never sends private beneficiary phone/contact/address from FieldSubmission!
            sent_text = seen_payloads[-1]["source_text"]
            assert "Private Beneficiary Name" not in sent_text
            assert "9876543210" not in sent_text
            assert "Private Lane 42" not in sent_text

            # Original FieldSubmission description untouched; provenance stored safely
            db.refresh(submission_bn)
            assert submission_bn.description.startswith("গোসাবা")
            assert isinstance(submission_bn.ai_extraction_result, dict)
            assert SUBMISSION_TRANSLATION_META_KEY in submission_bn.ai_extraction_result

            # Audit log recorded without leaking source text or PII
            audit_rows = list(
                db.scalars(
                    select(NeedsOfficerAuditLog).where(
                        NeedsOfficerAuditLog.action
                        == "multilingual.ai_translation_evaluated"
                    )
                ).all()
            )
            assert len(audit_rows) >= 1
            assert "Private Beneficiary Name" not in str(audit_rows[-1].details)

            # Regeneration cooldown blocks identical re-request inside 10s
            cd_again = client.post(
                "/api/v1/needs-officer/translate",
                headers=data["branch_officer_headers"],
                json={"submission_id": str(submission_bn.id), "target_language": "en"},
            )
            assert cd_again.status_code == 200
            assert cd_again.json()["ai_availability_state"] == "cooldown_active"

            # Proactive staleness when submission is corrected via Needs Officer API
            corr = client.patch(
                f"/api/v1/needs-officer/submissions/{submission_bn.id}/correct",
                headers=data["officer_headers"],
                json={
                    "description": "গোসাবা ব্লকে 75 টি পরিবার পরিষ্কার পানীয় জল চাইছে।",
                    "correction_reason": "Field worker updated household count.",
                },
            )
            assert corr.status_code == 200
            corr_body = corr.json()
            assert corr_body["translation_stale"] is True
            assert corr_body["translation_stale_reason"] == "submission_corrected"

            # Same staleness lifecycle for Need Draft
            tr_draft = client.post(
                "/api/v1/needs-officer/translate",
                headers=data["officer_headers"],
                json={"need_id": str(draft_a.id), "target_language": "en"},
            )
            assert tr_draft.status_code == 200
            assert tr_draft.json()["translation_state"] == "translated_for_human_review"
            db.refresh(draft_a)
            assert draft_a.description.startswith("गोसाबा")
            assert TRANSLATION_PROVENANCE_KEY in (draft_a.ai_provenance or {})

            patch_draft = client.patch(
                f"/api/v1/needs-officer/drafts/{draft_a.id}",
                headers=data["officer_headers"],
                json={
                    "description": "गोसाबा वार्ड 2 में 50 परिवारों को सूखे राशन पैकेट की आवश्यकता है।",
                },
            )
            assert patch_draft.status_code == 200
            assert patch_draft.json()["translation_stale"] is True
            assert (
                patch_draft.json()["translation_stale_reason"] == "need_draft_updated"
            )
        finally:
            client._cleanup()  # type: ignore[attr-defined]
    finally:
        db.close()
        engine.dispose()


def test_translation_ttl_staleness_and_audio_speech_strictly_deferred() -> None:
    """Verifies TTL expiry staleness and confirms audio_speech_processing stays strictly disabled."""
    now = datetime.now(UTC)
    expired_prov = {
        "source_context_fingerprint": "abc",
        "generated_at": (now - timedelta(hours=200)).isoformat(),
        "stale": False,
    }
    stale, reason = is_translation_stale(expired_prov, now_utc=now, ttl_hours=168)
    assert stale is True
    assert reason == "translation_ttl_expired"

    cfg = _phase8_settings(ai_audio_speech_processing_enabled=True)
    summary = get_multilingual_capabilities_summary(cfg)
    assert summary["audio_speech_enabled"] is False
    assert summary["audio_speech_status"] == "deferred_no_approved_free_tier_provider"

    gw = _mock_gateway(cfg, MockAIProvider())
    audio_res = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.AUDIO_SPEECH_PROCESSING.value,
            payload={"language_hint": "en"},
        )
    )
    assert audio_res.success is False
    assert audio_res.error_category == AIErrorCategory.TASK_DISABLED
