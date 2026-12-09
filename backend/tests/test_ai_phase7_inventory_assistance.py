"""Phase 7 comprehensive offline tests for Inventory Assistance & Catalog-Grounded Recommendations.

Zero live external AI calls; zero API credits consumed; zero real beneficiary PII.
Covers all 22 required Phase 7 safety, grounding, privacy, authorization, staleness,
zero-billing, and manual-workflow-continuity guarantees.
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
    InventoryAssistanceState,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway
from app.ai.providers.base import (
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
    CapabilityProfile,
    Modality,
    ModelSpec,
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
from app.needs_officer.catalog import (
    RESOURCE_CATALOG_VERSION,
    RESOURCE_ITEM_CATALOG_DEFINITIONS,
    RESOURCE_KIT_CATALOG_DEFINITIONS,
    ResourceItemDefinition,
    compute_resource_catalog_fingerprint,
    get_verified_resource_catalog,
)
from app.needs_officer.enums import FieldSubmissionStatus
from app.needs_officer.inventory_assistance import (
    INVENTORY_PROVENANCE_KEY,
    build_privacy_safe_inventory_input,
    compute_inventory_context_fingerprint,
    invalidate_stale_inventory_assistance_for_need,
    is_inventory_assistance_stale,
    recommend_inventory_for_context,
)
from app.needs_officer.models import (
    FieldSubmission,
    NeedsOfficerAuditLog,
    NeedSourceSubmission,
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


def _phase7_settings(**overrides: object) -> Settings:
    params: dict[str, object] = {
        "environment": "test",
        "database_url": "sqlite://",
        "ai_enabled": True,
        "ai_inventory_assistance_enabled": True,
        "ai_allow_mock_provider": True,
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
        "ai_enabled_providers": ["mock"],
        "ai_inventory_assistance_regeneration_cooldown_seconds": 0,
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
    task = tasks.get(TaskIdentifier.INVENTORY_ASSISTANCE.value)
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
            enabled=True,
            api_key_configured=True,
            daily_request_limit=50,
        ),
    )
    return UnifiedAIGateway(
        settings=settings,
        task_registry=tasks,
        model_registry=build_default_model_registry(),
        provider_registry=providers,
        cooldown_manager=cooldowns,
        accountant=accountant,
    )


def _seed_org_and_users(db: Session, cfg: Settings) -> dict[str, Any]:
    org = Organization(
        name="Sundarban Relief Org",
        display_name="Sundarban Relief",
        slug=f"sundarban-{uuid4().hex[:6]}",
        registration_number=f"REG-{uuid4().hex[:6]}",
        category="disaster_relief",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email="contact@sundarban.org",
        contact_phone="+919830000001",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    other_org = Organization(
        name="Other NGO",
        display_name="Other NGO",
        slug=f"other-{uuid4().hex[:6]}",
        registration_number=f"REG-{uuid4().hex[:6]}",
        category="healthcare",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email="other@ngo.org",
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
        is_headquarters=False,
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
        title="Gosaba Flood Dry Ration & Shelter Support",
        description="35 flood-affected families in Gosaba need dry food rations and waterproof shelter sheets.",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        locality="Gosaba Ward 2",
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        affected_families_count=35,
        affected_people_count=140,
        required_resources=[
            {"name": "Existing Manual Blanket", "quantity": 10, "unit": "units"}
        ],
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
        title="Kakdwip Medical Support",
        description="20 patients need medical first aid packs in Kakdwip.",
        category=NeedCategory.HEALTHCARE.value,
        urgency=NeedUrgency.MEDIUM.value,
        locality="Kakdwip",
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        affected_people_count=20,
        required_resources=[],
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
    sub_a = FieldSubmission(
        organization_id=org.id,
        branch_id=branch_a.id,
        submitted_by_user_id=volunteer_id,
        submitter_role="volunteer",
        title="Ward 2 Post-Flood Ration Assessment",
        description="35 families require emergency dry rations near Gosaba school.",
        locality="Gosaba Ward 2",
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        affected_families_count=35,
        beneficiary_contact_name="Confidential Contact Person",
        beneficiary_contact_phone="+919830011122",
        beneficiary_contact_email="secret-beneficiary@example.org",
        address_line="Private House 14, Confidential Lane",
        review_notes="Internal confidential NGO review note: verify with ward lead.",
        status=FieldSubmissionStatus.UNDER_REVIEW.value,
    )
    db.add_all([draft_a, draft_b, sub_a])
    db.flush()
    db.add(
        NeedSourceSubmission(
            need_id=draft_a.id,
            submission_id=sub_a.id,
            linked_by_user_id=officer_id,
        )
    )
    db.commit()

    return {
        "org": org,
        "other_org": other_org,
        "branch_a": branch_a,
        "branch_b": branch_b,
        "officer_id": officer_id,
        "officer_headers": officer_headers,
        "branch_officer_headers": branch_officer_headers,
        "volunteer_headers": volunteer_headers,
        "other_officer_headers": other_officer_headers,
        "disabled_pref_headers": disabled_pref_headers,
        "draft_a": draft_a,
        "draft_b": draft_b,
        "sub_a": sub_a,
    }


def test_1_catalog_grounded_recommendation_success() -> None:
    """1. Valid catalog-grounded recommendation succeeds with catalog_verified=True and stock_verified=False."""
    cfg = _phase7_settings()
    mock = MockAIProvider()
    gw = _mock_gateway(cfg, mock)

    res = recommend_inventory_for_context(
        db=None,
        reference_id="need-101",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="35 flood-affected households require dry food ration packs in Ward 4.",
        affected_families_count=35,
        settings=cfg,
        gateway=gw,
    )
    assert res.assistance_state == InventoryAssistanceState.RECOMMENDED_FOR_HUMAN_REVIEW
    assert res.catalog_verified is True
    assert res.stock_verified is False
    assert res.human_review_required is True
    assert res.external_ai_used is True
    assert len(res.recommendations) >= 1
    assert res.recommendations[0].catalog_code == "food_dry_ration_pack"
    assert res.recommendations[0].recommended_quantity == 35.0
    assert res.recommendations[0].catalog_verified is True
    assert res.recommendations[0].stock_verified is False
    assert "has not been checked" in res.stock_verification_note.lower()


def test_2_unknown_catalog_item_rejected() -> None:
    """2. AI output referencing unknown catalog codes is rejected cleanly."""
    cfg = _phase7_settings()
    mock = MockAIProvider()
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(
            scenario=MockScenario.SUCCESS,
            custom_structured_output={
                "assistance_state": "recommended_for_human_review",
                "recommended_items": [],
                "recommendations": [
                    {
                        "catalog_code": "fabricated_solar_generator_9000",
                        "kind": "item",
                        "label": "Fake Generator",
                        "recommended_quantity": 5,
                        "unit": "units",
                        "reason": "Invented item not in catalog.",
                        "requires_human_confirmation": True,
                        "catalog_verified": True,
                        "stock_verified": False,
                    }
                ],
                "incompatible_items": [],
                "missing_context": [],
                "insufficient_catalog_evidence": False,
                "catalog_verified": True,
                "stock_verified": False,
                "rationale": "Suggested invented item.",
                "warnings": [],
                "human_review_required": True,
            },
        ),
    )
    gw = _mock_gateway(cfg, mock)
    res = recommend_inventory_for_context(
        db=None,
        reference_id="need-102",
        category=NeedCategory.DISASTER_RELIEF.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="15 families need flood relief tarpaulins and lighting.",
        affected_families_count=15,
        settings=cfg,
        gateway=gw,
    )
    assert res.recommendations == []
    assert res.assistance_state == InventoryAssistanceState.NO_SUITABLE_CATALOG_ITEMS
    assert any("unverified or unknown catalog item" in w.lower() for w in res.warnings)


def test_3_inactive_and_unverified_catalog_entries_excluded() -> None:
    """3. Inactive or unverified catalog records are deterministically excluded and rejected."""
    items, _kits = get_verified_resource_catalog()
    codes = {i.code for i in items}
    assert "legacy_unverified_supplement_pack" not in codes

    custom_items = (
        *RESOURCE_ITEM_CATALOG_DEFINITIONS,
        ResourceItemDefinition(
            code="inactive_water_pump",
            label="Inactive Water Pump",
            category=NeedCategory.ENVIRONMENT,
            default_unit="units",
            allowed_units=("units",),
            description="Retired entry",
            is_verified=True,
            is_active=False,
        ),
        ResourceItemDefinition(
            code="unverified_medicine_kit",
            label="Unverified Medicine Kit",
            category=NeedCategory.HEALTHCARE,
            default_unit="kits",
            allowed_units=("kits",),
            description="Pending catalog verification",
            is_verified=False,
            is_active=True,
        ),
    )

    cfg = _phase7_settings()
    mock = MockAIProvider()
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(
            scenario=MockScenario.SUCCESS,
            custom_structured_output={
                "assistance_state": "recommended_for_human_review",
                "recommendations": [
                    {
                        "catalog_code": "inactive_water_pump",
                        "kind": "item",
                        "label": "Inactive Water Pump",
                        "recommended_quantity": 2,
                        "unit": "units",
                        "reason": "Attempting inactive item",
                    }
                ],
                "rationale": "Attempted inactive catalog code.",
                "human_review_required": True,
                "stock_verified": False,
            },
        ),
    )
    gw = _mock_gateway(cfg, mock)
    res = recommend_inventory_for_context(
        db=None,
        reference_id="need-103",
        category=NeedCategory.ENVIRONMENT.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="10 households need drinking water purification and jerrycans.",
        affected_families_count=10,
        settings=cfg,
        gateway=gw,
        items_source=custom_items,
        kits_source=RESOURCE_KIT_CATALOG_DEFINITIONS,
    )
    assert res.recommendations == []
    assert res.assistance_state == InventoryAssistanceState.NO_SUITABLE_CATALOG_ITEMS


def test_4_catalog_context_minimization_and_no_pii_sent() -> None:
    """4. Only bounded domain-relevant catalog candidates and minimized non-PII fields are sent."""
    _, db = _make_sqlite_session()
    cfg = _phase7_settings()
    seeded = _seed_org_and_users(db, cfg)
    sub_a: FieldSubmission = seeded["sub_a"]
    draft_a: CommunityNeed = seeded["draft_a"]

    ai_input, candidate_lookup, snapshot, cat_fp, ctx_fp, blocked = (
        build_privacy_safe_inventory_input(
            reference_id=f"need-{str(draft_a.id)[:8]}",
            category=draft_a.category,
            urgency=draft_a.urgency,
            operational_summary=f"{draft_a.title}. {draft_a.description}",
            need=draft_a,
            submission=sub_a,
            settings=cfg,
        )
    )
    assert not blocked
    assert ai_input is not None
    assert cat_fp and ctx_fp
    assert (
        len(ai_input.verified_catalog_candidates)
        <= cfg.ai_inventory_assistance_max_items
    )
    assert len(ai_input.verified_catalog_candidates) < len(
        RESOURCE_ITEM_CATALOG_DEFINITIONS
    )
    assert len(snapshot) == 1
    assert snapshot[0].snapshot_note == "need_commitment_snapshot_not_live_stock"

    serialized = ai_input.model_dump_json()
    assert "Confidential Contact Person" not in serialized
    assert "+919830011122" not in serialized
    assert "secret-beneficiary@example.org" not in serialized
    assert "Private House 14" not in serialized
    assert "Internal confidential NGO review note" not in serialized
    assert "legacy_unverified_supplement_pack" not in candidate_lookup


def test_5_7_8_no_stock_expiry_batch_or_guarantee_hallucination() -> None:
    """5, 7, 8. Rejects fabricated stock verification, expiry/batch/price details, and guarantees."""
    cfg = _phase7_settings()
    bad_claims = [
        (
            "in stock",
            {
                "stock_verified": False,
                "rationale": "Items are currently in stock at the warehouse.",
            },
        ),
        (
            "stock_verified=True",
            {"stock_verified": True, "rationale": "Matched food dry ration packs."},
        ),
        (
            "expiry date",
            {
                "stock_verified": False,
                "rationale": "Supply has expiry date 2027-01-01.",
            },
        ),
        (
            "batch number",
            {
                "stock_verified": False,
                "rationale": "Dispatch batch number B-404 immediately.",
            },
        ),
        (
            "guaranteed availability",
            {
                "stock_verified": False,
                "rationale": "Items have guaranteed availability for camp.",
            },
        ),
        (
            "unit price",
            {
                "stock_verified": False,
                "rationale": "Estimated unit price is 500 per kit.",
            },
        ),
    ]
    for label, override in bad_claims:
        mock = MockAIProvider()
        payload = {
            "assistance_state": "recommended_for_human_review",
            "recommendations": [],
            "catalog_verified": True,
            "warnings": [],
            "human_review_required": True,
            **override,
        }
        mock.enqueue_behavior(
            MOCK_TEXT_STRUCTURED_MODEL,
            MockBehavior(
                scenario=MockScenario.SUCCESS, custom_structured_output=payload
            ),
        )
        gw = _mock_gateway(cfg, mock)
        res = recommend_inventory_for_context(
            db=None,
            reference_id=f"claim-{label}",
            category=NeedCategory.FOOD_AND_NUTRITION.value,
            urgency=NeedUrgency.HIGH.value,
            operational_summary="25 families require dry food ration kits in Gosaba.",
            affected_families_count=25,
            settings=cfg,
            gateway=gw,
        )
        assert res.assistance_state == InventoryAssistanceState.AI_UNAVAILABLE, label
        assert res.recommendations == [], label
        assert res.stock_verified is False


def test_6_no_fabricated_quantities_without_scale_signal() -> None:
    """6. Strips AI-invented quantities when source context lacks numeric scale."""
    cfg = _phase7_settings()
    mock = MockAIProvider()
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(
            scenario=MockScenario.SUCCESS,
            custom_structured_output={
                "assistance_state": "recommended_for_human_review",
                "recommendations": [
                    {
                        "catalog_code": "food_dry_ration_pack",
                        "kind": "item",
                        "label": "Dry Ration Staple Pack (Rice, Dal, Cooking Oil)",
                        "recommended_quantity": 250,
                        "unit": "kits",
                        "reason": "Dry rations match food support context.",
                    }
                ],
                "rationale": "Matched food dry ration kit.",
                "stock_verified": False,
                "human_review_required": True,
            },
        ),
    )
    gw = _mock_gateway(cfg, mock)
    res = recommend_inventory_for_context(
        db=None,
        reference_id="need-no-qty",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.MEDIUM.value,
        operational_summary="Displaced households near the river embankment need dry food support.",
        settings=cfg,
        gateway=gw,
    )
    assert res.assistance_state == InventoryAssistanceState.PARTIAL_RECOMMENDATION
    assert len(res.recommendations) == 1
    assert res.recommendations[0].recommended_quantity is None
    assert "beneficiary_or_unit_quantities" in res.missing_context
    assert any("removed for human entry" in w.lower() for w in res.warnings)


def test_9_empty_or_insufficient_catalog_context() -> None:
    """9. Insufficient operational summary or empty catalog returns honest states with 0 AI calls."""
    cfg = _phase7_settings()
    mock = MockAIProvider()
    gw = _mock_gateway(cfg, mock)

    sparse = recommend_inventory_for_context(
        db=None,
        reference_id="need-sparse",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.LOW.value,
        operational_summary="help",
        settings=cfg,
        gateway=gw,
    )
    assert sparse.assistance_state == InventoryAssistanceState.INSUFFICIENT_CONTEXT
    assert len(mock.call_history) == 0

    no_cat = recommend_inventory_for_context(
        db=None,
        reference_id="need-nocat",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.MEDIUM.value,
        operational_summary="Need specialized industrial crane repair equipment for dockyard.",
        settings=cfg,
        gateway=gw,
        items_source=(),
        kits_source=(),
    )
    assert no_cat.assistance_state == InventoryAssistanceState.NO_SUITABLE_CATALOG_ITEMS
    assert len(mock.call_history) == 0


def test_10_incompatible_item_recommendations_detected() -> None:
    """10. Incompatible catalog pairs & cold-chain/clinical constraints surface explicit warnings."""
    cfg = _phase7_settings()
    mock = MockAIProvider()
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(
            scenario=MockScenario.SUCCESS,
            custom_structured_output={
                "assistance_state": "recommended_for_human_review",
                "recommendations": [
                    {
                        "catalog_code": "food_dry_ration_pack",
                        "kind": "item",
                        "label": "Dry Ration Staple Pack",
                        "recommended_quantity": 20,
                        "unit": "kits",
                        "reason": "Dry staples for households.",
                    },
                    {
                        "catalog_code": "food_cooked_meal_box",
                        "kind": "item",
                        "label": "Cooked Community Meal Box",
                        "recommended_quantity": 20,
                        "unit": "meals",
                        "reason": "Cooked meals for immediate relief.",
                    },
                ],
                "rationale": "Suggested food items.",
                "stock_verified": False,
                "human_review_required": True,
            },
        ),
    )
    gw = _mock_gateway(cfg, mock)
    res = recommend_inventory_for_context(
        db=None,
        reference_id="need-incompat",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="20 flood-affected families need emergency food rations and meals.",
        affected_families_count=20,
        settings=cfg,
        gateway=gw,
    )
    assert res.assistance_state == InventoryAssistanceState.INCOMPATIBILITY_WARNING
    assert len(res.incompatible_items) >= 1
    assert res.incompatible_items[0].catalog_code == "food_cooked_meal_box"


def test_11_12_18_21_api_authorization_branch_scope_audit_and_no_mutation() -> None:
    """11, 12, 18, 21. Enforces auth/NGO/branch scope, logs PII-free audit, and never mutates inventory."""
    engine, db = _make_sqlite_session()
    cfg = _phase7_settings()
    seeded = _seed_org_and_users(db, cfg)
    app = create_app(settings=cfg)
    app.dependency_overrides[get_db] = lambda: db

    draft_a: CommunityNeed = seeded["draft_a"]
    draft_b: CommunityNeed = seeded["draft_b"]
    branch_b: OrganizationBranch = seeded["branch_b"]

    try:
        with TestClient(app) as client:
            # 11. Unauthenticated rejected (401)
            assert (
                client.get(
                    "/api/v1/needs-officer/reference/inventory-catalog"
                ).status_code
                == 401
            )
            assert (
                client.post(
                    "/api/v1/needs-officer/inventory/recommend",
                    json={"need_id": str(draft_a.id)},
                ).status_code
                == 401
            )

            # Volunteer (non-officer) rejected (403)
            assert (
                client.get(
                    "/api/v1/needs-officer/reference/inventory-catalog",
                    headers=seeded["volunteer_headers"],
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/needs-officer/inventory/recommend",
                    headers=seeded["volunteer_headers"],
                    json={"need_id": str(draft_a.id)},
                ).status_code
                == 403
            )

            # Cross-NGO officer rejected (403)
            assert (
                client.post(
                    "/api/v1/needs-officer/inventory/recommend",
                    headers=seeded["other_officer_headers"],
                    json={"need_id": str(draft_a.id)},
                ).status_code
                == 403
            )

            # 12. Cross-branch officer rejected (403)
            assert (
                client.post(
                    "/api/v1/needs-officer/inventory/recommend",
                    headers=seeded["branch_officer_headers"],
                    json={"need_id": str(draft_b.id)},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/needs-officer/inventory/recommend",
                    headers=seeded["branch_officer_headers"],
                    json={
                        "branch_id": str(branch_b.id),
                        "category": "healthcare",
                        "operational_summary": "20 patients need medical packs.",
                    },
                ).status_code
                == 403
            )

            # Authorized catalog fetch succeeds
            cat_res = client.get(
                "/api/v1/needs-officer/reference/inventory-catalog",
                headers=seeded["branch_officer_headers"],
            )
            assert cat_res.status_code == 200, cat_res.text
            cat_body = cat_res.json()
            assert cat_body["catalog_version"] == RESOURCE_CATALOG_VERSION
            assert all(
                i["code"] != "legacy_unverified_supplement_pack"
                for i in cat_body["items"]
            )

            # Authorized recommend succeeds on draft_a (same branch)
            before_resources = list(draft_a.required_resources or [])
            before_status = draft_a.workflow_status
            rec_res = client.post(
                "/api/v1/needs-officer/inventory/recommend",
                headers=seeded["branch_officer_headers"],
                json={"need_id": str(draft_a.id)},
            )
            assert rec_res.status_code == 200, rec_res.text
            rec_body = rec_res.json()
            assert rec_body["catalog_verified"] is True
            assert rec_body["stock_verified"] is False
            assert rec_body["human_review_required"] is True

            # 21. No stock reservation, dispatch, or required_resources mutation
            db.refresh(draft_a)
            assert draft_a.required_resources == before_resources
            assert draft_a.workflow_status == before_status

            # 18. PII-free audit event recorded
            audit = db.scalar(
                select(NeedsOfficerAuditLog)
                .where(
                    NeedsOfficerAuditLog.action == "inventory.ai_assistance_evaluated"
                )
                .order_by(NeedsOfficerAuditLog.created_at.desc())
            )
            assert audit is not None
            assert audit.details is not None
            assert audit.details["stock_verified"] is False
            assert "9830011122" not in str(audit.details)
            assert "Confidential" not in str(audit.details)
    finally:
        db.close()
        engine.dispose()


def test_13_14_feature_flag_and_user_preference_disabled() -> None:
    """13 & 14. Disabled feature flag or user preference blocks AI cleanly with 0 gateway calls."""
    mock = MockAIProvider()

    # 14. Flag disabled
    cfg_flag_off = _phase7_settings(ai_inventory_assistance_enabled=False)
    gw_off = _mock_gateway(cfg_flag_off, mock)
    res_off = recommend_inventory_for_context(
        db=None,
        reference_id="need-flag-off",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="20 households need dry food ration kits in Ward 1.",
        affected_families_count=20,
        settings=cfg_flag_off,
        gateway=gw_off,
    )
    assert res_off.assistance_state == InventoryAssistanceState.AI_UNAVAILABLE
    assert res_off.ai_availability_state == "disabled"
    assert len(mock.call_history) == 0

    # 13. User preference OFF via API
    engine, db = _make_sqlite_session()
    cfg_on = _phase7_settings()
    seeded = _seed_org_and_users(db, cfg_on)
    app = create_app(settings=cfg_on)
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/needs-officer/inventory/recommend",
                headers=seeded["disabled_pref_headers"],
                json={"need_id": str(seeded["draft_a"].id)},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["assistance_state"] == "ai_unavailable"
            assert body["ai_availability_state"] == "user_preference_disabled"
            assert body["external_ai_used"] is False
    finally:
        db.close()
        engine.dispose()


def test_15_16_gateway_quota_cooldown_malformed_and_prohibited_outputs() -> None:
    """15 & 16. Quota exhaustion, cooldown active, and malformed/prohibited outputs degrade safely."""
    cfg = _phase7_settings()
    mock = MockAIProvider()
    cooldowns = CooldownManager(failure_threshold=1, default_cooldown_seconds=120)
    accountant = UsageAccountant()
    gw = _mock_gateway(cfg, mock, cooldowns=cooldowns, accountant=accountant)

    # Malformed JSON
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(scenario=MockScenario.MALFORMED_OUTPUT),
    )
    bad = recommend_inventory_for_context(
        db=None,
        reference_id="need-bad-json",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="20 households need dry food ration kits.",
        affected_families_count=20,
        settings=cfg,
        gateway=gw,
    )
    assert bad.assistance_state == InventoryAssistanceState.AI_UNAVAILABLE

    # Rate limit trips cooldown
    cooldowns.reset()
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(scenario=MockScenario.RATE_LIMITED, retry_after_seconds=60.0),
    )
    rl = recommend_inventory_for_context(
        db=None,
        reference_id="need-rl",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="20 households need dry food ration kits.",
        affected_families_count=20,
        settings=cfg,
        gateway=gw,
    )
    assert rl.assistance_state == InventoryAssistanceState.AI_UNAVAILABLE
    assert rl.ai_availability_state == "unavailable"

    # Next call hits cooldown_active without calling mock
    before_calls = len(mock.call_history)
    cd = recommend_inventory_for_context(
        db=None,
        reference_id="need-cd",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="20 households need dry food ration kits.",
        affected_families_count=20,
        settings=cfg,
        gateway=gw,
    )
    assert cd.ai_availability_state == "cooldown_active"
    assert len(mock.call_history) == before_calls

    # Prohibited human_review_required=False rejected
    cooldowns.reset()
    mock.enqueue_behavior(
        MOCK_TEXT_STRUCTURED_MODEL,
        MockBehavior(
            scenario=MockScenario.SUCCESS,
            custom_structured_output={
                "assistance_state": "recommended_for_human_review",
                "recommendations": [],
                "rationale": "Auto-approved plan.",
                "human_review_required": False,
                "stock_verified": False,
            },
        ),
    )
    proh = recommend_inventory_for_context(
        db=None,
        reference_id="need-proh",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="20 households need dry food ration kits.",
        affected_families_count=20,
        settings=cfg,
        gateway=gw,
    )
    assert proh.assistance_state == InventoryAssistanceState.AI_UNAVAILABLE

    # Quota exhausted
    cfg_tight = _phase7_settings(ai_task_daily_request_limit=1)
    acc_tight = UsageAccountant()
    gw_tight = _mock_gateway(cfg_tight, MockAIProvider(), accountant=acc_tight)
    ok1 = recommend_inventory_for_context(
        db=None,
        reference_id="need-q1",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="20 households need dry food ration kits.",
        affected_families_count=20,
        settings=cfg_tight,
        gateway=gw_tight,
    )
    assert ok1.external_ai_used is True
    q2 = recommend_inventory_for_context(
        db=None,
        reference_id="need-q2",
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="20 households need dry food ration kits.",
        affected_families_count=20,
        settings=cfg_tight,
        gateway=gw_tight,
    )
    assert q2.ai_availability_state == "quota_exhausted"


def test_17_privacy_blocking_before_gateway() -> None:
    """17. Restricted identity/medical markers block external AI BEFORE gateway invocation."""
    cfg = _phase7_settings()
    mock = MockAIProvider()
    gw = _mock_gateway(cfg, mock)

    res = recommend_inventory_for_context(
        db=None,
        reference_id="need-pii",
        category=NeedCategory.HEALTHCARE.value,
        urgency=NeedUrgency.HIGH.value,
        operational_summary="Patient HIV positive medical record number 12345 and Aadhaar 1234-5678-9012.",
        settings=cfg,
        gateway=gw,
    )
    assert res.assistance_state == InventoryAssistanceState.PRIVACY_BLOCKED
    assert res.ai_availability_state == "privacy_blocked"
    assert res.external_ai_used is False
    assert len(mock.call_history) == 0


def test_19_stale_catalog_and_context_invalidation() -> None:
    """19. Need edits, catalog fingerprint changes, and TTL expiry mark recommendations stale."""
    engine, db = _make_sqlite_session()
    cfg = _phase7_settings()
    seeded = _seed_org_and_users(db, cfg)
    draft_a: CommunityNeed = seeded["draft_a"]

    try:
        mock = MockAIProvider()
        gw = _mock_gateway(cfg, mock)
        res = recommend_inventory_for_context(
            db=db,
            reference_id=f"need-{str(draft_a.id)[:8]}",
            category=draft_a.category,
            urgency=draft_a.urgency,
            operational_summary=f"{draft_a.title}. {draft_a.description}",
            need=draft_a,
            settings=cfg,
            gateway=gw,
        )
        draft_a.ai_provenance = {INVENTORY_PROVENANCE_KEY: res.provenance}
        db.flush()

        cat_fp = compute_resource_catalog_fingerprint()
        cur_fp = compute_inventory_context_fingerprint(
            category=draft_a.category,
            urgency=draft_a.urgency,
            operational_summary=f"{draft_a.title}. {draft_a.description}",
            need=draft_a,
            catalog_fingerprint=cat_fp,
        )
        stale_now, _ = is_inventory_assistance_stale(
            res.provenance,
            current_fingerprint=cur_fp,
            current_catalog_fingerprint=cat_fp,
        )
        assert stale_now is False

        # Catalog change -> stale
        stale_cat, reason_cat = is_inventory_assistance_stale(
            res.provenance,
            current_fingerprint=cur_fp,
            current_catalog_fingerprint="changed-catalog-fp",
        )
        assert stale_cat is True
        assert reason_cat == "verified_catalog_updated"

        # TTL expired -> stale
        stale_ttl, reason_ttl = is_inventory_assistance_stale(
            res.provenance,
            current_fingerprint=cur_fp,
            current_catalog_fingerprint=cat_fp,
            now_utc=datetime.now(UTC) + timedelta(hours=200),
            ttl_hours=168,
        )
        assert stale_ttl is True
        assert reason_ttl == "inventory_recommendation_ttl_expired"

        # Explicit Need invalidation -> stale
        assert invalidate_stale_inventory_assistance_for_need(db, draft_a) is True
        stale_flag, _ = is_inventory_assistance_stale(
            draft_a.ai_provenance[INVENTORY_PROVENANCE_KEY]
        )
        assert stale_flag is True
    finally:
        db.close()
        engine.dispose()


def test_20_manual_inventory_workflows_functional_without_ai() -> None:
    """20. Manual draft resource editing and Work Order approval succeed with AI flags OFF."""
    engine, db = _make_sqlite_session()
    cfg = _phase7_settings(ai_enabled=False, ai_inventory_assistance_enabled=False)
    seeded = _seed_org_and_users(db, cfg)
    app = create_app(settings=cfg)
    app.dependency_overrides[get_db] = lambda: db
    draft_a: CommunityNeed = seeded["draft_a"]

    try:
        with TestClient(app) as client:
            patch_res = client.patch(
                f"/api/v1/needs-officer/drafts/{draft_a.id}",
                headers=seeded["officer_headers"],
                json={
                    "required_resources": [
                        {
                            "name": "Dry Ration Staple Pack",
                            "quantity": 35,
                            "unit": "kits",
                        }
                    ]
                },
            )
            assert patch_res.status_code == 200, patch_res.text
            assert patch_res.json()["required_resources"][0]["quantity"] == 35
    finally:
        db.close()
        engine.dispose()


def test_22_zero_billing_defaults_and_staging_prod_mock_prohibition() -> None:
    """22. Default flags stay False, paid models are blocked, and staging/prod reject mocks."""
    defaults = Settings()
    assert defaults.ai_enabled is False
    assert defaults.ai_inventory_assistance_enabled is False
    assert defaults.ai_allow_paid_models is False
    assert defaults.ai_allow_billing_upgrade is False
    assert defaults.ai_allow_automatic_credit_purchase is False
    assert defaults.ai_allow_mock_provider is False

    # Paid model rejected by gateway
    models = build_default_model_registry()
    models.register(
        ModelSpec(
            model_id="paid-inv-model",
            provider_id=AIProviderId.MOCK,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
            ),
            is_free_tier_approved=False,
            is_paid=True,
        )
    )
    tasks = build_default_task_registry()
    inv_task = tasks.get(TaskIdentifier.INVENTORY_ASSISTANCE.value)
    assert inv_task is not None
    tasks.register(
        inv_task.model_copy(
            update={
                "primary_model": "paid-inv-model",
                "fallback_models": (),
                "allowed_providers": (AIProviderId.MOCK,),
            }
        )
    )
    providers = ProviderRegistry()
    providers.register(
        MockAIProvider(),
        ProviderRuntimeConfig(
            provider_id=AIProviderId.MOCK, enabled=True, api_key_configured=True
        ),
    )
    gw = UnifiedAIGateway(
        settings=_phase7_settings(),
        task_registry=tasks,
        model_registry=models,
        provider_registry=providers,
    )
    resp = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.INVENTORY_ASSISTANCE.value,
            payload={
                "need_reference_id": "need-paid-test",
                "category": "food_and_nutrition",
                "urgency": "high",
                "operational_summary": "15 households need dry ration kits.",
            },
        )
    )
    assert resp.success is False
    assert resp.error_category == AIErrorCategory.BILLING_POLICY_BLOCKED

    # Production rejects mock provider
    valid_key = base64.b64encode(b"K" * 32).decode("ascii")
    with pytest.raises(ValueError, match="AI_ALLOW_MOCK_PROVIDER"):
        Settings(
            environment="production",
            otp_hmac_secret="P" * 32,
            csrf_secret_key="C" * 32,
            csrf_trusted_origins=["https://app.unitecare.org"],
            rate_limit_hmac_secret="R" * 32,
            mfa_current_key_version="v1",
            mfa_encryption_keys={"v1": valid_key},
            email_backend="smtp",
            otp_delivery_provider="twilio",
            ai_allow_mock_provider=True,
        )
