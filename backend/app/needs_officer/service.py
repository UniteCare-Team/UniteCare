"""Application service implementing all WP7 Needs Officer Workspace workflows (Cases A–G)."""

from __future__ import annotations

import base64
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.ai.enums import ClusterEligibilityState
from app.core.config import Settings, get_settings
from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import IdentifierType
from app.identity.service import IdentityService
from app.needs.enums import (
    CollaborationStatus,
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
from app.needs.models import CommunityNeed, NeedCollaboration, NeedLifecycleAuditLog
from app.needs.schemas import (
    CollaborationReviewRequest,
    NeedAuditLogEntryResponse,
    NeedCollaborationResponse,
    NeedEvidenceAttachmentSummary,
    NeedReviewFlagItem,
    ResourceRequirementSchema,
)
from app.needs.service import NeedsService
from app.needs_officer.authorization import (
    NeedsOfficerActorContext,
    NeedsOfficerAuthorizationResolver,
    enforce_approval_queue_access,
    enforce_entity_scope,
    enforce_officer_workspace_access,
    enforce_policy_manage_access,
    enforce_policy_read_access,
    enforce_unrestricted,
    resolve_branch_filter,
    resolve_branch_for_write,
)
from app.needs_officer.catalog import (
    CATEGORY_SKILL_GROUPS,
    RESOURCE_CATALOG_VERSION,
    SKILL_CATALOG_DEFINITIONS,
    compute_resource_catalog_fingerprint,
    get_allowed_skills_for_category,
    get_verified_resource_catalog,
    validate_and_normalize_skills,
)
from app.needs_officer.enums import (
    AssessmentGroupStatus,
    AssistanceType,
    AttachmentKind,
    AuditEntityType,
    ClinicalReviewStatus,
    CollaborationRequestStatus,
    DuplicateReviewState,
    FieldSubmissionStatus,
    GroupOrigin,
    GroupSubmissionRelation,
    MatchingJobStatus,
    MatchingStatus,
    NeedApprovalDecision,
    NeedSourceLinkType,
    SimilarityConfidenceBand,
    SimilarityDecisionState,
    SubmissionVerificationState,
    WorkflowStage,
)
from app.needs_officer.exceptions import (
    NeedsOfficerAuthorizationError,
    NeedsOfficerConflictError,
    NeedsOfficerNotFoundError,
    NeedsOfficerValidationError,
)
from app.needs_officer.intake import extract_intake_fields
from app.needs_officer.matching import normalize_pin_code
from app.needs_officer.matching_worker import (
    enqueue_matching_job,
    reconcile_stale_matching_jobs,
)
from app.needs_officer.models import (
    AssessmentGroup,
    AssessmentGroupSubmission,
    FieldSubmission,
    FieldSubmissionAttachment,
    NeedApprovalRecord,
    NeedCollaborationRequest,
    NeedsOfficerAuditLog,
    NeedSourceSubmission,
    NgoNeedApprovalPolicy,
    SimilarityMatchingJob,
    SubmissionSimilarityMatch,
    SubmissionVerificationLog,
)
from app.needs_officer.repository import NeedsOfficerRepository
from app.needs_officer.schemas import (
    AiFieldDecision,
    AiSourceReportReference,
    ApprovalDetailResponse,
    ApprovalQueueItem,
    ApprovalQueueListResponse,
    ApprovedNeedFollowUpUpdateRequest,
    ApprovedNeedLinkedCollaborationSummary,
    ApprovedNeedListItem,
    ApprovedNeedsListResponse,
    AssessmentGroupAddSubmissionRequest,
    AssessmentGroupCreateRequest,
    AssessmentGroupDeleteResponse,
    AssessmentGroupDetailResponse,
    AssessmentGroupFinalizeRequest,
    AssessmentGroupListItem,
    AssessmentGroupListResponse,
    AssessmentGroupMemberSubmission,
    AssessmentGroupMergeRequest,
    AssessmentGroupMoveSubmissionRequest,
    AssessmentGroupReviewRequest,
    AssessmentGroupSplitRequest,
    AssessmentGroupUpdateRequest,
    AssessmentGroupUpdateSubmissionRequest,
    AttachmentMetadataResponse,
    AttachmentUploadRequest,
    AuditLogItemResponse,
    CategorySkillsCatalogResponse,
    CategorySkillsReferenceItem,
    CollaborationRequestCompleteInput,
    CollaborationRequestCreateInput,
    CollaborationRequestDetailResponse,
    CollaborationRequestIssueInput,
    CollaborationRequestListItem,
    CollaborationRequestListResponse,
    ContactVerificationLogItem,
    DomainVerificationData,
    DuplicateCandidateItem,
    FieldSubmissionCreateRequest,
    FieldSubmissionDetailResponse,
    FieldSubmissionListItem,
    FieldSubmissionListResponse,
    GroupConflictItem,
    GroupConflictValueItem,
    InventoryAssistanceResponse,
    InventoryCatalogItemResponse,
    InventoryCatalogKitComponentResponse,
    InventoryCatalogKitResponse,
    InventoryCatalogResponse,
    InventoryCommitmentSnapshotItemResponse,
    InventoryIncompatibleEntryResponse,
    InventoryRecommendedEntryResponse,
    InventoryRecommendRequest,
    LinkedAssessmentGroupSummary,
    MatchingEngineStatusResponse,
    MatchingReconcileResponse,
    MultilingualTranslateRequest,
    MultilingualTranslateResponse,
    NeedApprovalDecisionRequest,
    NeedApprovalRecordResponse,
    NeedApprovalSensitivityUpdateRequest,
    NeedDraftAiAssistRequest,
    NeedDraftAiAssistResponse,
    NeedDraftCreateRequest,
    NeedDraftDetailResponse,
    NeedDraftListItem,
    NeedDraftListResponse,
    NeedDraftUpdateRequest,
    NeedIntakeAiExtractRequest,
    NeedIntakeAiExtractResponse,
    NeedRequestAcceptInput,
    NeedRequestAcceptResponse,
    NeedRequestInquiryInput,
    NeedRequestInvalidInput,
    NgoNeedApprovalPolicyResponse,
    NgoNeedApprovalPolicyUpdateRequest,
    OfficerBranchOption,
    OfficerContextResponse,
    OfficerNeedRequestDetailResponse,
    OfficerNeedRequestListItem,
    OfficerNeedRequestListResponse,
    OfficerOverviewResponse,
    OverviewCountsResponse,
    OverviewPriorityItem,
    SimilarityMatchDecisionRequest,
    SimilarityMatchItem,
    SkillCatalogCategoryItem,
    SkillReferenceItem,
    SkillRequirementSchema,
    SourceSubmissionSummary,
    SubmissionClarificationRequest,
    SubmissionClarificationResponseInput,
    SubmissionClinicalReviewRequest,
    SubmissionContactLogCreateRequest,
    SubmissionCorrectionRequest,
    SubmissionDuplicateRequest,
    SubmissionDuplicateReviewRequest,
    SubmissionIntakeExtractRequest,
    SubmissionIntakeExtractResponse,
    SubmissionLinkNeedRequest,
    SubmissionRejectRequest,
    SubmissionReviewNotesUpdate,
    SubmissionStartReviewRequest,
    SubmissionUnderstandRequest,
    SubmissionVerificationUpdateRequest,
    SubmissionWorkOrderApproveRequest,
    TranslationCapabilitiesResponse,
    TranslationLanguageInfoResponse,
    WorkOrderCheckItem,
    WorkOrderReadinessResponse,
    WorkOrderSummaryResponse,
)
from app.onboarding.storage import BaseFileStorage, StorageValidationError
from app.organizations.models import Organization

logger = logging.getLogger("unitecare.needs_officer")

_URGENCY_RANK = {
    NeedUrgency.CRITICAL.value: 0,
    NeedUrgency.HIGH.value: 1,
    NeedUrgency.MEDIUM.value: 2,
    NeedUrgency.LOW.value: 3,
}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _short_desc(text_val: str, max_len: int = 160) -> str:
    cleaned = " ".join((text_val or "").split())
    if len(cleaned) <= max_len:
        return cleaned
    return f"{cleaned[: max_len - 1].rstrip()}…"


_FOOD_KEYWORDS = (
    "food",
    "ration",
    "rice",
    "dal",
    "lentil",
    "meal",
    "nutrition",
    "hunger",
    "kitchen",
    "flour",
    "infant formula",
)
_MEDICAL_KEYWORDS = (
    "medical",
    "medicine",
    "clinic",
    "hospital",
    "doctor",
    "health",
    "prescription",
    "insulin",
    "dialysis",
    "ambulance",
    "diagnostics",
    "oxygen",
)


def _infer_submission_category(title: str, description: str) -> NeedCategory:
    combined = f"{title} {description}".lower()
    if any(kw in combined for kw in _MEDICAL_KEYWORDS):
        return NeedCategory.HEALTHCARE
    if any(kw in combined for kw in _FOOD_KEYWORDS):
        return NeedCategory.FOOD_AND_NUTRITION
    return NeedCategory.OTHER


def _tokenize(text_val: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{4,}", (text_val or "").lower())}


def _beneficiary_alias(sub: FieldSubmission) -> str:
    suffix = str(sub.id).split("-")[0].upper()
    if sub.affected_families_count and sub.affected_families_count > 1:
        return f"Community Group #{suffix} ({sub.affected_families_count} families)"
    if sub.affected_people_count and sub.affected_people_count > 1:
        return f"Beneficiary Group #{suffix} ({sub.affected_people_count} people)"
    return f"Beneficiary Case #{suffix}"


def _parse_domain_verification_data(
    raw: dict[str, Any] | None,
) -> DomainVerificationData:
    if not raw:
        return DomainVerificationData()
    try:
        return DomainVerificationData.model_validate(raw)
    except ValidationError, ValueError, TypeError:
        return DomainVerificationData()


_URGENCY_SEVERITY_WEIGHT: dict[str, int] = {
    NeedUrgency.CRITICAL.value: 4,
    NeedUrgency.HIGH.value: 3,
    NeedUrgency.MEDIUM.value: 2,
    NeedUrgency.LOW.value: 1,
}

_FORBIDDEN_AI_PROVENANCE_KEYS = (
    "phone",
    "email",
    "beneficiary_contact",
    "password",
    "token",
    "secret",
    "api_key",
    "gov_id",
    "document",
)


def _sanitize_ai_provenance(value: Any) -> Any:
    """Recursively strip private contact/credential keys before persisting AI provenance."""
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if any(bad in key_lower for bad in _FORBIDDEN_AI_PROVENANCE_KEYS):
                continue
            sanitized[str(k)] = _sanitize_ai_provenance(v)
        return sanitized
    if isinstance(value, list):
        return [_sanitize_ai_provenance(item) for item in value[:50]]
    if isinstance(value, str):
        return value[:1000]
    return value


def _derive_group_operational_summary(
    links: list[AssessmentGroupSubmission],
    *,
    scan_pool: list[FieldSubmission] | None = None,
    user_names: dict[UUID, str] | None = None,
) -> tuple[
    NeedCategory,
    list[NeedCategory],
    NeedUrgency,
    int,
    int,
    int,
    int,
]:
    """Compute category, priority, duplicate-review state, and new-report counts for a group."""
    confirmed_dups = 0
    pending_dups = 0
    new_count = 0
    active_subs: list[FieldSubmission] = []
    all_subs: list[FieldSubmission] = []

    for lnk in links:
        sub = lnk.submission
        if sub is None:
            continue
        all_subs.append(sub)
        is_confirmed_dup = (
            lnk.relation_type == GroupSubmissionRelation.DUPLICATE.value
            or sub.status == FieldSubmissionStatus.DUPLICATE_LINKED.value
            or sub.duplicate_review_state == DuplicateReviewState.MERGED.value
        )
        if is_confirmed_dup:
            confirmed_dups += 1
        elif (
            scan_pool is not None
            and user_names is not None
            and (
                sub.duplicate_review_state or DuplicateReviewState.PENDING_REVIEW.value
            )
            == DuplicateReviewState.PENDING_REVIEW.value
            and len(_find_duplicate_candidates_for_sub(sub, scan_pool, user_names)) > 0
        ):
            pending_dups += 1

        if sub.status == FieldSubmissionStatus.SUBMITTED.value:
            new_count += 1

        if (
            not is_confirmed_dup
            and lnk.relation_type != GroupSubmissionRelation.KEPT_SEPARATE.value
        ):
            active_subs.append(sub)

    target_subs = active_subs or all_subs
    if not target_subs:
        return (
            NeedCategory.OTHER,
            [],
            NeedUrgency.MEDIUM,
            0,
            confirmed_dups,
            pending_dups,
            new_count,
        )

    cat_counts: dict[str, int] = {}
    ordered_cats: list[NeedCategory] = []
    highest_urg = NeedUrgency.LOW
    max_score = 0
    for s in target_subs:
        c_val = s.category or NeedCategory.OTHER.value
        cat_counts[c_val] = cat_counts.get(c_val, 0) + 1
        c_enum = NeedCategory(c_val)
        if c_enum not in ordered_cats:
            ordered_cats.append(c_enum)
        u_enum = NeedUrgency(s.urgency or NeedUrgency.MEDIUM.value)
        if _URGENCY_SEVERITY_WEIGHT.get(u_enum.value, 0) > _URGENCY_SEVERITY_WEIGHT.get(
            highest_urg.value, 0
        ):
            highest_urg = u_enum
        sub_score, _, _ = _compute_triage_priority(s)
        max_score = max(max_score, sub_score)

    # Dominant category (tie-broken by first non-'other' primary/active report)
    primary_cat_val = max(
        cat_counts.keys(),
        key=lambda c: (cat_counts[c], 1 if c != NeedCategory.OTHER.value else 0),
    )
    return (
        NeedCategory(primary_cat_val),
        ordered_cats,
        highest_urg,
        max_score,
        confirmed_dups,
        pending_dups,
        new_count,
    )


def _compute_triage_priority(
    sub: FieldSubmission,
    *,
    now: datetime | None = None,
) -> tuple[int, str, list[str]]:
    """Compute operational triage priority combining urgency, actionability, scale, and wait time.

    Never relies purely on submission timestamp and never auto-elevates all medical cases to Critical.
    """
    ref_now = now or _utcnow()
    reasons: list[str] = []
    urgency_val = sub.urgency
    if urgency_val == NeedUrgency.CRITICAL.value:
        score = 50
        reasons.append("Critical urgency reported")
    elif urgency_val == NeedUrgency.HIGH.value:
        score = 30
        reasons.append("High urgency reported")
    elif urgency_val == NeedUrgency.MEDIUM.value:
        score = 15
    else:
        score = 0

    if sub.status in (
        FieldSubmissionStatus.SUBMITTED.value,
        FieldSubmissionStatus.UNDER_REVIEW.value,
    ):
        score += 20
    elif sub.status == FieldSubmissionStatus.CLARIFICATION_REQUIRED.value:
        score += 10
        reasons.append("Awaiting clarification response")
    else:
        score -= 40

    if sub.clinical_review_status in (
        ClinicalReviewStatus.REQUESTED.value,
        ClinicalReviewStatus.IN_REVIEW.value,
    ):
        score += 8
        reasons.append("Clinical review pending")

    people = sub.affected_people_count or 0
    families = sub.affected_families_count or 0
    if people >= 50 or families >= 15:
        score += 12
        reasons.append("Large affected household scale")
    elif people >= 10 or families >= 3:
        score += 6
        reasons.append("Multi-household impact")

    submitted_at = _ensure_utc(sub.submitted_at) or ref_now
    hours_waiting = max(0.0, (ref_now - submitted_at).total_seconds() / 3600.0)
    age_boost = min(10, int(hours_waiting // 4))
    score += age_boost

    if (
        sub.verification_state == SubmissionVerificationState.VERIFIED.value
        and sub.status != FieldSubmissionStatus.PROCESSED.value
    ):
        score += 6
        reasons.append("Verified and ready for work order")

    if score >= 65:
        label = "Immediate"
    elif score >= 45:
        label = "High Priority"
    elif score >= 25:
        label = "Standard"
    else:
        label = "Routine"
    return score, label, reasons


def _compute_workflow_stage(sub: FieldSubmission) -> WorkflowStage:
    if (
        sub.status == FieldSubmissionStatus.PROCESSED.value
        or sub.linked_need_id is not None
        or sub.verification_state == SubmissionVerificationState.VERIFIED.value
    ):
        return WorkflowStage.WORK_ORDER
    if (
        sub.duplicate_review_state != DuplicateReviewState.PENDING_REVIEW.value
        or sub.verification_state
        in (
            SubmissionVerificationState.IN_PROGRESS.value,
            SubmissionVerificationState.CLARIFICATION_REQUESTED.value,
            SubmissionVerificationState.REJECTED.value,
        )
        or sub.status == FieldSubmissionStatus.CLARIFICATION_REQUIRED.value
    ):
        return WorkflowStage.VERIFICATION
    if sub.status in (
        FieldSubmissionStatus.UNDER_REVIEW.value,
        FieldSubmissionStatus.DUPLICATE_LINKED.value,
    ):
        return WorkflowStage.DUPLICATE_REVIEW
    return WorkflowStage.INCOMING_TRIAGE


def _find_duplicate_candidates_for_sub(
    sub: FieldSubmission,
    pool: list[FieldSubmission],
    user_names: dict[UUID, str],
) -> list[DuplicateCandidateItem]:
    sub_tokens = _tokenize(f"{sub.title} {sub.description}")
    sub_city = (sub.city or "").strip().lower()
    sub_loc = (sub.locality or "").strip().lower()
    sub_ts = _ensure_utc(sub.submitted_at) or _utcnow()

    matches: list[DuplicateCandidateItem] = []
    for cand in pool:
        if cand.id == sub.id:
            continue
        if cand.duplicate_of_submission_id == sub.id:
            continue
        if cand.status == FieldSubmissionStatus.REJECTED.value:
            continue

        reasons: list[str] = []
        cand_city = (cand.city or "").strip().lower()
        cand_loc = (cand.locality or "").strip().lower()
        cand_ts = _ensure_utc(cand.submitted_at) or _utcnow()

        same_city = bool(sub_city and cand_city and sub_city == cand_city)
        same_loc = bool(sub_loc and cand_loc and sub_loc == cand_loc)
        same_cat = (
            sub.category == cand.category and sub.category != NeedCategory.OTHER.value
        )
        within_window = (
            abs((sub_ts - cand_ts).total_seconds())
            <= timedelta(days=14).total_seconds()
        )
        shared_tokens = sub_tokens & _tokenize(f"{cand.title} {cand.description}")

        if same_city and same_loc:
            reasons.append(f"Same city & locality ({cand.locality or cand.city})")
        elif same_city and same_cat and within_window:
            reasons.append(f"Same domain & city within 14 days ({cand.city})")
        elif same_city and len(shared_tokens) >= 2:
            reasons.append(
                f"Same city with overlapping terms ({', '.join(sorted(shared_tokens)[:3])})"
            )

        if not reasons:
            continue

        if same_cat and "Same domain" not in reasons[0]:
            reasons.append(f"Same domain ({cand.category.replace('_', ' ').title()})")
        if len(shared_tokens) >= 2 and "overlapping terms" not in reasons[0]:
            reasons.append(f"Matching keywords: {', '.join(sorted(shared_tokens)[:3])}")

        matches.append(
            DuplicateCandidateItem(
                id=cand.id,
                title=cand.title,
                status=FieldSubmissionStatus(cand.status),
                category=NeedCategory(cand.category),
                urgency=NeedUrgency(cand.urgency),
                locality=cand.locality,
                city=cand.city,
                affected_people_count=cand.affected_people_count,
                affected_families_count=cand.affected_families_count,
                submitter_name=user_names.get(
                    cand.submitted_by_user_id, "Field Worker"
                ),
                submitter_role=cand.submitter_role,
                submitted_at=cand_ts,
                match_reasons=reasons,
            )
        )
    return matches[:10]


class NeedsOfficerService:
    """Orchestrates the restricted WP7 Needs Officer Workspace inside the NGO Portal."""

    def __init__(
        self,
        session: Session,
        *,
        storage: BaseFileStorage | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._repo = NeedsOfficerRepository(session)
        self._authz = NeedsOfficerAuthorizationResolver(session)
        self._identity = IdentityService(session)
        self._storage = storage
        self._settings = settings
        self.pending_matching_job_ids: list[UUID] = []

    def _count_suggested_matches(self, submission_id: UUID) -> int:
        return int(
            self._session.scalar(
                select(func.count(SubmissionSimilarityMatch.id)).where(
                    or_(
                        SubmissionSimilarityMatch.source_submission_id == submission_id,
                        SubmissionSimilarityMatch.target_submission_id == submission_id,
                    ),
                    SubmissionSimilarityMatch.decision_state
                    == SimilarityDecisionState.SUGGESTED.value,
                )
            )
            or 0
        )

    def _build_similarity_match_item(
        self,
        r: SubmissionSimilarityMatch,
        *,
        src_sub: FieldSubmission | None,
        tgt_sub: FieldSubmission | None,
        other: FieldSubmission,
    ) -> SimilarityMatchItem:
        from app.needs_officer.matching_verification import evaluate_match_eligibility

        cfg = get_settings()
        if src_sub is not None and tgt_sub is not None:
            decision = evaluate_match_eligibility(
                match=r,
                sub_a=src_sub,
                sub_b=tgt_sub,
                settings=cfg,
            )
            eligibility_state = decision.eligibility_state.value
            is_ai_supported = decision.is_ai_supported_match
            presentation_label = decision.presentation_label
            human_review_req = decision.human_review_required
            is_stale = decision.is_stale
            validated = decision.validated_output
        else:
            eligibility_state = r.match_eligibility_state or "candidate_ranked"
            is_ai_supported = False
            presentation_label = "Unverified Candidate (Deterministic)"
            human_review_req = True
            is_stale = False
            validated = None

        return SimilarityMatchItem(
            id=r.id,
            source_submission_id=r.source_submission_id,
            target_submission_id=r.target_submission_id,
            other_submission_id=other.id,
            other_submission_title=other.title,
            other_submission_locality=other.locality,
            other_submission_pin_code=other.pin_code,
            other_submission_landmark=other.landmark,
            other_submission_category=NeedCategory(
                other.category or NeedCategory.OTHER.value
            ),
            other_submission_urgency=NeedUrgency(
                other.urgency or NeedUrgency.MEDIUM.value
            ),
            other_submission_status=FieldSubmissionStatus(other.status),
            other_submitted_at=_ensure_utc(other.submitted_at),
            target_group_id=r.target_group_id,
            similarity_score=r.similarity_score,
            confidence_band=SimilarityConfidenceBand(r.confidence_band),
            layer_scores=r.layer_scores or {},
            explanations=list(r.explanations or []),
            conflicts=list(r.conflicts or []),
            decision_state=SimilarityDecisionState(r.decision_state),
            decided_at=_ensure_utc(r.decided_at),
            decision_notes=r.decision_notes,
            match_eligibility_state=eligibility_state,
            is_ai_supported_match=is_ai_supported,
            presentation_label=presentation_label,
            human_review_required=human_review_req,
            ai_verification_status=r.ai_verification_status,
            ai_verification_stale=is_stale,
            ai_verified_at=_ensure_utc(r.ai_verified_at),
            ai_verification_explanation=(
                validated.explanation if validated and not is_stale else None
            ),
            ai_supporting_factors=(
                list(validated.supporting_factors) if validated and not is_stale else []
            ),
            ai_conflicting_signals=(
                list(validated.conflicting_signals)
                if validated and not is_stale
                else []
            ),
            ai_limitations=(
                list(validated.limitations) if validated and not is_stale else []
            ),
            ai_missing_context=(
                list(validated.missing_context) if validated and not is_stale else []
            ),
            ai_evidence_strength=(
                validated.evidence_strength.value
                if validated and validated.evidence_strength and not is_stale
                else None
            ),
            ai_verification_provenance=r.ai_verification_provenance,
        )

    def _serialize_similarity_matches(
        self, submission_id: UUID
    ) -> list[SimilarityMatchItem]:
        rows = list(
            self._session.scalars(
                select(SubmissionSimilarityMatch)
                .where(
                    or_(
                        SubmissionSimilarityMatch.source_submission_id == submission_id,
                        SubmissionSimilarityMatch.target_submission_id == submission_id,
                    )
                )
                .order_by(SubmissionSimilarityMatch.similarity_score.desc())
                .limit(25)
            ).all()
        )
        if not rows:
            return []
        all_sub_ids = (
            {submission_id}
            | {r.source_submission_id for r in rows}
            | {r.target_submission_id for r in rows}
        )
        subs_map = {
            s.id: s
            for s in self._session.scalars(
                select(FieldSubmission).where(FieldSubmission.id.in_(all_sub_ids))
            ).all()
        }
        items: list[SimilarityMatchItem] = []
        for r in rows:
            other_id = (
                r.target_submission_id
                if r.source_submission_id == submission_id
                else r.source_submission_id
            )
            other = subs_map.get(other_id)
            if other is None:
                continue
            items.append(
                self._build_similarity_match_item(
                    r,
                    src_sub=subs_map.get(r.source_submission_id),
                    tgt_sub=subs_map.get(r.target_submission_id),
                    other=other,
                )
            )
        return items

    def _serialize_finalized_group_alerts(
        self, group_id: UUID
    ) -> list[SimilarityMatchItem]:
        rows = list(
            self._session.scalars(
                select(SubmissionSimilarityMatch)
                .where(
                    SubmissionSimilarityMatch.target_group_id == group_id,
                    SubmissionSimilarityMatch.decision_state
                    == SimilarityDecisionState.SUGGESTED.value,
                )
                .order_by(SubmissionSimilarityMatch.similarity_score.desc())
                .limit(20)
            ).all()
        )
        if not rows:
            return []
        sub_ids = {r.source_submission_id for r in rows} | {
            r.target_submission_id for r in rows
        }
        subs_map = {
            s.id: s
            for s in self._session.scalars(
                select(FieldSubmission).where(FieldSubmission.id.in_(sub_ids))
            ).all()
        }
        member_ids = {
            lnk.submission_id
            for lnk in self._session.scalars(
                select(AssessmentGroupSubmission).where(
                    AssessmentGroupSubmission.group_id == group_id
                )
            ).all()
        }
        items: list[SimilarityMatchItem] = []
        for r in rows:
            new_id = (
                r.source_submission_id
                if r.source_submission_id not in member_ids
                else r.target_submission_id
            )
            other = subs_map.get(new_id)
            if other is None:
                continue
            items.append(
                self._build_similarity_match_item(
                    r,
                    src_sub=subs_map.get(r.source_submission_id),
                    tgt_sub=subs_map.get(r.target_submission_id),
                    other=other,
                )
            )
        return items

    # ------------------------------------------------------------------
    # Internal Helpers
    # ------------------------------------------------------------------

    def _record_audit(
        self,
        *,
        ctx: NeedsOfficerActorContext,
        entity_type: AuditEntityType,
        entity_id: UUID,
        action: str,
        branch_id: UUID | None = None,
        from_status: str | None = None,
        to_status: str | None = None,
        reason: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        assert ctx.organization_id is not None
        self._repo.add_audit_log(
            NeedsOfficerAuditLog(
                organization_id=ctx.organization_id,
                branch_id=branch_id,
                entity_type=entity_type.value,
                entity_id=entity_id,
                action=action,
                from_status=from_status,
                to_status=to_status,
                actor_user_id=ctx.principal.user_id,
                actor_role=ctx.primary_actor_role,
                reason=reason,
                details=details,
            )
        )

    def _serialize_audit_logs(
        self, logs: list[NeedsOfficerAuditLog]
    ) -> list[AuditLogItemResponse]:
        actor_ids = {log.actor_user_id for log in logs}
        names = self._repo.load_user_names(actor_ids)
        return [
            AuditLogItemResponse(
                id=log.id,
                entity_type=AuditEntityType(log.entity_type),
                entity_id=log.entity_id,
                action=log.action,
                from_status=log.from_status,
                to_status=log.to_status,
                actor_user_id=log.actor_user_id,
                actor_name=names.get(log.actor_user_id, "Officer"),
                actor_role=log.actor_role,
                reason=log.reason,
                details=log.details,
                created_at=_ensure_utc(log.created_at) or _utcnow(),
            )
            for log in logs
        ]

    def _get_or_default_policy(self, organization_id: UUID) -> NgoNeedApprovalPolicy:
        policy = self._repo.get_approval_policy(organization_id)
        if policy is not None:
            return policy
        return NgoNeedApprovalPolicy(
            organization_id=organization_id,
            ordinary_required_approvers=1,
            sensitive_required_approvers=2,
            require_additional_approval_for_critical=True,
            high_manpower_threshold=25,
            allow_ngo_admin_additional_approval=True,
            allow_self_approval_ordinary=True,
        )

    def _evaluate_policy_for_need(
        self, policy: NgoNeedApprovalPolicy, need: CommunityNeed
    ) -> tuple[int, str, str]:
        """Return (required_approvers_count, policy_code, human_policy_label).

        Authoritative sensitivity-based approval rule:
        - Not sensitive (any urgency, including critical): one authorized officer.
        - Sensitive (any urgency, including low): two independent authorized officers.
        """
        del policy
        if bool(need.is_sensitive_or_high_impact):
            return (
                2,
                "two_step_sensitive",
                "Sensitive need — two independent officer approvals required.",
            )
        return (
            1,
            "standard_single_officer",
            "Standard verification — one officer approval required.",
        )

    def _compute_missing_required_fields(self, need: CommunityNeed) -> list[str]:
        missing: list[str] = []
        if not need.title or len(need.title.strip()) < 3:
            missing.append("title")
        if not need.description or len(need.description.strip()) < 10:
            missing.append("description")
        if not (
            (need.address_line and need.address_line.strip())
            or (need.locality and need.locality.strip())
        ):
            missing.append("address_line")
        if not need.city or len(need.city.strip()) < 2:
            missing.append("city")
        if not need.state_province or len(need.state_province.strip()) < 2:
            missing.append("state_province")
        if not need.urgency:
            missing.append("urgency")
        if not need.category:
            missing.append("category")
        if need.manpower_required and (
            need.min_manpower_required is None or need.min_manpower_required < 1
        ):
            missing.append("min_manpower_required")
        has_contact_name = bool(need.contact_name and need.contact_name.strip())
        has_contact_channel = bool(
            (need.contact_phone and need.contact_phone.strip())
            or (need.contact_email and need.contact_email.strip())
        )
        if not (has_contact_name and has_contact_channel):
            missing.append("contact_details")
        return missing

    def _compute_group_conflicts(
        self, links: list[AssessmentGroupSubmission]
    ) -> list[GroupConflictItem]:
        """Detect differing source submission values without silently merging or summing."""
        active_links = [
            lnk
            for lnk in links
            if lnk.relation_type
            not in (
                GroupSubmissionRelation.DUPLICATE.value,
                GroupSubmissionRelation.KEPT_SEPARATE.value,
            )
            and lnk.submission is not None
            and lnk.submission.status != FieldSubmissionStatus.DUPLICATE_LINKED.value
        ]
        if len(active_links) < 2:
            return []

        conflicts: list[GroupConflictItem] = []

        # Affected families conflict check
        family_entries = [
            (lnk.submission, lnk.submission.affected_families_count)
            for lnk in active_links
            if lnk.submission.affected_families_count is not None
        ]
        if len({val for _, val in family_entries}) > 1:
            conflicts.append(
                GroupConflictItem(
                    field_name="affected_families_count",
                    label="Affected Families",
                    values=[
                        GroupConflictValueItem(
                            submission_id=sub.id,
                            submission_title=sub.title,
                            value=f"{val} families",
                        )
                        for sub, val in family_entries
                    ],
                )
            )

        # Affected people conflict check
        people_entries = [
            (lnk.submission, lnk.submission.affected_people_count)
            for lnk in active_links
            if lnk.submission.affected_people_count is not None
        ]
        if len({val for _, val in people_entries}) > 1:
            conflicts.append(
                GroupConflictItem(
                    field_name="affected_people_count",
                    label="Affected People",
                    values=[
                        GroupConflictValueItem(
                            submission_id=sub.id,
                            submission_title=sub.title,
                            value=f"{val} people",
                        )
                        for sub, val in people_entries
                    ],
                )
            )

        # Urgency conflict check
        urgency_entries = [
            (lnk.submission, lnk.submission.urgency) for lnk in active_links
        ]
        if len({val for _, val in urgency_entries}) > 1:
            conflicts.append(
                GroupConflictItem(
                    field_name="urgency",
                    label="Reported Urgency",
                    values=[
                        GroupConflictValueItem(
                            submission_id=sub.id,
                            submission_title=sub.title,
                            value=val.replace("_", " ").title(),
                        )
                        for sub, val in urgency_entries
                    ],
                )
            )

        return conflicts

    def _serialize_submission_list_item(
        self,
        sub: FieldSubmission,
        user_names: dict[UUID, str],
        branch_names: dict[UUID, str],
        att_counts: dict[UUID, int],
        *,
        geo_counts: dict[UUID, int] | None = None,
        contact_counts: dict[UUID, int] | None = None,
        dup_counts: dict[UUID, int] | None = None,
        group_links: dict[UUID, list[tuple[UUID, str]]] | None = None,
    ) -> FieldSubmissionListItem:
        score, label, reasons = _compute_triage_priority(sub)
        linked_groups = [
            LinkedAssessmentGroupSummary(id=gid, title=gtitle)
            for gid, gtitle in (group_links or {}).get(sub.id, [])
        ]
        return FieldSubmissionListItem(
            id=sub.id,
            title=sub.title,
            short_description=_short_desc(sub.description),
            submitter_user_id=sub.submitted_by_user_id,
            submitter_name=user_names.get(sub.submitted_by_user_id, "Field Worker"),
            submitter_role=sub.submitter_role,
            submitter_membership_ref=sub.submitter_membership_ref,
            branch_id=sub.branch_id,
            branch_name=branch_names.get(sub.branch_id) if sub.branch_id else None,
            locality=sub.locality,
            pin_code=sub.pin_code,
            ward_or_gp=sub.ward_or_gp,
            landmark=sub.landmark,
            city=sub.city,
            district=sub.district,
            state_province=sub.state_province,
            affected_people_count=sub.affected_people_count,
            affected_families_count=sub.affected_families_count,
            beneficiary_family_info=sub.beneficiary_family_info,
            urgency=NeedUrgency(sub.urgency),
            status=FieldSubmissionStatus(sub.status),
            category=NeedCategory(sub.category or NeedCategory.OTHER.value),
            matching_status=MatchingStatus(
                sub.matching_status or MatchingStatus.PENDING.value
            ),
            matching_updated_at=_ensure_utc(sub.matching_updated_at),
            suggested_match_count=self._count_suggested_matches(sub.id),
            verification_state=SubmissionVerificationState(
                sub.verification_state or SubmissionVerificationState.UNVERIFIED.value
            ),
            duplicate_review_state=DuplicateReviewState(
                sub.duplicate_review_state or DuplicateReviewState.PENDING_REVIEW.value
            ),
            clinical_review_status=ClinicalReviewStatus(
                sub.clinical_review_status or ClinicalReviewStatus.NOT_REQUIRED.value
            ),
            workflow_stage=_compute_workflow_stage(sub),
            triage_priority_score=score,
            triage_priority_label=label,
            triage_reasons=reasons,
            attachment_count=att_counts.get(sub.id, 0),
            geo_attachment_count=(geo_counts or {}).get(sub.id, 0),
            contact_log_count=(contact_counts or {}).get(sub.id, 0),
            potential_duplicate_count=(dup_counts or {}).get(sub.id, 0),
            beneficiary_alias=_beneficiary_alias(sub),
            is_follow_up=sub.is_follow_up,
            linked_need_id=sub.linked_need_id,
            source_community_need_id=sub.source_community_need_id,
            duplicate_of_submission_id=sub.duplicate_of_submission_id,
            assessment_groups=linked_groups,
            submitted_at=_ensure_utc(sub.submitted_at) or _utcnow(),
            updated_at=_ensure_utc(sub.updated_at) or _utcnow(),
        )

    def _serialize_attachment(
        self, att: FieldSubmissionAttachment
    ) -> AttachmentMetadataResponse:
        base_url = f"/api/v1/needs-officer/submissions/{att.submission_id}/attachments/{att.id}/download"
        return AttachmentMetadataResponse(
            id=att.id,
            submission_id=att.submission_id,
            attachment_kind=AttachmentKind(att.attachment_kind),
            file_name=att.file_name,
            mime_type=att.mime_type,
            file_size_bytes=att.file_size_bytes,
            checksum_sha256=att.checksum_sha256,
            caption=att.caption,
            geo_latitude=att.geo_latitude,
            geo_longitude=att.geo_longitude,
            geo_captured_at=_ensure_utc(att.geo_captured_at),
            geo_location_label=att.geo_location_label,
            is_private=att.is_private,
            download_url=base_url,
            preview_url=f"{base_url}?inline=true",
            created_at=_ensure_utc(att.created_at) or _utcnow(),
        )

    # ------------------------------------------------------------------
    # Context & Reference Catalog
    # ------------------------------------------------------------------

    def get_officer_context(
        self, principal: AuthenticatedPrincipal
    ) -> OfficerContextResponse:
        ctx = self._authz.resolve(principal)
        user = self._identity.get_user(principal.user_id)
        email: str | None = None
        phone: str | None = None
        if user is not None:
            identifiers = list(user.identifiers or [])
            emails = [
                i
                for i in identifiers
                if i.identifier_type == IdentifierType.EMAIL.value
            ]
            phones = [
                i
                for i in identifiers
                if i.identifier_type == IdentifierType.PHONE.value
            ]
            primary_email = next((i for i in emails if i.is_primary), None)
            email = (
                primary_email.normalized_value
                if primary_email
                else (emails[0].normalized_value if emails else None)
            )
            primary_phone = next((i for i in phones if i.is_primary), None)
            phone = (
                primary_phone.normalized_value
                if primary_phone
                else (phones[0].normalized_value if phones else None)
            )

        branches = [
            OfficerBranchOption(
                id=b.id,
                name=b.name,
                branch_code=b.branch_code,
                is_headquarters=b.is_headquarters,
                city=b.city,
                state_province=b.state_province,
                contact_email=b.contact_email,
                contact_phone=b.contact_phone,
            )
            for b in ctx.accessible_branches
        ]
        org = ctx.organization
        return OfficerContextResponse(
            user_id=principal.user_id,
            user_full_name=(user.full_name if user and user.full_name else "NGO Staff"),
            user_email=email,
            user_phone=phone,
            primary_actor_role=ctx.primary_actor_role,
            roles=sorted({g.role_code.value for g in principal.grants}),
            organization_id=org.id if org else None,
            organization_name=(org.display_name or org.name) if org else None,
            organization_contact_email=org.contact_email if org else None,
            organization_contact_phone=org.contact_phone if org else None,
            organization_city=org.city if org else None,
            organization_state=org.state_province if org else None,
            is_org_wide_scope=ctx.is_org_wide_scope,
            accessible_branches=branches,
            can_access_workspace=ctx.can_access_workspace,
            can_review_submissions=ctx.can_review_submissions,
            can_manage_groups=ctx.can_manage_groups,
            can_manage_drafts=ctx.can_manage_drafts,
            can_approve_ordinary_needs=ctx.can_approve_ordinary_needs,
            can_additional_approve=ctx.can_additional_approve,
            can_access_approval_queue=ctx.can_access_approval_queue,
            can_manage_collaborations=ctx.can_manage_collaborations,
            can_manage_approval_policy=ctx.can_manage_approval_policy,
            can_submit_field_report=ctx.can_submit_field_report,
        )

    @staticmethod
    def get_categories_skills_catalog() -> CategorySkillsCatalogResponse:
        return CategorySkillsCatalogResponse(
            categories=[
                CategorySkillsReferenceItem(
                    category=group.category,
                    label=group.label,
                    skills=[
                        SkillReferenceItem(
                            code=s.code,
                            label=s.label,
                            description=s.description,
                        )
                        for s in group.skills
                    ],
                )
                for group in CATEGORY_SKILL_GROUPS
            ],
            skill_catalog=[
                SkillCatalogCategoryItem(
                    code=cat.code,
                    label=cat.label,
                    description=cat.description,
                    need_category=cat.need_category,
                    is_primary=cat.is_primary,
                    is_cross_cutting=cat.is_cross_cutting,
                    skills=[
                        SkillReferenceItem(
                            code=s.code,
                            label=s.label,
                            description=s.description,
                        )
                        for s in cat.skills
                    ],
                )
                for cat in SKILL_CATALOG_DEFINITIONS
            ],
        )

    def get_inventory_catalog(
        self,
        principal: AuthenticatedPrincipal,
        *,
        category: NeedCategory | None = None,
    ) -> InventoryCatalogResponse:
        """Return active, verified resource items and kits strictly for authorized NGO officers."""
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        all_items, _ = get_verified_resource_catalog()
        item_label_map = {i.code: i.label for i in all_items}
        items, kits = get_verified_resource_catalog(category=category)
        return InventoryCatalogResponse(
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=compute_resource_catalog_fingerprint(),
            items=[
                InventoryCatalogItemResponse(
                    code=item.code,
                    label=item.label,
                    category=item.category,
                    default_unit=item.default_unit,
                    allowed_units=list(item.allowed_units),
                    description=item.description,
                    requires_cold_chain=item.requires_cold_chain,
                    requires_clinical_oversight=item.requires_clinical_oversight,
                    incompatible_with=list(item.incompatible_with),
                    compatibility_notes=item.compatibility_notes,
                )
                for item in items
            ],
            kits=[
                InventoryCatalogKitResponse(
                    code=kit.code,
                    label=kit.label,
                    category=kit.category,
                    default_unit=kit.default_unit,
                    description=kit.description,
                    components=[
                        InventoryCatalogKitComponentResponse(
                            item_code=comp_code,
                            label=item_label_map.get(comp_code, comp_code),
                            quantity_per_kit=qty,
                            unit=unit,
                        )
                        for comp_code, qty, unit in kit.component_items
                    ],
                    compatibility_notes=kit.compatibility_notes,
                )
                for kit in kits
            ],
        )

    def recommend_inventory(
        self,
        principal: AuthenticatedPrincipal,
        payload: InventoryRecommendRequest,
    ) -> InventoryAssistanceResponse:
        """Provide catalog-grounded, non-authoritative supply recommendations via UnifiedAIGateway."""
        from app.ai.dependencies import resolve_user_ai_assist_enabled
        from app.needs_officer.inventory_assistance import (
            INVENTORY_PROVENANCE_KEY,
            recommend_inventory_for_context,
        )

        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        need: CommunityNeed | None = None
        sub: FieldSubmission | None = None

        if payload.need_id is not None:
            need = self._repo.get_internal_need_by_id(payload.need_id)
            if need is None:
                raise NeedsOfficerNotFoundError("Community Need was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=need.submitting_organization_id
                or need.verified_by_organization_id,
                entity_branch_id=need.branch_id,
                entity_label="community need",
            )

        if payload.submission_id is not None:
            sub = self._repo.get_submission_by_id(payload.submission_id)
            if sub is None:
                raise NeedsOfficerNotFoundError("Field Submission was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="field submission",
            )

        target_branch_id: UUID | None = (
            need.branch_id
            if need is not None
            else (sub.branch_id if sub is not None else payload.branch_id)
        )
        if target_branch_id is not None:
            resolve_branch_for_write(ctx, target_branch_id)
        elif payload.branch_id is not None:
            resolve_branch_for_write(ctx, payload.branch_id)

        resolved_category = (
            payload.category.value
            if payload.category is not None
            else (
                need.category
                if need is not None
                else (sub.category if sub is not None else NeedCategory.OTHER.value)
            )
        )
        resolved_urgency = (
            payload.urgency.value
            if payload.urgency is not None
            else (
                need.urgency
                if need is not None
                else (sub.urgency if sub is not None else NeedUrgency.MEDIUM.value)
            )
        )
        summary_parts: list[str] = []
        if payload.operational_summary and payload.operational_summary.strip():
            summary_parts.append(payload.operational_summary.strip())
        elif need is not None:
            summary_parts.append(f"{need.title}. {need.description}")
        elif sub is not None:
            summary_parts.append(f"{sub.title}. {sub.description}")
        operational_summary = " ".join(summary_parts).strip()

        ref_id = (
            f"need-{str(need.id)[:8]}"
            if need is not None
            else (
                f"sub-{str(sub.id)[:8]}"
                if sub is not None
                else f"org-{str(ctx.organization_id)[:8]}"
            )
        )
        user_pref = resolve_user_ai_assist_enabled(self._session, principal.user_id)
        result = recommend_inventory_for_context(
            db=self._session,
            reference_id=ref_id,
            category=resolved_category,
            urgency=resolved_urgency,
            operational_summary=operational_summary,
            affected_people_count=payload.affected_people_count,
            affected_families_count=payload.affected_families_count,
            need=need,
            submission=sub,
            user_ai_assist_enabled=user_pref,
            settings=self._settings or get_settings(),
        )

        # Store non-authoritative provenance on Need Draft ONLY (never mutating required_resources or state)
        if (
            need is not None
            and need.workflow_status == NeedWorkflowStatus.DRAFT.value
            and result.provenance
        ):
            updated_prov = dict(need.ai_provenance or {})
            updated_prov[INVENTORY_PROVENANCE_KEY] = dict(result.provenance)
            need.ai_provenance = updated_prov
            self._session.flush()

        audit_entity_type = (
            AuditEntityType.COMMUNITY_NEED
            if need is not None
            else (
                AuditEntityType.FIELD_SUBMISSION
                if sub is not None
                else AuditEntityType.COMMUNITY_NEED
            )
        )
        audit_entity_id = (
            need.id
            if need is not None
            else (sub.id if sub is not None else ctx.organization_id)
        )
        self._record_audit(
            ctx=ctx,
            entity_type=audit_entity_type,
            entity_id=audit_entity_id,
            action="inventory.ai_assistance_evaluated",
            branch_id=target_branch_id,
            details={
                "category": resolved_category,
                "assistance_state": result.assistance_state.value,
                "ai_availability_state": result.ai_availability_state,
                "external_ai_used": result.external_ai_used,
                "catalog_version": result.catalog_version,
                "catalog_fingerprint": result.catalog_fingerprint,
                "recommended_codes": [r.catalog_code for r in result.recommendations],
                "stock_verified": False,
            },
        )

        return InventoryAssistanceResponse(
            assistance_state=result.assistance_state.value,
            state_label=result.state_label,
            ai_availability_state=result.ai_availability_state,
            external_ai_used=result.external_ai_used,
            catalog_verified=result.catalog_verified,
            stock_verified=result.stock_verified,
            stock_verification_note=result.stock_verification_note,
            human_review_required=result.human_review_required,
            catalog_version=result.catalog_version,
            catalog_fingerprint=result.catalog_fingerprint,
            source_context_fingerprint=result.source_context_fingerprint,
            recommendations=[
                InventoryRecommendedEntryResponse(**r.model_dump())
                for r in result.recommendations
            ],
            incompatible_items=[
                InventoryIncompatibleEntryResponse(**inc.model_dump())
                for inc in result.incompatible_items
            ],
            commitment_snapshot=[
                InventoryCommitmentSnapshotItemResponse(**snap.model_dump())
                for snap in result.commitment_snapshot
            ],
            missing_context=result.missing_context,
            warnings=result.warnings,
            rationale=result.rationale,
            stale=result.stale,
            stale_reason=result.stale_reason,
            provenance=result.provenance,
        )

    def get_translation_capabilities(
        self,
        principal: AuthenticatedPrincipal,
    ) -> TranslationCapabilitiesResponse:
        """Return active Phase 8 language support and explicit audio/speech status."""
        from app.needs_officer.multilingual import (
            get_multilingual_capabilities_summary,
        )

        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        summary = get_multilingual_capabilities_summary(
            self._settings or get_settings()
        )
        return TranslationCapabilitiesResponse(
            schema_version=str(summary["schema_version"]),
            translation_task_id=str(summary["translation_task_id"]),
            translation_feature_enabled=bool(summary["translation_feature_enabled"]),
            supported_languages=[
                TranslationLanguageInfoResponse(**lang)
                for lang in summary["supported_languages"]
            ],
            max_source_chars=int(summary["max_source_chars"]),
            audio_task_id=str(summary["audio_task_id"]),
            audio_speech_enabled=bool(summary["audio_speech_enabled"]),
            audio_speech_status=str(summary["audio_speech_status"]),
            audio_speech_blocker=str(summary["audio_speech_blocker"]),
        )

    def translate_operational_text(
        self,
        principal: AuthenticatedPrincipal,
        payload: MultilingualTranslateRequest,
    ) -> MultilingualTranslateResponse:
        """Translate minimized operational text via UnifiedAIGateway without altering originals."""
        from app.ai.dependencies import resolve_user_ai_assist_enabled
        from app.needs_officer.multilingual import (
            translate_operational_text as run_multilingual_translation,
        )

        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        if not (
            ctx.can_review_submissions
            or ctx.can_manage_drafts
            or ctx.can_manage_groups
            or ctx.can_access_approval_queue
        ):
            raise NeedsOfficerAuthorizationError(
                "You do not have permission to translate Needs Officer operational records."
            )

        need: CommunityNeed | None = None
        sub: FieldSubmission | None = None

        if payload.need_id is not None:
            need = self._repo.get_internal_need_by_id(payload.need_id)
            if need is None:
                raise NeedsOfficerNotFoundError("Community Need was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=need.submitting_organization_id
                or need.verified_by_organization_id,
                entity_branch_id=need.branch_id,
                entity_label="community need",
            )

        if payload.submission_id is not None:
            sub = self._repo.get_submission_by_id(payload.submission_id)
            if sub is None:
                raise NeedsOfficerNotFoundError("Field Submission was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="field submission",
            )

        target_branch_id: UUID | None = (
            need.branch_id
            if need is not None
            else (sub.branch_id if sub is not None else payload.branch_id)
        )
        if target_branch_id is not None:
            resolve_branch_for_write(ctx, target_branch_id)
        elif payload.branch_id is not None:
            resolve_branch_for_write(ctx, payload.branch_id)

        # Assemble strictly minimized operational text only (never personal contacts or private addresses)
        if payload.source_text is not None and payload.source_text.strip():
            raw_source_text = payload.source_text.strip()
        elif sub is not None:
            if payload.content_kind == "additional_notes":
                raw_source_text = (sub.additional_notes or "").strip()
            else:
                raw_source_text = (sub.description or "").strip()
        elif need is not None:
            raw_source_text = (need.description or "").strip()
        else:
            raw_source_text = ""

        entity_kind = (
            "community_need"
            if need is not None
            else ("field_submission" if sub is not None else "operational_text")
        )
        user_pref = resolve_user_ai_assist_enabled(self._session, principal.user_id)
        result = run_multilingual_translation(
            self._session,
            settings=self._settings or get_settings(),
            user_ai_assist_enabled=user_pref,
            source_text=raw_source_text,
            source_language=payload.source_language,
            target_language=payload.target_language,
            content_kind=payload.content_kind,
            entity_kind=entity_kind,
            need=need,
            submission=sub,
        )

        audit_entity_type = (
            AuditEntityType.COMMUNITY_NEED
            if need is not None
            else (
                AuditEntityType.FIELD_SUBMISSION
                if sub is not None
                else AuditEntityType.COMMUNITY_NEED
            )
        )
        audit_entity_id = (
            need.id
            if need is not None
            else (sub.id if sub is not None else ctx.organization_id)
        )
        self._record_audit(
            ctx=ctx,
            entity_type=audit_entity_type,
            entity_id=audit_entity_id,
            action="multilingual.ai_translation_evaluated",
            branch_id=target_branch_id,
            details={
                "translation_state": result.translation_state.value,
                "ai_availability_state": result.ai_availability_state,
                "external_ai_used": result.external_ai_used,
                "requested_source_language": result.requested_source_language,
                "detected_source_language": result.detected_source_language,
                "target_language": result.target_language,
                "human_review_required": True,
                "auto_applied": False,
            },
        )

        return MultilingualTranslateResponse(
            translation_state=result.translation_state.value,
            state_label=result.state_label,
            ai_availability_state=result.ai_availability_state,
            external_ai_used=result.external_ai_used,
            human_review_required=result.human_review_required,
            auto_applied=result.auto_applied,
            original_text=result.original_text,
            minimized_source_text=result.minimized_source_text,
            translated_text=result.translated_text,
            requested_source_language=result.requested_source_language,
            detected_source_language=result.detected_source_language,
            target_language=result.target_language,
            confidence_level=result.confidence_level,
            preserved_tokens=result.preserved_tokens,
            redacted_fields=result.redacted_fields,
            warnings=result.warnings,
            missing_context=result.missing_context,
            source_context_fingerprint=result.source_context_fingerprint,
            stale=result.stale,
            stale_reason=result.stale_reason,
            provenance=result.provenance,
        )

    # ------------------------------------------------------------------
    # Screen A — Officer Overview
    # ------------------------------------------------------------------

    def get_overview(
        self,
        principal: AuthenticatedPrincipal,
        *,
        branch_id: UUID | None = None,
    ) -> OfficerOverviewResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        branch_filter = resolve_branch_filter(ctx, branch_id)
        counts_dict = self._repo.get_overview_counts(
            ctx.organization_id, allowed_branch_ids=branch_filter
        )

        # Compact top priority items across awaiting approvals, new submissions, and drafts
        pending_approvals, _ = self._repo.list_internal_needs(
            organization_id=ctx.organization_id,
            workflow_statuses=[
                NeedWorkflowStatus.PENDING_APPROVAL.value,
                NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value,
            ],
            allowed_branch_ids=branch_filter,
            skip=0,
            limit=4,
        )
        new_subs, _ = self._repo.list_submissions(
            organization_id=ctx.organization_id,
            allowed_branch_ids=branch_filter,
            status=FieldSubmissionStatus.SUBMITTED.value,
            skip=0,
            limit=4,
        )
        active_drafts, _ = self._repo.list_internal_needs(
            organization_id=ctx.organization_id,
            workflow_statuses=[
                NeedWorkflowStatus.RETURNED_FOR_CORRECTION.value,
                NeedWorkflowStatus.DRAFT.value,
            ],
            allowed_branch_ids=branch_filter,
            skip=0,
            limit=3,
        )
        pending_need_requests, _, _ = self._repo.list_need_requests(
            organization_id=ctx.organization_id,
            status_filter="pending_review",
            skip=0,
            limit=4,
        )

        need_ids = {n.id for n in pending_approvals} | {n.id for n in active_drafts}
        source_counts = self._repo.count_source_submissions_by_need(need_ids)
        branch_ids = {
            bid
            for bid in (
                [n.branch_id for n in pending_approvals]
                + [n.branch_id for n in active_drafts]
                + [s.branch_id for s in new_subs]
            )
            if bid is not None
        }
        branch_names = self._repo.load_branch_names(branch_ids)

        priority_items: list[OverviewPriorityItem] = []
        for n in pending_approvals:
            priority_items.append(
                OverviewPriorityItem(
                    item_type="approval_pending",
                    id=n.id,
                    title=n.title,
                    locality_or_branch=(
                        branch_names.get(n.branch_id)
                        if n.branch_id
                        else (n.locality or n.city)
                    ),
                    urgency=NeedUrgency(n.urgency),
                    status=n.workflow_status,
                    occurred_at=_ensure_utc(n.submitted_for_approval_at or n.updated_at)
                    or _utcnow(),
                    source_submissions_count=source_counts.get(n.id, 0),
                    target_route=f"/officer/approvals/{n.id}",
                )
            )
        for s in new_subs:
            priority_items.append(
                OverviewPriorityItem(
                    item_type="field_submission",
                    id=s.id,
                    title=s.title,
                    locality_or_branch=(
                        branch_names.get(s.branch_id)
                        if s.branch_id
                        else (s.locality or s.city)
                    ),
                    urgency=NeedUrgency(s.urgency),
                    status=s.status,
                    occurred_at=_ensure_utc(s.submitted_at) or _utcnow(),
                    source_submissions_count=1,
                    target_route=f"/officer/submissions/{s.id}",
                )
            )
        for d in active_drafts:
            priority_items.append(
                OverviewPriorityItem(
                    item_type="need_draft",
                    id=d.id,
                    title=d.title,
                    locality_or_branch=(
                        branch_names.get(d.branch_id)
                        if d.branch_id
                        else (d.locality or d.city)
                    ),
                    urgency=NeedUrgency(d.urgency),
                    status=d.workflow_status,
                    occurred_at=_ensure_utc(d.updated_at) or _utcnow(),
                    source_submissions_count=source_counts.get(d.id, 0),
                    target_route=f"/officer/drafts/{d.id}",
                )
            )
        for req in pending_need_requests:
            priority_items.append(
                OverviewPriorityItem(
                    item_type="need_request",
                    id=req.id,
                    title=req.title,
                    locality_or_branch=req.locality or req.city,
                    urgency=NeedUrgency(req.urgency),
                    status=req.verification_status,
                    occurred_at=_ensure_utc(req.created_at) or _utcnow(),
                    source_submissions_count=None,
                    target_route=f"/officer/requests/{req.id}",
                )
            )

        priority_items.sort(
            key=lambda item: (
                _URGENCY_RANK.get(item.urgency.value, 3),
                -item.occurred_at.timestamp(),
            )
        )
        recent_logs = self._repo.list_recent_audit_logs(
            ctx.organization_id, allowed_branch_ids=branch_filter, limit=10
        )

        return OfficerOverviewResponse(
            counts=OverviewCountsResponse(**counts_dict),
            priority_items=priority_items[:8],
            recent_activity=self._serialize_audit_logs(recent_logs),
        )

    # ------------------------------------------------------------------
    # Screen B — Field Submissions & Private Attachments
    # ------------------------------------------------------------------

    def create_field_submission(
        self,
        principal: AuthenticatedPrincipal,
        payload: FieldSubmissionCreateRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        if not ctx.can_submit_field_report or ctx.organization_id is None:
            raise NeedsOfficerAuthorizationError(
                "An active verified NGO membership is required to submit an internal field report."
            )

        branch_id = resolve_branch_for_write(ctx, payload.branch_id)

        if payload.linked_need_id is not None:
            linked_need = self._repo.get_internal_need_by_id(payload.linked_need_id)
            if linked_need is None:
                raise NeedsOfficerNotFoundError("Linked community need was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=linked_need.submitting_organization_id,
                entity_branch_id=linked_need.branch_id,
                entity_label="community need",
            )

        resolved_category = payload.category or _infer_submission_category(
            payload.title, payload.description
        )
        additional_cats = list(
            dict.fromkeys(
                c.value
                for c in (payload.additional_categories or [])
                if c.value != resolved_category.value
            )
        )
        submission = FieldSubmission(
            organization_id=ctx.organization_id,
            branch_id=branch_id,
            submitted_by_user_id=principal.user_id,
            submitter_role=ctx.primary_actor_role,
            submitter_membership_ref=payload.submitter_membership_ref,
            title=payload.title,
            description=payload.description,
            locality=payload.locality,
            pin_code=normalize_pin_code(payload.pin_code),
            ward_or_gp=payload.ward_or_gp.strip() if payload.ward_or_gp else None,
            landmark=payload.landmark.strip() if payload.landmark else None,
            city=payload.city,
            district=payload.district,
            state_province=payload.state_province,
            country_code=payload.country_code,
            address_line=payload.address_line,
            affected_people_count=payload.affected_people_count,
            affected_families_count=payload.affected_families_count,
            beneficiary_family_info=(
                payload.beneficiary_family_info.strip()
                if payload.beneficiary_family_info
                else None
            ),
            urgency=payload.urgency.value,
            category=resolved_category.value,
            additional_categories=additional_cats or None,
            geo_latitude=payload.geo_latitude,
            geo_longitude=payload.geo_longitude,
            geo_accuracy_meters=payload.geo_accuracy_meters,
            geo_captured_at=_ensure_utc(payload.geo_captured_at),
            observed_at=_ensure_utc(payload.observed_at),
            verification_state=SubmissionVerificationState.UNVERIFIED.value,
            duplicate_review_state=DuplicateReviewState.PENDING_REVIEW.value,
            clinical_review_status=ClinicalReviewStatus.NOT_REQUIRED.value,
            beneficiary_contact_name=(
                payload.beneficiary_contact_name.strip()
                if payload.beneficiary_contact_name
                else None
            ),
            beneficiary_contact_phone=(
                payload.beneficiary_contact_phone.strip()
                if payload.beneficiary_contact_phone
                else None
            ),
            beneficiary_contact_email=(
                payload.beneficiary_contact_email.strip().lower()
                if payload.beneficiary_contact_email
                else None
            ),
            source_of_information=payload.source_of_information,
            additional_notes=payload.additional_notes,
            additional_feedback=(
                payload.additional_feedback.strip()
                if payload.additional_feedback
                else None
            ),
            intake_provenance=_sanitize_ai_provenance(payload.intake_provenance),
            matching_status=MatchingStatus.PENDING.value,
            original_submission_snapshot={
                "title": payload.title,
                "description": payload.description,
                "locality": payload.locality,
                "pin_code": normalize_pin_code(payload.pin_code),
                "ward_or_gp": payload.ward_or_gp,
                "landmark": payload.landmark,
                "city": payload.city,
                "district": payload.district,
                "state_province": payload.state_province,
                "urgency": payload.urgency.value,
                "category": resolved_category.value,
                "additional_categories": additional_cats,
                "affected_people_count": payload.affected_people_count,
                "affected_families_count": payload.affected_families_count,
                "beneficiary_family_info": payload.beneficiary_family_info,
                "additional_feedback": payload.additional_feedback,
                "geo_latitude": payload.geo_latitude,
                "geo_longitude": payload.geo_longitude,
                "geo_accuracy_meters": payload.geo_accuracy_meters,
                "observed_at": (
                    _ensure_utc(payload.observed_at).isoformat()
                    if payload.observed_at
                    else None
                ),
                "captured_at": _utcnow().isoformat(),
            },
            status=FieldSubmissionStatus.SUBMITTED.value,
            is_follow_up=payload.is_follow_up,
            linked_need_id=payload.linked_need_id,
            submitted_at=_utcnow(),
        )
        self._repo.add_submission(submission)

        # Automatically enqueue continuous background similarity matching
        matching_job = enqueue_matching_job(
            self._session, submission, trigger_reason="created"
        )
        self.pending_matching_job_ids.append(matching_job.id)

        if payload.linked_need_id is not None:
            self._session.add(
                NeedSourceSubmission(
                    need_id=payload.linked_need_id,
                    submission_id=submission.id,
                    link_type=(
                        NeedSourceLinkType.FOLLOW_UP.value
                        if payload.is_follow_up
                        else NeedSourceLinkType.SOURCE_EVIDENCE.value
                    ),
                    linked_by_user_id=principal.user_id,
                )
            )
            self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=submission.id,
            action="submission.created",
            branch_id=branch_id,
            to_status=FieldSubmissionStatus.SUBMITTED.value,
            details={"title": submission.title, "urgency": submission.urgency},
        )
        return self._build_submission_detail(submission, ctx)

    def list_field_submissions(
        self,
        principal: AuthenticatedPrincipal,
        *,
        status: FieldSubmissionStatus | None = None,
        queue_scope: str | None = None,
        urgency: NeedUrgency | None = None,
        category: NeedCategory | None = None,
        verification_state: SubmissionVerificationState | None = None,
        duplicate_review_state: DuplicateReviewState | None = None,
        sort_by: str = "triage_priority",
        branch_id: UUID | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> FieldSubmissionListResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        effective_queue_scope = (
            queue_scope
            if queue_scope in ("active", "progressed", "all")
            else ("all" if status is not None else "active")
        )

        branch_filter = resolve_branch_filter(ctx, branch_id)
        if sort_by == "triage_priority":
            # Fetch up to 200 matching rows to sort accurately by operational triage score
            all_items, total = self._repo.list_submissions(
                organization_id=ctx.organization_id,
                allowed_branch_ids=branch_filter,
                status=status.value if status else None,
                queue_scope=effective_queue_scope,
                urgency=urgency.value if urgency else None,
                category=category.value if category else None,
                verification_state=(
                    verification_state.value if verification_state else None
                ),
                duplicate_review_state=(
                    duplicate_review_state.value if duplicate_review_state else None
                ),
                date_from=date_from,
                date_to=date_to,
                search=search,
                skip=0,
                limit=200,
                order_mode="urgency",
            )
            now_ref = _utcnow()
            ranked = sorted(
                all_items,
                key=lambda s: (
                    -_compute_triage_priority(s, now=now_ref)[0],
                    -(_ensure_utc(s.submitted_at) or now_ref).timestamp(),
                ),
            )
            items = ranked[skip : skip + limit]
        else:
            items, total = self._repo.list_submissions(
                organization_id=ctx.organization_id,
                allowed_branch_ids=branch_filter,
                status=status.value if status else None,
                queue_scope=effective_queue_scope,
                urgency=urgency.value if urgency else None,
                category=category.value if category else None,
                verification_state=(
                    verification_state.value if verification_state else None
                ),
                duplicate_review_state=(
                    duplicate_review_state.value if duplicate_review_state else None
                ),
                date_from=date_from,
                date_to=date_to,
                search=search,
                skip=skip,
                limit=limit,
                order_mode=sort_by,
            )

        sub_ids = {s.id for s in items}
        user_ids = {s.submitted_by_user_id for s in items}
        branch_ids = {s.branch_id for s in items if s.branch_id is not None}

        user_names = self._repo.load_user_names(user_ids)
        branch_names = self._repo.load_branch_names(branch_ids)
        att_counts = self._repo.load_attachment_counts(sub_ids)
        geo_counts = self._repo.load_geo_attachment_counts(sub_ids)
        contact_counts = self._repo.load_contact_log_counts(sub_ids)
        group_links = self._repo.load_groups_for_submissions(sub_ids)

        scan_pool = self._repo.list_org_submissions_for_duplicate_scan(
            organization_id=ctx.organization_id,
            allowed_branch_ids=branch_filter,
            limit=80,
        )
        dup_counts: dict[UUID, int] = {
            s.id: len(_find_duplicate_candidates_for_sub(s, scan_pool, user_names))
            for s in items
        }

        return FieldSubmissionListResponse(
            items=[
                self._serialize_submission_list_item(
                    s,
                    user_names,
                    branch_names,
                    att_counts,
                    geo_counts=geo_counts,
                    contact_counts=contact_counts,
                    dup_counts=dup_counts,
                    group_links=group_links,
                )
                for s in items
            ],
            total=total,
            skip=skip,
            limit=limit,
        )

    def _build_work_order_readiness(
        self,
        sub: FieldSubmission,
        domain_data: DomainVerificationData,
        contact_logs: list[SubmissionVerificationLog],
    ) -> WorkOrderReadinessResponse:
        gates = domain_data.verification_gates
        blocking_reasons: list[str] = []
        checks: list[WorkOrderCheckItem] = []

        is_active = sub.status not in (
            FieldSubmissionStatus.REJECTED.value,
            FieldSubmissionStatus.DUPLICATE_LINKED.value,
        )
        checks.append(
            WorkOrderCheckItem(
                code="active_report",
                label="Submission is active for fulfillment",
                passed=is_active,
                detail=(
                    "Active report"
                    if is_active
                    else f"Blocked: submission is {sub.status.replace('_', ' ')}"
                ),
            )
        )
        if not is_active:
            blocking_reasons.append(
                f"Submission is currently {sub.status.replace('_', ' ')}."
            )

        dup_ok = sub.duplicate_review_state in (
            DuplicateReviewState.CLEARED.value,
            DuplicateReviewState.MERGED.value,
            DuplicateReviewState.KEPT_SEPARATE.value,
        )
        checks.append(
            WorkOrderCheckItem(
                code="duplicate_reviewed",
                label="Duplicate review completed",
                passed=dup_ok,
                detail=(
                    f"Duplicate state: {sub.duplicate_review_state.replace('_', ' ')}"
                    if dup_ok
                    else "Confirm Unique, Merge duplicates, or Keep Separate before creating Work Order."
                ),
            )
        )
        if not dup_ok:
            blocking_reasons.append(
                "Duplicate review must be completed (Confirm Unique, Merge, or Keep Separate)."
            )

        admin_ok = bool(gates.admin_verified)
        checks.append(
            WorkOrderCheckItem(
                code="admin_verified",
                label="Administrative check verified",
                passed=admin_ok,
                detail=(
                    f"Verified by {gates.admin_verified_by}"
                    if admin_ok and gates.admin_verified_by
                    else (
                        "Verified"
                        if admin_ok
                        else "Confirm report details, NGO/branch scope, and human review of any AI suggestions."
                    )
                ),
            )
        )
        if not admin_ok:
            blocking_reasons.append("Administrative check has not been verified.")

        evidence_ok = bool(gates.evidence_verified)
        checks.append(
            WorkOrderCheckItem(
                code="evidence_verified",
                label="Evidence & documentation reviewed",
                passed=evidence_ok,
                detail=(
                    f"Verified by {gates.evidence_verified_by}"
                    if evidence_ok and gates.evidence_verified_by
                    else (
                        "Reviewed"
                        if evidence_ok
                        else "Review uploaded documents/photos (or confirm field evidence sufficiency)."
                    )
                ),
            )
        )
        if not evidence_ok:
            blocking_reasons.append("Evidence review has not been confirmed.")

        has_verified_log = any(
            log.contact_outcome == "verified" for log in contact_logs
        )
        contact_ok = bool(
            gates.contact_verified
            or has_verified_log
            or sub.clarification_response_notes
        )
        checks.append(
            WorkOrderCheckItem(
                code="contact_verified",
                label="Beneficiary or field contact verified",
                passed=contact_ok,
                detail=(
                    f"{len(contact_logs)} contact log(s) recorded"
                    if contact_logs
                    else (
                        "Confirmed by clarification / officer"
                        if contact_ok
                        else "Log a verified contact call/visit or confirm contact verification."
                    )
                ),
            )
        )
        if not contact_ok:
            blocking_reasons.append(
                "Beneficiary or reporter contact verification missing."
            )

        if sub.category == NeedCategory.HEALTHCARE.value:
            clinical_pending = sub.clinical_review_status in (
                ClinicalReviewStatus.REQUESTED.value,
                ClinicalReviewStatus.IN_REVIEW.value,
            )
            clinical_ok = (
                sub.clinical_review_status == ClinicalReviewStatus.COMPLETED.value
                or (bool(gates.clinical_verified) and not clinical_pending)
            )
            if clinical_pending:
                detail = "Awaiting external/doctor clinical review completion."
            elif clinical_ok:
                detail = (
                    f"Clinical review completed ({sub.clinical_reviewer_name or 'clinician'})"
                    if sub.clinical_review_status
                    == ClinicalReviewStatus.COMPLETED.value
                    else "Officer confirmed clinical triage readiness"
                )
            else:
                detail = "Complete Request Clinical Review or confirm medical triage verification."
            checks.append(
                WorkOrderCheckItem(
                    code="clinical_review",
                    label="Medical & clinical verification",
                    passed=clinical_ok,
                    detail=detail,
                )
            )
            if not clinical_ok:
                blocking_reasons.append(detail)

        return WorkOrderReadinessResponse(
            is_unlocked=len(blocking_reasons) == 0,
            blocking_reasons=blocking_reasons,
            checks=checks,
        )

    def _build_work_order_summary(
        self, need: CommunityNeed, ctx: NeedsOfficerActorContext
    ) -> WorkOrderSummaryResponse:
        wo_data = need.work_order_data or {}
        req_res = [
            ResourceRequirementSchema.model_validate(item)
            for item in (need.required_resources or [])
        ]
        contrib_raw = wo_data.get("contributed_resources") or []
        contrib_res = [
            ResourceRequirementSchema.model_validate(item) for item in contrib_raw
        ]
        contrib_map: dict[tuple[str, str], float] = {}
        for c in contrib_res:
            key = (c.name.strip().lower(), c.unit.strip().lower())
            contrib_map[key] = contrib_map.get(key, 0.0) + float(c.quantity)

        unmet_res: list[ResourceRequirementSchema] = []
        for req in req_res:
            key = (req.name.strip().lower(), req.unit.strip().lower())
            remaining = max(0.0, float(req.quantity) - contrib_map.get(key, 0.0))
            if remaining > 0:
                unmet_res.append(
                    ResourceRequirementSchema(
                        name=req.name, quantity=remaining, unit=req.unit
                    )
                )

        approver_name: str | None = None
        if need.approved_by_user_id:
            approver_name = self._repo.load_user_names({need.approved_by_user_id}).get(
                need.approved_by_user_id
            )

        collabs_count = len(need.collaborations or [])
        return WorkOrderSummaryResponse(
            need_id=need.id,
            title=need.title,
            category=NeedCategory(need.category),
            urgency=NeedUrgency(need.urgency),
            workflow_status=NeedWorkflowStatus(need.workflow_status),
            operational_status=NeedStatus(need.status),
            required_resources=req_res,
            contributed_resources=contrib_res,
            unmet_resources=unmet_res,
            clinical_reference=wo_data.get("clinical_reference"),
            dispatch_readiness_notes=wo_data.get("dispatch_readiness_notes"),
            allocation_plan=wo_data.get("allocation_plan"),
            work_order_approved_at=_ensure_utc(need.approved_at),
            work_order_approved_by_name=approver_name,
            collaborations_count=collabs_count,
        )

    def _build_submission_detail(
        self, sub: FieldSubmission, ctx: NeedsOfficerActorContext
    ) -> FieldSubmissionDetailResponse:
        contact_logs = self._repo.list_contact_logs(sub.id)
        merged_dups = self._repo.list_merged_duplicates_for_submission(sub.id)
        branch_filter = ctx.allowed_branch_ids
        scan_pool = self._repo.list_org_submissions_for_duplicate_scan(
            organization_id=sub.organization_id,
            allowed_branch_ids=branch_filter,
            limit=80,
        )

        user_ids = {sub.submitted_by_user_id}
        if sub.reviewed_by_user_id:
            user_ids.add(sub.reviewed_by_user_id)
        for lg in contact_logs:
            user_ids.add(lg.actor_user_id)
        for item in scan_pool:
            user_ids.add(item.submitted_by_user_id)
        for md in merged_dups:
            user_ids.add(md.submitted_by_user_id)

        user_names = self._repo.load_user_names(user_ids)
        branch_ids_set = {
            bid
            for bid in ([sub.branch_id] + [md.branch_id for md in merged_dups])
            if bid is not None
        }
        branch_names = self._repo.load_branch_names(branch_ids_set)
        org = ctx.organization
        org_name = (org.display_name or org.name) if org else "Organization"

        dup_title: str | None = None
        if sub.duplicate_of_submission_id:
            orig = self._repo.get_submission_by_id(sub.duplicate_of_submission_id)
            dup_title = orig.title if orig else None

        linked_need_title: str | None = None
        linked_work_order: WorkOrderSummaryResponse | None = None
        if sub.linked_need_id:
            linked = self._repo.get_internal_need_by_id(sub.linked_need_id)
            if linked is not None:
                linked_need_title = linked.title
                linked_work_order = self._build_work_order_summary(linked, ctx)

        attachments = [
            self._serialize_attachment(att)
            for att in sorted(
                sub.attachments or [],
                key=lambda a: (
                    _ensure_utc(a.created_at) or datetime.min.replace(tzinfo=UTC)
                ),
            )
        ]
        geo_att_count = sum(
            1
            for att in attachments
            if att.attachment_kind == AttachmentKind.GEO_TAGGED_PHOTOGRAPH
            or att.geo_latitude is not None
        )
        group_ids = self._repo.get_group_ids_for_submission(sub.id)
        audit_logs = self._repo.list_audit_logs_for_entity(
            AuditEntityType.FIELD_SUBMISSION, sub.id
        )

        domain_data = _parse_domain_verification_data(sub.domain_verification_data)
        dup_candidates = _find_duplicate_candidates_for_sub(sub, scan_pool, user_names)
        readiness = self._build_work_order_readiness(sub, domain_data, contact_logs)
        triage_score, triage_label, triage_reasons = _compute_triage_priority(sub)

        from app.needs_officer.document_understanding import (
            evaluate_submission_understanding_status,
        )

        (
            ai_understanding_state,
            ai_understanding_stale,
            ai_understanding_stale_reason,
            ai_understanding_provenance,
        ) = evaluate_submission_understanding_status(
            sub,
            list(sub.attachments or []),
            settings=get_settings(),
        )

        from app.needs_officer.multilingual import (
            SUBMISSION_TRANSLATION_META_KEY,
            is_translation_stale,
        )

        tr_prov = (
            sub.ai_extraction_result.get(SUBMISSION_TRANSLATION_META_KEY)
            if isinstance(sub.ai_extraction_result, dict)
            and isinstance(
                sub.ai_extraction_result.get(SUBMISSION_TRANSLATION_META_KEY), dict
            )
            else None
        )
        tr_stale, tr_stale_reason = is_translation_stale(
            tr_prov,
            ttl_hours=get_settings().ai_multilingual_translation_ttl_hours,
        )

        return FieldSubmissionDetailResponse(
            id=sub.id,
            source_community_need_id=sub.source_community_need_id,
            title=sub.title,
            short_description=_short_desc(sub.description),
            description=sub.description,
            submitter_user_id=sub.submitted_by_user_id,
            submitter_name=user_names.get(sub.submitted_by_user_id, "Field Worker"),
            submitter_role=sub.submitter_role,
            submitter_membership_ref=sub.submitter_membership_ref,
            organization_id=sub.organization_id,
            organization_name=org_name,
            branch_id=sub.branch_id,
            branch_name=branch_names.get(sub.branch_id) if sub.branch_id else None,
            locality=sub.locality,
            city=sub.city,
            district=sub.district,
            state_province=sub.state_province,
            country_code=sub.country_code,
            address_line=sub.address_line,
            affected_people_count=sub.affected_people_count,
            affected_families_count=sub.affected_families_count,
            urgency=NeedUrgency(sub.urgency),
            category=NeedCategory(sub.category or NeedCategory.OTHER.value),
            verification_state=SubmissionVerificationState(
                sub.verification_state or SubmissionVerificationState.UNVERIFIED.value
            ),
            duplicate_review_state=DuplicateReviewState(
                sub.duplicate_review_state or DuplicateReviewState.PENDING_REVIEW.value
            ),
            clinical_review_status=ClinicalReviewStatus(
                sub.clinical_review_status or ClinicalReviewStatus.NOT_REQUIRED.value
            ),
            workflow_stage=_compute_workflow_stage(sub),
            triage_priority_score=triage_score,
            triage_priority_label=triage_label,
            triage_reasons=triage_reasons,
            source_of_information=sub.source_of_information,
            additional_notes=sub.additional_notes,
            additional_feedback=sub.additional_feedback,
            pin_code=sub.pin_code,
            ward_or_gp=sub.ward_or_gp,
            landmark=sub.landmark,
            beneficiary_family_info=sub.beneficiary_family_info,
            matching_status=MatchingStatus(
                sub.matching_status or MatchingStatus.PENDING.value
            ),
            matching_updated_at=_ensure_utc(sub.matching_updated_at),
            suggested_match_count=self._count_suggested_matches(sub.id),
            intake_provenance=sub.intake_provenance,
            additional_categories=list(sub.additional_categories or []),
            geo_latitude=sub.geo_latitude,
            geo_longitude=sub.geo_longitude,
            geo_accuracy_meters=sub.geo_accuracy_meters,
            geo_captured_at=_ensure_utc(sub.geo_captured_at),
            observed_at=_ensure_utc(sub.observed_at),
            original_submission_snapshot=sub.original_submission_snapshot,
            similarity_matches=self._serialize_similarity_matches(sub.id),
            status=FieldSubmissionStatus(sub.status),
            attachment_count=len(attachments),
            geo_attachment_count=geo_att_count,
            contact_log_count=len(contact_logs),
            potential_duplicate_count=len(dup_candidates),
            beneficiary_alias=_beneficiary_alias(sub),
            beneficiary_contact_name=sub.beneficiary_contact_name,
            beneficiary_contact_phone=sub.beneficiary_contact_phone,
            beneficiary_contact_email=sub.beneficiary_contact_email,
            clinical_review_requested_at=_ensure_utc(sub.clinical_review_requested_at),
            clinical_review_notes=sub.clinical_review_notes,
            clinical_reviewer_name=sub.clinical_reviewer_name,
            domain_verification_data=domain_data,
            contact_verification_logs=[
                ContactVerificationLogItem(
                    id=lg.id,
                    submission_id=lg.submission_id,
                    contact_target_role=lg.contact_target_role,
                    contact_channel=lg.contact_channel,
                    contact_outcome=lg.contact_outcome,
                    contacted_person_label=lg.contacted_person_label,
                    summary_notes=lg.summary_notes,
                    actor_user_id=lg.actor_user_id,
                    actor_name=user_names.get(lg.actor_user_id, "Officer"),
                    actor_role=lg.actor_role,
                    created_at=_ensure_utc(lg.created_at) or _utcnow(),
                )
                for lg in contact_logs
            ],
            duplicate_candidates=dup_candidates,
            merged_duplicates=[
                self._serialize_submission_list_item(
                    md,
                    user_names,
                    branch_names,
                    self._repo.load_attachment_counts({md.id}),
                )
                for md in merged_dups
            ],
            linked_work_order=linked_work_order,
            work_order_readiness=readiness,
            is_follow_up=sub.is_follow_up,
            linked_need_id=sub.linked_need_id,
            linked_need_title=linked_need_title,
            duplicate_of_submission_id=sub.duplicate_of_submission_id,
            duplicate_of_title=dup_title,
            duplicate_reason=sub.duplicate_reason,
            review_notes=sub.review_notes,
            clarification_request_notes=sub.clarification_request_notes,
            clarification_response_notes=sub.clarification_response_notes,
            clarification_responded_at=_ensure_utc(sub.clarification_responded_at),
            rejection_reason=sub.rejection_reason,
            reviewed_by_name=(
                user_names.get(sub.reviewed_by_user_id)
                if sub.reviewed_by_user_id
                else None
            ),
            reviewed_at=_ensure_utc(sub.reviewed_at),
            ai_extraction_result=sub.ai_extraction_result,
            ai_understanding_state=ai_understanding_state,
            ai_understanding_stale=ai_understanding_stale,
            ai_understanding_stale_reason=ai_understanding_stale_reason,
            ai_understanding_provenance=ai_understanding_provenance,
            translation_stale=tr_stale,
            translation_stale_reason=tr_stale_reason,
            translation_provenance=tr_prov,
            attachments=attachments,
            assessment_group_ids=group_ids,
            audit_history=self._serialize_audit_logs(audit_logs),
            submitted_at=_ensure_utc(sub.submitted_at) or _utcnow(),
            updated_at=_ensure_utc(sub.updated_at) or _utcnow(),
        )

    def get_field_submission_detail(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")

        is_own_submitter = (
            sub.submitted_by_user_id == principal.user_id
            and ctx.organization_id == sub.organization_id
        )
        if not is_own_submitter:
            enforce_officer_workspace_access(ctx)
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="field submission",
            )
        return self._build_submission_detail(sub, ctx)

    def upload_submission_attachment(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: AttachmentUploadRequest,
    ) -> AttachmentMetadataResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        sub = self._repo.get_submission_by_id(submission_id)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")

        is_own_submitter = (
            sub.submitted_by_user_id == principal.user_id
            and ctx.organization_id == sub.organization_id
        )
        if not is_own_submitter:
            enforce_officer_workspace_access(ctx)
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="field submission",
            )

        if self._storage is None:
            raise NeedsOfficerValidationError(
                "Private document storage is not configured."
            )

        try:
            raw_bytes = base64.b64decode(payload.file_content_base64, validate=True)
        except Exception as exc:
            raise NeedsOfficerValidationError(
                "Invalid base64 encoding for attachment file."
            ) from exc

        try:
            storage_path, checksum, size_bytes = self._storage.save_file(
                file_content=raw_bytes,
                filename=payload.file_name,
                application_id=sub.id,
                mime_type=payload.mime_type,
            )
        except StorageValidationError as exc:
            raise NeedsOfficerValidationError(str(exc)) from exc

        resolved_mime = payload.mime_type or "application/octet-stream"
        att = FieldSubmissionAttachment(
            submission_id=sub.id,
            organization_id=sub.organization_id,
            uploaded_by_user_id=principal.user_id,
            attachment_kind=payload.attachment_kind.value,
            file_name=payload.file_name.strip(),
            mime_type=resolved_mime,
            file_size_bytes=size_bytes,
            storage_path=storage_path,
            checksum_sha256=checksum,
            caption=payload.caption,
            geo_latitude=payload.geo_latitude,
            geo_longitude=payload.geo_longitude,
            geo_captured_at=payload.geo_captured_at,
            geo_location_label=payload.geo_location_label,
            is_private=True,
        )
        self._repo.add_attachment(att)
        from app.needs_officer.document_understanding import (
            invalidate_submission_understanding,
        )

        invalidate_submission_understanding(sub, reason="attachment_uploaded")
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.attachment_uploaded",
            branch_id=sub.branch_id,
            details={
                "attachment_id": str(att.id),
                "file_name": att.file_name,
                "kind": att.attachment_kind,
            },
        )
        return self._serialize_attachment(att)

    def download_submission_attachment(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        attachment_id: UUID,
    ) -> tuple[FieldSubmissionAttachment, bytes]:
        ctx = self._authz.resolve(principal)
        sub = self._repo.get_submission_by_id(submission_id)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")

        is_own_submitter = (
            sub.submitted_by_user_id == principal.user_id
            and ctx.organization_id == sub.organization_id
        )
        if not is_own_submitter:
            enforce_officer_workspace_access(ctx)
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="field submission attachment",
            )

        att = self._repo.get_attachment_by_id(attachment_id)
        if att is None or att.submission_id != sub.id:
            raise NeedsOfficerNotFoundError("Submission attachment was not found.")
        if self._storage is None:
            raise NeedsOfficerValidationError(
                "Private document storage is not configured."
            )

        try:
            content = self._storage.read_file(att.storage_path)
        except FileNotFoundError as exc:
            raise NeedsOfficerNotFoundError(
                "Stored attachment file could not be found in private storage."
            ) from exc
        return att, content

    def start_submission_review(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionStartReviewRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="field submission",
        )

        if sub.status in (
            FieldSubmissionStatus.PROCESSED.value,
            FieldSubmissionStatus.REJECTED.value,
        ):
            raise NeedsOfficerConflictError(
                f"Submission in status '{sub.status}' cannot be moved to under review."
            )

        prev = sub.status
        sub.status = FieldSubmissionStatus.UNDER_REVIEW.value
        if sub.verification_state == SubmissionVerificationState.UNVERIFIED.value:
            sub.verification_state = SubmissionVerificationState.IN_PROGRESS.value
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = _utcnow()
        if payload.review_notes is not None:
            sub.review_notes = payload.review_notes.strip() or None
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.under_review",
            branch_id=sub.branch_id,
            from_status=prev,
            to_status=sub.status,
            reason=payload.review_notes,
        )
        return self._build_submission_detail(sub, ctx)

    def request_submission_clarification(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionClarificationRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="field submission",
        )
        if sub.status in (
            FieldSubmissionStatus.PROCESSED.value,
            FieldSubmissionStatus.REJECTED.value,
            FieldSubmissionStatus.DUPLICATE_LINKED.value,
        ):
            raise NeedsOfficerConflictError(
                f"Cannot request clarification for submission in status '{sub.status}'."
            )

        prev = sub.status
        sub.status = FieldSubmissionStatus.CLARIFICATION_REQUIRED.value
        sub.verification_state = (
            SubmissionVerificationState.CLARIFICATION_REQUESTED.value
        )
        sub.clarification_request_notes = payload.reason.strip()
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = _utcnow()
        self._session.flush()

        logger.info(
            "clarification_requested submission_id=%s submitter_user_id=%s",
            sub.id,
            sub.submitted_by_user_id,
        )
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.clarification_requested",
            branch_id=sub.branch_id,
            from_status=prev,
            to_status=sub.status,
            reason=sub.clarification_request_notes,
        )
        return self._build_submission_detail(sub, ctx)

    def respond_to_clarification(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionClarificationResponseInput,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")

        is_own_submitter = (
            sub.submitted_by_user_id == principal.user_id
            and ctx.organization_id == sub.organization_id
        )
        if not is_own_submitter:
            enforce_officer_workspace_access(ctx)
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="field submission",
            )

        if sub.status != FieldSubmissionStatus.CLARIFICATION_REQUIRED.value:
            raise NeedsOfficerConflictError(
                "Clarification response can only be submitted when clarification is requested."
            )

        prev = sub.status
        sub.clarification_response_notes = payload.response_notes.strip()
        sub.clarification_responded_at = _utcnow()
        if payload.additional_notes is not None:
            sub.additional_notes = (
                payload.additional_notes.strip() or sub.additional_notes
            )
        if payload.affected_people_count is not None:
            sub.affected_people_count = payload.affected_people_count
        if payload.affected_families_count is not None:
            sub.affected_families_count = payload.affected_families_count
        sub.status = FieldSubmissionStatus.UNDER_REVIEW.value
        sub.verification_state = SubmissionVerificationState.IN_PROGRESS.value
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.clarification_submitted",
            branch_id=sub.branch_id,
            from_status=prev,
            to_status=sub.status,
            reason=sub.clarification_response_notes,
        )
        return self._build_submission_detail(sub, ctx)

    def mark_submission_duplicate(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionDuplicateRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="field submission",
        )
        if payload.original_submission_id == sub.id:
            raise NeedsOfficerValidationError(
                "A submission cannot be marked as a duplicate of itself."
            )

        original = self._repo.get_submission_by_id(payload.original_submission_id)
        if original is None:
            raise NeedsOfficerNotFoundError(
                "Original submission referenced for duplicate link was not found."
            )
        enforce_entity_scope(
            ctx,
            entity_org_id=original.organization_id,
            entity_branch_id=original.branch_id,
            entity_label="original field submission",
        )

        prev = sub.status
        sub.status = FieldSubmissionStatus.DUPLICATE_LINKED.value
        sub.duplicate_review_state = DuplicateReviewState.MERGED.value
        sub.duplicate_of_submission_id = original.id
        sub.duplicate_reason = payload.reason.strip()
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = _utcnow()
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.marked_duplicate",
            branch_id=sub.branch_id,
            from_status=prev,
            to_status=sub.status,
            reason=sub.duplicate_reason,
            details={"original_submission_id": str(original.id)},
        )
        return self._build_submission_detail(sub, ctx)

    def reject_submission(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionRejectRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="field submission",
        )
        if sub.status == FieldSubmissionStatus.PROCESSED.value:
            raise NeedsOfficerConflictError(
                "Processed submissions linked to approved needs cannot be rejected."
            )

        prev = sub.status
        sub.status = FieldSubmissionStatus.REJECTED.value
        sub.verification_state = SubmissionVerificationState.REJECTED.value
        sub.rejection_reason = payload.reason.strip()
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = _utcnow()
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.rejected",
            branch_id=sub.branch_id,
            from_status=prev,
            to_status=sub.status,
            reason=sub.rejection_reason,
        )
        return self._build_submission_detail(sub, ctx)

    def link_submission_to_need(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionLinkNeedRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="field submission",
        )

        need = self._repo.get_internal_need_by_id(payload.need_id)
        if need is None:
            raise NeedsOfficerNotFoundError("Target community need was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=need.submitting_organization_id,
            entity_branch_id=need.branch_id,
            entity_label="community need",
        )

        existing = self._session.execute(
            select(NeedSourceSubmission).where(
                NeedSourceSubmission.need_id == need.id,
                NeedSourceSubmission.submission_id == sub.id,
            )
        ).scalar_one_or_none()
        link_type = (
            NeedSourceLinkType.FOLLOW_UP.value
            if payload.is_follow_up
            else NeedSourceLinkType.SOURCE_EVIDENCE.value
        )
        if existing is None:
            self._session.add(
                NeedSourceSubmission(
                    need_id=need.id,
                    submission_id=sub.id,
                    link_type=link_type,
                    linked_by_user_id=principal.user_id,
                )
            )
        else:
            existing.link_type = link_type

        prev = sub.status
        sub.linked_need_id = need.id
        sub.is_follow_up = payload.is_follow_up
        if sub.status == FieldSubmissionStatus.SUBMITTED.value:
            sub.status = FieldSubmissionStatus.UNDER_REVIEW.value
        if payload.notes:
            sub.review_notes = (
                f"{sub.review_notes}\n{payload.notes.strip()}"
                if sub.review_notes
                else payload.notes.strip()
            )
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = _utcnow()
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.linked_to_need",
            branch_id=sub.branch_id,
            from_status=prev,
            to_status=sub.status,
            reason=payload.notes,
            details={"need_id": str(need.id), "is_follow_up": payload.is_follow_up},
        )
        return self._build_submission_detail(sub, ctx)

    def update_submission_review_notes(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionReviewNotesUpdate,
    ) -> FieldSubmissionDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="field submission",
        )
        sub.review_notes = payload.review_notes.strip() or None
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = _utcnow()
        self._session.flush()
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.review_notes_updated",
            branch_id=sub.branch_id,
        )
        return self._build_submission_detail(sub, ctx)

    def _load_submission_for_officer(
        self, principal: AuthenticatedPrincipal, submission_id: UUID
    ) -> tuple[NeedsOfficerActorContext, FieldSubmission]:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        sub = self._repo.get_submission_by_id(submission_id, load_attachments=True)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="field submission",
        )
        return ctx, sub

    def update_submission_verification(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionVerificationUpdateRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx, sub = self._load_submission_for_officer(principal, submission_id)
        if sub.status == FieldSubmissionStatus.REJECTED.value:
            raise NeedsOfficerConflictError(
                "Rejected submissions cannot be verified without reopening."
            )

        actor_name = self._repo.load_user_names({principal.user_id}).get(
            principal.user_id, "Officer"
        )
        now = _utcnow()
        prev_ver = sub.verification_state

        if payload.category is not None:
            sub.category = payload.category.value
        if payload.urgency is not None:
            sub.urgency = payload.urgency.value
        if payload.affected_people_count is not None:
            sub.affected_people_count = payload.affected_people_count
        if payload.affected_families_count is not None:
            sub.affected_families_count = payload.affected_families_count
        if payload.beneficiary_contact_name is not None:
            sub.beneficiary_contact_name = (
                payload.beneficiary_contact_name.strip() or None
            )
        if payload.beneficiary_contact_phone is not None:
            sub.beneficiary_contact_phone = (
                payload.beneficiary_contact_phone.strip() or None
            )
        if payload.beneficiary_contact_email is not None:
            sub.beneficiary_contact_email = (
                payload.beneficiary_contact_email.strip().lower() or None
            )

        domain_data = _parse_domain_verification_data(sub.domain_verification_data)
        gates = domain_data.verification_gates

        if payload.admin_verified is not None:
            gates.admin_verified = payload.admin_verified
            gates.admin_verified_by = actor_name if payload.admin_verified else None
            gates.admin_verified_at = now if payload.admin_verified else None
        if payload.evidence_verified is not None:
            gates.evidence_verified = payload.evidence_verified
            gates.evidence_verified_by = (
                actor_name if payload.evidence_verified else None
            )
            gates.evidence_verified_at = now if payload.evidence_verified else None
        if payload.contact_verified is not None:
            gates.contact_verified = payload.contact_verified

        if payload.food_details is not None:
            domain_data.food_details = payload.food_details
        if payload.medical_details is not None:
            domain_data.medical_details = payload.medical_details
        if payload.ai_field_decisions:
            for k, dec in payload.ai_field_decisions.items():
                domain_data.ai_field_decisions[k] = AiFieldDecision(
                    status=dec.status,
                    human_value=dec.human_value,
                    decided_by_name=dec.decided_by_name or actor_name,
                    decided_at=dec.decided_at or now,
                )

        sub.domain_verification_data = domain_data.model_dump(mode="json")

        if payload.verification_state is not None:
            sub.verification_state = payload.verification_state.value
        elif sub.verification_state == SubmissionVerificationState.UNVERIFIED.value:
            sub.verification_state = SubmissionVerificationState.IN_PROGRESS.value

        # Auto-advance verification_state to verified only when all gates pass & human marks or all checks pass
        contact_logs = self._repo.list_contact_logs(sub.id)
        readiness = self._build_work_order_readiness(sub, domain_data, contact_logs)
        if readiness.is_unlocked and payload.verification_state is None:
            sub.verification_state = SubmissionVerificationState.VERIFIED.value

        if sub.status == FieldSubmissionStatus.SUBMITTED.value:
            sub.status = FieldSubmissionStatus.UNDER_REVIEW.value
        if (
            payload.verification_notes is not None
            and payload.verification_notes.strip()
        ):
            sub.review_notes = payload.verification_notes.strip()
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = now
        self._session.flush()

        # Re-enqueue background similarity matching when matching-relevant fields changed
        if any(
            v is not None
            for v in (
                payload.category,
                payload.urgency,
                payload.affected_people_count,
                payload.affected_families_count,
            )
        ):
            from app.needs_officer.document_understanding import (
                invalidate_submission_understanding,
            )

            sub.matching_status = MatchingStatus.STALE.value
            invalidate_submission_understanding(
                sub, reason="submission_verification_fields_updated"
            )
            self._session.flush()
            job = enqueue_matching_job(
                self._session, sub, trigger_reason="verification_updated"
            )
            self.pending_matching_job_ids.append(job.id)

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action=(
                "submission.ai_suggestion_reviewed"
                if payload.ai_field_decisions
                else "submission.verification_updated"
            ),
            branch_id=sub.branch_id,
            from_status=prev_ver,
            to_status=sub.verification_state,
            reason=payload.verification_notes,
            details={
                "category": sub.category,
                "admin_verified": gates.admin_verified,
                "evidence_verified": gates.evidence_verified,
                "contact_verified": gates.contact_verified,
            },
        )
        return self._build_submission_detail(sub, ctx)

    def add_submission_contact_log(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionContactLogCreateRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx, sub = self._load_submission_for_officer(principal, submission_id)
        assert ctx.organization_id is not None

        entry = SubmissionVerificationLog(
            submission_id=sub.id,
            organization_id=ctx.organization_id,
            contact_target_role=payload.contact_target_role.value,
            contact_channel=payload.contact_channel.value,
            contact_outcome=payload.contact_outcome.value,
            contacted_person_label=(
                payload.contacted_person_label.strip()
                if payload.contacted_person_label
                else None
            ),
            summary_notes=payload.summary_notes.strip(),
            actor_user_id=principal.user_id,
            actor_role=ctx.primary_actor_role,
        )
        self._repo.add_contact_log(entry)

        if payload.contact_outcome.value == "verified":
            domain_data = _parse_domain_verification_data(sub.domain_verification_data)
            domain_data.verification_gates.contact_verified = True
            sub.domain_verification_data = domain_data.model_dump(mode="json")
        if sub.status == FieldSubmissionStatus.SUBMITTED.value:
            sub.status = FieldSubmissionStatus.UNDER_REVIEW.value
        if sub.verification_state == SubmissionVerificationState.UNVERIFIED.value:
            sub.verification_state = SubmissionVerificationState.IN_PROGRESS.value
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = _utcnow()
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.contact_verified",
            branch_id=sub.branch_id,
            reason=entry.summary_notes,
            details={
                "target_role": entry.contact_target_role,
                "channel": entry.contact_channel,
                "outcome": entry.contact_outcome,
            },
        )
        return self._build_submission_detail(sub, ctx)

    def update_submission_clinical_review(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionClinicalReviewRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx, sub = self._load_submission_for_officer(principal, submission_id)
        now = _utcnow()
        prev_status = sub.clinical_review_status
        actor_name = self._repo.load_user_names({principal.user_id}).get(
            principal.user_id, "Officer"
        )
        domain_data = _parse_domain_verification_data(sub.domain_verification_data)

        if payload.action == "request":
            sub.clinical_review_status = ClinicalReviewStatus.REQUESTED.value
            sub.clinical_review_requested_at = now
            sub.clinical_review_requested_by_user_id = principal.user_id
            if payload.notes:
                sub.clinical_review_notes = payload.notes.strip()
            domain_data.verification_gates.clinical_verified = False
            audit_action = "submission.clinical_review_requested"
        elif payload.action == "start_review":
            sub.clinical_review_status = ClinicalReviewStatus.IN_REVIEW.value
            if payload.notes:
                sub.clinical_review_notes = payload.notes.strip()
            if payload.reviewer_name:
                sub.clinical_reviewer_name = payload.reviewer_name.strip()
            audit_action = "submission.clinical_review_started"
        else:
            sub.clinical_review_status = ClinicalReviewStatus.COMPLETED.value
            if payload.notes:
                sub.clinical_review_notes = payload.notes.strip()
            sub.clinical_reviewer_name = (
                payload.reviewer_name.strip()
                if payload.reviewer_name and payload.reviewer_name.strip()
                else (sub.clinical_reviewer_name or actor_name)
            )
            is_verified = (
                True if payload.clinical_verified is None else payload.clinical_verified
            )
            domain_data.verification_gates.clinical_verified = is_verified
            domain_data.verification_gates.clinical_verified_by = (
                sub.clinical_reviewer_name if is_verified else None
            )
            domain_data.verification_gates.clinical_verified_at = (
                now if is_verified else None
            )
            audit_action = "submission.clinical_review_completed"

        sub.domain_verification_data = domain_data.model_dump(mode="json")
        if sub.status == FieldSubmissionStatus.SUBMITTED.value:
            sub.status = FieldSubmissionStatus.UNDER_REVIEW.value
        if sub.verification_state == SubmissionVerificationState.UNVERIFIED.value:
            sub.verification_state = SubmissionVerificationState.IN_PROGRESS.value
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action=audit_action,
            branch_id=sub.branch_id,
            from_status=prev_status,
            to_status=sub.clinical_review_status,
            reason=payload.notes,
            details={"clinical_reviewer_name": sub.clinical_reviewer_name},
        )
        return self._build_submission_detail(sub, ctx)

    def review_submission_duplicates(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionDuplicateReviewRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx, sub = self._load_submission_for_officer(principal, submission_id)
        now = _utcnow()
        prev_dup = sub.duplicate_review_state

        if payload.action == "confirm_unique":
            sub.duplicate_review_state = DuplicateReviewState.CLEARED.value
            sub.duplicate_reason = payload.reason.strip()
            audit_action = "submission.duplicate_cleared"
            details: dict[str, Any] = {"action": "confirm_unique"}
        elif payload.action == "keep_separate":
            sub.duplicate_review_state = DuplicateReviewState.KEPT_SEPARATE.value
            sub.duplicate_reason = payload.reason.strip()
            audit_action = "submission.duplicate_kept_separate"
            details = {"action": "keep_separate"}
        else:
            primary_id = payload.primary_submission_id or sub.id
            primary = (
                sub
                if primary_id == sub.id
                else self._repo.get_submission_by_id(primary_id, load_attachments=True)
            )
            if primary is None:
                raise NeedsOfficerNotFoundError("Primary submission was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=primary.organization_id,
                entity_branch_id=primary.branch_id,
                entity_label="primary field submission",
            )
            secondary_ids = [
                sid
                for sid in dict.fromkeys(payload.secondary_submission_ids)
                if sid != primary.id
            ]
            if not secondary_ids:
                raise NeedsOfficerValidationError(
                    "Select at least one duplicate submission to merge into the primary record."
                )

            merged_titles: list[str] = []
            for sid in secondary_ids:
                sec = self._repo.get_submission_by_id(sid)
                if sec is None:
                    raise NeedsOfficerNotFoundError(
                        f"Duplicate submission '{sid}' was not found."
                    )
                enforce_entity_scope(
                    ctx,
                    entity_org_id=sec.organization_id,
                    entity_branch_id=sec.branch_id,
                    entity_label="duplicate field submission",
                )
                sec_prev = sec.status
                sec.status = FieldSubmissionStatus.DUPLICATE_LINKED.value
                sec.duplicate_of_submission_id = primary.id
                sec.duplicate_review_state = DuplicateReviewState.MERGED.value
                sec.duplicate_reason = payload.reason.strip()
                sec.reviewed_by_user_id = principal.user_id
                sec.reviewed_at = now
                merged_titles.append(sec.title)
                self._record_audit(
                    ctx=ctx,
                    entity_type=AuditEntityType.FIELD_SUBMISSION,
                    entity_id=sec.id,
                    action="submission.merged_into_primary",
                    branch_id=sec.branch_id,
                    from_status=sec_prev,
                    to_status=sec.status,
                    reason=payload.reason.strip(),
                    details={"primary_submission_id": str(primary.id)},
                )

            # Update primary non-destructively & avoid naive double-counting
            primary.duplicate_review_state = DuplicateReviewState.MERGED.value
            primary.duplicate_reason = payload.reason.strip()
            if payload.reconcile_affected_people is not None:
                primary.affected_people_count = payload.reconcile_affected_people
            if payload.reconcile_affected_families is not None:
                primary.affected_families_count = payload.reconcile_affected_families
            sub = primary
            audit_action = "submission.duplicate_merge_executed"
            details = {
                "merged_submission_ids": [str(s) for s in secondary_ids],
                "merged_titles": merged_titles,
                "reconcile_affected_people": payload.reconcile_affected_people,
                "reconcile_affected_families": payload.reconcile_affected_families,
            }

        if sub.status == FieldSubmissionStatus.SUBMITTED.value:
            sub.status = FieldSubmissionStatus.UNDER_REVIEW.value
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = now
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action=audit_action,
            branch_id=sub.branch_id,
            from_status=prev_dup,
            to_status=sub.duplicate_review_state,
            reason=payload.reason.strip(),
            details=details,
        )
        return self._build_submission_detail(sub, ctx)

    def approve_submission_work_order(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionWorkOrderApproveRequest,
    ) -> FieldSubmissionDetailResponse:
        ctx, sub = self._load_submission_for_officer(principal, submission_id)
        assert ctx.organization_id is not None

        contact_logs = self._repo.list_contact_logs(sub.id)
        domain_data = _parse_domain_verification_data(sub.domain_verification_data)
        readiness = self._build_work_order_readiness(sub, domain_data, contact_logs)
        if not readiness.is_unlocked:
            raise NeedsOfficerConflictError(
                "Final NGO Work Order is locked until verification completes: "
                + "; ".join(readiness.blocking_reasons)
            )

        category = NeedCategory(sub.category or NeedCategory.OTHER.value)
        try:
            normalized_skills = validate_and_normalize_skills(
                category,
                [s.model_dump() for s in payload.required_skills],
                require_positive_counts=True,
            )
        except (ValueError, TypeError) as exc:
            raise NeedsOfficerValidationError(str(exc)) from exc

        req_resources = [r.model_dump() for r in payload.required_resources]
        if not req_resources:
            if (
                category == NeedCategory.FOOD_AND_NUTRITION
                and domain_data.food_details
                and domain_data.food_details.food_items_needed
            ):
                req_resources = [
                    r.model_dump() for r in domain_data.food_details.food_items_needed
                ]
            elif (
                category == NeedCategory.HEALTHCARE
                and domain_data.medical_details
                and domain_data.medical_details.medical_items_needed
            ):
                req_resources = [
                    r.model_dump()
                    for r in domain_data.medical_details.medical_items_needed
                ]

        if not req_resources:
            raise NeedsOfficerValidationError(
                "Add at least one structured Food ration or Medical item/service before approving the Work Order."
            )

        org = ctx.organization
        branch = (
            next(
                (b for b in ctx.accessible_branches if b.id == sub.branch_id),
                None,
            )
            if sub.branch_id
            else None
        )
        # Keep CommunityNeed free of beneficiary PII — use NGO/officer operational contact
        op_contact_name = (
            ctx.principal_name
            if hasattr(ctx, "principal_name")
            else (
                self._repo.load_user_names({principal.user_id}).get(
                    principal.user_id, "Needs Officer"
                )
            )
        )
        op_contact_email = (branch.contact_email if branch else None) or (
            org.contact_email if org else None
        )
        op_contact_phone = (branch.contact_phone if branch else None) or (
            org.contact_phone if org else None
        )

        need: CommunityNeed | None = (
            self._repo.get_internal_need_by_id(sub.linked_need_id)
            if sub.linked_need_id
            else None
        )
        work_order_meta = {
            "contributed_resources": [
                r.model_dump() for r in payload.contributed_resources
            ],
            "clinical_reference": payload.clinical_reference
            or sub.clinical_reviewer_name,
            "allocation_plan": payload.allocation_plan,
            "dispatch_readiness_notes": payload.dispatch_readiness_notes,
        }
        now = _utcnow()

        if need is None:
            need = CommunityNeed(
                title=(payload.title or sub.title).strip(),
                description=(payload.description or sub.description).strip(),
                category=category.value,
                urgency=(payload.urgency.value if payload.urgency else sub.urgency),
                address_line=sub.address_line,
                locality=sub.locality,
                city=sub.city,
                district=sub.district,
                state_province=sub.state_province,
                country_code=sub.country_code,
                required_resources=req_resources,
                required_skills=normalized_skills,
                manpower_required=payload.manpower_required,
                min_manpower_required=(
                    payload.min_manpower_required if payload.manpower_required else None
                ),
                contact_name=op_contact_name,
                contact_phone=op_contact_phone,
                contact_email=op_contact_email,
                is_sensitive_or_high_impact=(
                    sub.urgency == NeedUrgency.CRITICAL.value
                    or category == NeedCategory.HEALTHCARE
                ),
                status=NeedStatus.OPEN.value,
                source_type=NeedSourceType.NGO.value,
                submitted_by_user_id=principal.user_id,
                submitting_organization_id=ctx.organization_id,
                disclose_source=False,
                visibility_scope=NeedVisibilityScope.NGO_INTERNAL.value,
                workflow_status=NeedWorkflowStatus.PENDING_APPROVAL.value,
                branch_id=sub.branch_id,
                work_order_data=work_order_meta,
            )
            self._session.add(need)
            self._session.flush()
            self._session.add(
                NeedSourceSubmission(
                    need_id=need.id,
                    submission_id=sub.id,
                    link_type=NeedSourceLinkType.SOURCE_EVIDENCE.value,
                    linked_by_user_id=principal.user_id,
                )
            )
        else:
            if payload.title:
                need.title = payload.title.strip()
            if payload.description:
                need.description = payload.description.strip()
            if payload.urgency:
                need.urgency = payload.urgency.value
            need.category = category.value
            need.required_resources = req_resources
            need.required_skills = normalized_skills
            need.manpower_required = payload.manpower_required
            need.min_manpower_required = (
                payload.min_manpower_required if payload.manpower_required else None
            )
            need.work_order_data = work_order_meta

        policy = self._get_or_default_policy(ctx.organization_id)
        req_count, policy_code, _ = self._evaluate_policy_for_need(policy, need)
        need.required_approvals_count = req_count
        need.submitted_for_approval_at = need.submitted_for_approval_at or now

        existing_approvals = self._current_cycle_approvals(
            need, self._repo.load_approval_records(need.id)
        )
        can_approve, _ = self._check_caller_can_approve_now(
            ctx, need, policy, existing_approvals
        )

        if can_approve:
            step_number = 2 if len(existing_approvals) >= 1 else 1
            self._repo.add_approval_record(
                NeedApprovalRecord(
                    need_id=need.id,
                    organization_id=ctx.organization_id,
                    step_number=step_number,
                    approver_user_id=principal.user_id,
                    approver_role=ctx.primary_actor_role,
                    decision=NeedApprovalDecision.APPROVED.value,
                    policy_applied=policy_code,
                    reason=(
                        payload.approval_reason.strip()
                        if payload.approval_reason
                        else "Work Order approved from Needs Officer Workspace."
                    ),
                    decided_at=now,
                )
            )
            if len(existing_approvals) + 1 >= req_count:
                need.workflow_status = NeedWorkflowStatus.APPROVED.value
                need.approved_at = now
                need.approved_by_user_id = principal.user_id
                self._handoff_approved_need_to_active_needs(need, ctx)
                wo_action = "work_order.approved"
            else:
                need.workflow_status = (
                    NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value
                )
                wo_action = "work_order.approved_step_1"
        else:
            need.workflow_status = NeedWorkflowStatus.PENDING_APPROVAL.value
            wo_action = "work_order.submitted_for_approval"

        prev_sub_status = sub.status
        sub.linked_need_id = need.id
        sub.verification_state = SubmissionVerificationState.VERIFIED.value
        sub.status = FieldSubmissionStatus.PROCESSED.value
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = now
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action=wo_action,
            branch_id=sub.branch_id,
            from_status=prev_sub_status,
            to_status=sub.status,
            reason=payload.approval_reason,
            details={
                "need_id": str(need.id),
                "workflow_status": need.workflow_status,
                "required_resources_count": len(req_resources),
            },
        )
        return self._build_submission_detail(sub, ctx)

    # ------------------------------------------------------------------
    # Screen C — Assessment Groups
    # ------------------------------------------------------------------

    def _find_latest_need_for_groups(
        self, group_ids: set[UUID]
    ) -> dict[UUID, CommunityNeed]:
        if not group_ids:
            return {}
        rows = list(
            self._session.execute(
                select(CommunityNeed)
                .where(CommunityNeed.assessment_group_id.in_(group_ids))
                .order_by(CommunityNeed.updated_at.desc())
            )
            .scalars()
            .all()
        )
        result: dict[UUID, CommunityNeed] = {}
        for row in rows:
            if row.assessment_group_id and row.assessment_group_id not in result:
                result[row.assessment_group_id] = row
        return result

    def _serialize_group_list_item(
        self,
        group: AssessmentGroup,
        user_names: dict[UUID, str],
        branch_names: dict[UUID, str],
        linked_needs: dict[UUID, CommunityNeed],
        *,
        scan_pool: list[FieldSubmission] | None = None,
    ) -> AssessmentGroupListItem:
        links = list(group.submission_links or [])
        dates = [
            _ensure_utc(lnk.submission.submitted_at)
            for lnk in links
            if lnk.submission is not None and lnk.submission.submitted_at is not None
        ]
        clean_dates = [d for d in dates if d is not None]
        conflicts = self._compute_group_conflicts(links)
        linked = linked_needs.get(group.id)
        (
            primary_cat,
            categories,
            highest_urg,
            priority_score,
            confirmed_dups,
            pending_dups,
            new_count,
        ) = _derive_group_operational_summary(
            links, scan_pool=scan_pool, user_names=user_names
        )
        distinct_volunteers = len(
            {
                lnk.submission.submitted_by_user_id
                for lnk in links
                if lnk.submission is not None
            }
        )
        finalized_alerts_count = int(
            self._session.scalar(
                select(func.count(SubmissionSimilarityMatch.id)).where(
                    SubmissionSimilarityMatch.target_group_id == group.id,
                    SubmissionSimilarityMatch.decision_state
                    == SimilarityDecisionState.SUGGESTED.value,
                )
            )
            or 0
        )

        # Phase 4: Evaluate centralized cluster eligibility live on read (catches staleness immediately)
        from app.needs_officer.clustering_verification import (
            _load_group_pair_matches,
            evaluate_cluster_eligibility,
        )

        member_sub_ids = [
            lnk.submission_id for lnk in links if lnk.submission is not None
        ]
        pair_matches = _load_group_pair_matches(self._session, member_sub_ids)
        eligibility = evaluate_cluster_eligibility(
            group=group,
            links=links,
            settings=get_settings(),
            pair_matches=pair_matches,
        )
        validated_out = eligibility.validated_output
        raw_prov = group.ai_verification_provenance or {}
        safe_prov = (
            {
                key: raw_prov[key]
                for key in (
                    "task_id",
                    "schema_version",
                    "provider_id",
                    "model_id",
                    "verified_at",
                    "expires_at",
                    "fallback_used",
                    "error_category",
                    "is_mock",
                    "stale_reason",
                )
                if key in raw_prov and raw_prov[key] is not None
            }
            if raw_prov
            else None
        )
        if eligibility.is_stale and safe_prov is not None:
            safe_prov["stale_reason"] = eligibility.stale_reason

        return AssessmentGroupListItem(
            id=group.id,
            title=group.title,
            locality=group.locality,
            primary_pin_code=group.primary_pin_code,
            primary_landmark=group.primary_landmark,
            branch_id=group.branch_id,
            branch_name=branch_names.get(group.branch_id) if group.branch_id else None,
            status=AssessmentGroupStatus(group.status),
            group_origin=GroupOrigin(
                group.group_origin or GroupOrigin.OFFICER_CREATED.value
            ),
            is_finalized=bool(group.is_finalized),
            finalized_at=_ensure_utc(group.finalized_at),
            cluster_version=group.cluster_version or 1,
            submission_count=len(links),
            distinct_volunteer_count=distinct_volunteers,
            primary_category=primary_cat,
            categories=categories,
            highest_urgency=highest_urg,
            priority_score=priority_score,
            confirmed_duplicate_count=confirmed_dups,
            pending_duplicate_count=pending_dups,
            new_submissions_count=new_count,
            earliest_submission_at=min(clean_dates) if clean_dates else None,
            latest_submission_at=max(clean_dates) if clean_dates else None,
            has_conflicts=len(conflicts) > 0,
            similarity_summary=group.similarity_summary,
            finalized_alerts_count=finalized_alerts_count,
            linked_need_id=linked.id if linked else None,
            linked_need_title=linked.title if linked else None,
            linked_need_workflow_status=(
                NeedWorkflowStatus(linked.workflow_status) if linked else None
            ),
            cluster_eligibility_state=eligibility.eligibility_state.value,
            is_ai_supported_cluster=eligibility.is_ai_supported_cluster,
            cluster_presentation_label=eligibility.presentation_label,
            human_review_required=eligibility.human_review_required,
            ai_verification_status=group.ai_verification_status,
            ai_verification_stale=eligibility.is_stale,
            ai_verified_at=_ensure_utc(group.ai_verified_at),
            ai_verification_explanation=(
                validated_out.explanation if validated_out else None
            ),
            ai_supporting_factors=(
                list(validated_out.supporting_factors) if validated_out else []
            ),
            ai_conflicting_signals=(
                list(validated_out.conflicting_signals) if validated_out else []
            ),
            ai_limitations=(list(validated_out.limitations) if validated_out else []),
            ai_missing_context=(
                list(validated_out.missing_context) if validated_out else []
            ),
            ai_group_cohesion_assessment=(
                validated_out.group_cohesion_assessment if validated_out else None
            ),
            ai_recommended_action=(
                validated_out.recommended_action if validated_out else None
            ),
            ai_evidence_strength=(
                validated_out.evidence_strength.value
                if validated_out and validated_out.evidence_strength
                else None
            ),
            ai_verification_provenance=safe_prov,
            human_review_decision=group.human_review_decision,
            human_reviewed_at=_ensure_utc(group.human_reviewed_at),
            human_review_notes=group.human_review_notes,
            created_by_name=user_names.get(group.created_by_user_id, "Officer"),
            created_at=_ensure_utc(group.created_at) or _utcnow(),
            updated_at=_ensure_utc(group.updated_at) or _utcnow(),
        )

    def _build_group_detail(
        self, group: AssessmentGroup
    ) -> AssessmentGroupDetailResponse:
        links = list(group.submission_links or [])
        sub_ids = {lnk.submission_id for lnk in links}
        user_ids = {group.created_by_user_id} | {
            lnk.submission.submitted_by_user_id
            for lnk in links
            if lnk.submission is not None
        }
        branch_ids = {
            bid
            for bid in (
                [group.branch_id]
                + [lnk.submission.branch_id for lnk in links if lnk.submission]
            )
            if bid is not None
        }
        user_names = self._repo.load_user_names(user_ids)
        branch_names = self._repo.load_branch_names(branch_ids)
        att_counts = self._repo.load_attachment_counts(sub_ids)
        linked_needs = self._find_latest_need_for_groups({group.id})

        base = self._serialize_group_list_item(
            group, user_names, branch_names, linked_needs
        )
        conflicts = self._compute_group_conflicts(links)
        members = [
            AssessmentGroupMemberSubmission(
                link_id=lnk.id,
                relation_type=GroupSubmissionRelation(lnk.relation_type),
                notes=lnk.notes,
                added_at=_ensure_utc(lnk.added_at) or _utcnow(),
                submission=self._serialize_submission_list_item(
                    lnk.submission, user_names, branch_names, att_counts
                ),
            )
            for lnk in sorted(
                links,
                key=lambda x: (
                    _ensure_utc(x.added_at) or datetime.min.replace(tzinfo=UTC)
                ),
            )
            if lnk.submission is not None
        ]
        audit_logs = self._repo.list_audit_logs_for_entity(
            AuditEntityType.ASSESSMENT_GROUP, group.id
        )
        return AssessmentGroupDetailResponse(
            **base.model_dump(),
            notes=group.notes,
            submissions=members,
            conflicts=conflicts,
            finalized_group_alerts=self._serialize_finalized_group_alerts(group.id),
            audit_history=self._serialize_audit_logs(audit_logs),
        )

    def list_assessment_groups(
        self,
        principal: AuthenticatedPrincipal,
        *,
        status: AssessmentGroupStatus | None = None,
        category: NeedCategory | None = None,
        urgency: NeedUrgency | None = None,
        sort_by: str = "priority",
        branch_id: UUID | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> AssessmentGroupListResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        branch_filter = resolve_branch_filter(ctx, branch_id)
        # Fetch up to 200 groups in authorized scope to compute priority ranking & derived filters cleanly
        groups, _ = self._repo.list_groups(
            organization_id=ctx.organization_id,
            allowed_branch_ids=branch_filter,
            status=status.value if status else None,
            search=search,
            skip=0,
            limit=200,
        )
        group_ids = {g.id for g in groups}
        user_ids = {g.created_by_user_id for g in groups}
        for g in groups:
            for lnk in g.submission_links or []:
                if lnk.submission is not None:
                    user_ids.add(lnk.submission.submitted_by_user_id)
        branch_ids = {g.branch_id for g in groups if g.branch_id is not None}

        user_names = self._repo.load_user_names(user_ids)
        branch_names = self._repo.load_branch_names(branch_ids)
        linked_needs = self._find_latest_need_for_groups(group_ids)
        scan_pool = self._repo.list_org_submissions_for_duplicate_scan(
            organization_id=ctx.organization_id,
            allowed_branch_ids=branch_filter,
            limit=80,
        )

        serialized = [
            self._serialize_group_list_item(
                g, user_names, branch_names, linked_needs, scan_pool=scan_pool
            )
            for g in groups
        ]
        if category is not None:
            serialized = [
                item
                for item in serialized
                if item.primary_category == category or category in item.categories
            ]
        if urgency is not None:
            serialized = [
                item for item in serialized if item.highest_urgency == urgency
            ]

        if sort_by == "priority":
            serialized.sort(
                key=lambda item: (
                    -_URGENCY_SEVERITY_WEIGHT.get(item.highest_urgency.value, 0),
                    -item.priority_score,
                    -(item.latest_submission_at or item.updated_at).timestamp(),
                )
            )
        elif sort_by == "report_count":
            serialized.sort(
                key=lambda item: (
                    -item.submission_count,
                    -item.updated_at.timestamp(),
                )
            )
        else:
            serialized.sort(key=lambda item: -item.updated_at.timestamp())

        total = len(serialized)
        paged = serialized[skip : skip + limit]
        return AssessmentGroupListResponse(
            items=paged,
            total=total,
            skip=skip,
            limit=limit,
        )

    def create_assessment_group(
        self,
        principal: AuthenticatedPrincipal,
        payload: AssessmentGroupCreateRequest,
    ) -> AssessmentGroupDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        branch_id = resolve_branch_for_write(ctx, payload.branch_id)
        group = AssessmentGroup(
            organization_id=ctx.organization_id,
            branch_id=branch_id,
            title=payload.title.strip(),
            locality=payload.locality.strip() if payload.locality else None,
            notes=payload.notes.strip() if payload.notes else None,
            status=AssessmentGroupStatus.OPEN.value,
            created_by_user_id=principal.user_id,
        )
        self._repo.add_group(group)

        for idx, sid in enumerate(dict.fromkeys(payload.submission_ids)):
            sub = self._repo.get_submission_by_id(sid)
            if sub is None:
                raise NeedsOfficerNotFoundError(f"Submission '{sid}' was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="field submission",
            )
            if group.branch_id is None and sub.branch_id is not None:
                group.branch_id = sub.branch_id
            if not group.locality and (sub.locality or sub.city):
                group.locality = sub.locality or sub.city
            self._repo.add_group_submission_link(
                AssessmentGroupSubmission(
                    group_id=group.id,
                    submission_id=sub.id,
                    relation_type=(
                        GroupSubmissionRelation.PRIMARY.value
                        if idx == 0
                        else GroupSubmissionRelation.SUPPORTING.value
                    ),
                    added_by_user_id=principal.user_id,
                )
            )

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.created",
            branch_id=group.branch_id,
            to_status=group.status,
            details={
                "title": group.title,
                "initial_submissions": len(payload.submission_ids),
            },
        )
        loaded = self._repo.get_group_by_id(group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def get_assessment_group_detail(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
    ) -> AssessmentGroupDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )
        return self._build_group_detail(group)

    def update_assessment_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
        payload: AssessmentGroupUpdateRequest,
    ) -> AssessmentGroupDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )

        prev_status = group.status
        if (
            group.is_finalized
            and payload.status is not None
            and payload.status
            not in (
                AssessmentGroupStatus.FINALIZED,
                AssessmentGroupStatus.DRAFT_CREATED,
                AssessmentGroupStatus.CLOSED,
            )
        ):
            raise NeedsOfficerConflictError(
                "Finalized Assessment Groups cannot be reopened to an unfinalized state."
            )
        if payload.title is not None:
            group.title = payload.title.strip()
        if payload.locality is not None:
            group.locality = payload.locality.strip() or None
        if payload.notes is not None:
            group.notes = payload.notes.strip() or None
        if payload.status is not None:
            group.status = payload.status.value
        if group.group_origin == GroupOrigin.SYSTEM_SUGGESTED.value:
            group.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        group.cluster_version = (group.cluster_version or 1) + 1
        from app.needs_officer.clustering_verification import (
            invalidate_cluster_verification,
        )

        invalidate_cluster_verification(group, reason="group_updated")
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.updated",
            branch_id=group.branch_id,
            from_status=prev_status,
            to_status=group.status,
            details={"title": group.title},
        )
        return self._build_group_detail(group)

    def add_submission_to_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
        payload: AssessmentGroupAddSubmissionRequest,
    ) -> AssessmentGroupDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )
        if group.is_finalized:
            raise NeedsOfficerConflictError(
                "Finalized Assessment Groups are locked and cannot accept additional submissions."
            )

        sub = self._repo.get_submission_by_id(payload.submission_id)
        if sub is None:
            raise NeedsOfficerNotFoundError("Field submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="field submission",
        )

        existing = self._repo.get_group_submission_link(group.id, sub.id)
        if existing is not None:
            raise NeedsOfficerConflictError(
                "This submission is already in the assessment group."
            )

        self._repo.add_group_submission_link(
            AssessmentGroupSubmission(
                group_id=group.id,
                submission_id=sub.id,
                relation_type=payload.relation_type.value,
                notes=payload.notes.strip() if payload.notes else None,
                added_by_user_id=principal.user_id,
            )
        )
        if group.status in (
            AssessmentGroupStatus.OPEN.value,
            AssessmentGroupStatus.SUGGESTED.value,
        ):
            group.status = AssessmentGroupStatus.IN_REVIEW.value
        if group.group_origin == GroupOrigin.SYSTEM_SUGGESTED.value:
            group.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        group.cluster_version = (group.cluster_version or 1) + 1
        from app.needs_officer.clustering_verification import (
            invalidate_cluster_verification,
        )

        invalidate_cluster_verification(group, reason="submission_added")
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.submission_added",
            branch_id=group.branch_id,
            details={
                "submission_id": str(sub.id),
                "relation_type": payload.relation_type.value,
            },
        )
        self._session.expire(group, ["submission_links"])
        loaded = self._repo.get_group_by_id(group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def update_group_submission_relation(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
        submission_id: UUID,
        payload: AssessmentGroupUpdateSubmissionRequest,
    ) -> AssessmentGroupDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )

        link = self._repo.get_group_submission_link(group.id, submission_id)
        if link is None:
            raise NeedsOfficerNotFoundError(
                "Submission is not linked to this assessment group."
            )
        if group.is_finalized:
            raise NeedsOfficerConflictError(
                "Finalized Assessment Groups are locked and membership classifications cannot be modified."
            )

        link.relation_type = payload.relation_type.value
        if payload.notes is not None:
            link.notes = payload.notes.strip() or None
        if group.group_origin == GroupOrigin.SYSTEM_SUGGESTED.value:
            group.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        group.cluster_version = (group.cluster_version or 1) + 1
        from app.needs_officer.clustering_verification import (
            invalidate_cluster_verification,
        )

        invalidate_cluster_verification(group, reason="submission_relation_updated")
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.submission_relation_updated",
            branch_id=group.branch_id,
            details={
                "submission_id": str(submission_id),
                "relation_type": payload.relation_type.value,
            },
        )
        self._session.expire(group, ["submission_links"])
        loaded = self._repo.get_group_by_id(group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def delete_assessment_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
        *,
        reason: str | None = None,
    ) -> AssessmentGroupDeleteResponse:
        """Delete an Assessment Group safely while preserving all underlying source records."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )

        # Safeguard: never delete a group that already produced approved or approval-pending Needs
        linked_needs = list(
            self._session.scalars(
                select(CommunityNeed).where(
                    CommunityNeed.assessment_group_id == group.id
                )
            ).all()
        )
        protected_needs = [
            n
            for n in linked_needs
            if n.workflow_status
            in (
                NeedWorkflowStatus.APPROVED.value,
                NeedWorkflowStatus.PENDING_APPROVAL.value,
                NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value,
            )
        ]
        if protected_needs:
            raise NeedsOfficerConflictError(
                "This Assessment Group has already produced an approved or approval-pending "
                "Community Need and cannot be deleted to preserve operational traceability."
            )

        # Detach any draft/returned/rejected Needs without deleting them or their source evidence links
        detached_need_ids: list[UUID] = []
        for need in linked_needs:
            need.assessment_group_id = None
            detached_need_ids.append(need.id)

        # Clear target_group_id pointers on similarity matches so no dangling references remain
        linked_matches = list(
            self._session.scalars(
                select(SubmissionSimilarityMatch).where(
                    SubmissionSimilarityMatch.target_group_id == group.id
                )
            ).all()
        )
        for match in linked_matches:
            match.target_group_id = None

        # Detach all member associations while keeping underlying FieldSubmissions & attachments intact
        detached_submission_ids: list[UUID] = [
            lnk.submission_id for lnk in (group.submission_links or [])
        ]
        group.submission_links.clear()
        self._session.flush()

        group_title = group.title
        prev_status = group.status
        group_branch_id = group.branch_id
        clean_reason = reason.strip() if reason and reason.strip() else None

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.deleted",
            branch_id=group_branch_id,
            from_status=prev_status,
            to_status="deleted",
            reason=clean_reason,
            details={
                "title": group_title,
                "detached_submission_ids": [
                    str(sid) for sid in detached_submission_ids
                ],
                "detached_need_ids": [str(nid) for nid in detached_need_ids],
                "underlying_records_preserved": True,
            },
        )
        self._repo.delete_group(group)

        return AssessmentGroupDeleteResponse(
            deleted_group_id=group_id,
            title=group_title,
            detached_submission_ids=detached_submission_ids,
            detached_need_ids=detached_need_ids,
            message=(
                f"Assessment Group '{group_title}' was deleted. "
                f"{len(detached_submission_ids)} member association(s) were removed and all original records remain intact."
            ),
        )

    def remove_submission_from_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
        submission_id: UUID,
    ) -> AssessmentGroupDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )

        link = self._repo.get_group_submission_link(group.id, submission_id)
        if link is None:
            raise NeedsOfficerNotFoundError(
                "Submission is not linked to this assessment group."
            )
        if group.is_finalized:
            raise NeedsOfficerConflictError(
                "Finalized Assessment Groups are locked and submissions cannot be removed."
            )
        remaining_member_ids = [
            lnk.submission_id
            for lnk in (group.submission_links or [])
            if lnk.submission_id != submission_id
        ]
        self._repo.delete_group_submission_link(link)

        # Record human rejection on suggested pairwise matches so background matching never re-adds it
        if remaining_member_ids:
            suggested_matches = list(
                self._session.scalars(
                    select(SubmissionSimilarityMatch).where(
                        SubmissionSimilarityMatch.decision_state
                        == SimilarityDecisionState.SUGGESTED.value,
                        or_(
                            (
                                SubmissionSimilarityMatch.source_submission_id
                                == submission_id
                            )
                            & (
                                SubmissionSimilarityMatch.target_submission_id.in_(
                                    remaining_member_ids
                                )
                            ),
                            (
                                SubmissionSimilarityMatch.target_submission_id
                                == submission_id
                            )
                            & (
                                SubmissionSimilarityMatch.source_submission_id.in_(
                                    remaining_member_ids
                                )
                            ),
                        ),
                    )
                ).all()
            )
            now = _utcnow()
            for match in suggested_matches:
                match.decision_state = SimilarityDecisionState.REJECTED.value
                match.decided_by_user_id = principal.user_id
                match.decided_at = now
                match.decision_notes = "Officer removed report from cluster; prevented automatic re-grouping."

        if group.group_origin == GroupOrigin.SYSTEM_SUGGESTED.value:
            group.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        group.cluster_version = (group.cluster_version or 1) + 1
        from app.needs_officer.clustering_verification import (
            invalidate_cluster_verification,
        )

        invalidate_cluster_verification(group, reason="submission_removed")
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.submission_removed",
            branch_id=group.branch_id,
            details={"submission_id": str(submission_id)},
        )
        self._session.expire(group, ["submission_links"])
        loaded = self._repo.get_group_by_id(group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    # ------------------------------------------------------------------
    # Unified Intake, Similarity Decisions & Group Lifecycle Operations
    # ------------------------------------------------------------------

    def extract_submission_intake(
        self,
        principal: AuthenticatedPrincipal,
        payload: SubmissionIntakeExtractRequest,
    ) -> SubmissionIntakeExtractResponse:
        """Secure backend AI/OCR extraction for volunteer forms (never exposes AI keys)."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        user_roles = {g.role_code.value for g in principal.grants}
        is_independent_reporter = bool(
            user_roles & {"independent_social_worker", "field_reporter"}
        )
        if not (
            ctx.can_submit_field_report
            or ctx.can_access_workspace
            or is_independent_reporter
        ):
            raise NeedsOfficerAuthorizationError(
                "An active verified NGO membership or independent reporter role is required to use intake extraction."
            )
        if not payload.raw_text and not payload.file_content_base64:
            raise NeedsOfficerValidationError(
                "Provide survey notes text or upload a document/image for extraction."
            )
        from app.ai.dependencies import resolve_user_ai_assist_enabled

        user_ai_assist_enabled = resolve_user_ai_assist_enabled(
            self._session, principal.user_id
        )
        try:
            result = extract_intake_fields(
                raw_text=payload.raw_text,
                file_name=payload.file_name,
                mime_type=payload.mime_type,
                file_content_base64=payload.file_content_base64,
                settings=get_settings(),
                user_ai_assist_enabled=user_ai_assist_enabled,
                db=self._session,
            )
        except ValueError as exc:
            raise NeedsOfficerValidationError(str(exc)) from exc
        return SubmissionIntakeExtractResponse(**result)

    def extract_need_intake_with_ai(
        self,
        principal: AuthenticatedPrincipal,
        payload: NeedIntakeAiExtractRequest,
    ) -> NeedIntakeAiExtractResponse:
        """Transform unstructured NGO requirement text into structured draft suggestions via UnifiedAIGateway."""
        from app.ai.dependencies import resolve_user_ai_assist_enabled
        from app.needs_officer.intake_ai import extract_need_intake_with_gateway

        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        resolved_branch_id = (
            resolve_branch_for_write(ctx, payload.branch_id)
            if payload.branch_id is not None
            else (
                ctx.accessible_branches[0].id
                if not ctx.is_org_wide_scope and len(ctx.accessible_branches) == 1
                else None
            )
        )
        branch_name = None
        if resolved_branch_id is not None:
            branch_names = self._repo.load_branch_names({resolved_branch_id})
            branch_name = branch_names.get(resolved_branch_id)

        user_ai_assist_enabled = resolve_user_ai_assist_enabled(
            self._session, principal.user_id
        )
        result = extract_need_intake_with_gateway(
            self._session,
            requirement_text=payload.requirement_text,
            organization_id=ctx.organization_id,
            branch_name=branch_name,
            language_hint=payload.language_hint,
            user_ai_assist_enabled=user_ai_assist_enabled,
            settings=self._settings or get_settings(),
        )
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=ctx.organization_id,
            action="intake.ai_extracted",
            branch_id=resolved_branch_id,
            details={
                "success": result.success,
                "ai_availability_state": result.ai_availability_state,
                "external_ai_used": result.external_ai_used,
                "provider_id": result.provider_id,
                "model_id": result.model_id,
                "error_category": result.error_category,
                "suggested_fields": result.suggested_fields,
                "human_review_required": True,
                "auto_submitted": False,
            },
        )
        return result

    def correct_field_submission(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionCorrectionRequest,
    ) -> FieldSubmissionDetailResponse:
        """Authorized correction of matching-relevant fields while preserving original snapshot."""
        ctx, sub = self._load_submission_for_officer(principal, submission_id)

        if sub.original_submission_snapshot is None:
            sub.original_submission_snapshot = {
                "title": sub.title,
                "description": sub.description,
                "locality": sub.locality,
                "pin_code": sub.pin_code,
                "ward_or_gp": sub.ward_or_gp,
                "landmark": sub.landmark,
                "city": sub.city,
                "district": sub.district,
                "state_province": sub.state_province,
                "urgency": sub.urgency,
                "category": sub.category,
                "affected_people_count": sub.affected_people_count,
                "affected_families_count": sub.affected_families_count,
                "beneficiary_family_info": sub.beneficiary_family_info,
                "additional_feedback": sub.additional_feedback,
                "captured_at": _utcnow().isoformat(),
            }

        changed_fields: list[str] = []
        updates = payload.model_dump(exclude_unset=True, exclude={"correction_reason"})
        for field_name, new_val in updates.items():
            if field_name == "pin_code":
                new_val = normalize_pin_code(new_val)
            elif field_name in ("category", "urgency") and new_val is not None:
                new_val = new_val.value if hasattr(new_val, "value") else str(new_val)
            elif isinstance(new_val, str):
                new_val = new_val.strip() or None
            if getattr(sub, field_name) != new_val:
                setattr(sub, field_name, new_val)
                changed_fields.append(field_name)

        if changed_fields:
            from app.needs_officer.clustering_verification import (
                invalidate_stale_clusters_for_submission,
            )
            from app.needs_officer.document_understanding import (
                invalidate_submission_understanding,
            )
            from app.needs_officer.draft_assistance import (
                invalidate_stale_drafts_for_submission,
            )
            from app.needs_officer.inventory_assistance import (
                invalidate_stale_inventory_assistance_for_submission,
            )
            from app.needs_officer.matching_verification import (
                invalidate_stale_matches_for_submission,
            )
            from app.needs_officer.multilingual import (
                invalidate_stale_translation_for_submission,
            )

            sub.matching_status = MatchingStatus.STALE.value
            invalidate_stale_matches_for_submission(self._session, sub.id)
            invalidate_stale_clusters_for_submission(self._session, sub.id)
            invalidate_stale_drafts_for_submission(self._session, sub.id)
            invalidate_stale_inventory_assistance_for_submission(self._session, sub.id)
            invalidate_submission_understanding(sub, reason="submission_corrected")
            invalidate_stale_translation_for_submission(
                self._session, sub, reason="submission_corrected"
            )
            self._session.flush()
            job = enqueue_matching_job(self._session, sub, trigger_reason="corrected")
            self.pending_matching_job_ids.append(job.id)
            self._record_audit(
                ctx=ctx,
                entity_type=AuditEntityType.FIELD_SUBMISSION,
                entity_id=sub.id,
                action="submission.corrected",
                branch_id=sub.branch_id,
                reason=payload.correction_reason.strip(),
                details={"changed_fields": changed_fields},
            )
        return self._build_submission_detail(sub, ctx)

    def understand_field_submission(
        self,
        principal: AuthenticatedPrincipal,
        submission_id: UUID,
        payload: SubmissionUnderstandRequest,
    ) -> FieldSubmissionDetailResponse:
        """Run Phase 6 privacy-safe, gateway-routed NGO document / field-report understanding."""
        from app.ai.dependencies import resolve_user_ai_assist_enabled
        from app.needs_officer.document_understanding import (
            understand_field_submission as run_submission_understanding,
        )

        ctx, sub = self._load_submission_for_officer(principal, submission_id)
        raw_attachments = list(sub.attachments or [])

        target_att: FieldSubmissionAttachment | None = None
        target_bytes: bytes | None = None
        if payload.attachment_id is not None:
            for att in raw_attachments:
                if att.id == payload.attachment_id:
                    target_att = att
                    break
            if target_att is None:
                raise NeedsOfficerNotFoundError(
                    "Attachment was not found on this field submission."
                )
            if self._storage is not None:
                try:
                    target_bytes = self._storage.read_file(target_att.storage_path)
                except (OSError, RuntimeError, ValueError, LookupError) as exc:
                    logger.warning(
                        "Unable to read attachment bytes for Phase 6 understanding: %s",
                        exc,
                    )
                    target_bytes = None

        user_pref = resolve_user_ai_assist_enabled(self._session, principal.user_id)
        result = run_submission_understanding(
            self._session,
            sub,
            raw_attachments,
            document_kind=payload.document_kind,
            attachment_bytes=target_bytes,
            attachment_meta=target_att,
            language_hint=payload.language_hint,
            user_ai_assist_enabled=user_pref,
            settings=get_settings(),
            correlation_id=f"officer-understand-{str(sub.id)[:8]}",
        )
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.ai_understanding_evaluated",
            branch_id=sub.branch_id,
            details={
                "document_kind": payload.document_kind,
                "attachment_id": str(target_att.id) if target_att else None,
                "understanding_state": result.understanding_state.value,
                "ai_availability_state": result.ai_availability_state,
                "external_ai_used": result.external_ai_used,
                "provider_id": result.provenance.get("provider_id"),
                "model_id": result.provenance.get("model_id"),
            },
        )
        return self._build_submission_detail(sub, ctx)

    def finalize_assessment_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
        payload: AssessmentGroupFinalizeRequest,
    ) -> AssessmentGroupDetailResponse:
        """Finalize an Assessment Group, locking membership against automatic background changes."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )
        active_members = [
            lnk
            for lnk in (group.submission_links or [])
            if lnk.relation_type
            not in (
                GroupSubmissionRelation.DUPLICATE.value,
                GroupSubmissionRelation.KEPT_SEPARATE.value,
            )
            and lnk.submission is not None
        ]
        if not active_members:
            raise NeedsOfficerValidationError(
                "An Assessment Group must have at least one active confirmed submission before finalizing."
            )

        prev_status = group.status
        group.is_finalized = True
        group.finalized_at = _utcnow()
        group.finalized_by_user_id = principal.user_id
        group.human_review_decision = "confirmed"
        group.human_reviewed_by_user_id = principal.user_id
        group.human_reviewed_at = group.finalized_at
        group.cluster_eligibility_state = ClusterEligibilityState.HUMAN_CONFIRMED.value
        group.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        if group.status not in (
            AssessmentGroupStatus.DRAFT_CREATED.value,
            AssessmentGroupStatus.CLOSED.value,
        ):
            group.status = AssessmentGroupStatus.FINALIZED.value
        if payload.notes:
            group.notes = payload.notes.strip()
        group.cluster_version = (group.cluster_version or 1) + 1
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.finalized",
            branch_id=group.branch_id,
            from_status=prev_status,
            to_status=group.status,
            reason=payload.notes,
            details={"confirmed_member_count": len(active_members)},
        )
        loaded = self._repo.get_group_by_id(group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def split_assessment_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
        payload: AssessmentGroupSplitRequest,
    ) -> AssessmentGroupDetailResponse:
        """Split selected submissions from a group into a new officer-reviewed Assessment Group."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        source_group = self._repo.get_group_by_id(group_id, load_links=True)
        if source_group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=source_group.organization_id,
            entity_branch_id=source_group.branch_id,
            entity_label="assessment group",
        )
        if source_group.is_finalized:
            raise NeedsOfficerConflictError(
                "Finalized Assessment Groups cannot be split."
            )

        move_ids = list(dict.fromkeys(payload.submission_ids))
        existing_links = {
            lnk.submission_id: lnk for lnk in (source_group.submission_links or [])
        }
        missing = [sid for sid in move_ids if sid not in existing_links]
        if missing:
            raise NeedsOfficerValidationError(
                "All selected submissions must belong to the source group."
            )

        new_group = AssessmentGroup(
            organization_id=source_group.organization_id,
            branch_id=source_group.branch_id,
            title=payload.new_group_title.strip(),
            locality=(
                payload.new_group_locality.strip()
                if payload.new_group_locality
                else source_group.locality
            ),
            notes=payload.notes.strip() if payload.notes else None,
            status=AssessmentGroupStatus.OPEN.value,
            group_origin=GroupOrigin.OFFICER_REVIEWED.value,
            is_finalized=False,
            cluster_version=1,
            created_by_user_id=principal.user_id,
        )
        self._session.add(new_group)
        self._session.flush()

        for idx, sid in enumerate(move_ids):
            old_link = existing_links[sid]
            self._session.add(
                AssessmentGroupSubmission(
                    group_id=new_group.id,
                    submission_id=sid,
                    relation_type=(
                        GroupSubmissionRelation.PRIMARY.value
                        if idx == 0
                        else old_link.relation_type
                    ),
                    notes=old_link.notes,
                    added_by_user_id=principal.user_id,
                )
            )
            self._repo.delete_group_submission_link(old_link)

        source_group.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        source_group.cluster_version = (source_group.cluster_version or 1) + 1
        from app.needs_officer.clustering_verification import (
            invalidate_cluster_verification,
        )

        invalidate_cluster_verification(source_group, reason="group_split")
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=source_group.id,
            action="group.split",
            branch_id=source_group.branch_id,
            details={
                "new_group_id": str(new_group.id),
                "moved_submission_ids": [str(sid) for sid in move_ids],
            },
        )
        loaded = self._repo.get_group_by_id(new_group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def merge_assessment_groups(
        self,
        principal: AuthenticatedPrincipal,
        payload: AssessmentGroupMergeRequest,
    ) -> AssessmentGroupDetailResponse:
        """Merge one or more non-finalized Assessment Groups into a target group."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        target = self._repo.get_group_by_id(payload.target_group_id, load_links=True)
        if target is None:
            raise NeedsOfficerNotFoundError("Target assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=target.organization_id,
            entity_branch_id=target.branch_id,
            entity_label="target assessment group",
        )
        if target.is_finalized:
            raise NeedsOfficerConflictError(
                "Cannot merge groups into an already finalized Assessment Group."
            )

        target_existing_ids = {
            lnk.submission_id for lnk in (target.submission_links or [])
        }
        merged_group_ids: list[str] = []

        for src_id in dict.fromkeys(payload.source_group_ids):
            if src_id == target.id:
                continue
            src = self._repo.get_group_by_id(src_id, load_links=True)
            if src is None:
                raise NeedsOfficerNotFoundError(
                    f"Source assessment group '{src_id}' was not found."
                )
            enforce_entity_scope(
                ctx,
                entity_org_id=src.organization_id,
                entity_branch_id=src.branch_id,
                entity_label="source assessment group",
            )
            if src.is_finalized:
                raise NeedsOfficerConflictError(
                    f"Cannot merge finalized group '{src.title}'."
                )
            for lnk in list(src.submission_links or []):
                if lnk.submission_id not in target_existing_ids:
                    self._session.add(
                        AssessmentGroupSubmission(
                            group_id=target.id,
                            submission_id=lnk.submission_id,
                            relation_type=GroupSubmissionRelation.SUPPORTING.value,
                            notes=lnk.notes,
                            added_by_user_id=principal.user_id,
                        )
                    )
                    target_existing_ids.add(lnk.submission_id)
                self._repo.delete_group_submission_link(lnk)
            src.status = AssessmentGroupStatus.CLOSED.value
            src.notes = (
                f"Merged into group '{target.title}' ({target.id})."
                if not src.notes
                else f"{src.notes}\nMerged into group '{target.title}' ({target.id})."
            )
            merged_group_ids.append(str(src.id))

        target.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        if target.status == AssessmentGroupStatus.SUGGESTED.value:
            target.status = AssessmentGroupStatus.IN_REVIEW.value
        target.cluster_version = (target.cluster_version or 1) + 1
        from app.needs_officer.clustering_verification import (
            invalidate_cluster_verification,
        )

        invalidate_cluster_verification(target, reason="group_merged")
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=target.id,
            action="group.merged",
            branch_id=target.branch_id,
            reason=payload.notes,
            details={"merged_source_group_ids": merged_group_ids},
        )
        self._session.expire(target, ["submission_links"])
        loaded = self._repo.get_group_by_id(target.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def move_submission_between_groups(
        self,
        principal: AuthenticatedPrincipal,
        source_group_id: UUID,
        payload: AssessmentGroupMoveSubmissionRequest,
    ) -> AssessmentGroupDetailResponse:
        """Move a submission from one non-finalized Assessment Group to another."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)

        src_group = self._repo.get_group_by_id(source_group_id, load_links=True)
        dst_group = self._repo.get_group_by_id(payload.target_group_id, load_links=True)
        if src_group is None or dst_group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=src_group.organization_id,
            entity_branch_id=src_group.branch_id,
            entity_label="source assessment group",
        )
        enforce_entity_scope(
            ctx,
            entity_org_id=dst_group.organization_id,
            entity_branch_id=dst_group.branch_id,
            entity_label="target assessment group",
        )
        if src_group.is_finalized or dst_group.is_finalized:
            raise NeedsOfficerConflictError(
                "Cannot move submissions into or out of a finalized Assessment Group."
            )

        old_link = self._repo.get_group_submission_link(
            src_group.id, payload.submission_id
        )
        if old_link is None:
            raise NeedsOfficerNotFoundError(
                "Submission is not linked to the source assessment group."
            )

        existing_dst = self._repo.get_group_submission_link(
            dst_group.id, payload.submission_id
        )
        if existing_dst is None:
            self._session.add(
                AssessmentGroupSubmission(
                    group_id=dst_group.id,
                    submission_id=payload.submission_id,
                    relation_type=payload.relation_type.value,
                    notes=payload.notes.strip() if payload.notes else None,
                    added_by_user_id=principal.user_id,
                )
            )
        self._repo.delete_group_submission_link(old_link)
        src_group.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        dst_group.group_origin = GroupOrigin.OFFICER_REVIEWED.value
        src_group.cluster_version = (src_group.cluster_version or 1) + 1
        dst_group.cluster_version = (dst_group.cluster_version or 1) + 1
        from app.needs_officer.clustering_verification import (
            invalidate_cluster_verification,
        )

        invalidate_cluster_verification(src_group, reason="submission_moved")
        invalidate_cluster_verification(dst_group, reason="submission_moved")
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=dst_group.id,
            action="group.submission_moved",
            branch_id=dst_group.branch_id,
            reason=payload.notes,
            details={
                "submission_id": str(payload.submission_id),
                "from_group_id": str(src_group.id),
                "to_group_id": str(dst_group.id),
            },
        )
        self._session.expire(dst_group, ["submission_links"])
        loaded = self._repo.get_group_by_id(dst_group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def decide_similarity_match(
        self,
        principal: AuthenticatedPrincipal,
        match_id: UUID,
        payload: SimilarityMatchDecisionRequest,
    ) -> SimilarityMatchItem:
        """Record an officer's decision on a machine-suggested similarity match."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)

        match = self._session.get(SubmissionSimilarityMatch, match_id)
        if match is None:
            raise NeedsOfficerNotFoundError("Similarity match record was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=match.organization_id,
            entity_branch_id=match.branch_id,
            entity_label="similarity match",
        )

        from app.ai.enums import MatchEligibilityState

        prev_state = match.decision_state
        match.decision_state = payload.decision.value
        match.decided_by_user_id = principal.user_id
        match.decided_at = _utcnow()
        match.decision_notes = payload.notes.strip() if payload.notes else None
        if payload.decision in (
            SimilarityDecisionState.CONFIRMED_SAME_NEED,
            SimilarityDecisionState.CONFIRMED_DUPLICATE,
        ):
            match.match_eligibility_state = MatchEligibilityState.HUMAN_CONFIRMED.value
        elif payload.decision in (
            SimilarityDecisionState.REJECTED,
            SimilarityDecisionState.RELATED_BUT_SEPARATE,
        ):
            match.match_eligibility_state = MatchEligibilityState.HUMAN_REJECTED.value
        self._session.flush()

        # If officer marks confirmed duplicate, update target submission duplicate state non-destructively
        if payload.decision == SimilarityDecisionState.CONFIRMED_DUPLICATE:
            tgt = self._repo.get_submission_by_id(match.target_submission_id)
            if tgt is not None:
                tgt.duplicate_review_state = DuplicateReviewState.MERGED.value
                tgt.duplicate_of_submission_id = match.source_submission_id
                tgt.duplicate_reason = (
                    payload.notes.strip()
                    if payload.notes
                    else "Confirmed duplicate via similarity review."
                )
                self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=match.source_submission_id,
            action="similarity.decision_recorded",
            branch_id=match.branch_id,
            from_status=prev_state,
            to_status=payload.decision.value,
            reason=payload.notes,
            details={
                "match_id": str(match.id),
                "target_submission_id": str(match.target_submission_id),
            },
        )
        items = self._serialize_similarity_matches(match.source_submission_id)
        for item in items:
            if item.id == match.id:
                return item
        raise NeedsOfficerNotFoundError("Similarity match record was not found.")

    def verify_similarity_match(
        self,
        principal: AuthenticatedPrincipal,
        match_id: UUID,
    ) -> SimilarityMatchItem:
        """Run task-specific AI context verification on a candidate match via UnifiedAIGateway."""
        from app.ai.dependencies import resolve_user_ai_assist_enabled
        from app.needs_officer.matching_verification import verify_candidate_match

        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)

        match = self._session.get(SubmissionSimilarityMatch, match_id)
        if match is None:
            raise NeedsOfficerNotFoundError("Similarity match record was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=match.organization_id,
            entity_branch_id=match.branch_id,
            entity_label="similarity match",
        )
        src_sub = self._repo.get_submission_by_id(match.source_submission_id)
        tgt_sub = self._repo.get_submission_by_id(match.target_submission_id)
        if src_sub is None or tgt_sub is None:
            raise NeedsOfficerNotFoundError(
                "Source or target submission for similarity match was not found."
            )

        user_pref = resolve_user_ai_assist_enabled(self._session, principal.user_id)
        decision = verify_candidate_match(
            self._session,
            match,
            src_sub,
            tgt_sub,
            settings=get_settings(),
            user_ai_assist_enabled=user_pref,
            correlation_id=f"officer-verify-{str(match.id)[:8]}",
        )
        prov = match.ai_verification_provenance or {}
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=match.source_submission_id,
            action="similarity.context_verification_evaluated",
            branch_id=match.branch_id,
            details={
                "match_id": str(match.id),
                "target_submission_id": str(match.target_submission_id),
                "eligibility_state": decision.eligibility_state.value,
                "is_ai_supported_match": decision.is_ai_supported_match,
                "ai_verification_status": match.ai_verification_status,
                "provider_id": prov.get("provider_id"),
                "model_id": prov.get("model_id"),
            },
        )
        return self._build_similarity_match_item(
            match,
            src_sub=src_sub,
            tgt_sub=tgt_sub,
            other=tgt_sub,
        )

    def verify_assessment_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
    ) -> AssessmentGroupDetailResponse:
        """Run task-specific AI group context verification on a candidate cluster via UnifiedAIGateway."""
        from app.ai.dependencies import resolve_user_ai_assist_enabled
        from app.needs_officer.clustering_verification import verify_candidate_cluster

        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)

        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )

        user_pref = resolve_user_ai_assist_enabled(self._session, principal.user_id)
        decision = verify_candidate_cluster(
            self._session,
            group,
            links=list(group.submission_links or []),
            settings=get_settings(),
            user_ai_assist_enabled=user_pref,
            correlation_id=f"officer-cluster-verify-{str(group.id)[:8]}",
        )
        prov = group.ai_verification_provenance or {}
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.context_verification_evaluated",
            branch_id=group.branch_id,
            details={
                "cluster_eligibility_state": decision.eligibility_state.value,
                "is_ai_supported_cluster": decision.is_ai_supported_cluster,
                "ai_verification_status": group.ai_verification_status,
                "provider_id": prov.get("provider_id"),
                "model_id": prov.get("model_id"),
                "cluster_version": group.cluster_version or 1,
            },
        )
        loaded = self._repo.get_group_by_id(group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def review_assessment_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
        payload: AssessmentGroupReviewRequest,
    ) -> AssessmentGroupDetailResponse:
        """Record an explicit authorized human confirmation or rejection for a candidate cluster."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)

        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )
        if group.is_finalized and payload.decision == "rejected":
            raise NeedsOfficerConflictError(
                "Finalized Assessment Groups cannot be rejected after finalization."
            )

        prev_status = group.status
        now = _utcnow()
        group.human_review_decision = payload.decision
        group.human_reviewed_by_user_id = principal.user_id
        group.human_reviewed_at = now
        group.human_review_notes = payload.notes.strip() if payload.notes else None
        if group.group_origin == GroupOrigin.SYSTEM_SUGGESTED.value:
            group.group_origin = GroupOrigin.OFFICER_REVIEWED.value

        if payload.decision == "confirmed":
            group.cluster_eligibility_state = (
                ClusterEligibilityState.HUMAN_CONFIRMED.value
            )
            if group.status == AssessmentGroupStatus.SUGGESTED.value:
                group.status = AssessmentGroupStatus.IN_REVIEW.value
        else:
            group.cluster_eligibility_state = (
                ClusterEligibilityState.HUMAN_REJECTED.value
            )
            if group.status in (
                AssessmentGroupStatus.SUGGESTED.value,
                AssessmentGroupStatus.OPEN.value,
                AssessmentGroupStatus.IN_REVIEW.value,
            ):
                group.status = AssessmentGroupStatus.CLOSED.value

        group.cluster_version = (group.cluster_version or 1) + 1
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.ASSESSMENT_GROUP,
            entity_id=group.id,
            action="group.cluster_review_recorded",
            branch_id=group.branch_id,
            from_status=prev_status,
            to_status=group.status,
            reason=group.human_review_notes,
            details={
                "decision": payload.decision,
                "cluster_eligibility_state": group.cluster_eligibility_state,
                "cluster_version": group.cluster_version,
            },
        )
        loaded = self._repo.get_group_by_id(group.id, load_links=True)
        assert loaded is not None
        return self._build_group_detail(loaded)

    def get_matching_status(
        self,
        principal: AuthenticatedPrincipal,
        *,
        branch_id: UUID | None = None,
    ) -> MatchingEngineStatusResponse:
        """Return lightweight live matching status for unobtrusive NGO Portal indicators."""
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None
        cfg = get_settings()

        queued = int(
            self._session.scalar(
                select(func.count(SimilarityMatchingJob.id)).where(
                    SimilarityMatchingJob.organization_id == ctx.organization_id,
                    SimilarityMatchingJob.status == MatchingJobStatus.QUEUED.value,
                )
            )
            or 0
        )
        running = int(
            self._session.scalar(
                select(func.count(SimilarityMatchingJob.id)).where(
                    SimilarityMatchingJob.organization_id == ctx.organization_id,
                    SimilarityMatchingJob.status == MatchingJobStatus.RUNNING.value,
                )
            )
            or 0
        )
        failed = int(
            self._session.scalar(
                select(func.count(SimilarityMatchingJob.id)).where(
                    SimilarityMatchingJob.organization_id == ctx.organization_id,
                    SimilarityMatchingJob.status == MatchingJobStatus.FAILED.value,
                )
            )
            or 0
        )
        completed = int(
            self._session.scalar(
                select(func.count(SimilarityMatchingJob.id)).where(
                    SimilarityMatchingJob.organization_id == ctx.organization_id,
                    SimilarityMatchingJob.status == MatchingJobStatus.COMPLETED.value,
                )
            )
            or 0
        )
        pending_subs = int(
            self._session.scalar(
                select(func.count(FieldSubmission.id)).where(
                    FieldSubmission.organization_id == ctx.organization_id,
                    FieldSubmission.matching_status.in_(
                        [
                            MatchingStatus.PENDING.value,
                            MatchingStatus.PROCESSING.value,
                            MatchingStatus.STALE.value,
                        ]
                    ),
                )
            )
            or 0
        )
        suggested_clusters = int(
            self._session.scalar(
                select(func.count(AssessmentGroup.id)).where(
                    AssessmentGroup.organization_id == ctx.organization_id,
                    AssessmentGroup.group_origin == GroupOrigin.SYSTEM_SUGGESTED.value,
                    AssessmentGroup.is_finalized.is_(False),
                )
            )
            or 0
        )
        finalized_alerts = int(
            self._session.scalar(
                select(func.count(SubmissionSimilarityMatch.id)).where(
                    SubmissionSimilarityMatch.organization_id == ctx.organization_id,
                    SubmissionSimilarityMatch.target_group_id.is_not(None),
                    SubmissionSimilarityMatch.decision_state
                    == SimilarityDecisionState.SUGGESTED.value,
                )
            )
            or 0
        )
        last_completed = self._session.scalar(
            select(func.max(SimilarityMatchingJob.completed_at)).where(
                SimilarityMatchingJob.organization_id == ctx.organization_id,
                SimilarityMatchingJob.status == MatchingJobStatus.COMPLETED.value,
            )
        )
        return MatchingEngineStatusResponse(
            queued_jobs=queued,
            running_jobs=running,
            failed_jobs=failed,
            completed_jobs=completed,
            pending_submissions=pending_subs,
            suggested_clusters_count=suggested_clusters,
            finalized_group_alerts_count=finalized_alerts,
            last_completed_at=_ensure_utc(last_completed),
            semantic_matching_enabled=cfg.semantic_matching_enabled,
            ai_matching_verification_enabled=bool(
                cfg.ai_enabled and cfg.ai_matching_verification_enabled
            ),
            ai_cluster_verification_enabled=bool(
                cfg.ai_enabled and cfg.ai_cluster_verification_enabled
            ),
            ai_provider=cfg.ai_provider,
        )

    def reconcile_matching_jobs(
        self,
        principal: AuthenticatedPrincipal,
    ) -> MatchingReconcileResponse:
        """Reconcile any pending, failed, or stale similarity matching jobs for this NGO."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None
        summary = reconcile_stale_matching_jobs(
            self._session,
            organization_id=ctx.organization_id,
            settings=get_settings(),
        )
        return MatchingReconcileResponse(**summary)

    def generate_draft_from_finalized_group(
        self,
        principal: AuthenticatedPrincipal,
        group_id: UUID,
    ) -> NeedDraftDetailResponse:
        """Generate (or idempotently return) exactly one AI-assisted Need Draft for a finalized group."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        group = self._repo.get_group_by_id(group_id, load_links=True)
        if group is None:
            raise NeedsOfficerNotFoundError("Assessment group was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=group.organization_id,
            entity_branch_id=group.branch_id,
            entity_label="assessment group",
        )
        if not group.is_finalized and group.status not in (
            AssessmentGroupStatus.FINALIZED.value,
            AssessmentGroupStatus.DRAFT_CREATED.value,
        ):
            raise NeedsOfficerValidationError(
                "Finalize the Assessment Group before generating its Need Draft."
            )

        # Idempotent 1-to-1 guarantee: return existing non-rejected draft/need for this group
        existing_need = self._session.scalar(
            select(CommunityNeed)
            .where(
                CommunityNeed.assessment_group_id == group.id,
                CommunityNeed.workflow_status != NeedWorkflowStatus.REJECTED.value,
            )
            .order_by(CommunityNeed.created_at.desc())
        )
        if existing_need is not None:
            return self._build_draft_detail(existing_need, ctx)

        # Synthesize strictly from officer-confirmed, non-excluded group members
        confirmed_ids = [
            lnk.submission_id
            for lnk in (group.submission_links or [])
            if lnk.relation_type
            not in (
                GroupSubmissionRelation.DUPLICATE.value,
                GroupSubmissionRelation.KEPT_SEPARATE.value,
            )
            and lnk.submission is not None
            and lnk.submission.status != FieldSubmissionStatus.DUPLICATE_LINKED.value
        ]
        if not confirmed_ids:
            raise NeedsOfficerValidationError(
                "No confirmed non-excluded submissions found in this finalized group."
            )

        assist = self.assist_need_draft_with_ai(
            principal,
            NeedDraftAiAssistRequest(
                assessment_group_id=group.id,
                source_submission_ids=confirmed_ids,
            ),
        )
        draft_payload = NeedDraftCreateRequest(
            title=assist.suggested_title,
            description=assist.problem_summary,
            branch_id=group.branch_id,
            assessment_group_id=group.id,
            source_submission_ids=confirmed_ids,
            locality=assist.locality,
            city=assist.city or "Unknown",
            district=assist.district,
            state_province=assist.state_province or "Unknown",
            country_code=assist.country_code or "IN",
            urgency=assist.urgency,
            category=assist.category,
            required_resources=assist.recommended_resources,
            ai_provenance={
                **assist.ai_provenance,
                "verification_warnings": assist.verification_warnings,
                "evidence_summary": assist.evidence_summary,
            },
        )
        return self.create_need_draft(principal, draft_payload)

    # ------------------------------------------------------------------
    # Screen D — Need Drafts & Formal Need Editor
    # ------------------------------------------------------------------

    def _serialize_draft_list_item(
        self,
        need: CommunityNeed,
        user_names: dict[UUID, str],
        branch_names: dict[UUID, str],
        group_titles: dict[UUID, str],
        source_counts: dict[UUID, int],
    ) -> NeedDraftListItem:
        return NeedDraftListItem(
            id=need.id,
            title=need.title,
            category=NeedCategory(need.category),
            urgency=NeedUrgency(need.urgency),
            workflow_status=NeedWorkflowStatus(need.workflow_status),
            branch_id=need.branch_id,
            branch_name=branch_names.get(need.branch_id) if need.branch_id else None,
            locality=need.locality,
            city=need.city,
            state_province=need.state_province,
            assessment_group_id=need.assessment_group_id,
            assessment_group_title=(
                group_titles.get(need.assessment_group_id)
                if need.assessment_group_id
                else None
            ),
            source_submissions_count=source_counts.get(need.id, 0),
            created_by_name=user_names.get(need.submitted_by_user_id, "Officer"),
            missing_required_fields=self._compute_missing_required_fields(need),
            rejection_or_return_reason=need.rejection_or_return_reason,
            updated_at=_ensure_utc(need.updated_at) or _utcnow(),
            created_at=_ensure_utc(need.created_at) or _utcnow(),
        )

    def _build_draft_detail(
        self, need: CommunityNeed, ctx: NeedsOfficerActorContext
    ) -> NeedDraftDetailResponse:
        assert ctx.organization_id is not None
        source_links = self._repo.load_source_submission_links(need.id)
        approval_records = self._repo.load_approval_records(need.id)
        audit_logs = self._repo.list_audit_logs_for_entity(
            AuditEntityType.COMMUNITY_NEED, need.id
        )

        user_ids = {need.submitted_by_user_id}
        if need.approved_by_user_id:
            user_ids.add(need.approved_by_user_id)
        for lnk in source_links:
            if lnk.submission:
                user_ids.add(lnk.submission.submitted_by_user_id)
        for rec in approval_records:
            user_ids.add(rec.approver_user_id)

        user_names = self._repo.load_user_names(user_ids)
        branch_names = (
            self._repo.load_branch_names({need.branch_id}) if need.branch_id else {}
        )
        sub_ids = {lnk.submission_id for lnk in source_links}
        att_counts = self._repo.load_attachment_counts(sub_ids)

        group_titles: dict[UUID, str] = {}
        linked_group: AssessmentGroup | None = None
        fields_requiring_confirmation: list[str] = []
        if need.assessment_group_id:
            grp = self._repo.get_group_by_id(need.assessment_group_id, load_links=True)
            if grp:
                linked_group = grp
                group_titles[grp.id] = grp.title
                grp_conflicts = self._compute_group_conflicts(
                    list(grp.submission_links or [])
                )
                for c in grp_conflicts:
                    fields_requiring_confirmation.append(
                        f"Conflicting source reports for {c.label}"
                    )

        from app.needs_officer.draft_assistance import (
            evaluate_persisted_draft_readiness,
        )

        linked_subs = [
            lnk.submission for lnk in source_links if lnk.submission is not None
        ]
        draft_readiness_state, ai_context_stale, ai_context_stale_reason = (
            evaluate_persisted_draft_readiness(
                need,
                linked_subs,
                group=linked_group,
                settings=get_settings(),
            )
        )
        if ai_context_stale:
            fields_requiring_confirmation.append(
                "AI draft context is stale because linked source report(s) changed; review or regenerate before submitting"
            )

        from app.needs_officer.inventory_assistance import (
            INVENTORY_PROVENANCE_KEY,
            compute_inventory_context_fingerprint,
            is_inventory_assistance_stale,
        )

        inv_prov = (
            need.ai_provenance.get(INVENTORY_PROVENANCE_KEY)
            if isinstance(need.ai_provenance, dict)
            and isinstance(need.ai_provenance.get(INVENTORY_PROVENANCE_KEY), dict)
            else None
        )
        inv_stale = False
        inv_stale_reason: str | None = None
        if inv_prov is not None:
            cur_cat_fp = compute_resource_catalog_fingerprint()
            cur_inv_fp = compute_inventory_context_fingerprint(
                category=need.category,
                urgency=need.urgency,
                operational_summary=f"{need.title}. {need.description}",
                need=need,
                catalog_fingerprint=cur_cat_fp,
            )
            inv_stale, inv_stale_reason = is_inventory_assistance_stale(
                inv_prov,
                current_fingerprint=cur_inv_fp,
                current_catalog_fingerprint=cur_cat_fp,
                ttl_hours=get_settings().ai_inventory_assistance_ttl_hours,
            )

        from app.needs_officer.multilingual import (
            TRANSLATION_PROVENANCE_KEY,
            is_translation_stale,
        )

        need_tr_prov = (
            need.ai_provenance.get(TRANSLATION_PROVENANCE_KEY)
            if isinstance(need.ai_provenance, dict)
            and isinstance(need.ai_provenance.get(TRANSLATION_PROVENANCE_KEY), dict)
            else None
        )
        need_tr_stale = False
        need_tr_stale_reason: str | None = None
        if need_tr_prov is not None:
            need_tr_stale, need_tr_stale_reason = is_translation_stale(
                need_tr_prov,
                ttl_hours=get_settings().ai_multilingual_translation_ttl_hours,
            )

        policy = self._get_or_default_policy(ctx.organization_id)
        req_count, _, policy_label = self._evaluate_policy_for_need(policy, need)
        if req_count >= 2:
            fields_requiring_confirmation.append(
                "Additional authorized approver required under NGO policy"
            )
        if not source_links:
            fields_requiring_confirmation.append("No source field submissions linked")

        base = self._serialize_draft_list_item(
            need,
            user_names,
            branch_names,
            group_titles,
            {need.id: len(source_links)},
        )

        source_summaries = [
            SourceSubmissionSummary(
                id=lnk.submission.id,
                title=lnk.submission.title,
                submitter_name=user_names.get(
                    lnk.submission.submitted_by_user_id, "Field Worker"
                ),
                submitter_role=lnk.submission.submitter_role,
                locality=lnk.submission.locality,
                city=lnk.submission.city,
                urgency=NeedUrgency(lnk.submission.urgency),
                status=FieldSubmissionStatus(lnk.submission.status),
                link_type=NeedSourceLinkType(lnk.link_type),
                affected_people_count=lnk.submission.affected_people_count,
                affected_families_count=lnk.submission.affected_families_count,
                attachment_count=att_counts.get(lnk.submission.id, 0),
                submitted_at=_ensure_utc(lnk.submission.submitted_at) or _utcnow(),
            )
            for lnk in source_links
            if lnk.submission is not None
        ]

        approval_history = [
            NeedApprovalRecordResponse(
                id=rec.id,
                step_number=rec.step_number,
                approver_user_id=rec.approver_user_id,
                approver_name=user_names.get(rec.approver_user_id, "Approver"),
                approver_role=rec.approver_role,
                decision=NeedApprovalDecision(rec.decision),
                policy_applied=rec.policy_applied,
                reason=rec.reason,
                decided_at=_ensure_utc(rec.decided_at) or _utcnow(),
            )
            for rec in approval_records
        ]

        return NeedDraftDetailResponse(
            **base.model_dump(),
            description=need.description,
            address_line=need.address_line,
            district=need.district,
            pin_code=need.pin_code,
            country_code=need.country_code,
            required_skills=[
                SkillRequirementSchema(**item) for item in (need.required_skills or [])
            ],
            manpower_required=need.manpower_required,
            min_manpower_required=need.min_manpower_required,
            required_resources=[
                ResourceRequirementSchema(**item)
                for item in (need.required_resources or [])
            ],
            target_date=need.target_date,
            timeframe_label=need.timeframe_label,
            contact_name=need.contact_name,
            contact_phone=need.contact_phone,
            contact_email=need.contact_email,
            is_sensitive_or_high_impact=need.is_sensitive_or_high_impact,
            required_approvals_count=req_count,
            policy_label=policy_label,
            fields_requiring_confirmation=fields_requiring_confirmation,
            ai_provenance=need.ai_provenance,
            draft_readiness_state=draft_readiness_state,
            ai_context_stale=ai_context_stale,
            ai_context_stale_reason=ai_context_stale_reason,
            inventory_assistance_stale=inv_stale,
            inventory_assistance_stale_reason=inv_stale_reason,
            inventory_assistance_provenance=inv_prov,
            translation_stale=need_tr_stale,
            translation_stale_reason=need_tr_stale_reason,
            translation_provenance=need_tr_prov,
            submitted_for_approval_at=_ensure_utc(need.submitted_for_approval_at),
            approved_at=_ensure_utc(need.approved_at),
            approved_by_name=(
                user_names.get(need.approved_by_user_id)
                if need.approved_by_user_id
                else None
            ),
            source_submissions=source_summaries,
            approval_history=approval_history,
            audit_history=self._serialize_audit_logs(audit_logs),
        )

    def _load_group_titles(self, group_ids: set[UUID]) -> dict[UUID, str]:
        if not group_ids:
            return {}
        rows = self._session.execute(
            select(AssessmentGroup.id, AssessmentGroup.title).where(
                AssessmentGroup.id.in_(group_ids)
            )
        ).all()
        return {gid: title for gid, title in rows}

    def list_need_drafts(
        self,
        principal: AuthenticatedPrincipal,
        *,
        branch_id: UUID | None = None,
        urgency: NeedUrgency | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> NeedDraftListResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        branch_filter = resolve_branch_filter(ctx, branch_id)
        needs, total = self._repo.list_internal_needs(
            organization_id=ctx.organization_id,
            workflow_statuses=[
                NeedWorkflowStatus.DRAFT.value,
                NeedWorkflowStatus.RETURNED_FOR_CORRECTION.value,
            ],
            allowed_branch_ids=branch_filter,
            urgency=urgency.value if urgency else None,
            search=search,
            skip=skip,
            limit=limit,
        )
        need_ids = {n.id for n in needs}
        user_ids = {n.submitted_by_user_id for n in needs}
        branch_ids = {n.branch_id for n in needs if n.branch_id}
        group_ids = {n.assessment_group_id for n in needs if n.assessment_group_id}

        user_names = self._repo.load_user_names(user_ids)
        branch_names = self._repo.load_branch_names(branch_ids)
        group_titles = self._load_group_titles(group_ids)
        source_counts = self._repo.count_source_submissions_by_need(need_ids)

        return NeedDraftListResponse(
            items=[
                self._serialize_draft_list_item(
                    n, user_names, branch_names, group_titles, source_counts
                )
                for n in needs
            ],
            total=total,
            skip=skip,
            limit=limit,
        )

    def create_need_draft(
        self,
        principal: AuthenticatedPrincipal,
        payload: NeedDraftCreateRequest,
    ) -> NeedDraftDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        try:
            normalized_skills = validate_and_normalize_skills(
                payload.category,
                [s.model_dump() for s in payload.required_skills],
                require_positive_counts=False,
            )
        except (ValueError, TypeError) as exc:
            raise NeedsOfficerValidationError(str(exc)) from exc

        group: AssessmentGroup | None = None
        if payload.assessment_group_id is not None:
            group = self._repo.get_group_by_id(
                payload.assessment_group_id, load_links=True
            )
            if group is None:
                raise NeedsOfficerNotFoundError("Assessment group was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=group.organization_id,
                entity_branch_id=group.branch_id,
                entity_label="assessment group",
            )
            existing_group_need = self._session.scalar(
                select(CommunityNeed).where(
                    CommunityNeed.assessment_group_id == group.id,
                    CommunityNeed.workflow_status != NeedWorkflowStatus.REJECTED.value,
                )
            )
            if existing_group_need is not None:
                raise NeedsOfficerConflictError(
                    "A Need Draft already exists for this Assessment Group. Resume the existing draft instead of creating a duplicate."
                )

        requested_branch_id = payload.branch_id or (group.branch_id if group else None)
        branch_id = resolve_branch_for_write(ctx, requested_branch_id)

        # Validate source submissions
        source_sub_ids: list[UUID] = list(dict.fromkeys(payload.source_submission_ids))
        if not source_sub_ids and group is not None:
            source_sub_ids = [
                lnk.submission_id
                for lnk in group.submission_links or []
                if lnk.relation_type
                not in (
                    GroupSubmissionRelation.DUPLICATE.value,
                    GroupSubmissionRelation.KEPT_SEPARATE.value,
                )
                and lnk.submission is not None
                and lnk.submission.status
                != FieldSubmissionStatus.DUPLICATE_LINKED.value
            ]

        validated_subs: list[FieldSubmission] = []
        for sid in source_sub_ids:
            sub = self._repo.get_submission_by_id(sid)
            if sub is None:
                raise NeedsOfficerNotFoundError(
                    f"Source submission '{sid}' was not found."
                )
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="source field submission",
            )
            validated_subs.append(sub)

        if branch_id is None and validated_subs and validated_subs[0].branch_id:
            branch_id = resolve_branch_for_write(ctx, validated_subs[0].branch_id)

        need = CommunityNeed(
            title=payload.title.strip(),
            description=payload.description.strip(),
            category=payload.category.value,
            urgency=payload.urgency.value,
            address_line=payload.address_line.strip() if payload.address_line else None,
            locality=payload.locality.strip() if payload.locality else None,
            city=payload.city.strip(),
            district=payload.district.strip() if payload.district else None,
            state_province=payload.state_province.strip(),
            pin_code=payload.pin_code,
            country_code=payload.country_code.strip().upper(),
            required_resources=[r.model_dump() for r in payload.required_resources],
            required_skills=normalized_skills,
            manpower_required=payload.manpower_required,
            min_manpower_required=(
                payload.min_manpower_required if payload.manpower_required else None
            ),
            contact_name=payload.contact_name.strip() if payload.contact_name else None,
            contact_phone=(
                payload.contact_phone.strip() if payload.contact_phone else None
            ),
            contact_email=(
                payload.contact_email.strip().lower() if payload.contact_email else None
            ),
            is_sensitive_or_high_impact=payload.is_sensitive_or_high_impact,
            target_date=payload.target_date,
            timeframe_label=(
                payload.timeframe_label.strip() if payload.timeframe_label else None
            ),
            status=NeedStatus.OPEN.value,
            source_type=NeedSourceType.NGO.value,
            submitted_by_user_id=principal.user_id,
            submitting_organization_id=ctx.organization_id,
            disclose_source=False,
            visibility_scope=NeedVisibilityScope.NGO_INTERNAL.value,
            workflow_status=NeedWorkflowStatus.DRAFT.value,
            branch_id=branch_id,
            assessment_group_id=group.id if group else None,
            ai_provenance=_sanitize_ai_provenance(payload.ai_provenance),
        )
        policy = self._get_or_default_policy(ctx.organization_id)
        req_count, _, _ = self._evaluate_policy_for_need(policy, need)
        need.required_approvals_count = req_count

        self._session.add(need)
        self._session.flush()

        for sub in validated_subs:
            link_type = (
                NeedSourceLinkType.DUPLICATE_REFERENCE.value
                if sub.status == FieldSubmissionStatus.DUPLICATE_LINKED.value
                else NeedSourceLinkType.SOURCE_EVIDENCE.value
            )
            self._session.add(
                NeedSourceSubmission(
                    need_id=need.id,
                    submission_id=sub.id,
                    link_type=link_type,
                    linked_by_user_id=principal.user_id,
                )
            )
            if sub.linked_need_id is None:
                sub.linked_need_id = need.id

        if group is not None:
            group.status = AssessmentGroupStatus.DRAFT_CREATED.value
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=need.id,
            action="draft.created",
            branch_id=branch_id,
            to_status=NeedWorkflowStatus.DRAFT.value,
            details={
                "title": need.title,
                "source_submissions_count": len(validated_subs),
                "assessment_group_id": str(group.id) if group else None,
                "ai_intake_assisted": bool(
                    isinstance(need.ai_provenance, dict)
                    and need.ai_provenance.get("task_id") == "need_intake_extraction"
                ),
                "external_ai_used": bool(
                    isinstance(need.ai_provenance, dict)
                    and need.ai_provenance.get("external_ai_used")
                ),
                "provider_id": (
                    need.ai_provenance.get("provider_id")
                    if isinstance(need.ai_provenance, dict)
                    else None
                ),
                "model_id": (
                    need.ai_provenance.get("model_id")
                    if isinstance(need.ai_provenance, dict)
                    else None
                ),
            },
        )
        return self._build_draft_detail(need, ctx)

    def get_need_draft_detail(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
    ) -> NeedDraftDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        need = self._repo.get_internal_need_by_id(need_id)
        if (
            need is None
            or need.visibility_scope != NeedVisibilityScope.NGO_INTERNAL.value
        ):
            raise NeedsOfficerNotFoundError("Need draft was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=need.submitting_organization_id,
            entity_branch_id=need.branch_id,
            entity_label="need draft",
        )
        return self._build_draft_detail(need, ctx)

    def update_need_draft(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedDraftUpdateRequest,
    ) -> NeedDraftDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        need = self._repo.get_internal_need_by_id(need_id)
        if (
            need is None
            or need.visibility_scope != NeedVisibilityScope.NGO_INTERNAL.value
        ):
            raise NeedsOfficerNotFoundError("Need draft was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=need.submitting_organization_id,
            entity_branch_id=need.branch_id,
            entity_label="need draft",
        )
        if need.workflow_status not in (
            NeedWorkflowStatus.DRAFT.value,
            NeedWorkflowStatus.RETURNED_FOR_CORRECTION.value,
        ):
            raise NeedsOfficerConflictError(
                f"Need in status '{need.workflow_status}' cannot be edited as a draft."
            )

        effective_category = (
            payload.category
            if payload.category is not None
            else NeedCategory(need.category)
        )
        category_changed = effective_category.value != need.category

        if payload.required_skills is not None:
            try:
                need.required_skills = validate_and_normalize_skills(
                    effective_category,
                    [s.model_dump() for s in payload.required_skills],
                    require_positive_counts=False,
                )
            except ValueError as exc:
                raise NeedsOfficerValidationError(str(exc)) from exc
        elif category_changed:
            # Prune legacy skills that have no explicit cross-category code or belong to the old primary category
            old_cat_code = need.category
            allowed_for_new = get_allowed_skills_for_category(effective_category)
            pruned: list[dict[str, Any]] = []
            for item in need.required_skills or []:
                item_cat = item.get("category_code")
                if item_cat and item_cat != old_cat_code:
                    # Explicitly scoped multi-category skill from another category: preserve it
                    pruned.append(item)
                elif item.get("skill_code") in allowed_for_new:
                    pruned.append(item)
            need.required_skills = pruned

        if payload.title is not None:
            need.title = payload.title.strip()
        if payload.description is not None:
            need.description = payload.description.strip()
        if payload.branch_id is not None:
            need.branch_id = resolve_branch_for_write(ctx, payload.branch_id)
        if payload.address_line is not None:
            need.address_line = payload.address_line.strip() or None
        if payload.locality is not None:
            need.locality = payload.locality.strip() or None
        if payload.city is not None:
            need.city = payload.city.strip()
        if payload.district is not None:
            need.district = payload.district.strip() or None
        if payload.state_province is not None:
            need.state_province = payload.state_province.strip()
        if payload.country_code is not None:
            need.country_code = payload.country_code.strip().upper()
        if "pin_code" in payload.model_fields_set:
            from app.needs_officer.schemas import validate_optional_pin_code

            try:
                need.pin_code = validate_optional_pin_code(
                    payload.pin_code, need.country_code
                )
            except ValueError as exc:
                raise NeedsOfficerValidationError(str(exc)) from exc
        if payload.urgency is not None:
            need.urgency = payload.urgency.value
        if payload.category is not None:
            need.category = payload.category.value

        # Manpower toggle enforcement
        if payload.manpower_required is not None:
            need.manpower_required = payload.manpower_required
            if not payload.manpower_required:
                need.min_manpower_required = None
            elif payload.min_manpower_required is not None:
                need.min_manpower_required = payload.min_manpower_required
        elif payload.min_manpower_required is not None:
            if not need.manpower_required:
                raise NeedsOfficerValidationError(
                    "Minimum manpower cannot be set while 'Manpower required?' is No."
                )
            need.min_manpower_required = payload.min_manpower_required

        if payload.required_resources is not None:
            need.required_resources = [
                r.model_dump() for r in payload.required_resources
            ]
        if payload.target_date is not None:
            need.target_date = payload.target_date
        if payload.timeframe_label is not None:
            need.timeframe_label = payload.timeframe_label.strip() or None
        if payload.contact_name is not None:
            need.contact_name = payload.contact_name.strip() or None
        if payload.contact_phone is not None:
            need.contact_phone = payload.contact_phone.strip() or None
        if payload.contact_email is not None:
            need.contact_email = payload.contact_email.strip().lower() or None
        if payload.is_sensitive_or_high_impact is not None:
            need.is_sensitive_or_high_impact = payload.is_sensitive_or_high_impact
        # Always keep required_approvals_count synchronized with current sensitivity classification
        policy = self._get_or_default_policy(ctx.organization_id)
        req_count, _, _ = self._evaluate_policy_for_need(policy, need)
        need.required_approvals_count = req_count
        if payload.ai_provenance is not None:
            need.ai_provenance = _sanitize_ai_provenance(payload.ai_provenance)

        # Record human edits in AI provenance without discarding source fingerprints
        human_edit_fields = [
            fname
            for fname in (
                "title",
                "description",
                "locality",
                "city",
                "district",
                "state_province",
                "pin_code",
                "urgency",
                "category",
                "required_resources",
                "target_date",
                "timeframe_label",
            )
            if getattr(payload, fname, None) is not None
        ]
        if human_edit_fields and isinstance(need.ai_provenance, dict):
            from app.needs_officer.inventory_assistance import (
                invalidate_stale_inventory_assistance_for_need,
            )
            from app.needs_officer.multilingual import (
                invalidate_stale_translation_for_need,
            )

            updated_prov = dict(need.ai_provenance)
            prev_edited = list(updated_prov.get("human_edited_fields") or [])
            updated_prov["human_edited"] = True
            updated_prov["human_edited_at"] = _utcnow().isoformat()
            updated_prov["human_edited_fields"] = list(
                dict.fromkeys([*prev_edited, *human_edit_fields])
            )[:25]
            need.ai_provenance = updated_prov
            invalidate_stale_inventory_assistance_for_need(
                self._session, need, reason="need_draft_updated"
            )
            invalidate_stale_translation_for_need(
                self._session, need, reason="need_draft_updated"
            )

        if payload.source_submission_ids is not None:
            existing_links = self._repo.load_source_submission_links(need.id)
            existing_by_sub = {lnk.submission_id: lnk for lnk in existing_links}
            desired_ids = set(payload.source_submission_ids)
            for sid in desired_ids - set(existing_by_sub.keys()):
                sub = self._repo.get_submission_by_id(sid)
                if sub is None:
                    raise NeedsOfficerNotFoundError(
                        f"Source submission '{sid}' was not found."
                    )
                enforce_entity_scope(
                    ctx,
                    entity_org_id=sub.organization_id,
                    entity_branch_id=sub.branch_id,
                    entity_label="source field submission",
                )
                self._session.add(
                    NeedSourceSubmission(
                        need_id=need.id,
                        submission_id=sub.id,
                        link_type=NeedSourceLinkType.SOURCE_EVIDENCE.value,
                        linked_by_user_id=principal.user_id,
                    )
                )
            for sid in set(existing_by_sub.keys()) - desired_ids:
                self._session.delete(existing_by_sub[sid])

        policy = self._get_or_default_policy(ctx.organization_id)
        req_count, _, _ = self._evaluate_policy_for_need(policy, need)
        need.required_approvals_count = req_count
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=need.id,
            action="draft.updated",
            branch_id=need.branch_id,
            to_status=need.workflow_status,
        )
        return self._build_draft_detail(need, ctx)

    def assist_need_draft_with_ai(
        self,
        principal: AuthenticatedPrincipal,
        payload: NeedDraftAiAssistRequest,
    ) -> NeedDraftAiAssistResponse:
        """Synthesize editable, non-authoritative Need Draft suggestions from group/source reports.

        Privacy & Governance:
        - Uses strictly minimum necessary operational fields (excludes beneficiary contacts,
          identity documents, and reporter contact secrets).
        - Never marks unverified reports as verified and never submits or approves a Need.
        """
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        if payload.assessment_group_id is None and not payload.source_submission_ids:
            raise NeedsOfficerValidationError(
                "Select an Assessment Group or at least one source Field Submission for AI draft assistance."
            )

        group: AssessmentGroup | None = None
        subs: list[FieldSubmission] = []
        seen_ids: set[UUID] = set()

        if payload.assessment_group_id is not None:
            group = self._repo.get_group_by_id(
                payload.assessment_group_id, load_links=True
            )
            if group is None:
                raise NeedsOfficerNotFoundError("Assessment group was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=group.organization_id,
                entity_branch_id=group.branch_id,
                entity_label="assessment group",
            )
            links = list(group.submission_links or [])
            requested_set = (
                set(payload.source_submission_ids)
                if payload.source_submission_ids
                else None
            )
            for lnk in links:
                if lnk.submission is None:
                    continue
                if requested_set is not None and lnk.submission.id not in requested_set:
                    continue
                if lnk.relation_type in (
                    GroupSubmissionRelation.DUPLICATE.value,
                    GroupSubmissionRelation.KEPT_SEPARATE.value,
                ):
                    continue
                if (
                    lnk.submission.status
                    == FieldSubmissionStatus.DUPLICATE_LINKED.value
                ):
                    continue
                if lnk.submission.id not in seen_ids:
                    subs.append(lnk.submission)
                    seen_ids.add(lnk.submission.id)

        for sid in payload.source_submission_ids:
            if sid in seen_ids:
                continue
            sub = self._repo.get_submission_by_id(sid)
            if sub is None:
                raise NeedsOfficerNotFoundError(
                    f"Source submission '{sid}' was not found."
                )
            enforce_entity_scope(
                ctx,
                entity_org_id=sub.organization_id,
                entity_branch_id=sub.branch_id,
                entity_label="source field submission",
            )
            subs.append(sub)
            seen_ids.add(sub.id)

        if not subs:
            raise NeedsOfficerValidationError(
                "No eligible active source submissions found for AI draft assistance."
            )

        sub_ids = {s.id for s in subs}
        att_counts = self._repo.load_attachment_counts(sub_ids)

        cat_counts: dict[str, int] = {}
        highest_urg = NeedUrgency.LOW
        recommended_resources: list[ResourceRequirementSchema] = []
        resource_seen: set[tuple[str, str]] = set()
        summary_lines: list[str] = []
        source_refs: list[AiSourceReportReference] = []
        warnings: list[str] = []
        uncertain_fields: set[str] = set()
        family_values: list[int] = []
        people_values: list[int] = []
        unverified_count = 0
        pending_dup_count = 0
        total_attachments = 0

        for sub in subs:
            cat_val = sub.category or NeedCategory.OTHER.value
            cat_counts[cat_val] = cat_counts.get(cat_val, 0) + 1
            urg = NeedUrgency(sub.urgency or NeedUrgency.MEDIUM.value)
            if _URGENCY_SEVERITY_WEIGHT.get(
                urg.value, 0
            ) > _URGENCY_SEVERITY_WEIGHT.get(highest_urg.value, 0):
                highest_urg = urg

            if (
                sub.verification_state or SubmissionVerificationState.UNVERIFIED.value
            ) != SubmissionVerificationState.VERIFIED.value:
                unverified_count += 1
            if (
                sub.duplicate_review_state or DuplicateReviewState.PENDING_REVIEW.value
            ) == DuplicateReviewState.PENDING_REVIEW.value:
                pending_dup_count += 1

            if sub.affected_families_count is not None:
                family_values.append(sub.affected_families_count)
            if sub.affected_people_count is not None:
                people_values.append(sub.affected_people_count)

            att_cnt = att_counts.get(sub.id, 0)
            total_attachments += att_cnt
            clean_desc = _short_desc(sub.description, max_len=180)
            loc_snippet = ", ".join(
                p for p in [sub.locality, sub.city] if p and p.strip()
            )
            summary_lines.append(f"- {sub.title.strip()} ({loc_snippet}): {clean_desc}")

            # Extract operational quantities conservatively from verified/structured items without summing conflicts
            domain_data = _parse_domain_verification_data(sub.domain_verification_data)
            if domain_data.food_details and domain_data.food_details.food_items_needed:
                for item in domain_data.food_details.food_items_needed:
                    key = (item.name.strip().lower(), item.unit.strip().lower())
                    if key not in resource_seen:
                        resource_seen.add(key)
                        recommended_resources.append(item)
            if (
                domain_data.medical_details
                and domain_data.medical_details.medical_items_needed
            ):
                for item in domain_data.medical_details.medical_items_needed:
                    key = (item.name.strip().lower(), item.unit.strip().lower())
                    if key not in resource_seen:
                        resource_seen.add(key)
                        recommended_resources.append(item)

            source_refs.append(
                AiSourceReportReference(
                    submission_id=sub.id,
                    title=sub.title,
                    status=FieldSubmissionStatus(sub.status),
                    verification_state=SubmissionVerificationState(
                        sub.verification_state
                        or SubmissionVerificationState.UNVERIFIED.value
                    ),
                    duplicate_review_state=DuplicateReviewState(
                        sub.duplicate_review_state
                        or DuplicateReviewState.PENDING_REVIEW.value
                    ),
                    urgency=urg,
                    category=NeedCategory(cat_val),
                    submitted_at=_ensure_utc(sub.submitted_at) or _utcnow(),
                )
            )

        dominant_cat = NeedCategory(
            max(
                cat_counts.keys(),
                key=lambda c: (
                    cat_counts[c],
                    1 if c != NeedCategory.OTHER.value else 0,
                ),
            )
        )
        primary_sub = subs[0]

        deterministic_conflicts: list[str] = []
        deterministic_missing_fields: list[str] = []
        if not recommended_resources:
            if dominant_cat == NeedCategory.FOOD_AND_NUTRITION and family_values:
                baseline_qty = float(min(family_values))
                if baseline_qty > 0:
                    recommended_resources.append(
                        ResourceRequirementSchema(
                            name="Emergency Food Ration Kits",
                            quantity=baseline_qty,
                            unit="kits",
                        )
                    )
                uncertain_fields.add("required_resources")
            elif dominant_cat == NeedCategory.HEALTHCARE and people_values:
                baseline_qty = float(min(people_values))
                if baseline_qty > 0:
                    recommended_resources.append(
                        ResourceRequirementSchema(
                            name="Essential Medical Support Packs",
                            quantity=baseline_qty,
                            unit="packs",
                        )
                    )
                uncertain_fields.add("required_resources")
            else:
                uncertain_fields.add("required_resources")
                deterministic_missing_fields.append(
                    "Explicit resource quantities and units"
                )
                warnings.append(
                    "No explicit beneficiary or resource quantities were reported in source submissions; AI did not invent baseline quantities."
                )

        if not (group and group.locality) and not primary_sub.locality:
            deterministic_missing_fields.append("General locality / service area")

        if unverified_count > 0:
            warnings.append(
                f"{unverified_count} of {len(subs)} source report(s) are not yet officer-verified; suggested values remain unverified until confirmed."
            )
            uncertain_fields.update(["description", "urgency", "required_resources"])
        if pending_dup_count > 0:
            warnings.append(
                f"{pending_dup_count} source report(s) still have pending duplicate review; confirm whether figures overlap before finalizing quantities."
            )
            uncertain_fields.add("required_resources")
        if len(set(family_values)) > 1:
            vals_str = ", ".join(str(v) for v in sorted(set(family_values)))
            conflict_msg = f"Conflicting affected family counts across reports ({vals_str}); AI did not auto-sum them."
            warnings.append(conflict_msg)
            deterministic_conflicts.append(conflict_msg)
            uncertain_fields.add("required_resources")
        if len(set(people_values)) > 1:
            vals_str = ", ".join(str(v) for v in sorted(set(people_values)))
            conflict_msg = f"Conflicting affected people counts across reports ({vals_str}); AI did not auto-sum them."
            warnings.append(conflict_msg)
            deterministic_conflicts.append(conflict_msg)

        suggested_title = (
            group.title.strip()
            if group is not None and group.title.strip()
            else primary_sub.title.strip()
        )
        # Keep problem_summary strictly operational need content — never embed AI status/review notices.
        problem_summary = "\n".join(summary_lines[:6])
        evidence_summary = (
            f"Synthesized from {len(subs)} non-PII field report(s); "
            f"{total_attachments} attachment(s) on file; "
            f"{len(subs) - unverified_count}/{len(subs)} report(s) officer-verified."
        )
        baseline_locality = (
            group.locality if group and group.locality else primary_sub.locality
        )
        raw_baseline_pin = (
            group.primary_pin_code
            if group and group.primary_pin_code
            else primary_sub.pin_code
        )
        baseline_pin_code = (raw_baseline_pin or "").strip() or None

        # Optional regeneration cooldown tracking when regenerating for an existing draft
        previous_generated_at: datetime | None = None
        if payload.draft_id is not None:
            existing_draft = self._repo.get_internal_need_by_id(payload.draft_id)
            if existing_draft is None:
                raise NeedsOfficerNotFoundError("Need draft was not found.")
            enforce_entity_scope(
                ctx,
                entity_org_id=existing_draft.submitting_organization_id,
                entity_branch_id=existing_draft.branch_id,
                entity_label="need draft",
            )
            if isinstance(existing_draft.ai_provenance, dict):
                prev_raw = existing_draft.ai_provenance.get("generated_at")
                if isinstance(prev_raw, str) and prev_raw.strip():
                    try:
                        previous_generated_at = _ensure_utc(
                            datetime.fromisoformat(prev_raw)
                        )
                    except ValueError:
                        previous_generated_at = None

        from app.ai.dependencies import resolve_user_ai_assist_enabled
        from app.needs_officer.document_understanding import (
            extract_reviewed_phase6_evidence_for_draft,
        )
        from app.needs_officer.draft_assistance import assist_draft_with_gateway

        # Phase 6 -> Phase 5 Stage E integration: consume ONLY non-stale, officer-reviewed extractions
        attachments_by_sub = {s.id: list(s.attachments or []) for s in subs}
        p6_notes, p6_conflicts, p6_missing = extract_reviewed_phase6_evidence_for_draft(
            subs,
            attachments_by_sub,
            settings=get_settings(),
        )
        if p6_notes:
            problem_summary = (
                problem_summary + "\n" + "\n".join(f"- {n}" for n in p6_notes[:5])
            )
        if p6_conflicts:
            deterministic_conflicts = list(
                dict.fromkeys([*deterministic_conflicts, *p6_conflicts])
            )
            warnings = list(dict.fromkeys([*warnings, *p6_conflicts]))
        if p6_missing:
            deterministic_missing_fields = list(
                dict.fromkeys([*deterministic_missing_fields, *p6_missing])
            )

        user_ai_assist_enabled = resolve_user_ai_assist_enabled(
            self._session, principal.user_id
        )
        draft_result = assist_draft_with_gateway(
            self._session,
            subs=subs,
            group=group,
            organization_id=ctx.organization_id,
            baseline_title=suggested_title,
            baseline_summary=problem_summary,
            baseline_category=dominant_cat,
            baseline_urgency=highest_urg.value,
            baseline_locality=baseline_locality,
            baseline_city=primary_sub.city,
            baseline_resources=recommended_resources,
            deterministic_conflicts=deterministic_conflicts,
            deterministic_missing_fields=deterministic_missing_fields,
            deterministic_warnings=warnings,
            unverified_source_count=unverified_count,
            pending_duplicate_count=pending_dup_count,
            user_ai_assist_enabled=user_ai_assist_enabled,
            previous_generated_at=previous_generated_at,
            settings=get_settings(),
            correlation_id=(
                f"draft-assist-{str(group.id)[:8]}"
                if group is not None
                else f"draft-assist-{str(primary_sub.id)[:8]}"
            ),
        )
        populated_suggested_fields = [
            "title",
            "description",
            "category",
            "urgency",
        ]
        if draft_result.locality:
            populated_suggested_fields.append("locality")
        if primary_sub.city and primary_sub.city.strip():
            populated_suggested_fields.append("city")
        if primary_sub.district and primary_sub.district.strip():
            populated_suggested_fields.append("district")
        if primary_sub.state_province and primary_sub.state_province.strip():
            populated_suggested_fields.append("state_province")
        if baseline_pin_code:
            populated_suggested_fields.append("pin_code")
        if draft_result.recommended_resources:
            populated_suggested_fields.append("required_resources")

        provenance = {
            **draft_result.provenance_fields,
            "user_ai_assist_enabled": user_ai_assist_enabled,
            "pii_excluded": True,
            "auto_submitted": False,
            "requires_human_review": True,
            "assessment_group_id": str(group.id) if group else None,
            "source_submission_ids": [str(s.id) for s in subs],
            "uncertain_fields": sorted(uncertain_fields),
            "suggested_fields": populated_suggested_fields,
        }
        deterministic_baseline = {
            "suggested_title": suggested_title,
            "problem_summary": problem_summary,
            "category": dominant_cat.value,
            "urgency": highest_urg.value,
            "locality": baseline_locality,
            "pin_code": baseline_pin_code,
            "recommended_resources": [r.model_dump() for r in recommended_resources],
        }

        self._record_audit(
            ctx=ctx,
            entity_type=(
                AuditEntityType.ASSESSMENT_GROUP
                if group is not None
                else AuditEntityType.FIELD_SUBMISSION
            ),
            entity_id=group.id if group is not None else primary_sub.id,
            action="draft.ai_assisted",
            branch_id=group.branch_id if group is not None else primary_sub.branch_id,
            details={
                "source_submissions_count": len(subs),
                "pii_excluded": True,
                "unverified_source_count": unverified_count,
                "readiness_state": draft_result.readiness_state.value,
                "ai_availability_state": draft_result.ai_availability_state,
                "external_ai_used": draft_result.external_ai_used,
                "provider_id": draft_result.provenance_fields.get("provider_id"),
                "model_id": draft_result.provenance_fields.get("model_id"),
            },
        )

        return NeedDraftAiAssistResponse(
            suggested_title=draft_result.suggested_title,
            problem_summary=draft_result.problem_summary,
            category=draft_result.category,
            urgency=highest_urg,
            locality=draft_result.locality,
            city=primary_sub.city,
            district=primary_sub.district,
            state_province=primary_sub.state_province,
            pin_code=baseline_pin_code,
            country_code=primary_sub.country_code or "IN",
            recommended_resources=draft_result.recommended_resources,
            evidence_summary=evidence_summary,
            source_report_references=source_refs,
            uncertain_fields=sorted(uncertain_fields),
            verification_warnings=draft_result.review_warnings,
            ai_provenance=provenance,
            readiness_state=draft_result.readiness_state.value,
            readiness_label=draft_result.readiness_label,
            ai_availability_state=draft_result.ai_availability_state,
            external_ai_used=draft_result.external_ai_used,
            human_review_required=True,
            missing_information=draft_result.missing_information,
            ambiguities=draft_result.ambiguities,
            conflicting_evidence=draft_result.conflicting_evidence,
            relevant_time_window=draft_result.relevant_time_window,
            evidence_strength=draft_result.evidence_strength,
            source_context_fingerprint=draft_result.source_context_fingerprint,
            deterministic_baseline=deterministic_baseline,
        )

    def submit_need_for_approval(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
    ) -> NeedDraftDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        need = self._repo.get_internal_need_by_id(need_id)
        if (
            need is None
            or need.visibility_scope != NeedVisibilityScope.NGO_INTERNAL.value
        ):
            raise NeedsOfficerNotFoundError("Need draft was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=need.submitting_organization_id,
            entity_branch_id=need.branch_id,
            entity_label="need draft",
        )
        if need.workflow_status not in (
            NeedWorkflowStatus.DRAFT.value,
            NeedWorkflowStatus.RETURNED_FOR_CORRECTION.value,
        ):
            raise NeedsOfficerConflictError(
                f"Need in status '{need.workflow_status}' cannot be submitted for approval."
            )

        missing = self._compute_missing_required_fields(need)
        if missing:
            raise NeedsOfficerValidationError(
                f"Complete all required fields before submitting for approval: {', '.join(missing)}."
            )

        # Strict skill validation against category before submission
        try:
            need.required_skills = validate_and_normalize_skills(
                NeedCategory(need.category),
                list(need.required_skills or []),
                require_positive_counts=True,
            )
        except (ValueError, TypeError) as exc:
            raise NeedsOfficerValidationError(str(exc)) from exc

        if not need.manpower_required:
            need.min_manpower_required = None

        policy = self._get_or_default_policy(ctx.organization_id)
        req_count, policy_code, _ = self._evaluate_policy_for_need(policy, need)

        prev = need.workflow_status
        need.required_approvals_count = req_count
        need.workflow_status = NeedWorkflowStatus.PENDING_APPROVAL.value
        need.submitted_for_approval_at = _utcnow()
        need.rejection_or_return_reason = None
        if isinstance(need.ai_provenance, dict):
            sub_prov = dict(need.ai_provenance)
            sub_prov["human_submitted"] = True
            sub_prov["human_submitted_at"] = need.submitted_for_approval_at.isoformat()
            sub_prov["readiness_state"] = "human_submitted"
            need.ai_provenance = sub_prov
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=need.id,
            action="need.submitted_for_approval",
            branch_id=need.branch_id,
            from_status=prev,
            to_status=need.workflow_status,
            details={
                "required_approvals_count": req_count,
                "policy_code": policy_code,
            },
        )
        return self._build_draft_detail(need, ctx)

    # ------------------------------------------------------------------
    # Screen E — Approval Queue & NGO Approval Policy
    # ------------------------------------------------------------------

    def _current_cycle_approvals(
        self, need: CommunityNeed, all_records: list[NeedApprovalRecord]
    ) -> list[NeedApprovalRecord]:
        """Return approval records belonging to the latest submission cycle."""
        submitted_at = _ensure_utc(need.submitted_for_approval_at)
        cycle_records = [
            rec
            for rec in all_records
            if rec.decision == NeedApprovalDecision.APPROVED.value
            and (
                submitted_at is None
                or (_ensure_utc(rec.decided_at) or _utcnow()) >= submitted_at
            )
        ]
        return cycle_records

    def _check_caller_can_approve_now(
        self,
        ctx: NeedsOfficerActorContext,
        need: CommunityNeed,
        policy: NgoNeedApprovalPolicy,
        cycle_approvals: list[NeedApprovalRecord],
    ) -> tuple[bool, str | None]:
        if ctx.principal.is_restricted:
            return False, "Restricted accounts cannot approve community needs."

        if need.workflow_status == NeedWorkflowStatus.PENDING_APPROVAL.value:
            if not ctx.can_approve_ordinary_needs:
                return (
                    False,
                    "Initial approval requires Needs Officer permission.",
                )
            if (
                not policy.allow_self_approval_ordinary
                and need.submitted_by_user_id == ctx.principal.user_id
            ):
                return (
                    False,
                    "Organization policy requires a different officer to approve this draft.",
                )
            return True, None

        if (
            need.workflow_status
            == NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value
        ):
            if not ctx.can_additional_approve:
                return (
                    False,
                    "Additional approval requires an authorized Needs Officer or permitted NGO Administrator.",
                )
            prior_approvers = {rec.approver_user_id for rec in cycle_approvals}
            if ctx.principal.user_id in prior_approvers:
                return (
                    False,
                    "A second distinct authorized approver is required to complete additional approval.",
                )
            return True, None

        return (
            False,
            f"Need in status '{need.workflow_status}' is not awaiting approval.",
        )

    def list_approval_queue(
        self,
        principal: AuthenticatedPrincipal,
        *,
        branch_id: UUID | None = None,
        urgency: NeedUrgency | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> ApprovalQueueListResponse:
        ctx = self._authz.resolve(principal)
        enforce_approval_queue_access(ctx)
        assert ctx.organization_id is not None

        branch_filter = resolve_branch_filter(ctx, branch_id)
        statuses = (
            [
                NeedWorkflowStatus.PENDING_APPROVAL.value,
                NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value,
            ]
            if ctx.has_officer_role
            else [NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value]
        )

        needs, total = self._repo.list_internal_needs(
            organization_id=ctx.organization_id,
            workflow_statuses=statuses,
            allowed_branch_ids=branch_filter,
            urgency=urgency.value if urgency else None,
            search=search,
            skip=skip,
            limit=limit,
        )

        need_ids = {n.id for n in needs}
        user_ids = {n.submitted_by_user_id for n in needs}
        branch_ids = {n.branch_id for n in needs if n.branch_id}
        group_ids = {n.assessment_group_id for n in needs if n.assessment_group_id}

        user_names = self._repo.load_user_names(user_ids)
        branch_names = self._repo.load_branch_names(branch_ids)
        group_titles = self._load_group_titles(group_ids)
        source_counts = self._repo.count_source_submissions_by_need(need_ids)
        approvals_map = self._repo.load_approval_records_for_needs(need_ids)
        policy = self._get_or_default_policy(ctx.organization_id)

        items: list[ApprovalQueueItem] = []
        for n in needs:
            base = self._serialize_draft_list_item(
                n, user_names, branch_names, group_titles, source_counts
            )
            cycle_approvals = self._current_cycle_approvals(
                n, approvals_map.get(n.id, [])
            )
            req_count, _, policy_label = self._evaluate_policy_for_need(policy, n)
            can_approve, cannot_reason = self._check_caller_can_approve_now(
                ctx, n, policy, cycle_approvals
            )
            items.append(
                ApprovalQueueItem(
                    **base.model_dump(),
                    required_approvals_count=req_count,
                    completed_approvals_count=len(cycle_approvals),
                    policy_label=policy_label,
                    is_sensitive_or_high_impact=n.is_sensitive_or_high_impact,
                    submitted_for_approval_at=_ensure_utc(n.submitted_for_approval_at),
                    can_caller_approve_now=can_approve,
                    cannot_approve_reason=cannot_reason,
                )
            )

        return ApprovalQueueListResponse(
            items=items, total=total, skip=skip, limit=limit
        )

    def get_approval_detail(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
    ) -> ApprovalDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_approval_queue_access(ctx)
        assert ctx.organization_id is not None

        need = self._repo.get_internal_need_by_id(need_id)
        if (
            need is None
            or need.visibility_scope != NeedVisibilityScope.NGO_INTERNAL.value
        ):
            raise NeedsOfficerNotFoundError("Need approval item was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=need.submitting_organization_id,
            entity_branch_id=need.branch_id,
            entity_label="need approval record",
        )
        all_records = self._repo.load_approval_records(need.id)
        if (
            not ctx.has_officer_role
            and need.workflow_status
            != NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value
            and not any(r.approver_user_id == principal.user_id for r in all_records)
        ):
            raise NeedsOfficerAuthorizationError(
                "NGO Admins without Needs Officer role may only review needs awaiting additional approval."
            )

        draft_detail = self._build_draft_detail(need, ctx)
        policy = self._get_or_default_policy(ctx.organization_id)
        cycle_approvals = self._current_cycle_approvals(need, all_records)
        can_approve, cannot_reason = self._check_caller_can_approve_now(
            ctx, need, policy, cycle_approvals
        )

        return ApprovalDetailResponse(
            **draft_detail.model_dump(),
            completed_approvals_count=len(cycle_approvals),
            can_caller_approve_now=can_approve,
            cannot_approve_reason=cannot_reason,
        )

    def _handoff_approved_need_to_active_needs(
        self,
        need: CommunityNeed,
        ctx: NeedsOfficerActorContext,
    ) -> NeedCollaboration:
        """Hand off an approved NGO-internal Need into originating NGO's My Active Needs."""
        assert ctx.organization_id is not None
        existing = self._session.execute(
            select(NeedCollaboration).where(
                NeedCollaboration.need_id == need.id,
                NeedCollaboration.organization_id == ctx.organization_id,
                NeedCollaboration.status.in_(
                    [
                        CollaborationStatus.ACCEPTED.value,
                        CollaborationStatus.IN_PROGRESS.value,
                        CollaborationStatus.COMPLETED.value,
                    ]
                ),
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing

        now = _utcnow()
        commitment = NeedCollaboration(
            need_id=need.id,
            organization_id=ctx.organization_id,
            branch_id=need.branch_id,
            requested_by_user_id=need.submitted_by_user_id,
            status=CollaborationStatus.ACCEPTED.value,
            proposed_contribution=f"Approved internal NGO Need managed by {ctx.organization.display_name or ctx.organization.name if ctx.organization else 'originating NGO'}.",
            contributed_resources=list(need.required_resources or []),
            progress_percent=0,
            progress_notes="Handed off from Needs Officer Workspace upon formal approval.",
            reviewed_by_user_id=ctx.principal.user_id,
            reviewed_at=now,
            committed_at=now,
        )
        self._session.add(commitment)
        if need.status == NeedStatus.OPEN.value:
            need.status = NeedStatus.PARTIALLY_COMMITTED.value
        self._session.flush()
        return commitment

    def decide_need_approval(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedApprovalDecisionRequest,
    ) -> ApprovalDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_approval_queue_access(ctx)
        assert ctx.organization_id is not None

        need = self._repo.get_internal_need_by_id(need_id)
        if (
            need is None
            or need.visibility_scope != NeedVisibilityScope.NGO_INTERNAL.value
        ):
            raise NeedsOfficerNotFoundError("Need approval item was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=need.submitting_organization_id,
            entity_branch_id=need.branch_id,
            entity_label="need approval record",
        )
        if need.workflow_status not in (
            NeedWorkflowStatus.PENDING_APPROVAL.value,
            NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value,
        ):
            raise NeedsOfficerConflictError(
                f"Need in status '{need.workflow_status}' is not awaiting an approval decision."
            )

        policy = self._get_or_default_policy(ctx.organization_id)
        all_records = self._repo.load_approval_records(need.id)
        cycle_approvals = self._current_cycle_approvals(need, all_records)
        req_count, policy_code, _ = self._evaluate_policy_for_need(policy, need)
        need.required_approvals_count = req_count
        effective_required = req_count
        step_number = 2 if len(cycle_approvals) >= 1 else 1
        prev_status = need.workflow_status

        if payload.decision == NeedApprovalDecision.APPROVED:
            can_approve, cannot_reason = self._check_caller_can_approve_now(
                ctx, need, policy, cycle_approvals
            )
            if not can_approve:
                raise NeedsOfficerAuthorizationError(
                    cannot_reason or "You are not authorized to approve this need."
                )

            now = _utcnow()
            self._repo.add_approval_record(
                NeedApprovalRecord(
                    need_id=need.id,
                    organization_id=ctx.organization_id,
                    step_number=step_number,
                    approver_user_id=principal.user_id,
                    approver_role=ctx.primary_actor_role,
                    decision=NeedApprovalDecision.APPROVED.value,
                    policy_applied=policy_code,
                    reason=payload.reason.strip() if payload.reason else None,
                    decided_at=now,
                )
            )
            completed = len(cycle_approvals) + 1
            if completed < effective_required:
                need.workflow_status = (
                    NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value
                )
                self._session.flush()
                self._record_audit(
                    ctx=ctx,
                    entity_type=AuditEntityType.COMMUNITY_NEED,
                    entity_id=need.id,
                    action="need.approved_step_1",
                    branch_id=need.branch_id,
                    from_status=prev_status,
                    to_status=need.workflow_status,
                    reason=payload.reason,
                    details={
                        "step_number": step_number,
                        "required_approvals_count": effective_required,
                        "policy_applied": policy_code,
                    },
                )
            else:
                need.workflow_status = NeedWorkflowStatus.APPROVED.value
                need.approved_at = now
                need.approved_by_user_id = principal.user_id
                need.rejection_or_return_reason = None

                # Mark non-duplicate linked source submissions as processed
                source_links = self._repo.load_source_submission_links(need.id)
                for lnk in source_links:
                    if (
                        lnk.submission is not None
                        and lnk.submission.status
                        != FieldSubmissionStatus.DUPLICATE_LINKED.value
                        and lnk.submission.status
                        != FieldSubmissionStatus.REJECTED.value
                    ):
                        lnk.submission.status = FieldSubmissionStatus.PROCESSED.value
                        lnk.submission.linked_need_id = need.id

                # Hand off into originating NGO's My Active Needs workflow
                commitment = self._handoff_approved_need_to_active_needs(need, ctx)
                self._session.flush()

                self._record_audit(
                    ctx=ctx,
                    entity_type=AuditEntityType.COMMUNITY_NEED,
                    entity_id=need.id,
                    action="need.approved",
                    branch_id=need.branch_id,
                    from_status=prev_status,
                    to_status=need.workflow_status,
                    reason=payload.reason,
                    details={
                        "step_number": step_number,
                        "policy_applied": policy_code,
                        "active_need_commitment_id": str(commitment.id),
                    },
                )
                self._record_audit(
                    ctx=ctx,
                    entity_type=AuditEntityType.COMMUNITY_NEED,
                    entity_id=need.id,
                    action="need.handed_off_active_needs",
                    branch_id=need.branch_id,
                    to_status=need.status,
                    details={"commitment_id": str(commitment.id)},
                )
        else:
            # Return for correction or reject
            if (
                not ctx.has_officer_role
                and need.workflow_status
                != NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value
            ):
                raise NeedsOfficerAuthorizationError(
                    "Only an authorized Needs Officer may decide on initial approval."
                )
            raw_reason = (payload.reason or "").strip()
            if payload.decision == NeedApprovalDecision.REJECTED:
                if len(raw_reason) < 5:
                    raise NeedsOfficerValidationError(
                        "A clear reason (at least 5 characters) is required when rejecting a Need."
                    )
                audit_reason = raw_reason
                stored_reason: str | None = raw_reason
            else:
                # Return for correction opens the existing Need Draft directly without blocking modal friction
                audit_reason = (
                    raw_reason
                    if raw_reason
                    else "Returned for officer review and correction."
                )
                stored_reason = raw_reason if raw_reason else None

            now = _utcnow()
            self._repo.add_approval_record(
                NeedApprovalRecord(
                    need_id=need.id,
                    organization_id=ctx.organization_id,
                    step_number=step_number,
                    approver_user_id=principal.user_id,
                    approver_role=ctx.primary_actor_role,
                    decision=payload.decision.value,
                    policy_applied=policy_code,
                    reason=audit_reason,
                    decided_at=now,
                )
            )
            if payload.decision == NeedApprovalDecision.RETURNED_FOR_CORRECTION:
                need.workflow_status = NeedWorkflowStatus.RETURNED_FOR_CORRECTION.value
                action_name = "need.returned_for_correction"
            else:
                need.workflow_status = NeedWorkflowStatus.REJECTED.value
                action_name = "need.rejected"
            need.rejection_or_return_reason = stored_reason
            self._session.flush()

            self._record_audit(
                ctx=ctx,
                entity_type=AuditEntityType.COMMUNITY_NEED,
                entity_id=need.id,
                action=action_name,
                branch_id=need.branch_id,
                from_status=prev_status,
                to_status=need.workflow_status,
                reason=audit_reason,
                details={"policy_applied": policy_code},
            )

        return self.get_approval_detail(principal, need.id)

    def update_need_approval_sensitivity(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedApprovalSensitivityUpdateRequest,
    ) -> ApprovalDetailResponse:
        """Update sensitivity before final approval and recalculate approval requirement."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        need = self._repo.get_internal_need_by_id(need_id)
        if (
            need is None
            or need.visibility_scope != NeedVisibilityScope.NGO_INTERNAL.value
        ):
            raise NeedsOfficerNotFoundError("Need approval item was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=need.submitting_organization_id,
            entity_branch_id=need.branch_id,
            entity_label="need approval record",
        )
        if need.workflow_status not in (
            NeedWorkflowStatus.PENDING_APPROVAL.value,
            NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value,
        ):
            raise NeedsOfficerConflictError(
                f"Sensitivity cannot be changed on approval queue when Need is in status '{need.workflow_status}'."
            )

        prev_sensitive = bool(need.is_sensitive_or_high_impact)
        prev_status = need.workflow_status
        need.is_sensitive_or_high_impact = bool(payload.is_sensitive_or_high_impact)

        policy = self._get_or_default_policy(ctx.organization_id)
        req_count, policy_code, _ = self._evaluate_policy_for_need(policy, need)
        need.required_approvals_count = req_count

        # If sensitivity was removed while awaiting a 2nd approver, return to pending_approval so 1 officer can complete verification cleanly without silently auto-approving.
        if (
            not need.is_sensitive_or_high_impact
            and need.workflow_status
            == NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value
        ):
            need.workflow_status = NeedWorkflowStatus.PENDING_APPROVAL.value

        self._session.flush()
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=need.id,
            action="need.sensitivity_updated",
            branch_id=need.branch_id,
            from_status=prev_status,
            to_status=need.workflow_status,
            reason=payload.reason.strip() if payload.reason else None,
            details={
                "from_sensitive": prev_sensitive,
                "to_sensitive": need.is_sensitive_or_high_impact,
                "required_approvals_count": req_count,
                "policy_applied": policy_code,
            },
        )
        return self.get_approval_detail(principal, need.id)

    def get_approval_policy(
        self, principal: AuthenticatedPrincipal
    ) -> NgoNeedApprovalPolicyResponse:
        ctx = self._authz.resolve(principal)
        enforce_policy_read_access(ctx)
        assert ctx.organization_id is not None
        policy = self._get_or_default_policy(ctx.organization_id)
        return NgoNeedApprovalPolicyResponse(
            organization_id=ctx.organization_id,
            ordinary_required_approvers=policy.ordinary_required_approvers,
            sensitive_required_approvers=policy.sensitive_required_approvers,
            require_additional_approval_for_critical=policy.require_additional_approval_for_critical,
            high_manpower_threshold=policy.high_manpower_threshold,
            allow_ngo_admin_additional_approval=policy.allow_ngo_admin_additional_approval,
            allow_self_approval_ordinary=policy.allow_self_approval_ordinary,
            updated_at=_ensure_utc(policy.updated_at),
        )

    def update_approval_policy(
        self,
        principal: AuthenticatedPrincipal,
        payload: NgoNeedApprovalPolicyUpdateRequest,
    ) -> NgoNeedApprovalPolicyResponse:
        ctx = self._authz.resolve(principal)
        enforce_policy_manage_access(ctx)
        assert ctx.organization_id is not None

        policy = self._repo.get_approval_policy(ctx.organization_id)
        if policy is None:
            policy = NgoNeedApprovalPolicy(organization_id=ctx.organization_id)

        policy.ordinary_required_approvers = payload.ordinary_required_approvers
        policy.sensitive_required_approvers = payload.sensitive_required_approvers
        policy.require_additional_approval_for_critical = (
            payload.require_additional_approval_for_critical
        )
        policy.high_manpower_threshold = payload.high_manpower_threshold
        policy.allow_ngo_admin_additional_approval = (
            payload.allow_ngo_admin_additional_approval
        )
        policy.allow_self_approval_ordinary = payload.allow_self_approval_ordinary
        policy.updated_by_user_id = principal.user_id
        self._repo.save_approval_policy(policy)

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.APPROVAL_POLICY,
            entity_id=policy.id,
            action="approval_policy.updated",
            details=payload.model_dump(),
        )
        return NgoNeedApprovalPolicyResponse(
            organization_id=ctx.organization_id,
            ordinary_required_approvers=policy.ordinary_required_approvers,
            sensitive_required_approvers=policy.sensitive_required_approvers,
            require_additional_approval_for_critical=policy.require_additional_approval_for_critical,
            high_manpower_threshold=policy.high_manpower_threshold,
            allow_ngo_admin_additional_approval=policy.allow_ngo_admin_additional_approval,
            allow_self_approval_ordinary=policy.allow_self_approval_ordinary,
            updated_at=_ensure_utc(policy.updated_at),
        )

    # ------------------------------------------------------------------
    # Screen F — Approved Needs (Handoff View — My Active Needs stays SOT)
    # ------------------------------------------------------------------

    def list_approved_needs(
        self,
        principal: AuthenticatedPrincipal,
        *,
        branch_id: UUID | None = None,
        urgency: NeedUrgency | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> ApprovedNeedsListResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        branch_filter = resolve_branch_filter(ctx, branch_id)
        needs, total = self._repo.list_internal_needs(
            organization_id=ctx.organization_id,
            workflow_statuses=[NeedWorkflowStatus.APPROVED.value],
            allowed_branch_ids=branch_filter,
            urgency=urgency.value if urgency else None,
            search=search,
            skip=skip,
            limit=limit,
        )

        need_ids = {n.id for n in needs}
        user_ids = {n.approved_by_user_id for n in needs if n.approved_by_user_id}
        branch_ids = {n.branch_id for n in needs if n.branch_id}

        user_names = self._repo.load_user_names(user_ids)
        branch_names = self._repo.load_branch_names(branch_ids)
        collab_reqs = self._repo.load_latest_collaboration_requests_by_source_need(
            need_ids
        )

        followup_counts: dict[UUID, int] = {}
        if need_ids:
            rows = self._session.execute(
                select(
                    NeedSourceSubmission.need_id,
                    func.count(NeedSourceSubmission.id),
                )
                .where(
                    NeedSourceSubmission.need_id.in_(need_ids),
                    NeedSourceSubmission.link_type
                    == NeedSourceLinkType.FOLLOW_UP.value,
                )
                .group_by(NeedSourceSubmission.need_id)
            ).all()
            followup_counts = {nid: int(cnt) for nid, cnt in rows}

        items: list[ApprovedNeedListItem] = []
        for n in needs:
            own_collab = next(
                (
                    c
                    for c in (n.collaborations or [])
                    if c.organization_id == ctx.organization_id
                ),
                None,
            )
            linked_cr = collab_reqs.get(n.id)
            items.append(
                ApprovedNeedListItem(
                    id=n.id,
                    title=n.title,
                    category=NeedCategory(n.category),
                    urgency=NeedUrgency(n.urgency),
                    branch_id=n.branch_id,
                    branch_name=branch_names.get(n.branch_id) if n.branch_id else None,
                    locality=n.locality,
                    city=n.city,
                    state_province=n.state_province,
                    approved_at=_ensure_utc(n.approved_at),
                    approved_by_name=(
                        user_names.get(n.approved_by_user_id)
                        if n.approved_by_user_id
                        else None
                    ),
                    operational_need_status=NeedStatus(n.status),
                    my_active_contribution_status=(
                        CollaborationStatus(own_collab.status) if own_collab else None
                    ),
                    my_active_progress_percent=(
                        own_collab.progress_percent if own_collab else None
                    ),
                    linked_collaboration_request=(
                        ApprovedNeedLinkedCollaborationSummary(
                            id=linked_cr.id,
                            title=linked_cr.title,
                            status=CollaborationRequestStatus(linked_cr.status),
                            pool_need_id=linked_cr.pool_need_id,
                        )
                        if linked_cr
                        else None
                    ),
                    follow_up_submissions_count=followup_counts.get(n.id, 0),
                    need_detail_route=f"/needs/{n.id}",
                )
            )

        return ApprovedNeedsListResponse(
            items=items, total=total, skip=skip, limit=limit
        )

    def apply_follow_up_update_to_approved_need(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: ApprovedNeedFollowUpUpdateRequest,
    ) -> NeedDraftDetailResponse:
        """Case E: Record an approved follow-up update from a linked submission without duplicating the Need."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)

        need = self._repo.get_internal_need_by_id(need_id)
        if (
            need is None
            or need.visibility_scope != NeedVisibilityScope.NGO_INTERNAL.value
            or need.workflow_status != NeedWorkflowStatus.APPROVED.value
        ):
            raise NeedsOfficerNotFoundError("Approved NGO Need was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=need.submitting_organization_id,
            entity_branch_id=need.branch_id,
            entity_label="approved community need",
        )

        sub = self._repo.get_submission_by_id(payload.follow_up_submission_id)
        if sub is None:
            raise NeedsOfficerNotFoundError("Follow-up submission was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=sub.organization_id,
            entity_branch_id=sub.branch_id,
            entity_label="follow-up submission",
        )

        existing = self._session.execute(
            select(NeedSourceSubmission).where(
                NeedSourceSubmission.need_id == need.id,
                NeedSourceSubmission.submission_id == sub.id,
            )
        ).scalar_one_or_none()
        if existing is None:
            self._session.add(
                NeedSourceSubmission(
                    need_id=need.id,
                    submission_id=sub.id,
                    link_type=NeedSourceLinkType.FOLLOW_UP.value,
                    linked_by_user_id=principal.user_id,
                )
            )

        sub.linked_need_id = need.id
        sub.is_follow_up = True
        sub.status = FieldSubmissionStatus.PROCESSED.value
        if payload.updated_urgency is not None:
            need.urgency = payload.updated_urgency.value
        if payload.updated_min_manpower is not None:
            need.manpower_required = True
            need.min_manpower_required = payload.updated_min_manpower
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=need.id,
            action="need.follow_up_update_applied",
            branch_id=need.branch_id,
            reason=payload.update_summary.strip(),
            details={
                "follow_up_submission_id": str(sub.id),
                "updated_urgency": payload.updated_urgency.value
                if payload.updated_urgency
                else None,
                "updated_min_manpower": payload.updated_min_manpower,
            },
        )
        return self._build_draft_detail(need, ctx)

    # ------------------------------------------------------------------
    # Screen G — Collaboration Requests (Integrated with Need Pool)
    # ------------------------------------------------------------------

    def _serialize_collaboration_request(
        self,
        req: NeedCollaborationRequest,
        source_need: CommunityNeed,
        pool_need: CommunityNeed | None,
        branch_names: dict[UUID, str],
        org_names: dict[UUID, str],
        *,
        include_details: bool = False,
    ) -> CollaborationRequestListItem | CollaborationRequestDetailResponse:
        responses_models = list(pool_need.collaborations or []) if pool_need else []
        # Exclude own org if ever present
        external_responses = [
            c for c in responses_models if c.organization_id != req.organization_id
        ]
        pending_count = sum(
            1
            for c in external_responses
            if c.status == CollaborationStatus.REQUESTED.value
        )
        accepted_names = [
            org_names.get(c.organization_id, "Partner NGO")
            for c in external_responses
            if c.status
            in (
                CollaborationStatus.ACCEPTED.value,
                CollaborationStatus.IN_PROGRESS.value,
                CollaborationStatus.COMPLETED.value,
            )
        ]

        # Derive live coordination status unless completed/cancelled/issue_raised/draft
        live_status = CollaborationRequestStatus(req.status)
        if live_status not in (
            CollaborationRequestStatus.DRAFT,
            CollaborationRequestStatus.COMPLETED,
            CollaborationRequestStatus.ISSUE_RAISED,
            CollaborationRequestStatus.CANCELLED,
        ):
            if any(
                c.status == CollaborationStatus.IN_PROGRESS.value
                for c in external_responses
            ):
                live_status = CollaborationRequestStatus.IN_PROGRESS
            elif accepted_names:
                live_status = CollaborationRequestStatus.ACCEPTED
            elif external_responses:
                live_status = CollaborationRequestStatus.RESPONDED
            elif req.pool_need_id is not None:
                live_status = CollaborationRequestStatus.PUBLISHED

        base_kwargs = {
            "id": req.id,
            "source_need_id": req.source_need_id,
            "source_need_title": source_need.title,
            "pool_need_id": req.pool_need_id,
            "branch_id": req.branch_id,
            "branch_name": branch_names.get(req.branch_id) if req.branch_id else None,
            "title": req.title,
            "assistance_sought": req.assistance_sought,
            "assistance_type": AssistanceType(req.assistance_type),
            "requested_resources": [
                ResourceRequirementSchema(**r) for r in (req.requested_resources or [])
            ],
            "requested_skills": [
                SkillRequirementSchema(**s) for s in (req.requested_skills or [])
            ],
            "manpower_needed": req.manpower_needed,
            "urgency": NeedUrgency(req.urgency),
            "status": live_status,
            "published_at": _ensure_utc(req.published_at),
            "response_count": len(external_responses),
            "pending_response_count": pending_count,
            "accepted_ngo_names": accepted_names,
            "completed_at": _ensure_utc(req.completed_at),
            "issue_notes": req.issue_notes,
            "created_at": _ensure_utc(req.created_at) or _utcnow(),
            "updated_at": _ensure_utc(req.updated_at) or _utcnow(),
        }

        if not include_details:
            return CollaborationRequestListItem(**base_kwargs)

        resp_branch_ids = {c.branch_id for c in external_responses if c.branch_id}
        resp_branch_names = self._repo.load_branch_names(resp_branch_ids)
        serialized_responses = [
            NeedCollaborationResponse(
                id=c.id,
                need_id=c.need_id,
                organization_id=c.organization_id,
                organization_name=org_names.get(c.organization_id),
                branch_id=c.branch_id,
                branch_name=resp_branch_names.get(c.branch_id) if c.branch_id else None,
                status=CollaborationStatus(c.status),
                proposed_contribution=c.proposed_contribution,
                contributed_resources=[
                    ResourceRequirementSchema(**r)
                    for r in (c.contributed_resources or [])
                ],
                progress_percent=c.progress_percent,
                progress_notes=c.progress_notes,
                decision_reason=c.decision_reason,
                reviewed_at=_ensure_utc(c.reviewed_at),
                committed_at=_ensure_utc(c.committed_at),
                completed_at=_ensure_utc(c.completed_at),
                created_at=_ensure_utc(c.created_at) or _utcnow(),
                updated_at=_ensure_utc(c.updated_at) or _utcnow(),
            )
            for c in sorted(
                external_responses,
                key=lambda x: (
                    0 if x.status == CollaborationStatus.REQUESTED.value else 1,
                    -(
                        _ensure_utc(x.created_at) or datetime.min.replace(tzinfo=UTC)
                    ).timestamp(),
                ),
            )
        ]
        audit_logs = self._repo.list_audit_logs_for_entity(
            AuditEntityType.COLLABORATION_REQUEST, req.id
        )

        return CollaborationRequestDetailResponse(
            **base_kwargs,
            source_need_category=NeedCategory(source_need.category),
            source_need_city=source_need.city,
            source_need_state=source_need.state_province,
            responses=serialized_responses,
            audit_history=self._serialize_audit_logs(audit_logs),
        )

    def _load_org_names(self, org_ids: set[UUID]) -> dict[UUID, str]:
        if not org_ids:
            return {}
        rows = self._session.execute(
            select(Organization.id, Organization.display_name, Organization.name).where(
                Organization.id.in_(org_ids)
            )
        ).all()
        return {oid: (disp or name) for oid, disp, name in rows}

    def list_collaboration_requests(
        self,
        principal: AuthenticatedPrincipal,
        *,
        status: CollaborationRequestStatus | None = None,
        branch_id: UUID | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> CollaborationRequestListResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        branch_filter = resolve_branch_filter(ctx, branch_id)
        reqs, total = self._repo.list_collaboration_requests(
            organization_id=ctx.organization_id,
            allowed_branch_ids=branch_filter,
            status=status.value if status else None,
            search=search,
            skip=skip,
            limit=limit,
        )

        need_ids = {r.source_need_id for r in reqs} | {
            r.pool_need_id for r in reqs if r.pool_need_id is not None
        }
        needs_by_id: dict[UUID, CommunityNeed] = {}
        if need_ids:
            rows = (
                self._session.execute(
                    select(CommunityNeed)
                    .where(CommunityNeed.id.in_(need_ids))
                    .options(selectinload(CommunityNeed.collaborations))
                )
                .scalars()
                .all()
            )
            needs_by_id = {n.id: n for n in rows}

        branch_ids = {r.branch_id for r in reqs if r.branch_id}
        org_ids: set[UUID] = set()
        for r in reqs:
            pn = needs_by_id.get(r.pool_need_id) if r.pool_need_id else None
            if pn:
                for c in pn.collaborations or []:
                    org_ids.add(c.organization_id)

        branch_names = self._repo.load_branch_names(branch_ids)
        org_names = self._load_org_names(org_ids)

        items: list[CollaborationRequestListItem] = []
        for r in reqs:
            src = needs_by_id.get(r.source_need_id)
            if src is None:
                continue
            pool = needs_by_id.get(r.pool_need_id) if r.pool_need_id else None
            serialized = self._serialize_collaboration_request(
                r, src, pool, branch_names, org_names, include_details=False
            )
            assert isinstance(serialized, CollaborationRequestListItem)
            items.append(serialized)

        return CollaborationRequestListResponse(
            items=items, total=total, skip=skip, limit=limit
        )

    def _publish_request_to_pool_internal(
        self,
        req: NeedCollaborationRequest,
        source_need: CommunityNeed,
        ctx: NeedsOfficerActorContext,
    ) -> CommunityNeed:
        """Create a sanitized public Need Pool entry without leaking internal private address."""
        assert ctx.organization_id is not None
        pool_need = CommunityNeed(
            title=req.title,
            description=req.assistance_sought,
            category=source_need.category,
            urgency=req.urgency,
            # Privacy-safe location only: NEVER copy private address_line or beneficiary details
            locality=source_need.locality,
            city=source_need.city,
            district=source_need.district,
            state_province=source_need.state_province,
            country_code=source_need.country_code,
            address_line=None,
            required_resources=list(req.requested_resources or []),
            required_skills=list(req.requested_skills or []),
            manpower_required=bool(req.manpower_needed and req.manpower_needed > 0),
            min_manpower_required=(
                req.manpower_needed
                if (req.manpower_needed and req.manpower_needed > 0)
                else None
            ),
            status=NeedStatus.OPEN.value,
            source_type=NeedSourceType.NGO.value,
            submitted_by_user_id=ctx.principal.user_id,
            submitting_organization_id=ctx.organization_id,
            disclose_source=True,
            target_date=source_need.target_date,
            timeframe_label=source_need.timeframe_label,
            visibility_scope=NeedVisibilityScope.PUBLIC_POOL.value,
            workflow_status=NeedWorkflowStatus.APPROVED.value,
            branch_id=req.branch_id,
            parent_internal_need_id=source_need.id,
        )
        self._session.add(pool_need)
        self._session.flush()

        now = _utcnow()
        req.pool_need_id = pool_need.id
        req.status = CollaborationRequestStatus.PUBLISHED.value
        req.published_at = now
        req.published_by_user_id = ctx.principal.user_id
        self._session.flush()
        return pool_need

    def create_collaboration_request(
        self,
        principal: AuthenticatedPrincipal,
        payload: CollaborationRequestCreateInput,
    ) -> CollaborationRequestDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        source_need = self._repo.get_internal_need_by_id(payload.source_need_id)
        if (
            source_need is None
            or source_need.visibility_scope != NeedVisibilityScope.NGO_INTERNAL.value
        ):
            raise NeedsOfficerNotFoundError("Source internal Need was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=source_need.submitting_organization_id,
            entity_branch_id=source_need.branch_id,
            entity_label="community need",
        )
        if source_need.workflow_status != NeedWorkflowStatus.APPROVED.value:
            raise NeedsOfficerConflictError(
                "Collaboration requests can only be created for formally approved Needs."
            )

        try:
            normalized_skills = validate_and_normalize_skills(
                NeedCategory(source_need.category),
                [s.model_dump() for s in payload.requested_skills],
                require_positive_counts=False,
            )
        except (ValueError, TypeError) as exc:
            raise NeedsOfficerValidationError(str(exc)) from exc

        req = NeedCollaborationRequest(
            organization_id=ctx.organization_id,
            branch_id=source_need.branch_id,
            source_need_id=source_need.id,
            title=payload.title.strip(),
            assistance_sought=payload.assistance_sought.strip(),
            assistance_type=payload.assistance_type.value,
            requested_resources=[r.model_dump() for r in payload.requested_resources],
            requested_skills=normalized_skills,
            manpower_needed=payload.manpower_needed,
            urgency=payload.urgency.value,
            status=CollaborationRequestStatus.DRAFT.value,
            created_by_user_id=principal.user_id,
        )
        self._repo.add_collaboration_request(req)
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COLLABORATION_REQUEST,
            entity_id=req.id,
            action="collab_request.created",
            branch_id=req.branch_id,
            to_status=req.status,
            details={"source_need_id": str(source_need.id), "title": req.title},
        )

        if payload.publish_immediately:
            pool_need = self._publish_request_to_pool_internal(req, source_need, ctx)
            self._record_audit(
                ctx=ctx,
                entity_type=AuditEntityType.COLLABORATION_REQUEST,
                entity_id=req.id,
                action="collab_request.published",
                branch_id=req.branch_id,
                from_status=CollaborationRequestStatus.DRAFT.value,
                to_status=CollaborationRequestStatus.PUBLISHED.value,
                details={"pool_need_id": str(pool_need.id)},
            )

        return self.get_collaboration_request_detail(principal, req.id)

    def get_collaboration_request_detail(
        self,
        principal: AuthenticatedPrincipal,
        request_id: UUID,
    ) -> CollaborationRequestDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        req = self._repo.get_collaboration_request_by_id(request_id)
        if req is None:
            raise NeedsOfficerNotFoundError("Collaboration request was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=req.organization_id,
            entity_branch_id=req.branch_id,
            entity_label="collaboration request",
        )

        source_need = self._repo.get_internal_need_by_id(req.source_need_id)
        if source_need is None:
            raise NeedsOfficerNotFoundError("Related source Need was not found.")
        pool_need = (
            self._repo.get_internal_need_by_id(req.pool_need_id)
            if req.pool_need_id
            else None
        )

        org_ids = (
            {c.organization_id for c in (pool_need.collaborations or [])}
            if pool_need
            else set()
        )
        org_names = self._load_org_names(org_ids)
        branch_names = (
            self._repo.load_branch_names({req.branch_id}) if req.branch_id else {}
        )
        detail = self._serialize_collaboration_request(
            req, source_need, pool_need, branch_names, org_names, include_details=True
        )
        assert isinstance(detail, CollaborationRequestDetailResponse)
        return detail

    def publish_collaboration_request(
        self,
        principal: AuthenticatedPrincipal,
        request_id: UUID,
    ) -> CollaborationRequestDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        req = self._repo.get_collaboration_request_by_id(request_id)
        if req is None:
            raise NeedsOfficerNotFoundError("Collaboration request was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=req.organization_id,
            entity_branch_id=req.branch_id,
            entity_label="collaboration request",
        )
        if (
            req.pool_need_id is not None
            or req.status != CollaborationRequestStatus.DRAFT.value
        ):
            raise NeedsOfficerConflictError(
                f"Collaboration request in status '{req.status}' cannot be published again."
            )

        source_need = self._repo.get_internal_need_by_id(req.source_need_id)
        if source_need is None:
            raise NeedsOfficerNotFoundError("Related source Need was not found.")

        pool_need = self._publish_request_to_pool_internal(req, source_need, ctx)
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COLLABORATION_REQUEST,
            entity_id=req.id,
            action="collab_request.published",
            branch_id=req.branch_id,
            from_status=CollaborationRequestStatus.DRAFT.value,
            to_status=CollaborationRequestStatus.PUBLISHED.value,
            details={"pool_need_id": str(pool_need.id)},
        )
        return self.get_collaboration_request_detail(principal, req.id)

    def review_collaboration_request_response(
        self,
        principal: AuthenticatedPrincipal,
        request_id: UUID,
        collaboration_id: UUID,
        payload: CollaborationReviewRequest,
    ) -> CollaborationRequestDetailResponse:
        """Accept or decline a partner NGO's response via the existing NeedsService workflow."""
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        req = self._repo.get_collaboration_request_by_id(request_id)
        if req is None:
            raise NeedsOfficerNotFoundError("Collaboration request was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=req.organization_id,
            entity_branch_id=req.branch_id,
            entity_label="collaboration request",
        )
        if req.pool_need_id is None:
            raise NeedsOfficerConflictError(
                "Collaboration request must be published to the Need Pool before reviewing responses."
            )

        needs_service = NeedsService(self._session)
        reviewed = needs_service.review_collaboration_request(
            principal, req.pool_need_id, collaboration_id, payload
        )

        prev_status = req.status
        if payload.decision == "approve":
            req.status = CollaborationRequestStatus.ACCEPTED.value
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COLLABORATION_REQUEST,
            entity_id=req.id,
            action="collab_request.response_reviewed",
            branch_id=req.branch_id,
            from_status=prev_status,
            to_status=req.status,
            reason=payload.decision_reason,
            details={
                "collaboration_id": str(collaboration_id),
                "partner_org_id": str(reviewed.organization_id),
                "decision": payload.decision,
            },
        )
        return self.get_collaboration_request_detail(principal, req.id)

    def complete_collaboration_request(
        self,
        principal: AuthenticatedPrincipal,
        request_id: UUID,
        payload: CollaborationRequestCompleteInput,
    ) -> CollaborationRequestDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        req = self._repo.get_collaboration_request_by_id(request_id)
        if req is None:
            raise NeedsOfficerNotFoundError("Collaboration request was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=req.organization_id,
            entity_branch_id=req.branch_id,
            entity_label="collaboration request",
        )
        if req.status == CollaborationRequestStatus.COMPLETED.value:
            raise NeedsOfficerConflictError(
                "Collaboration request is already completed."
            )

        prev_status = req.status
        req.status = CollaborationRequestStatus.COMPLETED.value
        req.completed_at = _utcnow()
        if req.pool_need_id is not None:
            pool_need = self._repo.get_internal_need_by_id(req.pool_need_id)
            if pool_need is not None and pool_need.status in (
                NeedStatus.OPEN.value,
                NeedStatus.PARTIALLY_COMMITTED.value,
                NeedStatus.IN_PROGRESS.value,
            ):
                pool_need.status = NeedStatus.FULFILLED.value
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COLLABORATION_REQUEST,
            entity_id=req.id,
            action="collab_request.completed",
            branch_id=req.branch_id,
            from_status=prev_status,
            to_status=req.status,
            reason=payload.completion_notes,
        )
        return self.get_collaboration_request_detail(principal, req.id)

    def raise_collaboration_issue(
        self,
        principal: AuthenticatedPrincipal,
        request_id: UUID,
        payload: CollaborationRequestIssueInput,
    ) -> CollaborationRequestDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        req = self._repo.get_collaboration_request_by_id(request_id)
        if req is None:
            raise NeedsOfficerNotFoundError("Collaboration request was not found.")
        enforce_entity_scope(
            ctx,
            entity_org_id=req.organization_id,
            entity_branch_id=req.branch_id,
            entity_label="collaboration request",
        )

        prev_status = req.status
        req.status = CollaborationRequestStatus.ISSUE_RAISED.value
        req.issue_notes = payload.reason.strip()
        req.issue_raised_at = _utcnow()
        self._session.flush()

        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COLLABORATION_REQUEST,
            entity_id=req.id,
            action="collab_request.issue_raised",
            branch_id=req.branch_id,
            from_status=prev_status,
            to_status=req.status,
            reason=req.issue_notes,
        )
        return self.get_collaboration_request_detail(principal, req.id)

    # ------------------------------------------------------------------
    # Screen H — Need Requests (Independent Field Reporter Intake Queue)
    # ------------------------------------------------------------------

    @staticmethod
    def _is_ngo_eligible_for_need_request(
        ctx: NeedsOfficerActorContext, need: CommunityNeed
    ) -> bool:
        if ctx.organization_id is None:
            return False
        if need.claimed_by_organization_id == ctx.organization_id:
            return True
        if need.distribution_mode == NeedDistributionMode.ALL_ELIGIBLE_NGOS.value:
            return True
        return bool(
            need.distribution_mode == NeedDistributionMode.SPECIFIC_NGO.value
            and need.target_organization_id == ctx.organization_id
        )

    def _serialize_need_request(
        self,
        need: CommunityNeed,
        ctx: NeedsOfficerActorContext,
        org_names: dict[UUID, str],
        *,
        include_details: bool = False,
    ) -> OfficerNeedRequestListItem | OfficerNeedRequestDetailResponse:
        verification_status = NeedVerificationStatus(need.verification_status)
        occupancy_status = NeedOccupancyStatus(need.occupancy_status)
        claimed_by_my_org = (
            ctx.organization_id is not None
            and need.claimed_by_organization_id == ctx.organization_id
        )
        is_occupied_by_other_ngo = (
            need.claimed_by_organization_id is not None and not claimed_by_my_org
        )

        if verification_status == NeedVerificationStatus.REJECTED:
            occupancy_label = "Marked Invalid"
        elif claimed_by_my_org:
            occupancy_label = "Accepted by Your NGO"
        elif is_occupied_by_other_ngo:
            occupancy_label = "Accepted by Another NGO"
        elif verification_status == NeedVerificationStatus.INQUIRY_REQUESTED:
            occupancy_label = "Inquiry Requested"
        elif occupancy_status == NeedOccupancyStatus.RELEASED_TO_POOL:
            occupancy_label = "Released to Pool"
        else:
            occupancy_label = "Pending Review"

        is_open_state = need.status in (
            NeedStatus.OPEN.value,
            NeedStatus.PARTIALLY_COMMITTED.value,
        )
        is_unclaimed_and_actionable = (
            need.claimed_by_organization_id is None
            and verification_status != NeedVerificationStatus.REJECTED
            and is_open_state
        )

        additional_cats: list[NeedCategory] = []
        for cat in need.additional_categories or []:
            try:
                additional_cats.append(NeedCategory(cat))
            except ValueError:
                continue

        evidence_summaries: list[NeedEvidenceAttachmentSummary] = []
        for item in need.evidence_attachments or []:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            uploaded_raw = item.get("uploaded_at")
            try:
                uploaded_dt = (
                    datetime.fromisoformat(uploaded_raw)
                    if isinstance(uploaded_raw, str)
                    else _utcnow()
                )
            except ValueError:
                uploaded_dt = _utcnow()
            evidence_summaries.append(
                NeedEvidenceAttachmentSummary(
                    id=str(item["id"]),
                    file_name=str(item.get("file_name", "attachment")),
                    mime_type=str(item.get("mime_type", "application/octet-stream")),
                    file_size_bytes=int(item.get("file_size_bytes", 0)),
                    attachment_kind=str(
                        item.get("attachment_kind", "supporting_document")
                    ),
                    caption=item.get("caption"),
                    uploaded_at=_ensure_utc(uploaded_dt) or _utcnow(),
                )
            )

        review_flags: list[NeedReviewFlagItem] = []
        for rf in need.review_flags or []:
            if isinstance(rf, dict) and rf.get("code") and rf.get("label"):
                sev = rf.get("severity", "warning")
                review_flags.append(
                    NeedReviewFlagItem(
                        code=str(rf["code"]),
                        severity="info" if sev == "info" else "warning",
                        label=str(rf["label"]),
                        detail=str(rf.get("detail", "")),
                    )
                )

        source_type = NeedSourceType(need.source_type)
        source_label = (
            "Independent Social Worker"
            if source_type == NeedSourceType.INDEPENDENT_SOCIAL_WORKER
            else "Independent Field Reporter"
        )
        claimed_by_org_name = (
            org_names.get(need.claimed_by_organization_id)
            if claimed_by_my_org and need.claimed_by_organization_id
            else ("Another Verified NGO" if is_occupied_by_other_ngo else None)
        )
        expose_inquiry = bool(
            ctx.organization_id is not None
            and (
                ctx.organization_id
                in (
                    need.inquiry_requested_by_organization_id,
                    need.target_organization_id,
                    need.claimed_by_organization_id,
                )
                or need.distribution_mode
                == NeedDistributionMode.ALL_ELIGIBLE_NGOS.value
            )
        )

        common_kwargs: dict[str, Any] = {
            "id": need.id,
            "title": need.title,
            "short_description": _short_desc(need.description),
            "description": need.description,
            "category": NeedCategory(need.category),
            "additional_categories": additional_cats,
            "urgency": NeedUrgency(need.urgency),
            "locality": need.locality,
            "pin_code": need.pin_code,
            "ward_or_gp": need.ward_or_gp,
            "landmark": need.landmark,
            "city": need.city,
            "district": need.district,
            "state_province": need.state_province,
            "country_code": need.country_code,
            "affected_people_count": need.affected_people_count,
            "affected_families_count": need.affected_families_count,
            "required_resources": [
                ResourceRequirementSchema(**r) for r in (need.required_resources or [])
            ],
            "source_type": source_type,
            "source_label": source_label,
            "reporter_reference": f"REP-{str(need.submitted_by_user_id)[:6].upper()}",
            "distribution_mode": NeedDistributionMode(need.distribution_mode),
            "target_organization_id": (
                need.target_organization_id
                if need.target_organization_id == ctx.organization_id
                else None
            ),
            "target_organization_name": (
                org_names.get(need.target_organization_id)
                if need.target_organization_id == ctx.organization_id
                and need.target_organization_id
                else None
            ),
            "verification_status": verification_status,
            "occupancy_status": occupancy_status,
            "occupancy_label": occupancy_label,
            "claimed_by_my_organization": claimed_by_my_org,
            "is_occupied_by_other_ngo": is_occupied_by_other_ngo,
            "claimed_by_organization_name": claimed_by_org_name,
            "claimed_at": _ensure_utc(need.claimed_at),
            "accepted_field_submission_id": (
                need.accepted_field_submission_id if claimed_by_my_org else None
            ),
            "inquiry_message": need.inquiry_message if expose_inquiry else None,
            "inquiry_requested_at": (
                _ensure_utc(need.inquiry_requested_at) if expose_inquiry else None
            ),
            "inquiry_requested_by_organization_name": (
                org_names.get(need.inquiry_requested_by_organization_id)
                if expose_inquiry and need.inquiry_requested_by_organization_id
                else None
            ),
            "inquiry_response": need.inquiry_response if expose_inquiry else None,
            "inquiry_responded_at": (
                _ensure_utc(need.inquiry_responded_at) if expose_inquiry else None
            ),
            "invalid_category": (
                need.invalid_category
                if verification_status == NeedVerificationStatus.REJECTED
                else None
            ),
            "rejection_reason": (
                need.rejection_or_return_reason
                if verification_status == NeedVerificationStatus.REJECTED
                else None
            ),
            "evidence_count": len(evidence_summaries),
            "has_gps": need.geo_latitude is not None and need.geo_longitude is not None,
            "geo_latitude": need.geo_latitude,
            "geo_longitude": need.geo_longitude,
            "geo_accuracy_meters": need.geo_accuracy_meters,
            "geo_captured_at": _ensure_utc(need.geo_captured_at),
            "observed_at": _ensure_utc(need.observed_at),
            "ai_assisted": bool(need.ai_provenance),
            "review_flags": review_flags,
            "can_accept": bool(
                ctx.can_review_submissions and is_unclaimed_and_actionable
            ),
            "can_inquire": bool(
                ctx.can_review_submissions and is_unclaimed_and_actionable
            ),
            "can_mark_invalid": bool(
                ctx.can_review_submissions and is_unclaimed_and_actionable
            ),
            "created_at": _ensure_utc(need.created_at) or _utcnow(),
            "updated_at": _ensure_utc(need.updated_at) or _utcnow(),
        }

        if not include_details:
            return OfficerNeedRequestListItem(**common_kwargs)

        raw_logs = self._repo.list_need_lifecycle_audit_logs(need.id)
        audit_org_ids = {
            entry.organization_id for entry in raw_logs if entry.organization_id
        }
        all_org_names = {
            **org_names,
            **(self._load_org_names(audit_org_ids) if audit_org_ids else {}),
        }
        audit_history = [
            NeedAuditLogEntryResponse(
                id=entry.id,
                need_id=entry.need_id,
                organization_id=entry.organization_id,
                organization_name=(
                    all_org_names.get(entry.organization_id)
                    if entry.organization_id
                    else None
                ),
                actor_user_id=entry.actor_user_id,
                actor_role=entry.actor_role,
                action=entry.action,
                from_state=entry.from_state,
                to_state=entry.to_state,
                reason=entry.reason,
                details=entry.details or {},
                created_at=_ensure_utc(entry.created_at) or _utcnow(),
            )
            for entry in raw_logs
        ]

        return OfficerNeedRequestDetailResponse(
            **common_kwargs,
            evidence_attachments=evidence_summaries,
            ai_provenance=need.ai_provenance,
            audit_history=audit_history,
        )

    def _collect_need_request_org_names(
        self, needs: list[CommunityNeed]
    ) -> dict[UUID, str]:
        org_ids: set[UUID] = set()
        for n in needs:
            for oid in (
                n.target_organization_id,
                n.claimed_by_organization_id,
                n.inquiry_requested_by_organization_id,
            ):
                if oid:
                    org_ids.add(oid)
        return self._load_org_names(org_ids)

    def list_need_requests(
        self,
        principal: AuthenticatedPrincipal,
        *,
        status_filter: str = "all",
        urgency: NeedUrgency | None = None,
        category: NeedCategory | None = None,
        distribution_mode: NeedDistributionMode | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> OfficerNeedRequestListResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        assert ctx.organization_id is not None

        items, total, counts = self._repo.list_need_requests(
            organization_id=ctx.organization_id,
            status_filter=status_filter,
            urgency=urgency.value if urgency else None,
            category=category.value if category else None,
            distribution_mode=distribution_mode.value if distribution_mode else None,
            search=search,
            skip=skip,
            limit=limit,
        )
        org_names = self._collect_need_request_org_names(list(items))
        serialized = [
            self._serialize_need_request(n, ctx, org_names, include_details=False)
            for n in items
        ]
        return OfficerNeedRequestListResponse(
            items=serialized,
            total=total,
            skip=skip,
            limit=limit,
            pending_review_count=counts["pending_review_count"],
            inquiry_requested_count=counts["inquiry_requested_count"],
            accepted_count=counts["accepted_count"],
            invalid_count=counts["invalid_count"],
        )

    def get_need_request_detail(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
    ) -> OfficerNeedRequestDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_officer_workspace_access(ctx)
        need = self._repo.get_reporter_need_by_id(need_id)
        if need is None:
            raise NeedsOfficerNotFoundError("Need request was not found.")
        if not self._is_ngo_eligible_for_need_request(ctx, need):
            raise NeedsOfficerAuthorizationError(
                "Your organization is not authorized to review this need request."
            )
        org_names = self._collect_need_request_org_names([need])
        res = self._serialize_need_request(need, ctx, org_names, include_details=True)
        assert isinstance(res, OfficerNeedRequestDetailResponse)
        return res

    def accept_need_request(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedRequestAcceptInput,
    ) -> NeedRequestAcceptResponse:
        """Atomically claim exclusive NGO responsibility for an independent reporter request
        and transition it into the existing Field Submission pipeline (NOT straight to My Active Needs).
        """
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        if not ctx.can_review_submissions or ctx.organization_id is None:
            raise NeedsOfficerAuthorizationError(
                "Needs Officer submission review permission is required to accept requests."
            )

        branch_id = resolve_branch_for_write(ctx, payload.branch_id)
        need = self._repo.get_reporter_need_by_id(need_id)
        if need is None:
            raise NeedsOfficerNotFoundError("Need request was not found.")
        if not self._is_ngo_eligible_for_need_request(ctx, need):
            raise NeedsOfficerAuthorizationError(
                "Your organization is not authorized to accept this need request."
            )

        if need.verification_status == NeedVerificationStatus.REJECTED.value:
            raise NeedsOfficerConflictError(
                "This request has been marked invalid and cannot be accepted."
            )
        if need.status in (
            NeedStatus.FULFILLED.value,
            NeedStatus.CLOSED.value,
            NeedStatus.CANCELLED.value,
        ):
            raise NeedsOfficerConflictError(
                f"Need request in status '{need.status}' is no longer eligible for acceptance."
            )
        if need.claimed_by_organization_id is not None:
            if need.claimed_by_organization_id == ctx.organization_id:
                raise NeedsOfficerConflictError(
                    "Your organization has already accepted this request into Field Submissions."
                )
            raise NeedsOfficerConflictError(
                "This request has already been accepted by another NGO."
            )

        now = _utcnow()
        prev_verification = need.verification_status
        prev_occupancy = need.occupancy_status

        won = self._repo.atomic_claim_reporter_request(
            need_id=need.id,
            organization_id=ctx.organization_id,
            user_id=principal.user_id,
            claimed_at=now,
        )
        if not won:
            self._session.expire(need)
            reloaded = self._repo.get_reporter_need_by_id(need_id)
            if reloaded is not None and reloaded.claimed_by_organization_id is not None:
                if reloaded.claimed_by_organization_id == ctx.organization_id:
                    raise NeedsOfficerConflictError(
                        "Your organization has already accepted this request into Field Submissions."
                    )
                raise NeedsOfficerConflictError(
                    "This request has already been accepted by another NGO."
                )
            raise NeedsOfficerConflictError(
                "This request is no longer eligible for acceptance."
            )

        existing_sub = self._repo.get_submission_by_source_need_id(need.id)
        if existing_sub is not None:
            raise NeedsOfficerConflictError(
                "A Field Submission has already been created for this need request."
            )

        source_label = (
            "Independent Social Worker"
            if need.source_type == NeedSourceType.INDEPENDENT_SOCIAL_WORKER.value
            else "Independent Field Reporter"
        )
        snapshot = {
            "source_community_need_id": str(need.id),
            "source_type": need.source_type,
            "source_label": source_label,
            "reporter_reference": f"REP-{str(need.submitted_by_user_id)[:6].upper()}",
            "distribution_mode": need.distribution_mode,
            "title": need.title,
            "description": need.description,
            "locality": need.locality,
            "pin_code": normalize_pin_code(need.pin_code),
            "ward_or_gp": need.ward_or_gp,
            "landmark": need.landmark,
            "city": need.city,
            "district": need.district,
            "state_province": need.state_province,
            "country_code": need.country_code,
            "urgency": need.urgency,
            "category": need.category,
            "additional_categories": list(need.additional_categories or []),
            "affected_people_count": need.affected_people_count,
            "affected_families_count": need.affected_families_count,
            "geo_latitude": need.geo_latitude,
            "geo_longitude": need.geo_longitude,
            "geo_accuracy_meters": need.geo_accuracy_meters,
            "geo_captured_at": (
                (_ensure_utc(need.geo_captured_at) or now).isoformat()
                if need.geo_captured_at
                else None
            ),
            "observed_at": (
                (_ensure_utc(need.observed_at) or now).isoformat()
                if need.observed_at
                else None
            ),
            "submitted_at": (_ensure_utc(need.created_at) or now).isoformat(),
            "inquiry_message": need.inquiry_message,
            "inquiry_response": need.inquiry_response,
        }
        provenance = {
            "origin": "independent_reporter_request",
            "source_community_need_id": str(need.id),
            "source_type": need.source_type,
            "source_label": source_label,
            "reporter_user_id": str(need.submitted_by_user_id),
            "reporter_reference": f"REP-{str(need.submitted_by_user_id)[:6].upper()}",
            "distribution_mode": need.distribution_mode,
            "target_organization_id": (
                str(need.target_organization_id)
                if need.target_organization_id
                else None
            ),
            "submitted_at": (_ensure_utc(need.created_at) or now).isoformat(),
            "accepted_by_user_id": str(principal.user_id),
            "accepted_by_organization_id": str(ctx.organization_id),
            "accepted_by_branch_id": str(branch_id) if branch_id else None,
            "accepted_at": now.isoformat(),
            "accepted_notes": payload.notes.strip() if payload.notes else None,
            "ai_provenance": _sanitize_ai_provenance(need.ai_provenance),
        }

        sub = FieldSubmission(
            organization_id=ctx.organization_id,
            branch_id=branch_id,
            submitted_by_user_id=need.submitted_by_user_id,
            submitter_role=need.source_type,
            title=need.title,
            description=need.description,
            locality=need.locality,
            pin_code=normalize_pin_code(need.pin_code),
            ward_or_gp=need.ward_or_gp,
            landmark=need.landmark,
            city=need.city,
            district=need.district,
            state_province=need.state_province,
            country_code=need.country_code,
            affected_people_count=need.affected_people_count,
            affected_families_count=need.affected_families_count,
            urgency=need.urgency,
            category=need.category,
            additional_categories=list(need.additional_categories or []) or None,
            geo_latitude=need.geo_latitude,
            geo_longitude=need.geo_longitude,
            geo_accuracy_meters=need.geo_accuracy_meters,
            geo_captured_at=_ensure_utc(need.geo_captured_at),
            observed_at=_ensure_utc(need.observed_at),
            verification_state=SubmissionVerificationState.IN_PROGRESS.value,
            duplicate_review_state=DuplicateReviewState.PENDING_REVIEW.value,
            clinical_review_status=ClinicalReviewStatus.NOT_REQUIRED.value,
            source_of_information=source_label,
            additional_notes=(
                payload.notes.strip()
                if payload.notes and payload.notes.strip()
                else None
            ),
            review_notes=need.verification_notes,
            clarification_request_notes=need.inquiry_message,
            clarification_response_notes=need.inquiry_response,
            clarification_responded_at=_ensure_utc(need.inquiry_responded_at),
            intake_provenance=provenance,
            original_submission_snapshot=snapshot,
            source_community_need_id=need.id,
            matching_status=MatchingStatus.PENDING.value,
            status=FieldSubmissionStatus.UNDER_REVIEW.value,
            reviewed_by_user_id=principal.user_id,
            reviewed_at=now,
            submitted_at=_ensure_utc(need.created_at) or now,
        )
        try:
            self._repo.add_submission(sub)
        except IntegrityError as exc:
            raise NeedsOfficerConflictError(
                "This request has already been accepted by another NGO."
            ) from exc

        # Attach private evidence references into FieldSubmissionAttachment without duplicating blobs
        valid_kinds = {k.value for k in AttachmentKind}
        for raw_att in need.evidence_attachments or []:
            if not isinstance(raw_att, dict) or not raw_att.get("storage_key"):
                continue
            fsize = int(raw_att.get("file_size_bytes") or 0)
            if fsize <= 0:
                continue
            att_kind = str(
                raw_att.get("attachment_kind")
                or AttachmentKind.SUPPORTING_DOCUMENT.value
            )
            if att_kind not in valid_kinds:
                att_kind = AttachmentKind.SUPPORTING_DOCUMENT.value
            self._session.add(
                FieldSubmissionAttachment(
                    submission_id=sub.id,
                    organization_id=ctx.organization_id,
                    uploaded_by_user_id=need.submitted_by_user_id,
                    attachment_kind=att_kind,
                    file_name=str(raw_att.get("file_name") or "evidence"),
                    mime_type=str(
                        raw_att.get("mime_type") or "application/octet-stream"
                    ),
                    file_size_bytes=fsize,
                    storage_path=str(raw_att["storage_key"]),
                    checksum_sha256=str(raw_att.get("checksum_sha256") or "source")[
                        :64
                    ],
                    caption=raw_att.get("caption"),
                    geo_latitude=need.geo_latitude
                    if att_kind == AttachmentKind.GEO_TAGGED_PHOTOGRAPH.value
                    else None,
                    geo_longitude=need.geo_longitude
                    if att_kind == AttachmentKind.GEO_TAGGED_PHOTOGRAPH.value
                    else None,
                    geo_captured_at=_ensure_utc(need.geo_captured_at)
                    if att_kind == AttachmentKind.GEO_TAGGED_PHOTOGRAPH.value
                    else None,
                    is_private=True,
                )
            )
        self._session.flush()

        # Link canonical Field Submission back on source CommunityNeed
        need.accepted_field_submission_id = sub.id
        if payload.notes and payload.notes.strip():
            need.verification_notes = payload.notes.strip()
        self._session.flush()

        matching_job = enqueue_matching_job(
            self._session, sub, trigger_reason="created"
        )
        self.pending_matching_job_ids.append(matching_job.id)

        self._session.add(
            NeedLifecycleAuditLog(
                need_id=need.id,
                organization_id=ctx.organization_id,
                actor_user_id=principal.user_id,
                actor_role=ctx.primary_actor_role,
                action="need.accepted_into_field_workflow",
                from_state=f"{prev_verification}/{prev_occupancy}",
                to_state="verified/claimed",
                reason=payload.notes.strip() if payload.notes else None,
                details={
                    "field_submission_id": str(sub.id),
                    "branch_id": str(branch_id) if branch_id else None,
                },
            )
        )
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.FIELD_SUBMISSION,
            entity_id=sub.id,
            action="submission.created_from_need_request",
            branch_id=branch_id,
            to_status=sub.status,
            reason=payload.notes.strip() if payload.notes else None,
            details={"source_community_need_id": str(need.id)},
        )
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=need.id,
            action="need_request.accepted",
            branch_id=branch_id,
            from_status=prev_verification,
            to_status=NeedVerificationStatus.VERIFIED.value,
            reason=payload.notes.strip() if payload.notes else None,
            details={"field_submission_id": str(sub.id)},
        )

        self._session.expire(need)
        req_detail = self.get_need_request_detail(principal, need.id)
        sub_detail = self._build_submission_detail(sub, ctx)
        return NeedRequestAcceptResponse(
            request=req_detail,
            field_submission_id=sub.id,
            field_submission=sub_detail,
        )

    def request_inquiry_on_need_request(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedRequestInquiryInput,
    ) -> OfficerNeedRequestDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        if not ctx.can_review_submissions or ctx.organization_id is None:
            raise NeedsOfficerAuthorizationError(
                "Needs Officer submission review permission is required to request inquiry."
            )

        need = self._repo.get_reporter_need_by_id(need_id)
        if need is None:
            raise NeedsOfficerNotFoundError("Need request was not found.")
        if not self._is_ngo_eligible_for_need_request(ctx, need):
            raise NeedsOfficerAuthorizationError(
                "Your organization is not authorized to review this need request."
            )

        if need.claimed_by_organization_id is not None:
            raise NeedsOfficerConflictError(
                "Inquiry cannot be requested after a need request has already been accepted."
            )
        if need.verification_status == NeedVerificationStatus.REJECTED.value:
            raise NeedsOfficerConflictError(
                "Inquiry cannot be requested on an invalid/rejected request."
            )
        if need.status in (
            NeedStatus.FULFILLED.value,
            NeedStatus.CLOSED.value,
            NeedStatus.CANCELLED.value,
        ):
            raise NeedsOfficerConflictError(
                f"Inquiry cannot be requested when request status is '{need.status}'."
            )

        now = _utcnow()
        prev_status = need.verification_status
        msg = payload.message.strip()
        need.verification_status = NeedVerificationStatus.INQUIRY_REQUESTED.value
        need.inquiry_message = msg
        need.inquiry_requested_at = now
        need.inquiry_requested_by_user_id = principal.user_id
        need.inquiry_requested_by_organization_id = ctx.organization_id
        self._session.flush()

        self._session.add(
            NeedLifecycleAuditLog(
                need_id=need.id,
                organization_id=ctx.organization_id,
                actor_user_id=principal.user_id,
                actor_role=ctx.primary_actor_role,
                action="need.inquiry_requested",
                from_state=prev_status,
                to_state=need.verification_status,
                reason=msg,
            )
        )
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=need.id,
            action="need_request.inquiry_requested",
            from_status=prev_status,
            to_status=need.verification_status,
            reason=msg,
        )
        return self.get_need_request_detail(principal, need.id)

    def mark_need_request_invalid(
        self,
        principal: AuthenticatedPrincipal,
        need_id: UUID,
        payload: NeedRequestInvalidInput,
    ) -> OfficerNeedRequestDetailResponse:
        ctx = self._authz.resolve(principal)
        enforce_unrestricted(ctx)
        enforce_officer_workspace_access(ctx)
        if not ctx.can_review_submissions or ctx.organization_id is None:
            raise NeedsOfficerAuthorizationError(
                "Needs Officer submission review permission is required to mark a request invalid."
            )

        need = self._repo.get_reporter_need_by_id(need_id)
        if need is None:
            raise NeedsOfficerNotFoundError("Need request was not found.")
        if not self._is_ngo_eligible_for_need_request(ctx, need):
            raise NeedsOfficerAuthorizationError(
                "Your organization is not authorized to review this need request."
            )

        if need.claimed_by_organization_id is not None:
            raise NeedsOfficerConflictError(
                "An accepted request cannot be invalidated from intake; manage it in Field Submissions."
            )
        if need.verification_status == NeedVerificationStatus.REJECTED.value:
            raise NeedsOfficerConflictError(
                "This request has already been marked invalid."
            )
        if need.status in (
            NeedStatus.FULFILLED.value,
            NeedStatus.CLOSED.value,
            NeedStatus.CANCELLED.value,
        ):
            raise NeedsOfficerConflictError(
                f"Cannot mark invalid when status is '{need.status}'."
            )

        now = _utcnow()
        prev_status = need.verification_status
        reason = payload.reason.strip()
        need.verification_status = NeedVerificationStatus.REJECTED.value
        need.workflow_status = NeedWorkflowStatus.REJECTED.value
        need.visibility_scope = NeedVisibilityScope.NGO_INTERNAL.value
        need.status = NeedStatus.CANCELLED.value
        need.invalid_category = payload.invalid_category.value
        need.rejection_or_return_reason = reason
        need.verified_by_organization_id = ctx.organization_id
        need.verified_by_user_id = principal.user_id
        need.verified_at = now
        self._session.flush()

        self._session.add(
            NeedLifecycleAuditLog(
                need_id=need.id,
                organization_id=ctx.organization_id,
                actor_user_id=principal.user_id,
                actor_role=ctx.primary_actor_role,
                action="need.marked_invalid",
                from_state=prev_status,
                to_state=need.verification_status,
                reason=reason,
                details={"invalid_category": payload.invalid_category.value},
            )
        )
        self._record_audit(
            ctx=ctx,
            entity_type=AuditEntityType.COMMUNITY_NEED,
            entity_id=need.id,
            action="need_request.marked_invalid",
            from_status=prev_status,
            to_status=need.verification_status,
            reason=reason,
            details={"invalid_category": payload.invalid_category.value},
        )
        return self.get_need_request_detail(principal, need.id)
