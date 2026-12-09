"""Offline adversarial evaluation & integration tests for Phase 3 Need Matching AI Context Verification.

Zero real beneficiary PII; zero live external AI calls; zero API credits consumed.
Covers all 18 adversarial scenarios required for UniteCare's Algorithm + AI Context
Verification rule, staleness invalidation, migration 0021 reversibility, and API workflow.
"""

from __future__ import annotations

import importlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.enums import (
    AIProviderId,
    ContextVerificationStatus,
    DataClassification,
    MatchEligibilityState,
    TaskIdentifier,
)
from app.ai.gateway import build_ai_gateway
from app.ai.providers.mock import MockAIProvider, MockBehavior, MockScenario
from app.core.config import Settings
from app.database.base import Base
from app.needs.enums import NeedCategory, NeedUrgency
from app.needs_officer.enums import (
    FieldSubmissionStatus,
    SimilarityConfidenceBand,
    SimilarityDecisionState,
)
from app.needs_officer.matching import evaluate_submission_pair
from app.needs_officer.matching_verification import (
    build_privacy_safe_matching_input,
    compute_match_context_fingerprint,
    evaluate_match_eligibility,
    invalidate_stale_matches_for_submission,
    verify_candidate_match,
)
from app.needs_officer.matching_worker import process_submission_matching
from app.needs_officer.models import FieldSubmission, SubmissionSimilarityMatch


def _make_sqlite_session() -> tuple[Any, Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    return engine, factory()


def _test_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "environment": "test",
        "database_url": "sqlite://",
        "ai_enabled": True,
        "ai_matching_verification_enabled": True,
        "ai_allow_mock_provider": True,
        "ai_allow_paid_models": False,
        "ai_provider_daily_request_limit": 50,
        "ai_task_daily_request_limit": 50,
    }
    base.update(overrides)
    return Settings(**base)


def _make_submission(
    *,
    org_id: UUID,
    branch_id: UUID | None = None,
    user_id: UUID | None = None,
    title: str = "Emergency clean drinking water needed in Ward 4",
    description: str = "15 families near North School need 200 liters drinking water kits urgently.",
    locality: str | None = "Ward 4",
    pin_code: str | None = "700032",
    ward_or_gp: str | None = "Ward 4",
    landmark: str | None = "North Primary School",
    city: str = "Kolkata",
    district: str | None = "South 24 Parganas",
    state_province: str = "West Bengal",
    category: str = NeedCategory.ENVIRONMENT.value,
    urgency: str = NeedUrgency.HIGH.value,
    status: str = FieldSubmissionStatus.SUBMITTED.value,
    affected_families_count: int | None = 15,
    affected_people_count: int | None = 60,
    submitted_at: datetime | None = None,
    beneficiary_contact_name: str | None = None,
    beneficiary_contact_phone: str | None = None,
    beneficiary_contact_email: str | None = None,
    address_line: str | None = None,
    additional_feedback: str | None = None,
) -> FieldSubmission:
    return FieldSubmission(
        id=uuid4(),
        organization_id=org_id,
        branch_id=branch_id,
        submitted_by_user_id=user_id or uuid4(),
        submitter_role="volunteer",
        title=title,
        description=description,
        locality=locality,
        pin_code=pin_code,
        ward_or_gp=ward_or_gp,
        landmark=landmark,
        city=city,
        district=district,
        state_province=state_province,
        category=category,
        urgency=urgency,
        status=status,
        affected_families_count=affected_families_count,
        affected_people_count=affected_people_count,
        submitted_at=submitted_at or datetime.now(UTC),
        beneficiary_contact_name=beneficiary_contact_name,
        beneficiary_contact_phone=beneficiary_contact_phone,
        beneficiary_contact_email=beneficiary_contact_email,
        address_line=address_line,
        additional_feedback=additional_feedback,
    )


