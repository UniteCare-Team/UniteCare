"""Phase 4 comprehensive offline tests for Need Clustering & AI Group Context Verification.

Covers:
- Default production-safe flags (`UNITECARE_AI_ENABLED=false`,
  `UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED=false`, zero-billing defaults)
- Deterministic candidate cluster generation without AI bypass
- All hard deterministic exclusions (cannot be overridden by AI)
- Task-specific gateway invocation (`TaskIdentifier.NEED_CLUSTERING_VERIFICATION`)
- Structured output validation & all 5 AI verification statuses
- Group-level consistency vs pairwise compatibility adversarial cases
- Quantity/unit mismatch, location/time conflict, missing evidence, blind score parroting
- Privacy minimization, PII redaction, and privacy-restricted blocking
- Provider unavailability, quota exhaustion, cooldown, timeout, malformed output, no paid fallback
- Staging/production mock provider rejection
- Staleness invalidation on member mutation, membership change, and TTL expiry
- API authentication, cross-NGO/branch authorization, user AI preference enforcement,
  explicit human confirm/reject review, and audit logging
- Migration 0022 upgrade / downgrade / re-upgrade and single Alembic head
"""

from __future__ import annotations

import importlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.accounting import CooldownManager, UsageAccountant
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ClusterEligibilityState,
    ContextVerificationStatus,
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
from app.needs_officer.clustering_verification import (
    CLUSTERING_VERIFICATION_SCHEMA_VERSION,
    build_privacy_safe_cluster_input,
    compute_cluster_context_fingerprint,
    evaluate_cluster_deterministic_exclusions,
    evaluate_cluster_eligibility,
    invalidate_cluster_verification,
    invalidate_stale_clusters_for_submission,
    is_cluster_verification_stale,
    verify_candidate_cluster,
)
from app.needs_officer.enums import (
    AssessmentGroupStatus,
    AuditEntityType,
    FieldSubmissionStatus,
    GroupOrigin,
    GroupSubmissionRelation,
    SimilarityDecisionState,
)
from app.needs_officer.matching_worker import process_submission_matching
from app.needs_officer.models import (
    AssessmentGroup,
    AssessmentGroupSubmission,
    FieldSubmission,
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
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, future=True
    )
    return engine, session_factory()


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "environment": "development",
        "ai_enabled": True,
        "ai_cluster_verification_enabled": True,
        "ai_allow_mock_provider": True,
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
        "ai_enabled_providers": [AIProviderId.MOCK.value],
        "ai_allowed_models": [MOCK_TEXT_STRUCTURED_MODEL],
        "ai_provider_daily_request_limit": 50,
        "ai_task_daily_request_limit": 50,
        "ai_cluster_verification_ttl_hours": 168,
        "ai_cluster_verification_max_clusters_per_job": 3,
        "ai_cluster_max_members": 25,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _build_mock_gateway(
    settings: Settings,
    *,
    default_status: ContextVerificationStatus = ContextVerificationStatus.SUPPORTED,
    custom_handler: Any = None,
    usage_accountant: UsageAccountant | None = None,
    cooldown_manager: CooldownManager | None = None,
) -> tuple[UnifiedAIGateway, MockAIProvider]:
    mock = MockAIProvider(
        default_verification_status=default_status,
        custom_handler=custom_handler,
    )
    provider_registry = ProviderRegistry()
    provider_registry.register(
        mock,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.MOCK,
            enabled=True,
            api_key_configured=True,
            daily_request_limit=settings.ai_provider_daily_request_limit,
            notes="Offline test mock provider",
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


def _seed_org_user_branch(
    db: Session,
    *,
    slug_suffix: str = "a",
    role: RoleCode = RoleCode.NEEDS_OFFICER,
    with_branch: bool = True,
    branch_scoped: bool = False,
) -> tuple[Organization, OrganizationBranch | None, UserAccount]:
    org = Organization(
        name=f"Relief NGO {slug_suffix.upper()}",
        display_name=f"Relief NGO {slug_suffix.upper()}",
        slug=f"relief-ngo-{slug_suffix}-{uuid4().hex[:6]}",
        registration_number=f"REG-{slug_suffix.upper()}-{uuid4().hex[:6]}",
        verification_status="verified",
        status="active",
    )
    db.add(org)
    db.flush()

    branch: OrganizationBranch | None = None
    if with_branch:
        branch = OrganizationBranch(
            organization_id=org.id,
            name=f"Branch {slug_suffix.upper()}",
            branch_code=f"BR-{slug_suffix.upper()}-{uuid4().hex[:4]}",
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
        raw_identifier=f"officer-{slug_suffix}-{uuid4().hex[:8]}@unitecare.org",
        full_name=f"Officer {slug_suffix.upper()}",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=user.id,
        role_code=role,
        scope_type=(
            ScopeType.BRANCH if (branch_scoped and branch) else ScopeType.ORGANIZATION
        ),
        scope_id=branch.id if (branch_scoped and branch) else org.id,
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
    title: str = "Dry food ration kits needed near Ward 12 School",
    description: str = "40 flood-affected families urgently need 40 ration kits with rice and lentils.",
    category: str = NeedCategory.FOOD_AND_NUTRITION.value,
    urgency: str = NeedUrgency.HIGH.value,
    locality: str = "Gosaba Block",
    pin_code: str = "743370",
    landmark: str = "Ward 12 Primary School",
    city: str = "South 24 Parganas",
    state_province: str = "West Bengal",
    status: str = FieldSubmissionStatus.SUBMITTED.value,
    affected_families_count: int | None = 40,
    affected_people_count: int | None = 160,
    submitted_at: datetime | None = None,
    duplicate_of_submission_id: UUID | None = None,
    duplicate_review_state: str = "cleared",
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
        landmark=landmark,
        city=city,
        state_province=state_province,
        status=status,
        affected_families_count=affected_families_count,
        affected_people_count=affected_people_count,
        submitted_at=submitted_at or datetime.now(UTC),
        duplicate_of_submission_id=duplicate_of_submission_id,
        duplicate_review_state=duplicate_review_state,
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


def _make_cluster(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    members: list[FieldSubmission],
    branch_id: UUID | None = None,
    title: str = "Suggested: Food & Nutrition — Gosaba Block",
    similarity_score: float = 0.86,
    explanations: list[str] | None = None,
    relations: list[str] | None = None,
) -> AssessmentGroup:
    grp = AssessmentGroup(
        organization_id=org_id,
        branch_id=branch_id,
        title=title,
        locality=members[0].locality if members else "Gosaba Block",
        primary_pin_code=members[0].pin_code if members else "743370",
        status=AssessmentGroupStatus.SUGGESTED.value,
        group_origin=GroupOrigin.SYSTEM_SUGGESTED.value,
        is_finalized=False,
        cluster_version=1,
        cluster_eligibility_state=ClusterEligibilityState.CANDIDATE_CLUSTER.value,
        similarity_summary={
            "max_similarity_score": similarity_score,
            "confidence_band": "high_similarity",
            "explanations": explanations
            or ["Same PIN code 743370", "Shared food ration need terms"],
            "conflicts": [],
        },
        created_by_user_id=user_id,
    )
    db.add(grp)
    db.flush()

    for idx, sub in enumerate(members):
        rel = (
            relations[idx]
            if relations and idx < len(relations)
            else (
                GroupSubmissionRelation.PRIMARY.value
                if idx == 0
                else GroupSubmissionRelation.SUPPORTING.value
            )
        )
        db.add(
            AssessmentGroupSubmission(
                group_id=grp.id,
                submission_id=sub.id,
                relation_type=rel,
                added_by_user_id=user_id,
            )
        )
    db.flush()
    db.refresh(grp)
    return grp


def _supported_cluster_output(
    *,
    cluster_ref: str = "grp-test",
    explanation: str = (
        "Both field reports request emergency dry food ration kits for flood-affected "
        "families in Gosaba Block (PIN 743370) within the same 24-hour window."
    ),
    supporting_factors: list[str] | None = None,
    conflicting_signals: list[str] | None = None,
    limitations: list[str] | None = None,
    missing_context: list[str] | None = None,
    group_cohesion_assessment: str = "cohesive",
    resource_compatibility: str = "compatible",
    location_time_compatibility: str = "compatible",
    recommended_action: str = "keep_group",
    evidence_strength: str = "strong",
    verification_status: str = ContextVerificationStatus.SUPPORTED.value,
    human_review_required: bool = True,
) -> dict[str, Any]:
    return {
        "verification_status": verification_status,
        "cluster_reference": cluster_ref,
        "explanation": explanation,
        "supporting_factors": (
            supporting_factors
            if supporting_factors is not None
            else [
                "Consistent food ration resource objective across all cluster members",
                "Matching locality Gosaba Block and PIN 743370 within 24 hours",
            ]
        ),
        "conflicting_signals": conflicting_signals or [],
        "limitations": limitations
        or ["Officer must confirm whether household counts overlap before drafting."],
        "missing_context": missing_context or [],
        "group_cohesion_assessment": group_cohesion_assessment,
        "resource_compatibility": resource_compatibility,
        "location_time_compatibility": location_time_compatibility,
        "duplicate_or_overlap_concerns": [],
        "recommended_action": recommended_action,
        "evidence_strength": evidence_strength,
        "human_review_required": human_review_required,
    }


# =============================================================================
# 1. Production Safety Flags & Zero-Billing Posture
# =============================================================================


def test_phase4_default_settings_keep_cluster_ai_and_billing_disabled() -> None:
    cfg = Settings()
    assert cfg.ai_enabled is False
    assert cfg.ai_cluster_verification_enabled is False
    assert cfg.ai_allow_paid_models is False
    assert cfg.ai_allow_billing_upgrade is False
    assert cfg.ai_allow_automatic_credit_purchase is False
    assert cfg.ai_cluster_verification_ttl_hours == 168
    assert cfg.ai_cluster_verification_max_clusters_per_job == 3
    assert cfg.ai_cluster_max_members == 25


def test_deterministic_clustering_never_produces_ai_supported_cluster_when_disabled() -> (
    None
):
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_user_branch(db)
        sub_a = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        sub_b = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            title="Emergency food ration kits needed near Ward 12 School",
            description="35 families near Ward 12 Primary School need dry food ration kits.",
            affected_families_count=35,
        )
        cfg = Settings(
            environment="development",
            ai_enabled=False,
            ai_cluster_verification_enabled=False,
        )
        summary = process_submission_matching(db, sub_b, settings=cfg)
        assert summary["clusters_touched"] >= 1
        assert summary["ai_cluster_verifications_run"] == 0

        grp = db.scalar(
            select(AssessmentGroup).where(AssessmentGroup.organization_id == org.id)
        )
        assert grp is not None
        decision = evaluate_cluster_eligibility(
            group=grp, links=list(grp.submission_links), settings=cfg
        )
        assert decision.eligibility_state == ClusterEligibilityState.CANDIDATE_CLUSTER
        assert decision.is_ai_supported_cluster is False
        assert "Not AI Verified" in decision.presentation_label
        assert sub_a.id != sub_b.id
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 2. Hard Deterministic Exclusions (AI Can NEVER Override)
# =============================================================================


def test_hard_exclusions_block_all_ineligible_cluster_scenarios() -> None:
    engine, db = _make_sqlite_session()
    try:
        org_a, branch_a, user_a = _seed_org_user_branch(db, slug_suffix="a")
        org_b, branch_b, user_b = _seed_org_user_branch(db, slug_suffix="b")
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
        cfg = _make_settings()

        # 2a. Fewer than 2 active members
        s1 = _make_submission(
            db, org_id=org_a.id, user_id=user_a.id, branch_id=branch_a.id
        )
        g_single = _make_cluster(
            db, org_id=org_a.id, user_id=user_a.id, branch_id=branch_a.id, members=[s1]
        )
        assert (
            "insufficient_active_members"
            in evaluate_cluster_deterministic_exclusions(
                g_single, list(g_single.submission_links), settings=cfg
            )
        )

        # 2b. Inactive (closed/rejected/processed) member
        s_active = _make_submission(
            db, org_id=org_a.id, user_id=user_a.id, branch_id=branch_a.id
        )
        s_closed = _make_submission(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            status=FieldSubmissionStatus.PROCESSED.value,
        )
        g_closed = _make_cluster(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            members=[s_active, s_closed],
        )
        assert (
            "inactive_member_status:processed"
            in evaluate_cluster_deterministic_exclusions(
                g_closed, list(g_closed.submission_links), settings=cfg
            )
        )

        # 2c. Duplicate member in active cluster
        s_dup = _make_submission(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            duplicate_of_submission_id=s_active.id,
            duplicate_review_state="merged",
        )
        g_dup = _make_cluster(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            members=[s_active, s_dup],
        )
        assert (
            "duplicate_member_in_active_cluster"
            in evaluate_cluster_deterministic_exclusions(
                g_dup, list(g_dup.submission_links), settings=cfg
            )
        )

        # 2d. Branch scope conflict
        s_br2 = _make_submission(
            db, org_id=org_a.id, user_id=user_a.id, branch_id=branch_a2.id
        )
        g_branch = _make_cluster(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            members=[s_active, s_br2],
        )
        assert "conflicting_branch_scope" in evaluate_cluster_deterministic_exclusions(
            g_branch, list(g_branch.submission_links), settings=cfg
        )

        # 2e. Organization conflict
        s_other_org = _make_submission(
            db, org_id=org_b.id, user_id=user_b.id, branch_id=branch_b.id
        )
        g_org = _make_cluster(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            members=[s_active, s_other_org],
        )
        assert "different_organization" in evaluate_cluster_deterministic_exclusions(
            g_org, list(g_org.submission_links), settings=cfg
        )

        # 2f. Incompatible resource categories across group (healthcare + food)
        s_med = _make_submission(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            category=NeedCategory.HEALTHCARE.value,
            title="Insulin vials needed at clinic",
            description="20 insulin vials needed urgently.",
        )
        g_cat = _make_cluster(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            members=[s_active, s_med],
        )
        assert (
            "incompatible_resource_categories"
            in evaluate_cluster_deterministic_exclusions(
                g_cat, list(g_cat.submission_links), settings=cfg
            )
        )

        # 2g. Time window conflict
        s_old = _make_submission(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            submitted_at=datetime.now(UTC) - timedelta(days=90),
        )
        g_time = _make_cluster(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            members=[s_active, s_old],
        )
        assert "time_window_exceeded" in evaluate_cluster_deterministic_exclusions(
            g_time, list(g_time.submission_links), settings=cfg
        )

        # 2h. Human-excluded member pair
        s_food2 = _make_submission(
            db, org_id=org_a.id, user_id=user_a.id, branch_id=branch_a.id
        )
        g_pair = _make_cluster(
            db,
            org_id=org_a.id,
            user_id=user_a.id,
            branch_id=branch_a.id,
            members=[s_active, s_food2],
        )
        rejected_match = SubmissionSimilarityMatch(
            organization_id=org_a.id,
            branch_id=branch_a.id,
            source_submission_id=s_active.id,
            target_submission_id=s_food2.id,
            similarity_score=0.75,
            confidence_band="high_similarity",
            decision_state=SimilarityDecisionState.REJECTED.value,
        )
        assert any(
            ex.startswith("human_excluded_member_pair")
            for ex in evaluate_cluster_deterministic_exclusions(
                g_pair,
                list(g_pair.submission_links),
                settings=cfg,
                pair_matches=[rejected_match],
            )
        )

        # 2i. Adversarial check: injecting a positive AI output NEVER overrides hard exclusions!
        g_cat.ai_verification_status = ContextVerificationStatus.SUPPORTED.value
        g_cat.ai_context_fingerprint = compute_cluster_context_fingerprint(
            g_cat, list(g_cat.submission_links)
        )
        g_cat.ai_verified_at = datetime.now(UTC)
        g_cat.ai_verification_result = _supported_cluster_output()
        g_cat.ai_verification_provenance = {
            "task_id": TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value,
            "is_mock": False,
        }
        decision = evaluate_cluster_eligibility(
            group=g_cat, links=list(g_cat.submission_links), settings=cfg
        )
        assert decision.is_ai_supported_cluster is False
        assert (
            decision.eligibility_state
            == ClusterEligibilityState.VERIFICATION_UNSUPPORTED
        )
        assert "incompatible_resource_categories" in decision.blocking_reasons
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 3. Gateway Invocation, All 5 Outcomes & Adversarial Group-Level Checks
# =============================================================================


def test_cluster_verification_supported_and_all_non_supported_outcomes() -> None:
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_user_branch(db)
        sub_a = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        sub_b = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            title="Food ration kits for 35 nearby families",
            description="35 families in Gosaba Block need dry ration kits with rice and dal.",
            affected_families_count=35,
        )
        grp = _make_cluster(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            members=[sub_a, sub_b],
        )
        cfg = _make_settings()

        # 3a. Supported outcome with rich group evidence
        gw, mock = _build_mock_gateway(
            cfg,
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_supported_cluster_output(),
                raw_model_id=req.model_id,
            ),
        )
        decision = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw)
        assert len(mock.call_history) == 1
        assert (
            mock.call_history[0]["task_id"]
            == TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value
        )
        assert (
            decision.eligibility_state == ClusterEligibilityState.VERIFICATION_SUPPORTED
        )
        assert decision.is_ai_supported_cluster is True
        assert decision.human_review_required is True
        assert grp.ai_verification_provenance is not None
        assert (
            grp.ai_verification_provenance["schema_version"]
            == CLUSTERING_VERIFICATION_SCHEMA_VERSION
        )

        # 3b. Test all 4 non-supported AI verdicts explicitly
        expected_map = {
            ContextVerificationStatus.UNSUPPORTED: ClusterEligibilityState.VERIFICATION_UNSUPPORTED,
            ContextVerificationStatus.INSUFFICIENT_CONTEXT: ClusterEligibilityState.VERIFICATION_INSUFFICIENT,
            ContextVerificationStatus.CONFLICTING_CONTEXT: ClusterEligibilityState.VERIFICATION_CONFLICTING,
            ContextVerificationStatus.NEEDS_HUMAN_REVIEW: ClusterEligibilityState.HUMAN_REVIEW_REQUIRED,
        }
        for ai_status, expected_state in expected_map.items():
            gw_status, _ = _build_mock_gateway(
                cfg,
                custom_handler=lambda req, st=ai_status: ProviderCallResult(
                    structured_output=_supported_cluster_output(
                        verification_status=st.value,
                        explanation="Independent assessment determined this candidate cluster requires caution.",
                    ),
                    raw_model_id=req.model_id,
                ),
            )
            dec = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw_status)
            assert dec.eligibility_state == expected_state
            assert dec.is_ai_supported_cluster is False
            assert dec.human_review_required is True
    finally:
        db.close()
        engine.dispose()


