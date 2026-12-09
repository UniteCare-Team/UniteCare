"""Phase 5 comprehensive offline tests for AI-Assisted Final Need Drafting & Submission Readiness.

Zero live external AI calls; zero API credits consumed; zero real beneficiary PII.
Covers:
- Default production-safe flags (`UNITECARE_AI_ENABLED=false`,
  `UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=false`, zero-billing defaults)
- AI contract validation (valid/invalid input & output, wrong task ID, malformed output)
- Gateway degradation: timeout, quota exhausted, cooldown active, AI disabled,
  paid provider blocked, staging/production mock prohibition, regeneration cooldown
- Evidence grounding: prohibited authority claims rejected, fabricated quantities
  stripped, missing quantities flagged, conflicting source counts preserved,
  fabricated dates stripped, unsupported locality rejected
- Privacy: beneficiary names, phones, emails, private address_line, family info,
  and internal review notes stripped/redacted; restricted identity/medical markers
  blocked before gateway invocation
- Draft lifecycle API: auth (401), cross-NGO & cross-branch (403), user AI pref OFF,
  human edit tracking (`human_edited`), source correction staleness (`stale_draft`),
  TTL staleness, AI never auto-submits, explicit human submission (`human_submitted`)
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
    DataClassification,
    NeedDraftReadinessState,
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
    NeedDraftAssistanceInput,
    NeedDraftAssistanceOutput,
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
from app.needs.enums import NeedCategory, NeedUrgency, NeedWorkflowStatus
from app.needs.models import CommunityNeed
from app.needs.schemas import ResourceRequirementSchema
from app.needs_officer.draft_assistance import (
    NEED_DRAFT_ASSISTANCE_SCHEMA_VERSION,
    assist_draft_with_gateway,
    build_privacy_safe_draft_input,
    compute_draft_sources_fingerprint,
    evaluate_persisted_draft_readiness,
    invalidate_stale_drafts_for_submission,
    is_draft_ai_context_stale,
)
from app.needs_officer.enums import (
    DuplicateReviewState,
    FieldSubmissionStatus,
    SubmissionVerificationState,
)
from app.needs_officer.models import FieldSubmission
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
        "ai_need_draft_assistance_enabled": True,
        "ai_allow_mock_provider": True,
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
        "ai_enabled_providers": [AIProviderId.MOCK.value],
        "ai_allowed_models": [MOCK_TEXT_STRUCTURED_MODEL],
        "ai_provider_daily_request_limit": 50,
        "ai_task_daily_request_limit": 50,
        "ai_need_draft_max_source_chars": 12000,
        "ai_need_draft_max_output_chars": 4000,
        "ai_need_draft_ttl_hours": 168,
        "ai_need_draft_regeneration_cooldown_seconds": 10,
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
            notes="Offline Phase 5 test mock provider",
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


def _seed_org_branch_officer(
    db: Session,
    *,
    suffix: str = "a",
    branch_scoped: bool = False,
) -> tuple[Organization, OrganizationBranch, UserAccount]:
    org = Organization(
        name=f"Draft NGO {suffix.upper()}",
        display_name=f"Draft NGO {suffix.upper()}",
        slug=f"draft-ngo-{suffix}-{uuid4().hex[:6]}",
        registration_number=f"REG-{suffix.upper()}-{uuid4().hex[:6]}",
        verification_status="verified",
        status="active",
    )
    db.add(org)
    db.flush()

    branch = OrganizationBranch(
        organization_id=org.id,
        name=f"Branch {suffix.upper()}",
        branch_code=f"BR-{suffix.upper()}-{uuid4().hex[:4]}",
        is_headquarters=True,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        postal_code="700032",
        operational_status="active",
    )
    db.add(branch)
    db.flush()

    identity = IdentityService(db)
    user, _ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"draft-officer-{suffix}-{uuid4().hex[:8]}@unitecare.org",
        full_name=f"Draft Officer {suffix.upper()}",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=user.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.BRANCH if branch_scoped else ScopeType.ORGANIZATION,
        scope_id=branch.id if branch_scoped else org.id,
    )
    db.flush()
    return org, branch, user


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


def _make_submission(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    branch_id: UUID | None = None,
    title: str = "Dry Food Ration Kits Needed in Gosaba Block",
    description: str = "40 flood-affected families urgently need 40 dry ration kits with rice and lentils.",
    category: str = NeedCategory.FOOD_AND_NUTRITION.value,
    urgency: str = NeedUrgency.HIGH.value,
    locality: str | None = "Gosaba Block",
    pin_code: str | None = "743370",
    city: str = "South 24 Parganas",
    state_province: str = "West Bengal",
    affected_families_count: int | None = 40,
    affected_people_count: int | None = 160,
    verification_state: str = SubmissionVerificationState.VERIFIED.value,
    duplicate_review_state: str = DuplicateReviewState.CLEARED.value,
    beneficiary_contact_name: str | None = None,
    beneficiary_contact_phone: str | None = None,
    beneficiary_contact_email: str | None = None,
    address_line: str | None = None,
    beneficiary_family_info: str | None = None,
    review_notes: str | None = None,
) -> FieldSubmission:
    sub = FieldSubmission(
        organization_id=org_id,
        branch_id=branch_id,
        submitted_by_user_id=user_id,
        submitter_role="volunteer",
        title=title,
        description=description,
        category=category,
        urgency=urgency,
        locality=locality,
        pin_code=pin_code,
        city=city,
        state_province=state_province,
        status=FieldSubmissionStatus.SUBMITTED.value,
        affected_families_count=affected_families_count,
        affected_people_count=affected_people_count,
        verification_state=verification_state,
        duplicate_review_state=duplicate_review_state,
        submitted_at=datetime.now(UTC),
        beneficiary_contact_name=beneficiary_contact_name,
        beneficiary_contact_phone=beneficiary_contact_phone,
        beneficiary_contact_email=beneficiary_contact_email,
        address_line=address_line,
        beneficiary_family_info=beneficiary_family_info,
        review_notes=review_notes,
    )
    db.add(sub)
    db.flush()
    return sub


def _grounded_ai_output(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "readiness_state": NeedDraftReadinessState.READY_FOR_HUMAN_REVIEW.value,
        "draft_title": "Emergency Dry Food Ration Kits — Gosaba Block",
        "need_description": (
            "Based on verified field evidence, 40 flood-affected families in Gosaba Block "
            "(South 24 Parganas) require 40 dry food ration kits containing rice and lentils."
        ),
        "resource_category": NeedCategory.FOOD_AND_NUTRITION.value,
        "requested_resources": [
            {
                "name": "Emergency Dry Food Ration Kits",
                "quantity": 40,
                "unit": "kits",
                "evidence_backed": True,
            }
        ],
        "relevant_time_window": "Immediate flood relief response",
        "general_locality": "Gosaba Block",
        "source_references": ["sub-00000001"],
        "missing_information": [],
        "ambiguities": [],
        "conflicting_evidence": [],
        "evidence_strength": "strong",
        "review_warnings": [
            "Officer must confirm stock availability before publishing."
        ],
        "human_review_required": True,
    }
    base.update(overrides)
    return base


# =============================================================================
# 1. Production Safety Defaults & Contract Validation
# =============================================================================


def test_phase5_default_settings_keep_draft_ai_and_billing_disabled() -> None:
    cfg = Settings()
    assert cfg.ai_enabled is False
    assert cfg.ai_need_draft_assistance_enabled is False
    assert cfg.ai_allow_paid_models is False
    assert cfg.ai_allow_billing_upgrade is False
    assert cfg.ai_allow_automatic_credit_purchase is False
    assert cfg.ai_allow_mock_provider is False
    assert cfg.ai_need_draft_max_source_chars == 12000
    assert cfg.ai_need_draft_max_output_chars == 4000
    assert cfg.ai_need_draft_max_attempts == 2
    assert cfg.ai_need_draft_ttl_hours == 168
    assert cfg.ai_need_draft_regeneration_cooldown_seconds == 10


def test_draft_contract_validation_and_wrong_task_identifier_rejected() -> None:
    # Invalid input (empty sources list) fails Pydantic validation
    with pytest.raises(ValidationError):
        NeedDraftAssistanceInput(
            draft_reference_id="grp-1",
            sources=[],
            source_context_fingerprint="abc12345",
        )

    # Prohibited authority claims detector catches misleading approval/verification claims
    bad_output = NeedDraftAssistanceOutput.model_validate(
        _grounded_ai_output(
            need_description="This need is already approved and guaranteed aid delivery."
        )
    )
    assert bad_output.has_prohibited_authority_claims() is True

    # Unknown / wrong task identifier fails cleanly through UnifiedAIGateway
    cfg = _make_settings()
    gw, mock = _build_mock_gateway(cfg)
    resp = gw.execute(
        AIRequest(
            task_id="nonexistent_draft_task",
            payload={"draft_reference_id": "grp-1"},
            data_classification=DataClassification.MINIMIZED_NON_PII,
        )
    )
    assert resp.success is False
    assert resp.error_category == AIErrorCategory.TASK_NOT_FOUND
    assert len(mock.call_history) == 0


# =============================================================================
# 2. Gateway Failures, Quota, Cooldown, Paid Block, Mock Prod Guard & Regen Cooldown
# =============================================================================


def test_draft_assistance_gateway_failures_quota_cooldown_paid_and_mock_prod_guard() -> (
    None
):
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_branch_officer(db)
        sub = _make_submission(db, org_id=org.id, user_id=user.id, branch_id=branch.id)
        baseline_res = [
            ResourceRequirementSchema(name="Food Ration Kits", quantity=40, unit="kits")
        ]

        def _call(
            cfg_arg: Settings,
            gw_arg: UnifiedAIGateway | None = None,
            *,
            user_pref: bool = True,
            prev_gen: datetime | None = None,
        ):
            return assist_draft_with_gateway(
                db,
                subs=[sub],
                group=None,
                organization_id=org.id,
                baseline_title=sub.title,
                baseline_summary="Deterministic baseline summary.",
                baseline_category=NeedCategory.FOOD_AND_NUTRITION,
                baseline_urgency=NeedUrgency.HIGH.value,
                baseline_locality=sub.locality,
                baseline_city=sub.city,
                baseline_resources=baseline_res,
                deterministic_conflicts=[],
                deterministic_missing_fields=[],
                deterministic_warnings=[],
                unverified_source_count=0,
                pending_duplicate_count=0,
                user_ai_assist_enabled=user_pref,
                previous_generated_at=prev_gen,
                settings=cfg_arg,
                gateway=gw_arg,
            )

        # 2a. AI disabled -> deterministic baseline, zero gateway calls
        cfg_off = _make_settings(
            ai_enabled=False, ai_need_draft_assistance_enabled=False
        )
        gw_off, mock_off = _build_mock_gateway(cfg_off)
        r_off = _call(cfg_off, gw_off)
        assert r_off.external_ai_used is False
        assert r_off.ai_availability_state == "ai_disabled"
        assert len(mock_off.call_history) == 0

        # 2b. User AI preference OFF -> deterministic baseline, zero gateway calls
        cfg_on = _make_settings()
        gw_pref, mock_pref = _build_mock_gateway(cfg_on)
        r_pref = _call(cfg_on, gw_pref, user_pref=False)
        assert r_pref.external_ai_used is False
        assert r_pref.ai_availability_state == "user_preference_disabled"
        assert len(mock_pref.call_history) == 0

        # 2c. Regeneration cooldown active -> skips external AI cleanly
        gw_regen, mock_regen = _build_mock_gateway(cfg_on)
        r_regen = _call(
            cfg_on, gw_regen, prev_gen=datetime.now(UTC) - timedelta(seconds=2)
        )
        assert r_regen.external_ai_used is False
        assert r_regen.ai_availability_state == "cooldown_active"
        assert len(mock_regen.call_history) == 0

        # 2d. Timeout -> degrades cleanly to deterministic baseline
        gw_to, mock_to = _build_mock_gateway(cfg_on)
        mock_to.enqueue_behavior("*", MockBehavior(scenario=MockScenario.TIMEOUT))
        mock_to.enqueue_behavior("*", MockBehavior(scenario=MockScenario.TIMEOUT))
        r_to = _call(cfg_on, gw_to)
        assert r_to.external_ai_used is False
        assert r_to.ai_availability_state == "ai_unavailable"
        assert r_to.readiness_state == NeedDraftReadinessState.AI_UNAVAILABLE

        # 2e. Malformed output -> degrades cleanly to deterministic baseline
        gw_mal, mock_mal = _build_mock_gateway(cfg_on)
        mock_mal.enqueue_behavior(
            "*", MockBehavior(scenario=MockScenario.MALFORMED_OUTPUT)
        )
        r_mal = _call(cfg_on, gw_mal)
        assert r_mal.external_ai_used is False
        assert r_mal.ai_availability_state == "ai_unavailable"

        # 2f. Quota exhausted
        cfg_quota = _make_settings(ai_task_daily_request_limit=1)
        gw_q, _ = _build_mock_gateway(
            cfg_quota,
            usage_accountant=UsageAccountant(),
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_grounded_ai_output(),
                raw_model_id=req.model_id,
            ),
        )
        r_q1 = _call(cfg_quota, gw_q)
        assert r_q1.external_ai_used is True
        assert r_q1.readiness_state == NeedDraftReadinessState.READY_FOR_HUMAN_REVIEW
        r_q2 = _call(cfg_quota, gw_q)
        assert r_q2.external_ai_used is False
        assert r_q2.ai_availability_state == "quota_exhausted"
        assert r_q2.readiness_state == NeedDraftReadinessState.AI_UNAVAILABLE

        # 2g. Provider cooldown active
        cd = CooldownManager(failure_threshold=1, default_cooldown_seconds=300)
        cd.record_failure(
            AIProviderId.MOCK, MOCK_TEXT_STRUCTURED_MODEL, is_rate_limit=True
        )
        gw_cd, mock_cd = _build_mock_gateway(cfg_on, cooldown_manager=cd)
        r_cd = _call(cfg_on, gw_cd)
        assert r_cd.external_ai_used is False
        assert len(mock_cd.call_history) == 0

        # 2h. Paid model / no paid fallback blocked
        cfg_paid = _make_settings(
            ai_enabled_providers=[AIProviderId.GROQ.value],
            ai_allowed_models=["paid-prohibited-model"],
            ai_allow_paid_models=False,
        )
        gw_paid = UnifiedAIGateway(
            settings=cfg_paid,
            task_registry=build_default_task_registry(),
            model_registry=build_default_model_registry(),
            provider_registry=ProviderRegistry(),
        )
        r_paid = _call(cfg_paid, gw_paid)
        assert r_paid.external_ai_used is False
        assert r_paid.ai_availability_state == "ai_unavailable"

        # 2i. Staging & production reject mock provider output
        for env_name in ("staging", "production"):
            env_cfg = cfg_on.model_copy(
                update={"environment": env_name, "ai_allow_mock_provider": False}
            )
            gw_env, _ = _build_mock_gateway(
                env_cfg,
                custom_handler=lambda req: ProviderCallResult(
                    structured_output=_grounded_ai_output(),
                    raw_model_id=req.model_id,
                ),
            )
            r_env = _call(env_cfg, gw_env)
            assert r_env.external_ai_used is False
            assert r_env.ai_availability_state == "ai_unavailable"
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 3. Evidence Grounding, Hallucination Guards & Privacy Minimization
# =============================================================================


def test_evidence_grounding_blocks_fabricated_quantities_dates_localities_and_authority_claims() -> (
    None
):
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_branch_officer(db)
        sub_a = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            affected_families_count=40,
        )
        sub_b = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            title="Second report from Gosaba Block",
            description="25 families reported needing food kits.",
            affected_families_count=25,
        )
        cfg = _make_settings()
        baseline_res = [
            ResourceRequirementSchema(name="Food Ration Kits", quantity=25, unit="kits")
        ]

        # 3a. Fabricated quantity (9999), fabricated locality ("Atlantis District"),
        #     fabricated ISO date ("2027-01-15"), and conflicting counts
        gw_halluc, _ = _build_mock_gateway(
            cfg,
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_grounded_ai_output(
                    readiness_state=NeedDraftReadinessState.READY_FOR_HUMAN_REVIEW.value,
                    requested_resources=[
                        {
                            "name": "Fabricated Blankets",
                            "quantity": 9999,
                            "unit": "blankets",
                            "evidence_backed": False,
                        }
                    ],
                    general_locality="Atlantis District",
                    relevant_time_window="Deliver by 2027-01-15",
                ),
                raw_model_id=req.model_id,
            ),
        )
        res = assist_draft_with_gateway(
            db,
            subs=[sub_a, sub_b],
            group=None,
            organization_id=org.id,
            baseline_title=sub_a.title,
            baseline_summary="Baseline summary",
            baseline_category=NeedCategory.FOOD_AND_NUTRITION,
            baseline_urgency=NeedUrgency.HIGH.value,
            baseline_locality="Gosaba Block",
            baseline_city=sub_a.city,
            baseline_resources=baseline_res,
            deterministic_conflicts=[
                "Conflicting affected family counts across reports (25, 40)"
            ],
            deterministic_missing_fields=[],
            deterministic_warnings=[],
            unverified_source_count=0,
            pending_duplicate_count=0,
            user_ai_assist_enabled=True,
            settings=cfg,
            gateway=gw_halluc,
        )
        assert res.external_ai_used is True
        # Fabricated 9999 quantity stripped; baseline preserved
        assert all(r.quantity != 9999 for r in res.recommended_resources)
        # Fabricated locality rejected; source locality preserved
        assert res.locality == "Gosaba Block"
        # Fabricated future date stripped and flagged as ambiguity
        assert res.relevant_time_window is None
        assert any("date" in a.lower() for a in res.ambiguities)
        # Conflicting source evidence overrides AI's premature `ready_for_human_review`
        assert (
            res.readiness_state
            == NeedDraftReadinessState.CONFLICTING_SOURCE_INFORMATION
        )
        assert (
            res.provenance_fields["task_id"]
            == TaskIdentifier.NEED_DRAFT_ASSISTANCE.value
        )
        assert (
            res.provenance_fields["schema_version"]
            == NEED_DRAFT_ASSISTANCE_SCHEMA_VERSION
        )

        # 3b. Prohibited authority claims ("already approved", "guaranteed aid") rejected completely
        gw_auth, _ = _build_mock_gateway(
            cfg,
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_grounded_ai_output(
                    need_description="This need is officially verified and aid confirmed for 40 families."
                ),
                raw_model_id=req.model_id,
            ),
        )
        res_auth = assist_draft_with_gateway(
            db,
            subs=[sub_a],
            group=None,
            organization_id=org.id,
            baseline_title=sub_a.title,
            baseline_summary="Safe deterministic summary.",
            baseline_category=NeedCategory.FOOD_AND_NUTRITION,
            baseline_urgency=NeedUrgency.HIGH.value,
            baseline_locality="Gosaba Block",
            baseline_city=sub_a.city,
            baseline_resources=baseline_res,
            deterministic_conflicts=[],
            deterministic_missing_fields=[],
            deterministic_warnings=[],
            unverified_source_count=0,
            pending_duplicate_count=0,
            user_ai_assist_enabled=True,
            settings=cfg,
            gateway=gw_auth,
        )
        assert res_auth.external_ai_used is False
        assert res_auth.problem_summary == "Safe deterministic summary."
        assert res_auth.readiness_state == NeedDraftReadinessState.AI_UNAVAILABLE

        # 3c. Missing quantities/fields forces `needs_clarification`
        gw_miss, _ = _build_mock_gateway(
            cfg,
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_grounded_ai_output(
                    requested_resources=[
                        {"name": "Drinking water", "quantity": None, "unit": "liters"}
                    ]
                ),
                raw_model_id=req.model_id,
            ),
        )
        res_miss = assist_draft_with_gateway(
            db,
            subs=[sub_a],
            group=None,
            organization_id=org.id,
            baseline_title=sub_a.title,
            baseline_summary="Baseline summary",
            baseline_category=NeedCategory.FOOD_AND_NUTRITION,
            baseline_urgency=NeedUrgency.HIGH.value,
            baseline_locality="Gosaba Block",
            baseline_city=sub_a.city,
            baseline_resources=[],
            deterministic_conflicts=[],
            deterministic_missing_fields=["Explicit resource quantities and units"],
            deterministic_warnings=[],
            unverified_source_count=0,
            pending_duplicate_count=0,
            user_ai_assist_enabled=True,
            settings=cfg,
            gateway=gw_miss,
        )
        assert res_miss.readiness_state == NeedDraftReadinessState.NEEDS_CLARIFICATION
        assert len(res_miss.missing_information) >= 1
    finally:
        db.close()
        engine.dispose()


def test_privacy_minimization_strips_pii_and_blocks_restricted_identity_medical_sources() -> (
    None
):
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_branch_officer(db)
        sub_pii = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            description="40 families need ration kits; call +91 9876543210 or beneficiary@example.org",
            beneficiary_contact_name="Suresh Das",
            beneficiary_contact_phone="+91-9876543210",
            beneficiary_contact_email="suresh.private@example.org",
            address_line="Plot 19B, Private House Lane, Behind Temple",
            beneficiary_family_info="Spouse Meera Das and 2 children",
            review_notes="Internal NGO audit note — never share externally",
        )
        cfg = _make_settings()
        draft_input, blocks = build_privacy_safe_draft_input(
            [sub_pii],
            {"suggested_title": sub_pii.title, "problem_summary": "Summary"},
            deterministic_conflicts=[],
            deterministic_missing_fields=[],
            settings=cfg,
        )
        assert draft_input is not None
        assert blocks == []
        serialized = draft_input.model_dump_json()
        for forbidden in (
            "Suresh Das",
            "9876543210",
            "beneficiary@example.org",
            "suresh.private@example.org",
            "Private House Lane",
            "Spouse Meera Das",
            "Internal NGO audit note",
        ):
            assert forbidden not in serialized

        # Restricted Aadhaar / medical record number blocks external AI before gateway call
        sub_restricted = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            description="Patient Aadhaar 1234-5678-9012 medical record number MRN-4455 needs aid",
        )
        gw, mock = _build_mock_gateway(cfg)
        res_blocked = assist_draft_with_gateway(
            db,
            subs=[sub_restricted],
            group=None,
            organization_id=org.id,
            baseline_title=sub_restricted.title,
            baseline_summary="Safe local synthesis",
            baseline_category=NeedCategory.HEALTHCARE,
            baseline_urgency=NeedUrgency.HIGH.value,
            baseline_locality="Gosaba Block",
            baseline_city=sub_restricted.city,
            baseline_resources=[],
            deterministic_conflicts=[],
            deterministic_missing_fields=[],
            deterministic_warnings=[],
            unverified_source_count=0,
            pending_duplicate_count=0,
            user_ai_assist_enabled=True,
            settings=cfg,
            gateway=gw,
        )
        assert len(mock.call_history) == 0
        assert res_blocked.external_ai_used is False
        assert res_blocked.ai_availability_state == "privacy_blocked"
        assert res_blocked.readiness_state == NeedDraftReadinessState.AI_UNAVAILABLE
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 4. Staleness, Human Edits, Authorization & End-to-End API Draft Lifecycle
# =============================================================================


def test_draft_staleness_human_edit_authorization_and_explicit_submission_lifecycle() -> (
    None
):
    engine, db = _make_sqlite_session()
    try:
        org_a, branch_a, officer_a = _seed_org_branch_officer(db, suffix="a")
        branch_a2 = OrganizationBranch(
            organization_id=org_a.id,
            name="Branch A2",
            branch_code="BR-A2",
            city="Howrah",
            state_province="West Bengal",
            country_code="IN",
            postal_code="711101",
            operational_status="active",
        )
        db.add(branch_a2)
        db.flush()
        identity = IdentityService(db)
        officer_br2, _ = identity.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier=f"draft-br2-{uuid4().hex[:8]}@unitecare.org",
            full_name="Officer Branch 2",
            is_verified=True,
            is_primary=True,
        )
        identity.grant_role(
            user_id=officer_br2.id,
            role_code=RoleCode.NEEDS_OFFICER,
            scope_type=ScopeType.BRANCH,
            scope_id=branch_a2.id,
        )
        _org_b, _branch_b, officer_b = _seed_org_branch_officer(db, suffix="b")

        sub = _make_submission(
            db, org_id=org_a.id, user_id=officer_a.id, branch_id=branch_a.id
        )
        db.add(
            WorkerProfile(
                user_id=officer_a.id,
                member_code="MEM-P5-OFF-A",
                ai_assist_enabled=True,
            )
        )
        db.commit()

        api_cfg = Settings(
            environment="test",
            database_url="sqlite://",
            ai_enabled=False,
            ai_need_draft_assistance_enabled=False,
        )
        test_app = create_app(settings=api_cfg)
        token_a = _issue_bearer_token(db, officer_a, api_cfg)
        token_br2 = _issue_bearer_token(db, officer_br2, api_cfg)
        token_b = _issue_bearer_token(db, officer_b, api_cfg)

        def _override_db():
            yield db

        test_app.dependency_overrides[get_db] = _override_db
        try:
            client = TestClient(test_app)

            # 4a. Unauthenticated rejected (401)
            assert (
                client.post(
                    "/api/v1/needs-officer/drafts/assist",
                    json={"source_submission_ids": [str(sub.id)]},
                ).status_code
                == 401
            )

            # 4b. Cross-NGO rejected (403)
            assert (
                client.post(
                    "/api/v1/needs-officer/drafts/assist",
                    headers={"Authorization": f"Bearer {token_b}"},
                    json={"source_submission_ids": [str(sub.id)]},
                ).status_code
                == 403
            )

            # 4c. Cross-branch rejected (403)
            assert (
                client.post(
                    "/api/v1/needs-officer/drafts/assist",
                    headers={"Authorization": f"Bearer {token_br2}"},
                    json={"source_submission_ids": [str(sub.id)]},
                ).status_code
                == 403
            )

            # 4d. Authorized officer invokes /drafts/assist with AI disabled -> deterministic baseline
            res_assist = client.post(
                "/api/v1/needs-officer/drafts/assist",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"source_submission_ids": [str(sub.id)]},
            )
            assert res_assist.status_code == 200
            assist_data = res_assist.json()
            assert assist_data["external_ai_used"] is False
            assert assist_data["ai_availability_state"] == "ai_disabled"
            assert assist_data["human_review_required"] is True
            assert assist_data[
                "source_context_fingerprint"
            ] == compute_draft_sources_fingerprint([sub])
            assert assist_data["deterministic_baseline"]["suggested_title"] == sub.title

            # AI assistance NEVER automatically creates or submits a CommunityNeed
            assert db.scalar(select(CommunityNeed)) is None

            # 4e. Officer explicitly creates draft -> stays `draft`, never auto-submitted
            res_create = client.post(
                "/api/v1/needs-officer/drafts",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "title": assist_data["suggested_title"],
                    "description": assist_data["problem_summary"],
                    "branch_id": str(branch_a.id),
                    "source_submission_ids": [str(sub.id)],
                    "address_line": "Community Relief Center, Gosaba Block",
                    "locality": assist_data["locality"],
                    "city": assist_data["city"],
                    "state_province": assist_data["state_province"],
                    "country_code": "IN",
                    "urgency": assist_data["urgency"],
                    "category": assist_data["category"],
                    "required_resources": assist_data["recommended_resources"],
                    "contact_name": "Officer A",
                    "contact_phone": "+919876543210",
                    "ai_provenance": assist_data["ai_provenance"],
                },
            )
            assert res_create.status_code == 201
            draft_body = res_create.json()
            draft_id = draft_body["id"]
            assert draft_body["workflow_status"] == NeedWorkflowStatus.DRAFT.value
            assert draft_body["ai_context_stale"] is False

            # 4f. Human edits draft -> recorded as `human_edited` in provenance & readiness
            res_edit = client.patch(
                f"/api/v1/needs-officer/drafts/{draft_id}",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"title": "Officer Refined Dry Food Ration Need"},
            )
            assert res_edit.status_code == 200
            edit_body = res_edit.json()
            assert (
                edit_body["draft_readiness_state"]
                == NeedDraftReadinessState.HUMAN_EDITED.value
            )
            assert edit_body["ai_provenance"]["human_edited"] is True
            assert "title" in edit_body["ai_provenance"]["human_edited_fields"]

            # 4g. Correcting linked source submission immediately marks draft `stale_draft`
            res_corr = client.patch(
                f"/api/v1/needs-officer/submissions/{sub.id}/correct",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "affected_families_count": 75,
                    "correction_reason": "Field re-count confirmed 75 families.",
                },
            )
            assert res_corr.status_code == 200

            res_stale = client.get(
                f"/api/v1/needs-officer/drafts/{draft_id}",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert res_stale.status_code == 200
            stale_body = res_stale.json()
            assert stale_body["ai_context_stale"] is True
            assert (
                stale_body["draft_readiness_state"]
                == NeedDraftReadinessState.STALE_DRAFT.value
            )

            # TTL staleness unit verification (with matching current fingerprint)
            fresh_prov = {
                **assist_data["ai_provenance"],
                "source_context_fingerprint": compute_draft_sources_fingerprint([sub]),
            }
            stale_ttl, ttl_reason = is_draft_ai_context_stale(
                fresh_prov,
                [sub],
                now_utc=datetime.now(UTC) + timedelta(hours=200),
                ttl_hours=168,
            )
            assert stale_ttl is True
            assert ttl_reason == "draft_context_ttl_expired"

            # 4h. Explicit human submission transitions to `pending_approval` & `human_submitted`
            res_submit = client.post(
                f"/api/v1/needs-officer/drafts/{draft_id}/submit",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert res_submit.status_code == 200
            submit_body = res_submit.json()
            assert (
                submit_body["workflow_status"]
                == NeedWorkflowStatus.PENDING_APPROVAL.value
            )
            assert (
                submit_body["draft_readiness_state"]
                == NeedDraftReadinessState.HUMAN_SUBMITTED.value
            )
            assert submit_body["ai_provenance"]["human_submitted"] is True

            # Sanity-check helper exports
            need_row = db.get(CommunityNeed, UUID(draft_id))
            assert need_row is not None
            state_live, _, _ = evaluate_persisted_draft_readiness(need_row, [sub])
            assert state_live == NeedDraftReadinessState.HUMAN_SUBMITTED.value
            assert invalidate_stale_drafts_for_submission(db, sub.id) == 0
        finally:
            test_app.dependency_overrides.pop(get_db, None)
    finally:
        db.close()
        engine.dispose()