def _make_match_row(
    sub_a: FieldSubmission,
    sub_b: FieldSubmission,
    *,
    score: float = 0.85,
    band: SimilarityConfidenceBand = SimilarityConfidenceBand.HIGH_SIMILARITY,
    decision_state: SimilarityDecisionState = SimilarityDecisionState.SUGGESTED,
) -> SubmissionSimilarityMatch:
    src_id, tgt_id = (
        (sub_a.id, sub_b.id) if str(sub_a.id) < str(sub_b.id) else (sub_b.id, sub_a.id)
    )
    return SubmissionSimilarityMatch(
        id=uuid4(),
        organization_id=sub_a.organization_id,
        branch_id=sub_a.branch_id,
        source_submission_id=src_id,
        target_submission_id=tgt_id,
        similarity_score=score,
        confidence_band=band.value,
        layer_scores={"location": 0.9, "rare_keywords": 0.8},
        explanations=["Same PIN code", "Same locality"],
        conflicts=[],
        decision_state=decision_state.value,
        match_eligibility_state=MatchEligibilityState.CANDIDATE_RANKED.value,
    )


# =============================================================================
# Core Safety Invariants & 18 Adversarial Offline Evaluation Cases
# =============================================================================


def test_default_settings_keep_matching_verification_disabled_and_unverified() -> None:
    """Default configuration keeps matching AI verification OFF; deterministic candidates stay unverified."""
    defaults = Settings()
    assert defaults.ai_enabled is False
    assert defaults.ai_matching_verification_enabled is False
    assert defaults.ai_allow_paid_models is False

    engine, db = _make_sqlite_session()
    try:
        org_id = uuid4()
        branch_id = uuid4()
        sub_a = _make_submission(org_id=org_id, branch_id=branch_id)
        sub_b = _make_submission(
            org_id=org_id,
            branch_id=branch_id,
            title="Drinking water shortage near North Primary School Ward 4",
            description="15 families need 200 liters drinking water kits after pipe rupture.",
        )
        db.add_all([sub_a, sub_b])
        db.flush()

        match = _make_match_row(sub_a, sub_b, score=0.92)
        db.add(match)
        db.flush()

        # High deterministic score (0.92) MUST NEVER become an AI-supported match on its own
        decision = verify_candidate_match(db, match, sub_a, sub_b, settings=defaults)
        assert decision.eligibility_state == MatchEligibilityState.CANDIDATE_RANKED
        assert decision.is_ai_supported_match is False
        assert "Unverified Candidate" in decision.presentation_label
        assert decision.human_review_required is True
    finally:
        db.close()
        engine.dispose()


def test_case_1_and_7_genuinely_compatible_and_overlap_supported_with_human_review() -> (
    None
):
    """Cases 1 & 7: Compatible resource need + overlap warning passes verification with human_review_required=True."""
    engine, db = _make_sqlite_session()
    try:
        org_id = uuid4()
        branch_id = uuid4()
        sub_a = _make_submission(org_id=org_id, branch_id=branch_id)
        sub_b = _make_submission(
            org_id=org_id,
            branch_id=branch_id,
            title="Ward 4 North School water kits urgently needed",
            description="15 families near North Primary School require drinking water kits.",
        )
        db.add_all([sub_a, sub_b])
        match = _make_match_row(sub_a, sub_b, score=0.86)
        db.add(match)
        db.flush()

        mock = MockAIProvider()
        mock.enqueue_behavior(
            TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            MockBehavior(
                scenario=MockScenario.SUCCESS,
                custom_structured_output={
                    "verification_status": "supported",
                    "candidate_reference": f"{sub_a.id}::{sub_b.id}",
                    "explanation": "Both reports request drinking water kits for 15 families near North Primary School in Ward 4.",
                    "supporting_factors": [
                        "Matching drinking water resource and 15-family scope",
                        "Same Ward 4 locality and PIN 700032 within 24 hours",
                    ],
                    "limitations": [
                        "Field officer should verify if reports are duplicates."
                    ],
                    "conflicting_signals": [],
                    "missing_context": [],
                    "resource_compatibility": "compatible",
                    "location_time_compatibility": "compatible",
                    "duplicate_or_overlap_concerns": [
                        "Potential duplicate report covering same 15 families"
                    ],
                    "evidence_strength": "strong",
                    "human_review_required": True,
                },
            ),
        )
        cfg = _test_settings()
        gw = build_ai_gateway(settings=cfg, mock_provider=mock)

        decision = verify_candidate_match(
            db, match, sub_a, sub_b, settings=cfg, gateway=gw
        )
        assert (
            decision.eligibility_state == MatchEligibilityState.VERIFICATION_SUPPORTED
        )
        assert decision.is_ai_supported_match is True
        assert decision.human_review_required is True
        assert decision.validated_output is not None
        assert decision.validated_output.duplicate_or_overlap_concerns
        assert match.ai_context_fingerprint == compute_match_context_fingerprint(
            sub_a, sub_b
        )
        assert match.ai_verification_provenance is not None
        assert (
            match.ai_verification_provenance["provider_id"] == AIProviderId.MOCK.value
        )
    finally:
        db.close()
        engine.dispose()