@pytest.mark.parametrize(
    "label,override_kwargs,expected_reason_fragment",
    [
        (
            "pairwise_compatible_but_group_too_broad",
            {
                "group_cohesion_assessment": "too_broad",
                "recommended_action": "split_group",
            },
            "failed_supported_cluster_contract",
        ),
        (
            "group_contradictory_cohesion",
            {
                "group_cohesion_assessment": "contradictory",
                "recommended_action": "reject_group",
            },
            "failed_supported_cluster_contract",
        ),
        (
            "quantity_and_unit_mismatch",
            {"resource_compatibility": "incompatible"},
            "failed_supported_cluster_contract",
        ),
        (
            "location_time_incompatible",
            {"location_time_compatibility": "incompatible"},
            "failed_supported_cluster_contract",
        ),
        (
            "missing_evidence_factors",
            {"supporting_factors": []},
            "failed_supported_cluster_contract",
        ),
        (
            "blind_score_parroting",
            {
                "explanation": "Deterministic similarity score is 0.86 so supported.",
                "supporting_factors": ["Same category therefore supported."],
            },
            "blind_score_parroting_rejected",
        ),
        (
            "human_review_bypass_attempt",
            {"human_review_required": False},
            "output_validation_error",
        ),
    ],
)
def test_adversarial_ai_supported_outputs_are_rejected(
    label: str,
    override_kwargs: dict[str, Any],
    expected_reason_fragment: str,
) -> None:
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_user_branch(db)
        sub_a = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        sub_b = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            title="Second food need",
        )
        grp = _make_cluster(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            members=[sub_a, sub_b],
        )
        cfg = _make_settings()
        gw, _ = _build_mock_gateway(
            cfg,
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_supported_cluster_output(**override_kwargs),
                raw_model_id=req.model_id,
            ),
        )
        decision = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw)
        assert decision.is_ai_supported_cluster is False, (
            f"Case {label} must NOT be AI-supported"
        )
        assert expected_reason_fragment in decision.blocking_reasons
    finally:
        db.close()
        engine.dispose()


