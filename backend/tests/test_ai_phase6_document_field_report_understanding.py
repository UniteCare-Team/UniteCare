"""Phase 6 comprehensive offline tests for NGO Document & Field-Report Understanding.

Zero live external AI calls; zero API credits consumed; zero real beneficiary PII.
Covers:
- Default production-safe flags (`UNITECARE_AI_ENABLED=false`,
  `UNITECARE_AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=false`, zero-billing defaults)
- AI disabled, user AI preference OFF, gateway timeout/unavailable, quota exhausted,
  cooldown active, regeneration cooldown, malformed output, paid provider blocked,
  staging/production mock prohibition
- OCR unavailable (image scan with no OCR -> `ocr_unavailable`, no fabricated OCR text)
  and empty/unreadable document (`insufficient_or_unreadable`)
- Both `field_report` (`TaskIdentifier.FIELD_REPORT_UNDERSTANDING`) and `ngo_document`
  (`TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING` via `intake.py`) paths
- Evidence grounding: fabricated quantities stripped, unsupported locality removed,
  fabricated dates cleared, missing info -> `needs_clarification`, conflicting
  statements -> `conflicting_information`, prohibited authority claims rejected
- Privacy & redaction: beneficiary contact name/phone/email, private `address_line`,
  `beneficiary_family_info`, internal `review_notes` never sent to gateway; restricted
  identity/medical markers and restricted attachment filenames blocked BEFORE gateway
- Human authority & edit preservation: original source fields untouched, `ai_field_decisions`
  preserved across regeneration, `human_reviewed` state reflected
- Staleness invalidation: source correction, attachment upload, verification field update,
  and TTL expiry -> `stale_extraction`
- Stage C related-submission suggestions: deterministic similarity alone never sets
  `is_ai_supported_match=True`; AI rejecting/flagging a related submission prevents
  AI-supported status
- Stage E Phase 5 integration: officer-reviewed non-stale Phase 6 evidence feeds into
  `POST /needs-officer/drafts/assist`; rejected fields skipped; stale extractions ignored;
  AI never auto-submits, approves, publishes, or merges
- API authorization & audit: 401 unauthenticated, 403 cross-NGO, 403 cross-branch,
  and PII-free audit event `submission.ai_understanding_evaluated`
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.accounting import CooldownManager, UsageAccountant
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ContextVerificationStatus,
    DataClassification,
    DocumentUnderstandingState,
    EvidenceStrength,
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
from app.ai.schemas import (
    AIRequest,
    DocumentUnderstandingOutput,
    FieldReportUnderstandingOutput,
)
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
from app.identity.models import UserAccount
from app.main import create_app
from app.members.models import WorkerProfile
from app.needs.enums import NeedCategory, NeedUrgency
from app.needs_officer.document_understanding import (
    PHASE6_META_KEY,
    build_privacy_safe_understanding_input,
    compute_submission_understanding_fingerprint,
    evaluate_submission_understanding_status,
    extract_reviewed_phase6_evidence_for_draft,
    invalidate_submission_understanding,
    is_submission_understanding_stale,
    understand_field_submission,
)
from app.needs_officer.enums import (
    DuplicateReviewState,
    FieldSubmissionStatus,
    SubmissionVerificationState,
)
from app.needs_officer.matching_verification import (
    evaluate_match_eligibility,
    verify_candidate_match,
)
from app.needs_officer.models import (
    FieldSubmission,
    FieldSubmissionAttachment,
    NeedsOfficerAuditLog,
    SubmissionSimilarityMatch,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink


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


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "environment": "development",
        "ai_enabled": True,
        "ai_ngo_document_field_report_understanding_enabled": True,
        "ai_need_draft_assistance_enabled": True,
        "ai_matching_verification_enabled": True,
        "ai_allow_mock_provider": True,
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
        "ai_enabled_providers": [AIProviderId.MOCK.value],
        "ai_allowed_models": [MOCK_TEXT_STRUCTURED_MODEL],
        "ai_provider_daily_request_limit": 50,
        "ai_task_daily_request_limit": 50,
        "ai_document_understanding_max_source_chars": 12000,
        "ai_document_understanding_ttl_hours": 168,
        "ai_document_understanding_regeneration_cooldown_seconds": 10,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _build_mock_gateway(
    settings: Settings,
    *,
    custom_handler: Any = None,
    usage_accountant: UsageAccountant | None = None,
    cooldown_manager: CooldownManager | None = None,
) -> tuple[UnifiedAIGateway, MockAIProvider]:
    mock = MockAIProvider(custom_handler=custom_handler)
    provider_registry = ProviderRegistry()
    provider_registry.register(
        mock,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.MOCK,
            enabled=True,
            api_key_configured=True,
            daily_request_limit=settings.ai_provider_daily_request_limit,
            notes="Offline Phase 6 test mock provider",
        ),
    )
    gw = UnifiedAIGateway(
        settings=settings,
        task_registry=build_default_task_registry(),
        model_registry=build_default_model_registry(),
        provider_registry=provider_registry,
        accountant=usage_accountant or UsageAccountant(),
        cooldown_manager=cooldown_manager or CooldownManager(),
    )
    return gw, mock


def _issue_bearer_token(db: Session, user: UserAccount, cfg: Settings) -> str:
    identity = IdentityService(db)
    ident = user.identifiers[0]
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
    db.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return token


def _seed_org_branch_officer(
    session: Session,
    *,
    slug: str,
    email: str,
    branch_code: str = "BR-MAIN",
    ai_assist_enabled: bool = True,
    branch_scoped: bool = False,
) -> tuple[Organization, OrganizationBranch, UserAccount, str]:
    org = Organization(
        name=f"Org {slug}",
        display_name=f"Org {slug}",
        slug=f"{slug}-{uuid4().hex[:6]}",
        registration_number=f"REG-{slug[:6].upper()}-{uuid4().hex[:6]}",
        verification_status="verified",
        status="active",
    )
    session.add(org)
    session.flush()

    branch = OrganizationBranch(
        organization_id=org.id,
        name=f"{slug} Branch",
        branch_code=f"{branch_code}-{uuid4().hex[:4]}",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        postal_code="700001",
        operational_status="active",
        is_headquarters=True,
    )
    session.add(branch)
    session.flush()

    id_svc = IdentityService(session)
    user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        full_name=f"Officer {slug}",
        is_verified=True,
        is_primary=True,
    )
    id_svc.grant_role(
        user_id=user.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.BRANCH if branch_scoped else ScopeType.ORGANIZATION,
        scope_id=branch.id if branch_scoped else org.id,
    )

    profile = WorkerProfile(
        user_id=user.id,
        member_code=f"MEM-{slug[:8].upper()}-{uuid4().hex[:4]}",
        ai_assist_enabled=ai_assist_enabled,
    )
    session.add(profile)
    session.flush()

    token = _issue_bearer_token(session, user, _make_settings())
    return org, branch, user, token


def _seed_submission(
    session: Session,
    *,
    org_id: UUID,
    branch_id: UUID,
    reporter_id: UUID,
    title: str = "Post-flood dry ration shortage in Gosaba Block",
    description: str = (
        "Heavy rain flooded 35 households in Gosaba Block on 2026-07-12; "
        "35 dry food ration kits and 20 tarpaulin sheets are requested."
    ),
    category: str = NeedCategory.FOOD_AND_NUTRITION.value,
    urgency: str = NeedUrgency.HIGH.value,
    locality: str = "Gosaba Block",
    city: str = "South 24 Parganas",
    district: str = "South 24 Parganas",
    state_province: str = "West Bengal",
    pin_code: str = "743370",
    affected_families_count: int | None = 35,
    affected_people_count: int | None = 140,
    beneficiary_contact_name: str | None = "Ramesh Mondal",
    beneficiary_contact_phone: str | None = "+919876543210",
    beneficiary_contact_email: str | None = "ramesh.private@example.com",
    address_line: str | None = "House 42, Riverbank Lane, Private Plot 9",
    beneficiary_family_info: str
    | None = "Head of household: Ramesh Mondal, 3 children",
    review_notes: str | None = "INTERNAL OFFICER NOTE: confidential donor remark",
) -> FieldSubmission:
    sub = FieldSubmission(
        organization_id=org_id,
        branch_id=branch_id,
        submitted_by_user_id=reporter_id,
        submitter_role="volunteer",
        title=title,
        description=description,
        category=category,
        urgency=urgency,
        locality=locality,
        city=city,
        district=district,
        state_province=state_province,
        country_code="IN",
        pin_code=pin_code,
        affected_families_count=affected_families_count,
        affected_people_count=affected_people_count,
        beneficiary_contact_name=beneficiary_contact_name,
        beneficiary_contact_phone=beneficiary_contact_phone,
        beneficiary_contact_email=beneficiary_contact_email,
        address_line=address_line,
        beneficiary_family_info=beneficiary_family_info,
        review_notes=review_notes,
        status=FieldSubmissionStatus.SUBMITTED.value,
        verification_state=SubmissionVerificationState.UNVERIFIED.value,
        duplicate_review_state=DuplicateReviewState.PENDING_REVIEW.value,
        submitted_at=datetime(2026, 7, 12, 9, 0, tzinfo=UTC),
    )
    session.add(sub)
    session.flush()
    return sub


# =============================================================================
# 1. Default Feature Flags & Zero-Billing Safety
# =============================================================================


def test_phase6_default_flags_strictly_disabled_and_zero_billing() -> None:
    cfg = Settings(_env_file=None)
    assert cfg.ai_enabled is False
    assert cfg.ai_ngo_document_field_report_understanding_enabled is False
    assert cfg.ai_allow_paid_models is False
    assert cfg.ai_allow_billing_upgrade is False
    assert cfg.ai_allow_automatic_credit_purchase is False
    assert cfg.ai_allow_mock_provider is False
    assert cfg.ai_document_understanding_max_source_chars == 12000
    assert cfg.ai_document_understanding_ttl_hours == 168
    assert cfg.ai_document_understanding_regeneration_cooldown_seconds == 10


# =============================================================================
# 2. AI Disabled, User Preference OFF, Gateway Degradation, Paid & Mock Guards
# =============================================================================


def test_understanding_disabled_by_flags_preserves_source_with_zero_gateway_calls() -> (
    None
):
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-off", email="p6off@ngo.org"
    )
    sub = _seed_submission(
        session, org_id=org.id, branch_id=branch.id, reporter_id=officer.id
    )
    orig_title, orig_desc = sub.title, sub.description

    cfg = _make_settings(
        ai_enabled=False, ai_ngo_document_field_report_understanding_enabled=False
    )
    gw, mock = _build_mock_gateway(cfg)
    res = understand_field_submission(
        session, sub, [], settings=cfg, gateway=gw, user_ai_assist_enabled=True
    )

    assert res.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert res.ai_availability_state == "ai_disabled"
    assert res.external_ai_used is False
    assert len(mock.call_history) == 0
    assert sub.title == orig_title
    assert sub.description == orig_desc


def test_understanding_blocked_when_user_ai_preference_off() -> None:
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-pref", email="p6pref@ngo.org", ai_assist_enabled=False
    )
    sub = _seed_submission(
        session, org_id=org.id, branch_id=branch.id, reporter_id=officer.id
    )
    cfg = _make_settings()
    gw, mock = _build_mock_gateway(cfg)
    res = understand_field_submission(
        session, sub, [], settings=cfg, gateway=gw, user_ai_assist_enabled=False
    )
    assert res.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert res.ai_availability_state == "user_preference_disabled"
    assert res.external_ai_used is False
    assert len(mock.call_history) == 0


def test_understanding_gateway_timeout_quota_cooldown_and_malformed_output() -> None:
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-deg", email="p6deg@ngo.org"
    )
    sub = _seed_submission(
        session, org_id=org.id, branch_id=branch.id, reporter_id=officer.id
    )
    cfg = _make_settings(ai_document_understanding_regeneration_cooldown_seconds=0)

    # Timeout (enqueue enough times to exhaust retries across all mock candidate models)
    gw_timeout, mock_t = _build_mock_gateway(cfg)
    for _ in range(6):
        mock_t.enqueue_behavior(
            TaskIdentifier.FIELD_REPORT_UNDERSTANDING.value,
            MockBehavior(scenario=MockScenario.TIMEOUT),
        )
    r_timeout = understand_field_submission(
        session, sub, [], settings=cfg, gateway=gw_timeout
    )
    assert r_timeout.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert r_timeout.ai_availability_state == "ai_unavailable"
    assert r_timeout.external_ai_used is False

    # Quota exhausted (limit=1 -> first call succeeds, second hits quota_exhausted)
    cfg_quota = _make_settings(
        ai_provider_daily_request_limit=1,
        ai_task_daily_request_limit=1,
        ai_document_understanding_regeneration_cooldown_seconds=0,
    )
    gw_quota, _ = _build_mock_gateway(cfg_quota)
    first_ok = understand_field_submission(
        session, sub, [], settings=cfg_quota, gateway=gw_quota
    )
    assert first_ok.external_ai_used is True
    r_quota = understand_field_submission(
        session, sub, [], settings=cfg_quota, gateway=gw_quota
    )
    assert r_quota.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert r_quota.ai_availability_state == "quota_exhausted"

    # Provider cooldown active
    cd = CooldownManager()
    cd.record_failure(
        AIProviderId.MOCK,
        is_rate_limit=True,
        retry_after_seconds=120,
        reason="429 rate limited",
    )
    gw_cd, _ = _build_mock_gateway(cfg, cooldown_manager=cd)
    r_cd = understand_field_submission(session, sub, [], settings=cfg, gateway=gw_cd)
    assert r_cd.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert r_cd.ai_availability_state == "cooldown_active"

    # Malformed output (missing required fields across all candidate routes)
    gw_bad, mock_bad = _build_mock_gateway(cfg)
    for _ in range(6):
        mock_bad.enqueue_behavior(
            TaskIdentifier.FIELD_REPORT_UNDERSTANDING.value,
            MockBehavior(scenario=MockScenario.MALFORMED_OUTPUT),
        )
    r_bad = understand_field_submission(session, sub, [], settings=cfg, gateway=gw_bad)
    assert r_bad.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert r_bad.external_ai_used is False


def test_understanding_regeneration_cooldown_and_staging_production_mock_blocked() -> (
    None
):
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-cd", email="p6cd@ngo.org"
    )
    sub = _seed_submission(
        session, org_id=org.id, branch_id=branch.id, reporter_id=officer.id
    )
    cfg = _make_settings(ai_document_understanding_regeneration_cooldown_seconds=60)
    gw, mock = _build_mock_gateway(cfg)

    first = understand_field_submission(session, sub, [], settings=cfg, gateway=gw)
    assert first.external_ai_used is True
    assert len(mock.call_history) == 1

    # Immediate second call blocked by regeneration cooldown
    second = understand_field_submission(session, sub, [], settings=cfg, gateway=gw)
    assert second.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert second.ai_availability_state == "cooldown_active"
    assert len(mock.call_history) == 1

    # Mock provider is strictly forbidden in production/staging at both Settings and runtime levels
    with pytest.raises(Exception, match="AI_ALLOW_MOCK_PROVIDER"):
        _make_settings(
            environment="production",
            ai_allow_mock_provider=True,
        )
    cfg_prod = _make_settings(
        ai_document_understanding_regeneration_cooldown_seconds=0,
    ).model_copy(update={"environment": "production", "ai_allow_mock_provider": False})
    gw_prod, _ = _build_mock_gateway(cfg_prod)
    r_prod = understand_field_submission(
        session, sub, [], settings=cfg_prod, gateway=gw_prod
    )
    assert r_prod.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert r_prod.external_ai_used is False
    assert r_prod.provenance.get("error_category") in (
        AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION.value,
        AIErrorCategory.NO_ELIGIBLE_MODEL.value,
    )


def test_paid_provider_route_blocked_by_gateway() -> None:
    cfg = _make_settings(
        ai_allow_paid_models=False,
        ai_enabled_providers=[AIProviderId.OPENROUTER.value],
        ai_allowed_models=["openai/gpt-4o"],
    )
    gw = UnifiedAIGateway(
        settings=cfg,
        task_registry=build_default_task_registry(),
        model_registry=build_default_model_registry(),
        provider_registry=ProviderRegistry(),
    )
    resp = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING.value,
            payload={
                "document_kind": "ngo_supporting_document",
                "extracted_text": "Relief dispatch sheet requesting 20 hygiene kits.",
            },
            data_classification=DataClassification.MINIMIZED_NON_PII,
            user_ai_assist_enabled=True,
        )
    )
    assert resp.success is False
    assert resp.error_category in {
        AIErrorCategory.BILLING_POLICY_BLOCKED,
        AIErrorCategory.PROVIDER_NOT_CONFIGURED,
        AIErrorCategory.NO_ELIGIBLE_MODEL,
    }


# =============================================================================
# 3. OCR Unavailable & Empty/Unreadable Document Handling
# =============================================================================


def test_ocr_unavailable_image_scan_preserves_document_without_fabricating_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-ocr", email="p6ocr@ngo.org"
    )
    sub = _seed_submission(
        session,
        org_id=org.id,
        branch_id=branch.id,
        reporter_id=officer.id,
        title="Scan upload",
        description="Handwritten sheet.",
    )
    att = FieldSubmissionAttachment(
        submission_id=sub.id,
        organization_id=org.id,
        attachment_kind="supporting_document",
        file_name="handwritten_tally_sheet.png",
        mime_type="image/png",
        file_size_bytes=64,
        storage_path="submissions/handwritten_tally_sheet.png",
        checksum_sha256="a" * 64,
        uploaded_by_user_id=officer.id,
    )
    session.add(att)
    session.flush()

    # Force local tesseract unavailable & no OCR vision gateway provider enabled
    monkeypatch.setattr(
        "app.needs_officer.intake._try_local_tesseract_ocr", lambda *_: None
    )
    cfg = _make_settings(
        ai_enabled=False, ai_ngo_document_field_report_understanding_enabled=False
    )
    gw, mock = _build_mock_gateway(cfg)
    fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

    res = understand_field_submission(
        session,
        sub,
        [att],
        document_kind="ngo_document",
        attachment_bytes=fake_png,
        attachment_meta=att,
        settings=cfg,
        gateway=gw,
    )
    assert res.understanding_state == DocumentUnderstandingState.OCR_UNAVAILABLE
    assert res.ai_availability_state == "ocr_unavailable"
    assert res.external_ai_used is False
    assert len(mock.call_history) == 0
    assert sub.description == "Handwritten sheet."


def test_empty_and_unreadable_source_returns_insufficient_or_unreadable() -> None:
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-empty", email="p6empty@ngo.org"
    )
    sub = _seed_submission(
        session,
        org_id=org.id,
        branch_id=branch.id,
        reporter_id=officer.id,
        title=" ",
        description="...",
        locality="",
        city="",
        district="",
        state_province="",
        pin_code="",
    )
    att = FieldSubmissionAttachment(
        submission_id=sub.id,
        organization_id=org.id,
        attachment_kind="supporting_document",
        file_name="blank.txt",
        mime_type="text/plain",
        file_size_bytes=1,
        storage_path="submissions/blank.txt",
        checksum_sha256="b" * 64,
        uploaded_by_user_id=officer.id,
    )
    session.add(att)
    session.flush()

    cfg = _make_settings()
    gw, mock = _build_mock_gateway(cfg)
    res = understand_field_submission(
        session,
        sub,
        [att],
        document_kind="ngo_document",
        attachment_bytes=b"",
        attachment_meta=att,
        settings=cfg,
        gateway=gw,
    )
    assert (
        res.understanding_state == DocumentUnderstandingState.INSUFFICIENT_OR_UNREADABLE
    )
    assert res.external_ai_used is False
    assert len(mock.call_history) == 0


# =============================================================================
# 4. Evidence Grounding, Conflicts, Missing Info & Authority Claim Rejection
# =============================================================================


def test_evidence_grounding_strips_fabricated_quantities_locality_dates_and_preserves_conflicts() -> (
    None
):
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-grd", email="p6grd@ngo.org"
    )
    sub = _seed_submission(
        session,
        org_id=org.id,
        branch_id=branch.id,
        reporter_id=officer.id,
        description=(
            "Field team visited Gosaba Block on 2026-07-12. "
            "One sheet says 35 food ration kits; another note says 50 food ration kits."
        ),
        affected_families_count=35,
    )

    def _hallucinating_handler(req: Any) -> ProviderCallResult:
        return ProviderCallResult(
            structured_output={
                "document_type": "field_report",
                "summary": "Gosaba Block needs food ration kits after heavy rain.",
                "suggested_title": "Dry food ration kits for Gosaba Block",
                "incident_description": "Flooding affected households in Gosaba Block.",
                "suggested_category": "food_and_nutrition",
                "suggested_urgency": "high",
                "general_locality": "Atlantis Imaginary District",
                "relevant_time_window": "Deliver by 2029-12-31",
                "extracted_resources": [
                    {
                        "name": "Food Ration Kits",
                        "quantity": 35,
                        "unit": "kits",
                        "evidence_backed": True,
                    },
                    {
                        "name": "Invented Generators",
                        "quantity": 999,
                        "unit": "units",
                        "evidence_backed": True,
                    },
                ],
                "observed_conditions": ["Flooded access road"],
                "evidence_references": [f"sub-{str(sub.id)[:8]}"],
                "missing_fields": ["storage_capacity"],
                "uncertain_fields": ["exact_delivery_window"],
                "ambiguities": [],
                "conflicting_statements": [
                    "One sheet requests 35 kits while another note states 50 kits."
                ],
                "evidence_strength": EvidenceStrength.MODERATE.value,
                "warnings": ["Confirm exact household tally."],
                "human_review_required": True,
            },
        )

    cfg = _make_settings()
    gw, _ = _build_mock_gateway(cfg, custom_handler=_hallucinating_handler)
    res = understand_field_submission(session, sub, [], settings=cfg, gateway=gw)

    assert res.external_ai_used is True
    assert res.understanding_state == DocumentUnderstandingState.CONFLICTING_INFORMATION
    # Supported quantity (35) kept; fabricated quantity (999) stripped
    resources = res.extracted_payload.get("extracted_resources") or []
    assert len(resources) == 1
    assert resources[0]["quantity"] == 35.0
    # Fabricated locality removed and fabricated 2029-12-31 date cleared
    assert "general_locality" not in res.extracted_payload
    assert "relevant_time_window" not in res.extracted_payload
    # Conflicting statements and missing fields preserved
    meta = res.extracted_payload[PHASE6_META_KEY]
    assert any("35 kits" in c for c in meta["conflicting_statements"])
    assert "storage_capacity" in meta["missing_fields"]
    assert any("999" in w for w in meta["warnings"])


def test_prohibited_authority_claims_are_rejected_for_both_tasks() -> None:
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-authclaim", email="p6authclaim@ngo.org"
    )
    sub = _seed_submission(
        session, org_id=org.id, branch_id=branch.id, reporter_id=officer.id
    )
    cfg = _make_settings(ai_document_understanding_regeneration_cooldown_seconds=0)

    def _prohibited_report_handler(_req: Any) -> ProviderCallResult:
        return ProviderCallResult(
            structured_output={
                "summary": "This need is officially verified and aid is guaranteed for all families.",
                "human_review_required": True,
            },
        )

    gw1, _ = _build_mock_gateway(cfg, custom_handler=_prohibited_report_handler)
    r1 = understand_field_submission(session, sub, [], settings=cfg, gateway=gw1)
    assert r1.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert r1.external_ai_used is False
    assert (
        r1.provenance["error_category"] == AIErrorCategory.OUTPUT_VALIDATION_ERROR.value
    )

    def _prohibited_doc_handler(_req: Any) -> ProviderCallResult:
        return ProviderCallResult(
            structured_output={
                "summary": "Document already approved for automatic dispatch.",
                "detected_fields": {"status": "approved"},
                "human_review_required": True,
            },
        )

    gw2, _ = _build_mock_gateway(cfg, custom_handler=_prohibited_doc_handler)
    r2 = understand_field_submission(
        session, sub, [], document_kind="ngo_document", settings=cfg, gateway=gw2
    )
    assert r2.understanding_state == DocumentUnderstandingState.AI_UNAVAILABLE
    assert r2.external_ai_used is False
    assert (
        r2.provenance["error_category"] == AIErrorCategory.OUTPUT_VALIDATION_ERROR.value
    )

    # Direct Pydantic schema helper verification
    assert (
        FieldReportUnderstandingOutput(
            summary="Officially verified community need.", human_review_required=True
        ).has_prohibited_authority_claims()
        is True
    )
    assert (
        DocumentUnderstandingOutput(
            summary="Aid is guaranteed by NGO.", human_review_required=True
        ).has_prohibited_authority_claims()
        is True
    )


def test_ngo_document_understanding_extracts_txt_attachment_via_intake_and_routes_to_doc_task() -> (
    None
):
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-doc", email="p6doc@ngo.org"
    )
    sub = _seed_submission(
        session, org_id=org.id, branch_id=branch.id, reporter_id=officer.id
    )
    att = FieldSubmissionAttachment(
        submission_id=sub.id,
        organization_id=org.id,
        attachment_kind="supporting_document",
        file_name="gosaba_relief_assessment.txt",
        mime_type="text/plain",
        file_size_bytes=128,
        storage_path="submissions/gosaba_relief_assessment.txt",
        checksum_sha256="c" * 64,
        uploaded_by_user_id=officer.id,
    )
    session.add(att)
    session.flush()

    captured_task_ids: list[str] = []

    def _doc_handler(req: Any) -> ProviderCallResult:
        captured_task_ids.append(req.task.task_id)
        return ProviderCallResult(
            structured_output={
                "summary": "NGO field sheet requesting 35 dry ration kits in Gosaba Block.",
                "detected_fields": {
                    "resource_type": "Dry Ration Kits",
                    "requested_quantity": "35 kits",
                },
                "evidence_references": [f"sub-{str(sub.id)[:8]}"],
                "missing_fields": [],
                "uncertain_fields": [],
                "ambiguities": [],
                "conflicting_statements": [],
                "evidence_strength": EvidenceStrength.STRONG.value,
                "warnings": [],
                "human_review_required": True,
            },
        )

    cfg = _make_settings()
    gw, _ = _build_mock_gateway(cfg, custom_handler=_doc_handler)
    raw_txt = b"NGO Assessment Sheet: 35 dry food ration kits needed for Gosaba Block."
    res = understand_field_submission(
        session,
        sub,
        [att],
        document_kind="ngo_document",
        attachment_bytes=raw_txt,
        attachment_meta=att,
        settings=cfg,
        gateway=gw,
    )
    assert captured_task_ids == [TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING.value]
    assert res.external_ai_used is True
    assert (
        res.understanding_state
        == DocumentUnderstandingState.UNDERSTOOD_FOR_HUMAN_REVIEW
    )
    assert res.provenance["ocr_status"] == "text_extracted"
    assert res.extracted_payload["doc_resource_type"] == "Dry Ration Kits"


# =============================================================================
# 5. Privacy Minimization & Pre-Gateway Blocking
# =============================================================================


def test_privacy_input_builder_strips_pii_and_blocks_restricted_identity_medical_content() -> (
    None
):
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-priv", email="p6priv@ngo.org"
    )
    sub = _seed_submission(
        session,
        org_id=org.id,
        branch_id=branch.id,
        reporter_id=officer.id,
        description=(
            "35 households need drinking water in Gosaba Block. "
            "Call +919876543210 or email secret@example.com for details."
        ),
        beneficiary_contact_name="Ramesh Mondal",
        beneficiary_contact_phone="+919876543210",
        beneficiary_contact_email="ramesh.private@example.com",
        address_line="Flat 42B Private Street Secret Residence",
        review_notes="CONFIDENTIAL INTERNAL NOTE: do not share externally",
    )

    built, blocks = build_privacy_safe_understanding_input(
        sub, [], settings=_make_settings()
    )
    assert blocks == []
    assert built is not None
    dumped = built.model_dump_json()
    assert "Ramesh Mondal" not in dumped
    assert "9876543210" not in dumped
    assert "ramesh.private@example.com" not in dumped
    assert "secret@example.com" not in dumped
    assert "Flat 42B Private Street" not in dumped
    assert "CONFIDENTIAL INTERNAL NOTE" not in dumped
    assert "Gosaba Block" in dumped

    # Restricted medical / identity content blocks external AI BEFORE gateway
    sub_restricted = _seed_submission(
        session,
        org_id=org.id,
        branch_id=branch.id,
        reporter_id=officer.id,
        description="Patient Aadhaar number 1234-5678-9012 and HIV clinic record attached.",
    )
    cfg = _make_settings()
    gw, mock = _build_mock_gateway(cfg)
    r_priv = understand_field_submission(
        session, sub_restricted, [], settings=cfg, gateway=gw
    )
    assert r_priv.understanding_state == DocumentUnderstandingState.PRIVACY_BLOCKED
    assert r_priv.ai_availability_state == "privacy_blocked"
    assert r_priv.external_ai_used is False
    assert len(mock.call_history) == 0

    # Restricted attachment filename blocks external AI BEFORE gateway
    att_id = FieldSubmissionAttachment(
        submission_id=sub.id,
        organization_id=org.id,
        attachment_kind="supporting_document",
        file_name="beneficiary_aadhaar_scan.png",
        mime_type="image/png",
        file_size_bytes=50,
        storage_path="submissions/beneficiary_aadhaar_scan.png",
        checksum_sha256="d" * 64,
        uploaded_by_user_id=officer.id,
    )
    session.add(att_id)
    session.flush()
    r_att = understand_field_submission(
        session,
        sub,
        [att_id],
        attachment_bytes=b"dummy",
        attachment_meta=att_id,
        settings=cfg,
        gateway=gw,
    )
    assert r_att.understanding_state == DocumentUnderstandingState.PRIVACY_BLOCKED
    assert len(mock.call_history) == 0


# =============================================================================
# 6. Human Edits Preserved & Staleness Invalidation
# =============================================================================


def test_human_edits_preserved_across_regeneration_and_staleness_triggers_on_changes_and_ttl() -> (
    None
):
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-stale", email="p6stale@ngo.org"
    )
    sub = _seed_submission(
        session, org_id=org.id, branch_id=branch.id, reporter_id=officer.id
    )
    cfg = _make_settings(ai_document_understanding_regeneration_cooldown_seconds=0)
    gw, _ = _build_mock_gateway(cfg)

    r1 = understand_field_submission(session, sub, [], settings=cfg, gateway=gw)
    assert r1.external_ai_used is True

    # Officer records human edit & rejection decisions
    sub.domain_verification_data = {
        "ai_field_decisions": {
            "summary": {
                "status": "edited",
                "human_value": "Officer verified summary: 35 dry ration kits needed.",
                "reviewed_at": datetime.now(UTC).isoformat(),
            },
            "suggested_title": {
                "status": "rejected",
                "reviewed_at": datetime.now(UTC).isoformat(),
            },
        }
    }
    session.flush()

    state, is_stale, _, prov = evaluate_submission_understanding_status(
        sub, [], settings=cfg
    )
    assert state == DocumentUnderstandingState.HUMAN_REVIEWED.value
    assert is_stale is False
    assert prov is not None and prov["human_reviewed_fields_count"] == 2

    # Regenerating AI understanding must NOT overwrite officer's `ai_field_decisions`
    r2 = understand_field_submission(session, sub, [], settings=cfg, gateway=gw)
    assert r2.external_ai_used is True
    assert (
        sub.domain_verification_data["ai_field_decisions"]["summary"]["human_value"]
        == "Officer verified summary: 35 dry ration kits needed."
    )
    assert (
        sub.domain_verification_data["ai_field_decisions"]["suggested_title"]["status"]
        == "rejected"
    )

    # Mutating source description triggers fingerprint staleness immediately on read
    fp_before = compute_submission_understanding_fingerprint(sub, [])
    sub.description = "Updated description: 60 families now affected after second tide."
    fp_after = compute_submission_understanding_fingerprint(sub, [])
    assert fp_before != fp_after

    state_stale, stale_flag, reason, _ = evaluate_submission_understanding_status(
        sub, [], settings=cfg
    )
    assert state_stale == DocumentUnderstandingState.STALE_EXTRACTION.value
    assert stale_flag is True
    assert reason == "source_or_attachment_changed"

    # Re-run to get fresh state, then verify TTL expiry staleness
    understand_field_submission(session, sub, [], settings=cfg, gateway=gw)
    future_now = datetime.now(UTC) + timedelta(hours=200)
    ttl_stale, ttl_reason = is_submission_understanding_stale(
        sub.ai_extraction_result,
        sub,
        [],
        now_utc=future_now,
        ttl_hours=168,
    )
    assert ttl_stale is True
    assert ttl_reason == "extraction_ttl_expired"

    # Proactive invalidation
    assert (
        invalidate_submission_understanding(sub, reason="attachment_uploaded") is True
    )
    inv_stale, inv_reason = is_submission_understanding_stale(
        sub.ai_extraction_result, sub, []
    )
    assert inv_stale is True
    assert inv_reason == "attachment_uploaded"


# =============================================================================
# 7. Stage C — Related-Submission Suggestions (No Deterministic-Only Support)
# =============================================================================


def test_stage_c_related_submission_deterministic_score_alone_never_ai_supported_and_ai_rejection_honored() -> (
    None
):
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-rel", email="p6rel@ngo.org"
    )
    sub_a = _seed_submission(
        session,
        org_id=org.id,
        branch_id=branch.id,
        reporter_id=officer.id,
        title="Dry ration kits in Gosaba Block",
    )
    sub_b = _seed_submission(
        session,
        org_id=org.id,
        branch_id=branch.id,
        reporter_id=officer.id,
        title="Dry ration kits in Gosaba Block Ward 4",
    )
    match = SubmissionSimilarityMatch(
        organization_id=org.id,
        branch_id=branch.id,
        source_submission_id=min(sub_a.id, sub_b.id),
        target_submission_id=max(sub_a.id, sub_b.id),
        similarity_score=0.94,
        confidence_band="high_similarity",
        layer_scores={
            "lexical": 0.92,
            "keyword": 0.95,
            "concept": 0.95,
            "semantic": 0.90,
        },
    )
    session.add(match)
    session.flush()

    # Deterministic 0.94 similarity alone MUST NOT be AI-supported
    ev_unverified = evaluate_match_eligibility(match=match, sub_a=sub_a, sub_b=sub_b)
    assert ev_unverified.is_ai_supported_match is False

    # When AI rejects the related-submission suggestion, it remains NOT AI-supported
    def _reject_match(_req: Any) -> ProviderCallResult:
        return ProviderCallResult(
            structured_output={
                "verification_status": ContextVerificationStatus.UNSUPPORTED.value,
                "candidate_reference": f"{str(sub_a.id)[:8]}::{str(sub_b.id)[:8]}",
                "explanation": "Submissions describe distinct wards with separate supply needs.",
                "supporting_factors": ["Same block"],
                "conflicting_signals": ["Different ward populations and supply lists"],
                "limitations": ["Independent ward confirmation required."],
                "missing_context": [],
                "resource_compatibility": "incompatible",
                "location_time_compatibility": "partial",
                "duplicate_or_overlap_concern": "low",
                "evidence_strength": EvidenceStrength.MODERATE.value,
                "human_review_required": True,
            },
        )

    cfg = _make_settings()
    gw, _ = _build_mock_gateway(cfg, custom_handler=_reject_match)
    verify_candidate_match(session, match, sub_a, sub_b, settings=cfg, gateway=gw)
    ev_rejected = evaluate_match_eligibility(match=match, sub_a=sub_a, sub_b=sub_b)
    assert ev_rejected.is_ai_supported_match is False
    assert match.ai_verification_status == ContextVerificationStatus.UNSUPPORTED.value


# =============================================================================
# 8. Stage E — Phase 5 Draft Assistance Bridge
# =============================================================================


def test_stage_e_phase6_reviewed_evidence_feeds_phase5_skips_rejected_and_ignores_stale() -> (
    None
):
    _, session = _make_sqlite_session()
    org, branch, officer, _ = _seed_org_branch_officer(
        session, slug="p6-p5", email="p6p5@ngo.org"
    )
    sub = _seed_submission(
        session, org_id=org.id, branch_id=branch.id, reporter_id=officer.id
    )
    cfg = _make_settings(ai_document_understanding_regeneration_cooldown_seconds=0)
    gw, _ = _build_mock_gateway(cfg)

    understand_field_submission(session, sub, [], settings=cfg, gateway=gw)
    sub.domain_verification_data = {
        "ai_field_decisions": {
            "summary": {
                "status": "edited",
                "human_value": "Confirmed 35 dry ration kits for Gosaba Block.",
            },
            "suggested_category": {"status": "accepted"},
            "suggested_title": {"status": "rejected"},
        }
    }
    session.flush()

    notes, _, _ = extract_reviewed_phase6_evidence_for_draft([sub], {}, settings=cfg)
    assert len(notes) == 1
    assert "Confirmed 35 dry ration kits" in notes[0]
    assert "suggested_category=" in notes[0]
    assert "suggested_title=" not in notes[0]

    # Once invalidated (stale), Phase 6 evidence MUST NOT be fed into Phase 5
    invalidate_submission_understanding(sub, reason="submission_corrected")
    notes_stale, conflicts_stale, missing_stale = (
        extract_reviewed_phase6_evidence_for_draft([sub], {}, settings=cfg)
    )
    assert notes_stale == []
    assert conflicts_stale == []
    assert missing_stale == []


# =============================================================================
# 9. API Authorization, Cross-NGO / Cross-Branch Scope, Staleness & Audit Log
# =============================================================================


def test_api_understand_endpoint_auth_scoping_staleness_and_audit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, session = _make_sqlite_session()
    org_a, branch_a, officer_a, token_a = _seed_org_branch_officer(
        session, slug="p6-api-a", email="p6apia@ngo.org", branch_code="BR-A1"
    )
    # Second branch in Org A with officer restricted to Branch A2
    branch_a2 = OrganizationBranch(
        organization_id=org_a.id,
        name="Org A Branch 2",
        branch_code="BR-A2",
        city="Howrah",
        state_province="West Bengal",
        country_code="IN",
        postal_code="711101",
        operational_status="active",
        is_headquarters=False,
    )
    session.add(branch_a2)
    session.flush()
    id_svc = IdentityService(session)
    officer_a2, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="p6apia2@ngo.org",
        full_name="Officer Branch 2",
        is_verified=True,
        is_primary=True,
    )
    id_svc.grant_role(
        user_id=officer_a2.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.BRANCH,
        scope_id=branch_a2.id,
    )
    session.add(
        WorkerProfile(
            user_id=officer_a2.id,
            member_code="MEM-A2",
            ai_assist_enabled=True,
        )
    )
    session.flush()
    token_a2 = _issue_bearer_token(session, officer_a2, _make_settings())

    # Separate Org B
    _, _, _, token_b = _seed_org_branch_officer(
        session, slug="p6-api-b", email="p6apib@ngo.org", branch_code="BR-B1"
    )

    sub_a = _seed_submission(
        session, org_id=org_a.id, branch_id=branch_a.id, reporter_id=officer_a.id
    )
    session.commit()

    cfg = _make_settings(ai_document_understanding_regeneration_cooldown_seconds=0)
    gw, _ = _build_mock_gateway(cfg)
    monkeypatch.setattr("app.needs_officer.service.get_settings", lambda: cfg)
    monkeypatch.setattr(
        "app.needs_officer.document_understanding.get_settings", lambda: cfg
    )
    monkeypatch.setattr(
        "app.needs_officer.document_understanding.resolve_ai_gateway",
        lambda **_: gw,
    )

    app = create_app()
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, future=True
    )

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    # 1. Unauthenticated -> 401
    r_unauth = client.post(
        f"/api/v1/needs-officer/submissions/{sub_a.id}/understand", json={}
    )
    assert r_unauth.status_code == 401

    # 2. Cross-NGO -> 403 or 404 (must never expose Org A submission)
    r_cross_ngo = client.post(
        f"/api/v1/needs-officer/submissions/{sub_a.id}/understand",
        headers={"Authorization": f"Bearer {token_b}"},
        json={},
    )
    assert r_cross_ngo.status_code in (403, 404)

    # 3. Cross-branch officer within same NGO -> 403 or 404
    r_cross_branch = client.post(
        f"/api/v1/needs-officer/submissions/{sub_a.id}/understand",
        headers={"Authorization": f"Bearer {token_a2}"},
        json={},
    )
    assert r_cross_branch.status_code in (403, 404)

    # 4. Authorized Needs Officer -> 200 with structured Phase 6 metadata
    r_ok = client.post(
        f"/api/v1/needs-officer/submissions/{sub_a.id}/understand",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"document_kind": "field_report"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["ai_understanding_state"] in (
        DocumentUnderstandingState.UNDERSTOOD_FOR_HUMAN_REVIEW.value,
        DocumentUnderstandingState.NEEDS_CLARIFICATION.value,
    )
    assert body["ai_understanding_stale"] is False
    assert body["ai_understanding_provenance"]["task_id"] == (
        TaskIdentifier.FIELD_REPORT_UNDERSTANDING.value
    )
    assert body["ai_understanding_provenance"]["human_review_required"] is True
    # Original authoritative submission status NEVER automatically verified/published/merged
    assert body["status"] == FieldSubmissionStatus.SUBMITTED.value
    assert body["linked_need_id"] is None

    # 5. Uploading a new PDF attachment invalidates existing Phase 6 extraction (stale)
    minimal_pdf = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
    r_att = client.post(
        f"/api/v1/needs-officer/submissions/{sub_a.id}/attachments",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "attachment_kind": "supporting_document",
            "file_name": "extra_note.pdf",
            "mime_type": "application/pdf",
            "file_content_base64": base64.b64encode(minimal_pdf).decode("ascii"),
        },
    )
    assert r_att.status_code in (200, 201), r_att.text

    r_after_att = client.get(
        f"/api/v1/needs-officer/submissions/{sub_a.id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert r_after_att.status_code == 200
    assert r_after_att.json()["ai_understanding_stale"] is True
    assert (
        r_after_att.json()["ai_understanding_state"]
        == DocumentUnderstandingState.STALE_EXTRACTION.value
    )

    # 6. Audit event logged without PII or raw prompts
    check_db = session_factory()
    try:
        audit_rows = check_db.scalars(
            select(NeedsOfficerAuditLog).where(
                NeedsOfficerAuditLog.action == "submission.ai_understanding_evaluated"
            )
        ).all()
        assert len(audit_rows) == 1
        details_str = str(audit_rows[0].details)
        assert "Ramesh Mondal" not in details_str
        assert "9876543210" not in details_str
        assert (
            "ai_understanding_state" in details_str
            or "understanding_state" in details_str
        )
    finally:
        check_db.close()