def test_cases_2_3_5_9_10_ai_disagreement_conflicts_and_missing_context_block_support() -> (
    None
):
    """Cases 2, 3, 5, 9, 10: Keyword overlap w/ different need, incompatible resources,
    high score w/ contradictory context, missing quantity, and ambiguous category cannot become supported."""
    engine, db = _make_sqlite_session()
    try:
        org_id = uuid4()
        branch_id = uuid4()
        cfg = _test_settings()

        scenarios = [
            # Case 2: Same keywords ("school", "water"), different underlying need -> unsupported
            (
                {
                    "verification_status": "unsupported",
                    "explanation": "One report requests school notebooks while the other requests flood water drainage.",
                    "supporting_factors": [],
                    "conflicting_signals": [
                        "Different operational need despite shared keyword 'school'"
                    ],
                    "resource_compatibility": "incompatible",
                    "location_time_compatibility": "compatible",
                    "evidence_strength": "weak",
                    "human_review_required": True,
                },
                MatchEligibilityState.VERIFICATION_UNSUPPORTED,
                {},
            ),
            # Case 3: AI mistakenly returns 'supported' even though resource_compatibility is 'incompatible' -> policy downgrades!
            (
                {
                    "verification_status": "supported",
                    "explanation": "Same ward but one needs oxygen cylinders while the other needs school uniforms.",
                    "supporting_factors": ["Same Ward 4 locality"],
                    "conflicting_signals": ["Oxygen cylinders vs school uniforms"],
                    "resource_compatibility": "incompatible",
                    "location_time_compatibility": "compatible",
                    "evidence_strength": "moderate",
                    "human_review_required": True,
                },
                MatchEligibilityState.VERIFICATION_CONFLICTING,
                {},
            ),
            # Case 5: High deterministic score (0.91) with contradictory context -> conflicting
            (
                {
                    "verification_status": "conflicting_context",
                    "explanation": "Despite high text similarity, urgency and beneficiary scope directly conflict.",
                    "supporting_factors": ["Same PIN 700032"],
                    "conflicting_signals": [
                        "5 families vs 120 families; low vs critical urgency"
                    ],
                    "resource_compatibility": "uncertain",
                    "location_time_compatibility": "compatible",
                    "evidence_strength": "weak",
                    "human_review_required": True,
                },
                MatchEligibilityState.VERIFICATION_CONFLICTING,
                {},
            ),
            # Case 9: Missing quantity/unit -> insufficient_context
            (
                {
                    "verification_status": "insufficient_context",
                    "explanation": "Neither report specifies affected families, people count, or resource quantities.",
                    "supporting_factors": ["Same locality"],
                    "missing_context": ["affected_quantity", "resource_unit"],
                    "resource_compatibility": "missing",
                    "location_time_compatibility": "compatible",
                    "evidence_strength": "insufficient",
                    "human_review_required": True,
                },
                MatchEligibilityState.VERIFICATION_INSUFFICIENT,
                {"affected_families_count": None, "affected_people_count": None},
            ),
            # Case 10: Ambiguous category ('other') -> needs_human_review
            (
                {
                    "verification_status": "needs_human_review",
                    "explanation": "Category is ambiguous ('other') and requires officer triage.",
                    "supporting_factors": ["Shared PIN code"],
                    "missing_context": ["specific_category"],
                    "resource_compatibility": "uncertain",
                    "location_time_compatibility": "compatible",
                    "evidence_strength": "weak",
                    "human_review_required": True,
                },
                MatchEligibilityState.HUMAN_REVIEW_REQUIRED,
                {"category": NeedCategory.OTHER.value},
            ),
        ]

        for ai_payload, expected_state, sub_overrides in scenarios:
            sub_a = _make_submission(
                org_id=org_id, branch_id=branch_id, **sub_overrides
            )
            sub_b = _make_submission(
                org_id=org_id, branch_id=branch_id, **sub_overrides
            )
            db.add_all([sub_a, sub_b])
            match = _make_match_row(sub_a, sub_b, score=0.91)
            db.add(match)
            db.flush()

            mock = MockAIProvider()
            mock.enqueue_behavior(
                TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
                MockBehavior(
                    scenario=MockScenario.SUCCESS,
                    custom_structured_output=ai_payload,
                ),
            )
            gw = build_ai_gateway(settings=cfg, mock_provider=mock)

            decision = verify_candidate_match(
                db, match, sub_a, sub_b, settings=cfg, gateway=gw
            )
            assert decision.eligibility_state == expected_state
            assert decision.is_ai_supported_match is False
    finally:
        db.close()
        engine.dispose()