def test_wrong_task_provenance_cannot_authorize_cluster() -> None:
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_user_branch(db)
        sub_a = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        sub_b = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        grp = _make_cluster(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            members=[sub_a, sub_b],
        )
        grp.ai_verification_status = ContextVerificationStatus.SUPPORTED.value
        grp.ai_context_fingerprint = compute_cluster_context_fingerprint(
            grp, list(grp.submission_links)
        )
        grp.ai_verified_at = datetime.now(UTC)
        grp.ai_verification_result = _supported_cluster_output()
        grp.ai_verification_provenance = {
            "task_id": TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            "is_mock": False,
        }
        decision = evaluate_cluster_eligibility(
            group=grp, links=list(grp.submission_links), settings=_make_settings()
        )
        assert decision.is_ai_supported_cluster is False
        assert "invalid_task_provenance" in decision.blocking_reasons
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 4. Privacy Redaction & Restricted Records
# =============================================================================


def test_privacy_minimization_excludes_pii_and_blocks_restricted_records() -> None:
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_user_branch(db)
        sub_a = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            description="40 families need 40 ration kits; contact +91 9876543210 or victim@example.org",
            beneficiary_contact_name="Ramesh Mondal",
            beneficiary_contact_phone="+91-9876543210",
            beneficiary_contact_email="ramesh.private@example.org",
            address_line="House 42B, Secret Private Lane, Plot 9",
            beneficiary_family_info="Wife Sunita and 3 children",
            review_notes="Internal NGO confidential audit note",
        )
        sub_b = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            title="Food ration kits for flood families",
            description="30 families need rice and dal packs.",
        )
        grp = _make_cluster(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            members=[sub_a, sub_b],
        )
        cfg = _make_settings()
        cluster_input = build_privacy_safe_cluster_input(
            grp, list(grp.submission_links), settings=cfg
        )
        serialized = cluster_input.model_dump_json()

        for forbidden in (
            "Ramesh Mondal",
            "9876543210",
            "victim@example.org",
            "ramesh.private@example.org",
            "Secret Private Lane",
            "Wife Sunita",
            "Internal NGO confidential audit note",
        ):
            assert forbidden not in serialized

        # Restricted identity record must block external AI invocation completely
        sub_restricted = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            description="Beneficiary Aadhaar 1234-5678-9012 medical record number MRN-99",
        )
        grp_restricted = _make_cluster(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            members=[sub_b, sub_restricted],
        )
        gw, mock = _build_mock_gateway(cfg)
        dec = verify_candidate_cluster(db, grp_restricted, settings=cfg, gateway=gw)
        assert len(mock.call_history) == 0
        assert dec.is_ai_supported_cluster is False
        assert "privacy_restricted_member" in dec.blocking_reasons
        assert (
            grp_restricted.ai_verification_provenance["error_category"]
            == AIErrorCategory.PRIVACY_POLICY_BLOCKED.value
        )
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 5. Provider Failures, Quota, Cooldown, Timeout, Malformed, Paid Fallback, Mock Guard
# =============================================================================


