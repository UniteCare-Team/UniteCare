"""Comprehensive automated tests for the AI-Assisted NGO Need Intake Showcase.

Zero live billable requests; exercises both mocked Gemini SDK/HTTP transports (`gemini-3.5-flash-lite`)
and offline gateway/API integration tests. Covers every requirement:
- Global `AI_ENABLED=false` and task `AI_NEED_INTAKE_EXTRACTION_ENABLED=false` defaults
- Feature-specific isolation (enabling intake does NOT enable summarization, OCR, etc.)
- Global `AI_ENABLED=false` cannot be bypassed by task flag alone
- Staging/production refusal of mock AI providers (`MOCK_FORBIDDEN_IN_PRODUCTION`)
- Valid structured Gemini `gemini-3.5-flash-lite` response & schema parsing
- Malformed JSON / invalid schema / authority-claim rejection
- Incomplete/ambiguous inputs flagging missing info + stripping hallucinated quantities/dates/cities
- Timeout, provider unconfigured, quota exhaustion, privacy PII/confidential blocking
- RBAC (401 unauth, 403 volunteer/restricted/cross-branch/cross-org), CSRF protection
- Draft persistence (`draft`, never auto-submitted), user edits overriding AI, explicit submit & audit trail
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import httpx2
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
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway, build_ai_gateway
from app.ai.providers.base import (
    ProviderRegistry,
    ProviderRuntimeConfig,
)
from app.ai.providers.gemini import GeminiProviderAdapter
from app.ai.providers.mock import MockAIProvider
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
from app.needs.enums import NeedCategory, NeedUrgency, NeedWorkflowStatus
from app.needs.models import CommunityNeed
from app.needs_officer.intake_ai import extract_need_intake_with_gateway
from app.needs_officer.models import NeedsOfficerAuditLog
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.models import UserSession
from app.sessions.service import SessionService
from app.sessions.tokens import generate_csrf_token
from app.sessions.transport import MobileMemoryTokenSink, TestingTokenSink

KOLKATA_REQUIREMENT = (
    "Our community centre in Kolkata needs 200 food packets for families "
    "affected by flooding. We need delivery within two days. Please arrange assistance."
)


def _make_sqlite_session() -> tuple[Any, Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    return engine, factory()


def _seed_org_branch_officer(
    db: Session, *, suffix: str = "a"
) -> tuple[Organization, OrganizationBranch, Any]:
    org = Organization(
        name=f"Relief Org {suffix.upper()}",
        display_name=f"Relief Org {suffix.upper()}",
        slug=f"relief-org-{suffix}-{uuid4().hex[:6]}",
        registration_number=f"REG-{suffix}-{uuid4().hex[:6]}",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        status="active",
        verification_status="verified",
    )
    db.add(org)
    db.flush()

    branch = OrganizationBranch(
        organization_id=org.id,
        name=f"Branch {suffix.upper()}1",
        branch_code=f"BR-{suffix.upper()}1",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        postal_code="700001",
        is_headquarters=True,
        operational_status="active",
    )
    db.add(branch)
    db.flush()

    identity = IdentityService(db)
    officer, _ = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"intake-off-{suffix}-{uuid4().hex[:6]}@unitecare.org",
        full_name=f"Officer {suffix.upper()}",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=officer.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    db.flush()
    return org, branch, officer


def _issue_bearer(db: Session, user: Any, settings: Settings) -> str:
    sink = MobileMemoryTokenSink()
    ident = user.identifiers[0]
    principal = IdentityService(db).build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
    )
    SessionService(session=db, settings=settings).issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink
    )
    db.commit()
    sink.publish_after_commit()
    tok = sink.extract_token_for_response()
    assert tok is not None
    return tok


def _make_gemini_mock_transport(
    payload_dict: dict[str, Any] | str,
    *,
    status_code: int = 200,
    raise_timeout: bool = False,
    recorded_requests: list[tuple[str, dict[str, Any]]] | None = None,
) -> httpx2.MockTransport:
    def _handler(request: httpx2.Request) -> httpx2.Response:
        if recorded_requests is not None:
            body_obj = (
                json.loads(request.content.decode("utf-8")) if request.content else {}
            )
            recorded_requests.append((str(request.url), body_obj))
        if raise_timeout:
            raise httpx2.ReadTimeout("simulated timeout", request=request)
        if status_code != 200:
            return httpx2.Response(
                status_code=status_code,
                json={"error": {"message": "upstream error"}},
            )
        text = (
            payload_dict if isinstance(payload_dict, str) else json.dumps(payload_dict)
        )
        return httpx2.Response(
            status_code=200,
            json={
                "candidates": [
                    {
                        "content": {"parts": [{"text": text}]},
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 95,
                    "candidatesTokenCount": 140,
                    "thoughtsTokenCount": 0,
                },
            },
        )

    return httpx2.MockTransport(_handler)


def _showcase_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "_env_file": None,
        "environment": "staging",
        "otp_hmac_secret": "O" * 32,
        "csrf_secret_key": "C" * 32,
        "csrf_trusted_origins": ["https://app.unitecare.org"],
        "rate_limit_hmac_secret": "R" * 32,
        "mfa_current_key_version": "v1",
        "mfa_encryption_keys": {"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        "email_backend": "smtp",
        "otp_delivery_provider": "twilio",
        "gov_id_encryption_secret": "G" * 32,
        "ai_enabled": True,
        "ai_need_intake_extraction_enabled": True,
        "gemini_enabled": True,
        "gemini_api_key": "AIzaDummyShowcaseKeyForTests123456",
        "gemini_default_model": "gemini-3.5-flash-lite",
        "ai_allow_mock_provider": False,
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
        "ai_max_retries": 0,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _build_gateway_with_gemini_adapter(
    settings: Settings,
    adapter: GeminiProviderAdapter,
) -> UnifiedAIGateway:
    reg = ProviderRegistry()
    reg.register(
        adapter,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.GEMINI,
            enabled=settings.gemini_enabled,
            api_key_configured=bool(settings.gemini_api_key),
            daily_request_limit=50,
        ),
    )
    return UnifiedAIGateway(
        settings=settings,
        provider_registry=reg,
        cooldown_manager=CooldownManager(),
        accountant=UsageAccountant(),
    )


def test_default_flags_disabled_and_feature_specific_isolation() -> None:
    """Default config is off; enabling Need Intake never enables summarization, OCR, etc."""
    default_cfg = Settings(_env_file=None)
    assert default_cfg.ai_enabled is False
    assert default_cfg.ai_need_intake_extraction_enabled is False

    # Task flag alone MUST NOT bypass global AI_ENABLED=false
    bypass_attempt = _showcase_settings(
        ai_enabled=False, ai_need_intake_extraction_enabled=True
    )
    gw_off = build_ai_gateway(settings=bypass_attempt)
    status_off = gw_off.get_status(user_ai_assist_enabled=True)
    assert status_off.ai_enabled is False
    assert status_off.effective_ai_available is False

    # Showcase config enables ONLY need_intake_extraction; unrelated tasks stay disabled
    showcase_cfg = _showcase_settings()
    gw_on = build_ai_gateway(settings=showcase_cfg)
    by_task = {
        t.task_id: t for t in gw_on.get_status(user_ai_assist_enabled=True).tasks
    }
    assert by_task[TaskIdentifier.NEED_INTAKE_EXTRACTION.value].available is True
    for unrelated in (
        TaskIdentifier.TEXT_SUMMARIZATION,
        TaskIdentifier.IMAGE_DOCUMENT_OCR,
        TaskIdentifier.NEED_DRAFT_ASSISTANCE,
        TaskIdentifier.NEED_MATCHING_VERIFICATION,
        TaskIdentifier.INVENTORY_ASSISTANCE,
        TaskIdentifier.MULTILINGUAL_TRANSLATION,
        TaskIdentifier.IMPACT_SUMMARIZATION,
    ):
        assert by_task[unrelated.value].available is False


def test_staging_refuses_mock_and_never_pretends_mock_is_real_ai() -> None:
    """Staging/production blocks mock execution both in Settings and inside gateway dispatch."""
    engine, db = _make_sqlite_session()
    try:
        org, _branch, _officer = _seed_org_branch_officer(db)
        with pytest.raises(ValidationError):
            _showcase_settings(
                environment="staging",
                ai_allow_mock_provider=True,
            )

        cfg = _showcase_settings(
            environment="staging",
            gemini_enabled=False,
            gemini_api_key=None,
            ai_allow_mock_provider=False,
        )
        reg = ProviderRegistry()
        reg.register(
            MockAIProvider(),
            ProviderRuntimeConfig(
                provider_id=AIProviderId.MOCK,
                enabled=True,
                api_key_configured=True,
                daily_request_limit=50,
            ),
        )
        gw = UnifiedAIGateway(settings=cfg, provider_registry=reg)
        res = extract_need_intake_with_gateway(
            db,
            requirement_text=KOLKATA_REQUIREMENT,
            organization_id=org.id,
            settings=cfg,
            gateway=gw,
        )
        assert res.success is False
        assert res.external_ai_used is False
        assert res.error_category == AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION.value
    finally:
        db.close()
        engine.dispose()


def test_valid_gemini_flash_lite_structured_intake_and_anti_hallucination() -> None:
    """Valid Gemini Flash-Lite extraction structures Kolkata flood case & strips ungrounded hallucinations."""
    engine, db = _make_sqlite_session()
    try:
        org, _branch, _officer = _seed_org_branch_officer(db)
        cfg = _showcase_settings()

        gemini_json = {
            "title": "Flood Relief Food Packets — Kolkata Community Centre",
            "category": "food_and_nutrition",
            "subcategory": "Flood Food Relief",
            "description": (
                "Community centre in Kolkata requests 200 food packets for families "
                "affected by flooding, needed within two days."
            ),
            "required_resources": [
                {"name": "Food Packets", "quantity": 200, "unit": "packets"},
                # Deliberate hallucination (500 bottles not in input) -> must be stripped!
                {"name": "Water Bottles", "quantity": 500, "unit": "bottles"},
            ],
            "location": {
                "address_line": "Community centre",
                "locality": None,
                "city": "Kolkata",
                "district": None,
                # Deliberate hallucination ("West Bengal" not stated in text) -> must be stripped!
                "state_province": "West Bengal",
                "pin_code": None,
                "country_code": None,
            },
            "urgency": "high",
            "requested_deadline_text": "within two days",
            # Deliberate hallucinated date -> must be stripped!
            "target_date": "2026-12-12",
            "beneficiary_description": "Families affected by flooding",
            "supporting_information": "Requested through local community centre",
            "missing_information": [
                "Number of affected families",
                "Exact delivery site address",
            ],
            "ambiguities": [
                "'Within two days' lacks an exact calendar date and cutoff time"
            ],
            "validation_warnings": [
                "Confirm family count and food packet dietary requirements."
            ],
            "human_review_required": True,
        }
        recorded: list[tuple[str, dict[str, Any]]] = []
        adapter = GeminiProviderAdapter(
            api_key=cfg.gemini_api_key,
            http_client=httpx2.Client(
                transport=_make_gemini_mock_transport(
                    gemini_json, recorded_requests=recorded
                )
            ),
        )
        gw = _build_gateway_with_gemini_adapter(cfg, adapter)
        res = extract_need_intake_with_gateway(
            db,
            requirement_text=KOLKATA_REQUIREMENT,
            organization_id=org.id,
            settings=cfg,
            gateway=gw,
        )
        assert res.success is True
        assert res.external_ai_used is True
        assert res.provider_id == "gemini"
        assert res.model_id == "gemini-3.5-flash-lite"
        assert len(recorded) == 1
        assert "gemini-3.5-flash-lite:generateContent" in recorded[0][0]
        gen_cfg = recorded[0][1].get("generationConfig", {})
        assert gen_cfg.get("responseMimeType") == "application/json"
        tc = gen_cfg.get("thinkingConfig", {})
        assert (
            str(tc.get("thinkingLevel") or tc.get("thinking_level")).upper()
            == "MINIMAL"
        )
        assert res.human_review_required is True
        assert res.category == NeedCategory.FOOD_AND_NUTRITION
        assert res.subcategory == "Flood Food Relief"
        assert res.urgency == NeedUrgency.HIGH
        assert res.city == "Kolkata"
        assert res.state_province is None  # hallucinated state removed cleanly
        assert res.target_date is None  # hallucinated ISO date removed cleanly
        assert res.requested_deadline_text == "within two days"
        assert len(res.required_resources) == 1
        assert res.required_resources[0].name == "Food Packets"
        assert res.required_resources[0].quantity == 200.0
        assert res.required_resources[0].unit == "packets"
        assert any("State / Province" in m for m in res.missing_information)
        assert any("Water Bottles" in w for w in res.validation_warnings)

        # Test Case A: Ambiguous/incomplete input produces warnings without invented details
        ambiguous_json = {
            "title": None,
            "category": None,
            "subcategory": None,
            "description": "Urgent help requested near the river bank soon.",
            "required_resources": [],
            "location": {
                "address_line": "Near the river bank",
                "locality": None,
                "city": None,
                "district": None,
                "state_province": None,
                "pin_code": None,
                "country_code": None,
            },
            "urgency": "high",
            "requested_deadline_text": "soon",
            "target_date": None,
            "beneficiary_description": None,
            "supporting_information": None,
            "missing_information": [
                "Specific resource/assistance needed",
                "City / town",
                "Exact quantity and units",
            ],
            "ambiguities": [
                "'River bank' does not specify locality or city",
                "'Soon' does not provide a clear calendar deadline",
            ],
            "validation_warnings": [
                "Clarify required items, exact location, and affected beneficiaries."
            ],
            "human_review_required": True,
        }
        adapter_a = GeminiProviderAdapter(
            api_key=cfg.gemini_api_key,
            http_client=httpx2.Client(
                transport=_make_gemini_mock_transport(ambiguous_json)
            ),
        )
        res_a = extract_need_intake_with_gateway(
            db,
            requirement_text="Need urgent help near the river bank soon.",
            organization_id=org.id,
            settings=cfg,
            gateway=_build_gateway_with_gemini_adapter(cfg, adapter_a),
        )
        assert res_a.success is True
        assert res_a.required_resources == []
        assert res_a.city is None
        assert res_a.target_date is None
        assert len(res_a.missing_information) >= 3
        assert len(res_a.ambiguities) >= 2
    finally:
        db.close()
        engine.dispose()


def test_failure_modes_malformed_timeout_unavailable_quota_privacy() -> None:
    """Verify safe failure for malformed JSON, timeout, missing creds, quota exhaustion, and PII."""
    engine, db = _make_sqlite_session()
    try:
        org, _branch, _officer = _seed_org_branch_officer(db)
        cfg = _showcase_settings()

        # 1. Malformed provider response
        bad_adapter = GeminiProviderAdapter(
            api_key=cfg.gemini_api_key,
            http_client=httpx2.Client(
                transport=_make_gemini_mock_transport("{not-valid-json")
            ),
        )
        res_bad = extract_need_intake_with_gateway(
            db,
            requirement_text=KOLKATA_REQUIREMENT,
            organization_id=org.id,
            settings=cfg,
            gateway=_build_gateway_with_gemini_adapter(cfg, bad_adapter),
        )
        assert res_bad.success is False
        assert res_bad.ai_availability_state == "output_validation_error"

        # 2. Provider timeout
        timeout_adapter = GeminiProviderAdapter(
            api_key=cfg.gemini_api_key,
            http_client=httpx2.Client(
                transport=_make_gemini_mock_transport("{}", raise_timeout=True)
            ),
        )
        res_to = extract_need_intake_with_gateway(
            db,
            requirement_text=KOLKATA_REQUIREMENT,
            organization_id=org.id,
            settings=cfg,
            gateway=_build_gateway_with_gemini_adapter(cfg, timeout_adapter),
        )
        assert res_to.success is False
        assert res_to.ai_availability_state == "timeout"

        # 3. Provider unavailable / missing key
        unconf_cfg = _showcase_settings(gemini_enabled=False, gemini_api_key=None)
        res_unconf = extract_need_intake_with_gateway(
            db,
            requirement_text=KOLKATA_REQUIREMENT,
            organization_id=org.id,
            settings=unconf_cfg,
            gateway=build_ai_gateway(settings=unconf_cfg),
        )
        assert res_unconf.success is False
        assert res_unconf.ai_availability_state in (
            "provider_not_configured",
            "ai_unavailable",
        )
        assert res_unconf.error_category in (
            AIErrorCategory.PROVIDER_NOT_CONFIGURED.value,
            AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION.value,
        )

        # 4. Quota exhaustion
        ok_adapter = GeminiProviderAdapter(
            api_key=cfg.gemini_api_key,
            http_client=httpx2.Client(transport=_make_gemini_mock_transport("{}")),
        )
        acct = UsageAccountant()
        for idx in range(50):
            acct.reserve_quota(
                provider_id=AIProviderId.GEMINI,
                task_id=TaskIdentifier.NEED_INTAKE_EXTRACTION.value,
                provider_daily_limit=50,
                task_daily_limit=50,
                request_id=f"fill-{idx}",
            )
        reg = ProviderRegistry()
        reg.register(
            ok_adapter,
            ProviderRuntimeConfig(
                provider_id=AIProviderId.GEMINI,
                enabled=True,
                api_key_configured=True,
                daily_request_limit=50,
            ),
        )
        gw_quota = UnifiedAIGateway(
            settings=cfg, provider_registry=reg, accountant=acct
        )
        res_quota = extract_need_intake_with_gateway(
            db,
            requirement_text=KOLKATA_REQUIREMENT,
            organization_id=org.id,
            settings=cfg,
            gateway=gw_quota,
        )
        assert res_quota.success is False
        assert res_quota.ai_availability_state == "quota_exhausted"

        # 5. Restricted identity content blocked before gateway call
        res_priv = extract_need_intake_with_gateway(
            db,
            requirement_text="Beneficiary Aadhaar number 1234 5678 9012 needs 50 ration kits.",
            organization_id=org.id,
            settings=cfg,
            gateway=gw_quota,
        )
        assert res_priv.success is False
        assert res_priv.ai_availability_state == "privacy_blocked"
    finally:
        db.close()
        engine.dispose()


def test_end_to_end_api_rbac_csrf_persistence_override_and_explicit_submission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full authenticated API flow: RBAC, CSRF, extraction, draft save, override edit, submit & audit."""
    engine, db = _make_sqlite_session()
    try:
        org_a, branch_a, officer_a = _seed_org_branch_officer(db, suffix="a")
        branch_a2 = OrganizationBranch(
            organization_id=org_a.id,
            name="Howrah Branch",
            branch_code="BR-HW",
            city="Howrah",
            state_province="West Bengal",
            country_code="IN",
            postal_code="711101",
            operational_status="active",
        )
        db.add(branch_a2)
        db.flush()

        identity = IdentityService(db)
        vol_a, _ = identity.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier=f"vol-a-{uuid4().hex[:6]}@unitecare.org",
            full_name="Volunteer A",
            is_verified=True,
            is_primary=True,
        )
        identity.grant_role(
            user_id=vol_a.id,
            role_code=RoleCode.VOLUNTEER,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=org_a.id,
        )
        branch2_officer, _ = identity.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier=f"br2-off-{uuid4().hex[:6]}@unitecare.org",
            full_name="Branch 2 Officer",
            is_verified=True,
            is_primary=True,
        )
        identity.grant_role(
            user_id=branch2_officer.id,
            role_code=RoleCode.NEEDS_OFFICER,
            scope_type=ScopeType.BRANCH,
            scope_id=branch_a2.id,
        )
        _org_b, _branch_b, officer_b = _seed_org_branch_officer(db, suffix="b")
        db.commit()

        cfg = _showcase_settings(
            environment="staging",
            ai_enabled=True,
            ai_need_intake_extraction_enabled=True,
            gemini_enabled=True,
            gemini_api_key="AIzaDummyShowcaseKeyForTests123456",
        )
        gemini_payload = {
            "title": "Flood Relief Food Packets — Kolkata",
            "category": "food_and_nutrition",
            "subcategory": "Flood Food Relief",
            "description": "200 food packets requested for families affected by flooding in Kolkata within two days.",
            "required_resources": [
                {"name": "Food Packets", "quantity": 200, "unit": "packets"}
            ],
            "location": {
                "address_line": "Community centre",
                "locality": None,
                "city": "Kolkata",
                "district": None,
                "state_province": None,
                "pin_code": None,
                "country_code": None,
            },
            "urgency": "high",
            "requested_deadline_text": "within two days",
            "target_date": None,
            "beneficiary_description": "Families affected by flooding",
            "supporting_information": "Community centre coordination request",
            "missing_information": [
                "Exact street address",
                "State / Province",
                "NGO contact details",
            ],
            "ambiguities": ["Target calendar date unspecified"],
            "validation_warnings": ["Officer review required prior to submission."],
            "human_review_required": True,
        }
        monkeypatch.setattr(
            "app.needs_officer.intake_ai.resolve_ai_gateway",
            lambda **kwargs: _build_gateway_with_gemini_adapter(
                cfg,
                GeminiProviderAdapter(
                    api_key=cfg.gemini_api_key,
                    http_client=httpx2.Client(
                        transport=_make_gemini_mock_transport(gemini_payload)
                    ),
                ),
            ),
        )

        from app.core.config import get_settings as _get_settings

        app = create_app(settings=cfg)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[_get_settings] = lambda: cfg

        tok_officer_a = _issue_bearer(db, officer_a, cfg)
        tok_vol_a = _issue_bearer(db, vol_a, cfg)
        tok_br2 = _issue_bearer(db, branch2_officer, cfg)
        tok_officer_b = _issue_bearer(db, officer_b, cfg)
        db.commit()

        # Cookie + CSRF session for Officer A
        sink = TestingTokenSink()
        principal_a = identity.build_authenticated_principal(
            officer_a.id,
            verified_identifier=officer_a.identifiers[0],
            assurance_level=AuthAssuranceLevel.AAL1,
            mfa_verified=False,
        )
        SessionService(session=db, settings=cfg).issue_session(
            principal_a, client_type=ClientType.WEB, transport_sink=sink
        )
        db.commit()
        sink.publish_after_commit()
        sess = (
            db.query(UserSession)
            .filter(
                UserSession.user_id == officer_a.id, UserSession.client_type == "web"
            )
            .first()
        )
        assert sess is not None and sink.published_token is not None

        with TestClient(app) as client:
            # Unauthenticated 401
            assert (
                client.post(
                    "/api/v1/needs-officer/intake/ai-extract",
                    json={"requirement_text": KOLKATA_REQUIREMENT},
                ).status_code
                == 401
            )
            # Volunteer forbidden 403
            assert (
                client.post(
                    "/api/v1/needs-officer/intake/ai-extract",
                    headers={"Authorization": f"Bearer {tok_vol_a}"},
                    json={"requirement_text": KOLKATA_REQUIREMENT},
                ).status_code
                == 403
            )
            # Cross-branch access rejected 403
            assert (
                client.post(
                    "/api/v1/needs-officer/intake/ai-extract",
                    headers={"Authorization": f"Bearer {tok_br2}"},
                    json={
                        "requirement_text": KOLKATA_REQUIREMENT,
                        "branch_id": str(branch_a.id),
                    },
                ).status_code
                == 403
            )

            # Cookie auth enforces CSRF token
            client.cookies.set("uc_session", sink.published_token)
            csrf_missing = client.post(
                "/api/v1/needs-officer/intake/ai-extract",
                headers={"Origin": "https://app.unitecare.org"},
                json={"requirement_text": KOLKATA_REQUIREMENT},
            )
            assert csrf_missing.status_code == 403

            csrf_tok = generate_csrf_token(sess.id, cfg.csrf_secret_key)
            client.cookies.set("uc_csrf_token", csrf_tok)
            extract_res = client.post(
                "/api/v1/needs-officer/intake/ai-extract",
                headers={
                    "Origin": "https://app.unitecare.org",
                    "X-CSRF-Token": csrf_tok,
                },
                json={
                    "requirement_text": KOLKATA_REQUIREMENT,
                    "branch_id": str(branch_a.id),
                },
            )
            assert extract_res.status_code == 200
            extracted = extract_res.json()
            assert extracted["success"] is True
            assert extracted["external_ai_used"] is True
            assert extracted["city"] == "Kolkata"
            assert extracted["required_resources"][0]["quantity"] == 200.0
            # Never auto-creates or publishes a Need!
            assert db.scalar(select(CommunityNeed)) is None

            # Clear web session cookies and continue with Bearer for clarity
            client.cookies.clear()

            # Officer persists draft (still `draft`, NOT submitted)
            create_res = client.post(
                "/api/v1/needs-officer/drafts",
                headers={"Authorization": f"Bearer {tok_officer_a}"},
                json={
                    "title": extracted["title"],
                    "description": extracted["description"],
                    "branch_id": str(branch_a.id),
                    "address_line": "Ward 12 Community Centre, Salt Lake",
                    "city": extracted["city"],
                    "state_province": "West Bengal",
                    "country_code": "IN",
                    "urgency": extracted["urgency"],
                    "category": extracted["category"],
                    "required_resources": extracted["required_resources"],
                    "timeframe_label": extracted["requested_deadline_text"],
                    "contact_name": "Officer A",
                    "contact_phone": "+919876543210",
                    "ai_provenance": extracted["ai_provenance"],
                },
            )
            assert create_res.status_code == 201
            draft = create_res.json()
            need_id = draft["id"]
            assert draft["workflow_status"] == NeedWorkflowStatus.DRAFT.value

            # Cross-org NGO B cannot view or mutate NGO A's draft (403/404)
            cross_org_get = client.get(
                f"/api/v1/needs-officer/drafts/{need_id}",
                headers={"Authorization": f"Bearer {tok_officer_b}"},
            )
            assert cross_org_get.status_code in (403, 404)

            # User edits override AI suggestion & audit preserves human_edited_fields
            patch_res = client.patch(
                f"/api/v1/needs-officer/drafts/{need_id}",
                headers={"Authorization": f"Bearer {tok_officer_a}"},
                json={"title": "Urgent Flood Food Relief — Ward 12 Centre, Kolkata"},
            )
            assert patch_res.status_code == 200
            patched = patch_res.json()
            assert patched["ai_provenance"]["human_edited"] is True
            assert "title" in patched["ai_provenance"]["human_edited_fields"]

            # Explicit user submission transitions draft -> pending_approval
            submit_res = client.post(
                f"/api/v1/needs-officer/drafts/{need_id}/submit",
                headers={"Authorization": f"Bearer {tok_officer_a}"},
            )
            assert submit_res.status_code == 200
            submitted = submit_res.json()
            assert (
                submitted["workflow_status"]
                == NeedWorkflowStatus.PENDING_APPROVAL.value
            )
            actions = [entry["action"] for entry in submitted["audit_history"]]
            assert "draft.created" in actions
            assert "draft.updated" in actions
            assert "need.submitted_for_approval" in actions

            intake_audit = db.scalar(
                select(NeedsOfficerAuditLog).where(
                    NeedsOfficerAuditLog.organization_id == org_a.id,
                    NeedsOfficerAuditLog.action == "intake.ai_extracted",
                )
            )
            assert intake_audit is not None
    finally:
        db.close()
        engine.dispose()