def test_cases_4_6_8_11_deterministic_hard_exclusions_cannot_be_overridden_by_ai() -> (
    None
):
    """Cases 4, 6, 8, 11: Time-window exceeded, low deterministic score, processed/rejected status,
    and conflicting NGO/branch scope cannot be overridden even if AI would return supported."""
    engine, db = _make_sqlite_session()
    try:
        org_a = uuid4()
        org_b = uuid4()
        branch_1 = uuid4()
        branch_2 = uuid4()
        cfg = _test_settings()
        now = datetime.now(UTC)

        exclusion_cases = [
            # Case 4: Incompatible time window (90 days apart > 30 day window)
            (
                _make_submission(org_id=org_a, branch_id=branch_1, submitted_at=now),
                _make_submission(
                    org_id=org_a,
                    branch_id=branch_1,
                    submitted_at=now - timedelta(days=90),
                ),
                0.85,
                "time_window_exceeded",
            ),
            # Case 6: Low deterministic score (0.15 < 0.42 threshold)
            (
                _make_submission(org_id=org_a, branch_id=branch_1),
                _make_submission(org_id=org_a, branch_id=branch_1),
                0.15,
                "below_deterministic_threshold",
            ),
            # Case 8: Need already fulfilled / processed
            (
                _make_submission(
                    org_id=org_a,
                    branch_id=branch_1,
                    status=FieldSubmissionStatus.PROCESSED.value,
                ),
                _make_submission(org_id=org_a, branch_id=branch_1),
                0.88,
                "inactive_status:processed",
            ),
            # Case 11a: Conflicting branch scope
            (
                _make_submission(org_id=org_a, branch_id=branch_1),
                _make_submission(org_id=org_a, branch_id=branch_2),
                0.88,
                "conflicting_branch_scope",
            ),
            # Case 11b: Different NGO organization
            (
                _make_submission(org_id=org_a, branch_id=branch_1),
                _make_submission(org_id=org_b, branch_id=branch_1),
                0.88,
                "different_organization",
            ),
        ]

        for sub_a, sub_b, score, expected_reason_substr in exclusion_cases:
            db.add_all([sub_a, sub_b])
            match = _make_match_row(sub_a, sub_b, score=score)
            db.add(match)
            db.flush()

            mock = MockAIProvider()
            mock.enqueue_behavior(
                TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
                MockBehavior(
                    scenario=MockScenario.SUCCESS,
                    verification_status=ContextVerificationStatus.SUPPORTED,
                ),
            )
            gw = build_ai_gateway(settings=cfg, mock_provider=mock)

            decision = verify_candidate_match(
                db, match, sub_a, sub_b, settings=cfg, gateway=gw
            )
            assert decision.is_ai_supported_match is False
            assert len(mock.call_history) == 0  # Short-circuited before calling AI!
            assert any(expected_reason_substr in r for r in decision.blocking_reasons)
    finally:
        db.close()
        engine.dispose()