def test_provider_failures_quota_cooldown_timeout_malformed_and_mock_prod_guard() -> (
    None
):
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_user_branch(db)
        sub_a = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        sub_b = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        grp = _make_cluster(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            members=[sub_a, sub_b],
        )
        cfg = _make_settings()

        # 5a. Timeout
        gw_to, mock_to = _build_mock_gateway(cfg)
        mock_to.enqueue_behavior("*", MockBehavior(scenario=MockScenario.TIMEOUT))
        mock_to.enqueue_behavior("*", MockBehavior(scenario=MockScenario.TIMEOUT))
        dec_to = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw_to)
        assert (
            dec_to.eligibility_state == ClusterEligibilityState.VERIFICATION_UNAVAILABLE
        )
        assert dec_to.is_ai_supported_cluster is False

        # 5b. Malformed output
        gw_mal, mock_mal = _build_mock_gateway(cfg)
        mock_mal.enqueue_behavior(
            "*", MockBehavior(scenario=MockScenario.MALFORMED_OUTPUT)
        )
        dec_mal = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw_mal)
        assert (
            dec_mal.eligibility_state
            == ClusterEligibilityState.VERIFICATION_UNAVAILABLE
        )
        assert dec_mal.is_ai_supported_cluster is False

        # 5c. Quota exhausted
        cfg_quota = _make_settings(ai_task_daily_request_limit=1)
        accountant = UsageAccountant()
        gw_q, _ = _build_mock_gateway(
            cfg_quota,
            usage_accountant=accountant,
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_supported_cluster_output(),
                raw_model_id=req.model_id,
            ),
        )
        # First call consumes the daily quota of 1
        d1 = verify_candidate_cluster(db, grp, settings=cfg_quota, gateway=gw_q)
        assert d1.is_ai_supported_cluster is True
        # Second call hits quota exhaustion
        d2 = verify_candidate_cluster(db, grp, settings=cfg_quota, gateway=gw_q)
        assert d2.eligibility_state == ClusterEligibilityState.VERIFICATION_UNAVAILABLE
        assert d2.is_ai_supported_cluster is False
        assert (
            grp.ai_verification_provenance["error_category"]
            == AIErrorCategory.QUOTA_EXHAUSTED.value
        )

        # 5d. Cooldown active
        cd = CooldownManager(failure_threshold=1, default_cooldown_seconds=300)
        cd.record_failure(
            AIProviderId.MOCK, MOCK_TEXT_STRUCTURED_MODEL, is_rate_limit=True
        )
        gw_cd, mock_cd = _build_mock_gateway(cfg, cooldown_manager=cd)
        d_cd = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw_cd)
        assert len(mock_cd.call_history) == 0
        assert (
            d_cd.eligibility_state == ClusterEligibilityState.VERIFICATION_UNAVAILABLE
        )
        assert d_cd.is_ai_supported_cluster is False

        # 5e. Staging / Production rejects mock provenance even if previously stored
        gw_ok, _ = _build_mock_gateway(
            cfg,
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_supported_cluster_output(),
                raw_model_id=req.model_id,
            ),
        )
        d_dev = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw_ok)
        assert d_dev.is_ai_supported_cluster is True

        for env_name in ("staging", "production"):
            env_cfg = cfg.model_copy(
                update={
                    "environment": env_name,
                    "ai_allow_mock_provider": False,
                }
            )
            d_env = evaluate_cluster_eligibility(
                group=grp, links=list(grp.submission_links), settings=env_cfg
            )
            assert d_env.is_ai_supported_cluster is False
            assert (
                d_env.eligibility_state
                == ClusterEligibilityState.VERIFICATION_UNAVAILABLE
            )
            assert (
                AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION.value
                in d_env.blocking_reasons
            )

        # 5f. No paid fallback (even when paid model is configured in overrides)
        cfg_paid = _make_settings(
            ai_enabled_providers=[AIProviderId.GROQ.value],
            ai_allowed_models=["paid-model-blocked"],
            ai_allow_paid_models=False,
        )
        gw_paid = UnifiedAIGateway(
            settings=cfg_paid,
            task_registry=build_default_task_registry(),
            model_registry=build_default_model_registry(),
            provider_registry=ProviderRegistry(),
        )
        d_paid = verify_candidate_cluster(db, grp, settings=cfg_paid, gateway=gw_paid)
        assert d_paid.is_ai_supported_cluster is False
        assert (
            d_paid.eligibility_state == ClusterEligibilityState.VERIFICATION_UNAVAILABLE
        )
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 6. Staleness: Source Edit, Membership Change & TTL Expiry
# =============================================================================