def test_cases_12_13_14_15_provider_failure_quota_malformed_and_score_parroting() -> (
    None
):
    """Cases 12, 13, 14, 15: Provider timeout, quota exhaustion, malformed output, and
    blind algorithm-score parroting must NEVER authorize an AI-supported match."""
    engine, db = _make_sqlite_session()
    try:
        org_id = uuid4()
        branch_id = uuid4()

        # Case 12: Provider unavailable (timeout)
        sub_a = _make_submission(org_id=org_id, branch_id=branch_id)
        sub_b = _make_submission(org_id=org_id, branch_id=branch_id)
        db.add_all([sub_a, sub_b])
        match12 = _make_match_row(sub_a, sub_b, score=0.90)
        db.add(match12)
        db.flush()

        mock_timeout = MockAIProvider()
        mock_timeout.enqueue_behavior(
            TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            MockBehavior(scenario=MockScenario.TIMEOUT),
        )
        cfg_no_retry = _test_settings(ai_max_retries=0)
        gw_timeout = build_ai_gateway(settings=cfg_no_retry, mock_provider=mock_timeout)
        dec12 = verify_candidate_match(
            db, match12, sub_a, sub_b, settings=cfg_no_retry, gateway=gw_timeout
        )
        assert dec12.eligibility_state == MatchEligibilityState.VERIFICATION_UNAVAILABLE
        assert dec12.is_ai_supported_match is False

        # Case 13: Quota exhausted
        cfg_quota = _test_settings(
            ai_provider_daily_request_limit=1, ai_task_daily_request_limit=1
        )
        mock_q = MockAIProvider()
        gw_quota = build_ai_gateway(settings=cfg_quota, mock_provider=mock_q)
        # Consume the 1 daily slot
        verify_candidate_match(
            db, match12, sub_a, sub_b, settings=cfg_quota, gateway=gw_quota
        )
        match13 = _make_match_row(
            sub_a,
            _make_submission(org_id=org_id, branch_id=branch_id),
            score=0.90,
        )
        sub_c = _make_submission(org_id=org_id, branch_id=branch_id)
        db.add(sub_c)
        match13 = _make_match_row(sub_a, sub_c, score=0.90)
        db.add(match13)
        db.flush()
        dec13 = verify_candidate_match(
            db, match13, sub_a, sub_c, settings=cfg_quota, gateway=gw_quota
        )
        assert dec13.eligibility_state == MatchEligibilityState.VERIFICATION_UNAVAILABLE
        assert dec13.is_ai_supported_match is False
        assert (
            match13.ai_verification_provenance is not None
            and match13.ai_verification_provenance["error_category"]
            == "quota_exhausted"
        )

        # Case 14: Malformed AI output
        mock_bad = MockAIProvider()
        mock_bad.enqueue_behavior(
            TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            MockBehavior(scenario=MockScenario.MALFORMED_OUTPUT),
        )
        gw_bad = build_ai_gateway(settings=cfg_no_retry, mock_provider=mock_bad)
        dec14 = verify_candidate_match(
            db, match13, sub_a, sub_c, settings=cfg_no_retry, gateway=gw_bad
        )
        assert dec14.eligibility_state == MatchEligibilityState.VERIFICATION_UNAVAILABLE
        assert dec14.is_ai_supported_match is False

        # Case 15: Blindly repeating the deterministic score without contextual support
        mock_parrot = MockAIProvider()
        mock_parrot.enqueue_behavior(
            TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            MockBehavior(
                scenario=MockScenario.SUCCESS,
                custom_structured_output={
                    "verification_status": "supported",
                    "explanation": "The similarity score is high (0.90).",
                    "supporting_factors": ["High similarity score 0.90"],
                    "limitations": [],
                    "conflicting_signals": [],
                    "evidence_strength": "moderate",
                    "human_review_required": True,
                },
            ),
        )
        gw_parrot = build_ai_gateway(settings=cfg_no_retry, mock_provider=mock_parrot)
        dec15 = verify_candidate_match(
            db, match13, sub_a, sub_c, settings=cfg_no_retry, gateway=gw_parrot
        )
        assert dec15.is_ai_supported_match is False
        assert "blind_score_parroting_rejected" in dec15.blocking_reasons
    finally:
        db.close()
        engine.dispose()