def test_staleness_invalidates_supported_cluster_on_member_edit_membership_and_ttl() -> (
    None
):
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_user_branch(db)
        sub_a = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        sub_b = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        sub_c = _make_submission(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            title="Third ration request",
        )
        grp = _make_cluster(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            members=[sub_a, sub_b],
        )
        cfg = _make_settings(ai_cluster_verification_ttl_hours=24)
        gw, _ = _build_mock_gateway(
            cfg,
            custom_handler=lambda req: ProviderCallResult(
                structured_output=_supported_cluster_output(),
                raw_model_id=req.model_id,
            ),
        )
        d0 = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw)
        assert d0.is_ai_supported_cluster is True

        # 6a. TTL expiry invalidates supported status
        future_now = datetime.now(UTC) + timedelta(hours=25)
        stale_ttl, ttl_reason = is_cluster_verification_stale(
            grp, list(grp.submission_links), now_utc=future_now, ttl_hours=24
        )
        assert stale_ttl is True
        assert ttl_reason == "verification_ttl_expired"
        d_ttl = evaluate_cluster_eligibility(
            group=grp,
            links=list(grp.submission_links),
            settings=cfg,
            now_utc=future_now,
        )
        assert d_ttl.eligibility_state == ClusterEligibilityState.STALE
        assert d_ttl.is_ai_supported_cluster is False

        # 6b. Editing a member submission immediately invalidates fingerprint
        sub_a.affected_families_count = 120
        db.flush()
        d_edit = evaluate_cluster_eligibility(
            group=grp, links=list(grp.submission_links), settings=cfg
        )
        assert d_edit.eligibility_state == ClusterEligibilityState.STALE
        assert d_edit.is_ai_supported_cluster is False
        assert invalidate_stale_clusters_for_submission(db, sub_a.id) == 1
        assert grp.cluster_eligibility_state == ClusterEligibilityState.STALE.value

        # Re-verify cleanly, then test adding a member invalidates verification
        d_re = verify_candidate_cluster(db, grp, settings=cfg, gateway=gw)
        assert d_re.is_ai_supported_cluster is True
        db.add(
            AssessmentGroupSubmission(
                group_id=grp.id,
                submission_id=sub_c.id,
                relation_type=GroupSubmissionRelation.SUPPORTING.value,
                added_by_user_id=user.id,
            )
        )
        grp.cluster_version += 1
        invalidate_cluster_verification(grp, reason="submission_added")
        db.flush()
        db.refresh(grp)
        d_member = evaluate_cluster_eligibility(
            group=grp, links=list(grp.submission_links), settings=cfg
        )
        assert d_member.eligibility_state == ClusterEligibilityState.STALE
        assert d_member.is_ai_supported_cluster is False
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 7. API Authorization, Branch Scope, User Preference, Human Review & Audit Logs
# =============================================================================


def test_cluster_api_authorization_user_pref_human_review_and_audit_logs() -> None:
    engine, db = _make_sqlite_session()
    try:
        org_a, branch_a, officer_a = _seed_org_user_branch(db, slug_suffix="a")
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
        officer_a_br2, _ident_br2 = identity.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier=f"officer-br2-{uuid4().hex[:8]}@unitecare.org",
            full_name="Officer Branch 2",
            is_verified=True,
            is_primary=True,
        )
        identity.grant_role(
            user_id=officer_a_br2.id,
            role_code=RoleCode.NEEDS_OFFICER,
            scope_type=ScopeType.BRANCH,
            scope_id=branch_a2.id,
        )
        _org_b, _branch_b, officer_b = _seed_org_user_branch(db, slug_suffix="b")
        db.flush()

        sub_1 = _make_submission(
            db, org_id=org_a.id, user_id=officer_a.id, branch_id=branch_a.id
        )
        sub_2 = _make_submission(
            db,
            org_id=org_a.id,
            user_id=officer_a.id,
            branch_id=branch_a.id,
            title="Flood food kits for Ward 12",
        )
        grp = _make_cluster(
            db,
            org_id=org_a.id,
            user_id=officer_a.id,
            branch_id=branch_a.id,
            members=[sub_1, sub_2],
        )

        # User preference disabled on worker_profiles
        db.add(
            WorkerProfile(
                user_id=officer_a.id,
                member_code="MEM-P4-OFF-A",
                ai_assist_enabled=False,
            )
        )
        db.commit()

        api_cfg = Settings(
            environment="test",
            database_url="sqlite://",
            ai_enabled=False,
            ai_cluster_verification_enabled=False,
        )
        test_app = create_app(settings=api_cfg)
        token_a = _issue_bearer_token(db, officer_a, api_cfg)
        token_a_br2 = _issue_bearer_token(db, officer_a_br2, api_cfg)
        token_b = _issue_bearer_token(db, officer_b, api_cfg)

        def _override_get_db():
            yield db

        test_app.dependency_overrides[get_db] = _override_get_db
        try:
            client = TestClient(test_app)

            # 7a. Unauthenticated requests rejected (401)
            assert (
                client.post(f"/api/v1/needs-officer/groups/{grp.id}/verify").status_code
                == 401
            )
            assert (
                client.post(
                    f"/api/v1/needs-officer/groups/{grp.id}/review",
                    json={"decision": "confirmed"},
                ).status_code
                == 401
            )

            # 7b. Cross-NGO access forbidden (403)
            res_cross_ngo = client.post(
                f"/api/v1/needs-officer/groups/{grp.id}/verify",
                headers={"Authorization": f"Bearer {token_b}"},
            )
            assert res_cross_ngo.status_code == 403

            # 7c. Cross-branch access forbidden (403)
            res_cross_branch = client.post(
                f"/api/v1/needs-officer/groups/{grp.id}/verify",
                headers={"Authorization": f"Bearer {token_a_br2}"},
            )
            assert res_cross_branch.status_code == 403

            # 7d. Matching status reports ai_cluster_verification_enabled=False by default
            res_status = client.get(
                "/api/v1/needs-officer/matching/status",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert res_status.status_code == 200
            assert res_status.json()["ai_cluster_verification_enabled"] is False

            # 7e. Authorized officer calling /verify with AI disabled returns safe unavailable state
            res_verify = client.post(
                f"/api/v1/needs-officer/groups/{grp.id}/verify",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert res_verify.status_code == 200
            body = res_verify.json()
            assert body["is_ai_supported_cluster"] is False
            assert (
                body["cluster_eligibility_state"]
                == ClusterEligibilityState.VERIFICATION_UNAVAILABLE.value
            )
            assert body["human_review_required"] is True

            # Verify audit log recorded for context verification
            verify_audit = db.scalar(
                select(NeedsOfficerAuditLog).where(
                    NeedsOfficerAuditLog.entity_type
                    == AuditEntityType.ASSESSMENT_GROUP.value,
                    NeedsOfficerAuditLog.entity_id == grp.id,
                    NeedsOfficerAuditLog.action
                    == "group.context_verification_evaluated",
                )
            )
            assert verify_audit is not None

            # 7f. Explicit human confirmation via /review preserves source submissions
            res_confirm = client.post(
                f"/api/v1/needs-officer/groups/{grp.id}/review",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "decision": "confirmed",
                    "notes": "Officer verified group cohesion manually.",
                },
            )
            assert res_confirm.status_code == 200
            confirm_body = res_confirm.json()
            assert confirm_body["human_review_decision"] == "confirmed"
            assert (
                confirm_body["cluster_eligibility_state"]
                == ClusterEligibilityState.HUMAN_CONFIRMED.value
            )
            assert (
                confirm_body["is_finalized"] is False
            )  # Never auto-finalizes or auto-merges

            # 7g. Explicit human rejection via /review sets human_rejected without deleting submissions
            res_reject = client.post(
                f"/api/v1/needs-officer/groups/{grp.id}/review",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "decision": "rejected",
                    "notes": "Distinct incidents in different wards.",
                },
            )
            assert res_reject.status_code == 200
            reject_body = res_reject.json()
            assert reject_body["human_review_decision"] == "rejected"
            assert (
                reject_body["cluster_eligibility_state"]
                == ClusterEligibilityState.HUMAN_REJECTED.value
            )
            assert db.get(FieldSubmission, sub_1.id) is not None
            assert db.get(FieldSubmission, sub_2.id) is not None

            review_audits = list(
                db.scalars(
                    select(NeedsOfficerAuditLog).where(
                        NeedsOfficerAuditLog.entity_type
                        == AuditEntityType.ASSESSMENT_GROUP.value,
                        NeedsOfficerAuditLog.entity_id == grp.id,
                        NeedsOfficerAuditLog.action == "group.cluster_review_recorded",
                    )
                ).all()
            )
            assert len(review_audits) == 2

            # 7h. Rejecting a finalized group is blocked (409)
            grp_fin = _make_cluster(
                db,
                org_id=org_a.id,
                user_id=officer_a.id,
                branch_id=branch_a.id,
                members=[sub_1, sub_2],
            )
            db.commit()
            res_fin = client.post(
                f"/api/v1/needs-officer/groups/{grp_fin.id}/finalize",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"notes": "Finalizing group"},
            )
            assert res_fin.status_code == 200
            assert (
                res_fin.json()["cluster_eligibility_state"]
                == ClusterEligibilityState.HUMAN_CONFIRMED.value
            )

            res_reject_fin = client.post(
                f"/api/v1/needs-officer/groups/{grp_fin.id}/review",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"decision": "rejected"},
            )
            assert res_reject_fin.status_code == 409
        finally:
            test_app.dependency_overrides.pop(get_db, None)
    finally:
        db.close()
        engine.dispose()