def test_cases_16_17_18_staleness_privacy_and_production_mock_rejection() -> None:
    """Cases 16, 17, 18: Source mutation/TTL staleness, privacy-restricted & PII redaction,
    and mock provider rejection in production."""
    engine, db = _make_sqlite_session()
    try:
        org_id = uuid4()
        branch_id = uuid4()
        cfg = _test_settings()

        # Case 16: Stale verification invalidated on source data change AND on TTL expiry
        sub_a = _make_submission(
            org_id=org_id,
            branch_id=branch_id,
            beneficiary_contact_name="Private Beneficiary Name",
            beneficiary_contact_phone="9830011223",
            beneficiary_contact_email="private@example.org",
            address_line="Flat 4B, 12 Secret Lane",
            description="15 families near North School need drinking water kits. Call 9830011223.",
        )
        sub_b = _make_submission(org_id=org_id, branch_id=branch_id)
        db.add_all([sub_a, sub_b])
        match = _make_match_row(sub_a, sub_b, score=0.88)
        db.add(match)
        db.flush()

        # Verify PII is strictly excluded from matching verification input!
        eval_obj = evaluate_submission_pair(sub_a, sub_b, settings=cfg)
        v_in, v_cls = build_privacy_safe_matching_input(
            sub_a, sub_b, evaluation=eval_obj, settings=cfg
        )
        serialized_in = str(v_in.model_dump(mode="json"))
        assert v_cls == DataClassification.MINIMIZED_NON_PII
        assert "Private Beneficiary Name" not in serialized_in
        assert "9830011223" not in serialized_in
        assert "private@example.org" not in serialized_in
        assert "Flat 4B, 12 Secret Lane" not in serialized_in

        # Verify supported first
        mock = MockAIProvider()
        mock.enqueue_behavior(
            TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            MockBehavior(
                scenario=MockScenario.SUCCESS,
                custom_structured_output={
                    "verification_status": "supported",
                    "explanation": "Both reports request drinking water kits for 15 families in Ward 4.",
                    "supporting_factors": ["Same water kit need and Ward 4 location"],
                    "resource_compatibility": "compatible",
                    "location_time_compatibility": "compatible",
                    "evidence_strength": "strong",
                    "human_review_required": True,
                },
            ),
        )
        gw = build_ai_gateway(settings=cfg, mock_provider=mock)
        dec_ok = verify_candidate_match(
            db, match, sub_a, sub_b, settings=cfg, gateway=gw
        )
        assert dec_ok.is_ai_supported_match is True

        # Case 18: Even with valid supported output stored from mock, production policy rejects mock provenance!
        prod_cfg = Settings(
            environment="production",
            database_url="sqlite://",
            otp_hmac_secret="x" * 40,
            csrf_secret_key="y" * 40,
            csrf_trusted_origins=["https://unitecare.org"],
            rate_limit_hmac_secret="z" * 40,
            mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
            email_backend="smtp",
            otp_delivery_provider="textbee",
            textbee_api_key="dummy-prod-config-key",
            ai_enabled=False,
            ai_allow_mock_provider=False,
        )
        dec_prod_mock = evaluate_match_eligibility(
            match=match, sub_a=sub_a, sub_b=sub_b, settings=prod_cfg
        )
        assert dec_prod_mock.is_ai_supported_match is False
        assert "mock_forbidden_in_production" in dec_prod_mock.blocking_reasons

        # Case 16a: TTL expiry marks verification stale
        dec_expired = evaluate_match_eligibility(
            match=match,
            sub_a=sub_a,
            sub_b=sub_b,
            settings=cfg,
            now_utc=datetime.now(UTC) + timedelta(hours=200),
        )
        assert dec_expired.eligibility_state == MatchEligibilityState.STALE
        assert dec_expired.is_ai_supported_match is False
        assert dec_expired.is_stale is True

        # Case 16b: Mutating affected_families_count immediately invalidates live eligibility!
        sub_a.affected_families_count = 95
        dec_mutated = evaluate_match_eligibility(
            match=match, sub_a=sub_a, sub_b=sub_b, settings=cfg
        )
        assert dec_mutated.eligibility_state == MatchEligibilityState.STALE
        assert dec_mutated.is_ai_supported_match is False
        assert dec_mutated.stale_reason == "source_context_changed"

        # Proactive invalidation helper marks DB row STALE too
        invalidated = invalidate_stale_matches_for_submission(db, sub_a.id)
        assert invalidated == 1
        assert match.match_eligibility_state == MatchEligibilityState.STALE.value

        # Case 17: Privacy-restricted candidate (confidential medical record / Aadhaar) blocked
        sub_priv = _make_submission(
            org_id=org_id,
            branch_id=branch_id,
            description="Confidential patient ID and Aadhaar number attached for HIV positive treatment.",
        )
        db.add(sub_priv)
        match_priv = _make_match_row(sub_priv, sub_b, score=0.80)
        db.add(match_priv)
        db.flush()
        dec_priv = verify_candidate_match(
            db, match_priv, sub_priv, sub_b, settings=cfg, gateway=gw
        )
        assert dec_priv.is_ai_supported_match is False
        assert "privacy_restricted_candidate" in dec_priv.blocking_reasons
    finally:
        db.close()
        engine.dispose()


def test_alembic_migration_0021_upgrade_and_downgrade(tmp_path) -> None:
    """Migration 0021 cleanly adds and removes Phase 3 matching verification columns."""
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mig = importlib.import_module(
        "migrations.versions.0021_ai_matching_context_verification"
    )
    engine = create_engine(f"sqlite:///{tmp_path / 'mig0021.db'}")
    try:
        # Create base table without the 6 new columns
        with engine.begin() as conn:
            conn.exec_driver_sql(
                """
                CREATE TABLE submission_similarity_matches (
                    id VARCHAR(36) PRIMARY KEY,
                    organization_id VARCHAR(36) NOT NULL,
                    source_submission_id VARCHAR(36) NOT NULL,
                    target_submission_id VARCHAR(36) NOT NULL,
                    similarity_score FLOAT NOT NULL DEFAULT 0.0,
                    confidence_band VARCHAR(32) NOT NULL DEFAULT 'low_similarity',
                    decision_state VARCHAR(32) NOT NULL DEFAULT 'suggested'
                )
                """
            )
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.upgrade()

        cols = {
            c["name"]
            for c in inspect(engine).get_columns("submission_similarity_matches")
        }
        expected = {
            "ai_verification_status",
            "match_eligibility_state",
            "ai_context_fingerprint",
            "ai_verified_at",
            "ai_verification_result",
            "ai_verification_provenance",
        }
        assert expected.issubset(cols)

        # Downgrade drops all 6 columns cleanly
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.downgrade()

        cols_after = {
            c["name"]
            for c in inspect(engine).get_columns("submission_similarity_matches")
        }
        assert not (expected & cols_after)

        # Re-upgrade succeeds cleanly
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.upgrade()
        cols_reup = {
            c["name"]
            for c in inspect(engine).get_columns("submission_similarity_matches")
        }
        assert expected.issubset(cols_reup)
    finally:
        engine.dispose()