def test_user_ai_assist_preference_disabled_blocks_cluster_verification() -> None:
    engine, db = _make_sqlite_session()
    try:
        org, branch, user = _seed_org_user_branch(db)
        sub_a = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        sub_b = _make_submission(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id
        )
        grp = _make_cluster(
            db,
            org_id=org.id,
            user_id=user.id,
            branch_id=branch.id,
            members=[sub_a, sub_b],
        )
        cfg = _make_settings()
        gw, mock = _build_mock_gateway(cfg)
        dec = verify_candidate_cluster(
            db, grp, settings=cfg, gateway=gw, user_ai_assist_enabled=False
        )
        assert len(mock.call_history) == 0
        assert dec.is_ai_supported_cluster is False
        assert dec.eligibility_state == ClusterEligibilityState.VERIFICATION_UNAVAILABLE
        assert (
            grp.ai_verification_provenance["error_category"]
            == AIErrorCategory.USER_PREFERENCE_DISABLED.value
        )
    finally:
        db.close()
        engine.dispose()


# =============================================================================
# 8. Alembic Migration 0022 Upgrade / Downgrade / Re-Upgrade & Single Head
# =============================================================================


def test_migration_0022_single_head_and_upgrade_downgrade_reupgrade() -> None:
    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "migrations")
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["0022_ai_cluster_context_verification"]
    rev = script.get_revision("0022_ai_cluster_context_verification")
    assert rev is not None
    assert rev.down_revision == "0021_ai_matching_context_verification"

    mod = importlib.import_module(
        "migrations.versions.0022_ai_cluster_context_verification"
    )

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    try:
        with engine.begin() as conn:
            # Minimal pre-0022 tables (`users` + `assessment_groups`)
            conn.execute(text("CREATE TABLE users (id TEXT PRIMARY KEY)"))
            conn.execute(
                text(
                    """
                    CREATE TABLE assessment_groups (
                        id TEXT PRIMARY KEY,
                        organization_id TEXT NOT NULL,
                        title TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'open'
                    )
                    """
                )
            )
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()

            insp = inspect(conn)
            cols_after_up = {c["name"] for c in insp.get_columns("assessment_groups")}
            idxs_after_up = {i["name"] for i in insp.get_indexes("assessment_groups")}
            expected_cols = {
                "ai_verification_status",
                "cluster_eligibility_state",
                "ai_context_fingerprint",
                "ai_verified_at",
                "ai_verification_result",
                "ai_verification_provenance",
                "human_review_decision",
                "human_reviewed_by_user_id",
                "human_reviewed_at",
                "human_review_notes",
            }
            assert expected_cols.issubset(cols_after_up)
            assert "ix_assessment_groups_org_eligibility" in idxs_after_up
            assert "ix_assessment_groups_verification_status" in idxs_after_up

            with Operations.context(ctx):
                mod.downgrade()

            insp_down = inspect(conn)
            cols_after_down = {
                c["name"] for c in insp_down.get_columns("assessment_groups")
            }
            assert expected_cols.isdisjoint(cols_after_down)

            # Re-upgrade cleanly
            with Operations.context(ctx):
                mod.upgrade()

            insp_reup = inspect(conn)
            cols_after_reup = {
                c["name"] for c in insp_reup.get_columns("assessment_groups")
            }
            assert expected_cols.issubset(cols_after_reup)
    finally:
        engine.dispose()