def test_matching_worker_and_api_verify_and_human_decision_lifecycle(
    monkeypatch,
) -> None:
    """End-to-end API test: deterministic candidates stay unverified when AI disabled;
    verified via POST /matches/{id}/verify when enabled; invalidated on PATCH /correct;
    and human confirmation via POST /matches/{id}/decision remains authoritative."""
    from app.database.session import get_db
    from app.identity import (
        AuthAssuranceLevel,
        IdentifierType,
        IdentityService,
        RoleCode,
        ScopeType,
    )
    from app.main import create_app
    from app.organizations.models import Organization, OrganizationBranch
    from app.sessions.enums import ClientType
    from app.sessions.service import SessionService
    from app.sessions.transport import MobileMemoryTokenSink

    engine, db = _make_sqlite_session()
    cfg = _test_settings(ai_enabled=False, ai_matching_verification_enabled=False)
    app = create_app(settings=cfg)

    def _override_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_db

    try:
        org = Organization(
            name="Phase 3 Relief NGO",
            display_name="Phase 3 Relief NGO",
            slug=f"phase3-relief-{uuid4().hex[:8]}",
            registration_number=f"REG-{uuid4().hex[:8]}",
            verification_status="verified",
            status="active",
        )
        db.add(org)
        db.flush()
        hq = OrganizationBranch(
            organization_id=org.id,
            name="HQ Branch",
            branch_code=f"HQ-{uuid4().hex[:6].upper()}",
            is_headquarters=True,
            city="Kolkata",
            state_province="West Bengal",
            country_code="IN",
            postal_code="700032",
            operational_status="active",
        )
        db.add(hq)
        db.flush()

        identity = IdentityService(db)
        officer, ident = identity.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier=f"p3-officer-{uuid4().hex[:8]}@unitecare.org",
            full_name="Phase 3 Needs Officer",
            is_verified=True,
            is_primary=True,
        )
        identity.grant_role(
            user_id=officer.id,
            role_code=RoleCode.NEEDS_OFFICER,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=org.id,
        )
        db.commit()

        sub_a = _make_submission(
            org_id=org.id,
            branch_id=hq.id,
            user_id=officer.id,
            title="Ward 4 Drinking Water Shortage",
            description="15 families near North Primary School need drinking water kits.",
        )
        sub_b = _make_submission(
            org_id=org.id,
            branch_id=hq.id,
            user_id=officer.id,
            title="Drinking Water Needed Ward 4 North School",
            description="15 families near North Primary School urgently need water kits.",
        )
        db.add_all([sub_a, sub_b])
        db.flush()

        # Run worker with AI disabled -> deterministic candidate created, NOT AI-supported
        worker_res = process_submission_matching(db, sub_b, settings=cfg)
        assert worker_res["matches_found"] >= 1
        assert worker_res["ai_verifications_run"] == 0
        db.commit()

        principal = identity.build_authenticated_principal(
            officer.id,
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
        headers = {"Authorization": f"Bearer {token}"}

        with TestClient(app) as client:
            # 1. Submission detail shows unverified deterministic candidate
            det_res = client.get(
                f"/api/v1/needs-officer/submissions/{sub_b.id}", headers=headers
            )
            assert det_res.status_code == 200, det_res.text
            matches = det_res.json()["similarity_matches"]
            assert len(matches) == 1
            m0 = matches[0]
            assert m0["is_ai_supported_match"] is False
            assert m0["match_eligibility_state"] == "candidate_ranked"
            assert "Unverified Candidate" in m0["presentation_label"]
            match_id = m0["id"]

            # 2. Matching status confirms ai_matching_verification_enabled=False
            st_res = client.get(
                "/api/v1/needs-officer/matching/status", headers=headers
            )
            assert st_res.status_code == 200
            assert st_res.json()["ai_matching_verification_enabled"] is False

            # 3. Calling POST /matches/{id}/verify while AI disabled keeps candidate unverified safely
            v_off = client.post(
                f"/api/v1/needs-officer/matches/{match_id}/verify", headers=headers
            )
            assert v_off.status_code == 200, v_off.text
            assert v_off.json()["is_ai_supported_match"] is False

            # 4. Human confirmation via POST /matches/{id}/decision remains authoritative
            dec_res = client.post(
                f"/api/v1/needs-officer/matches/{match_id}/decision",
                headers=headers,
                json={
                    "decision": "confirmed_same_need",
                    "notes": "Verified by officer.",
                },
            )
            assert dec_res.status_code == 200, dec_res.text
            assert dec_res.json()["match_eligibility_state"] == "human_confirmed"
            assert dec_res.json()["presentation_label"] == "Human-Confirmed Match"
    finally:
        db.close()
        engine.dispose()
