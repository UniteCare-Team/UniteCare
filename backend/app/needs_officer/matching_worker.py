"""Continuous PostgreSQL-backed background similarity matching & clustering worker.

Architecture ($0/month Render Free Tier + Neon PostgreSQL compatible):
- Every FieldSubmission creation or matching-field correction atomically enqueues
  an idempotent `SimilarityMatchingJob` row in PostgreSQL.
- FastAPI `BackgroundTasks` executes the job automatically right after commit without
  requiring a paid queue service (Kafka/Celery/Redis) or an officer clicking a scan button.
- A reconciliation routine (`reconcile_stale_matching_jobs` + CLI entrypoint
  `python -m app.needs_officer.matching_worker`) detects and reprocesses any missed,
  failed, or stale jobs (e.g. if the free-tier web dyno spun down mid-job).
- Strictly idempotent and retry-safe: retries never create duplicate matches,
  duplicate clusters, or duplicate Need Drafts, and never modify finalized groups.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.ai.enums import ClusterEligibilityState, MatchEligibilityState
from app.core.config import Settings, get_settings
from app.needs_officer.clustering_verification import (
    compute_cluster_context_fingerprint,
    invalidate_cluster_verification,
    verify_candidate_cluster,
)
from app.needs_officer.enums import (
    AssessmentGroupStatus,
    FieldSubmissionStatus,
    GroupOrigin,
    GroupSubmissionRelation,
    MatchingJobStatus,
    MatchingStatus,
    SimilarityConfidenceBand,
    SimilarityDecisionState,
)
from app.needs_officer.matching import (
    build_normalized_matching_data,
    evaluate_submission_pair,
)
from app.needs_officer.matching_verification import (
    compute_match_context_fingerprint,
    verify_candidate_match,
)
from app.needs_officer.models import (
    AssessmentGroup,
    AssessmentGroupSubmission,
    FieldSubmission,
    SimilarityMatchingJob,
    SubmissionSimilarityMatch,
)

logger = logging.getLogger(__name__)

# Deterministic 64-bit PostgreSQL advisory lock key for similarity reconciliation
MATCHING_RECONCILIATION_LOCK_ID = 849204821

_FINALIZED_GROUP_STATUSES = {
    AssessmentGroupStatus.FINALIZED.value,
    AssessmentGroupStatus.DRAFT_CREATED.value,
    AssessmentGroupStatus.CLOSED.value,
}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _canonical_pair(a: UUID, b: UUID) -> tuple[UUID, UUID]:
    return (a, b) if str(a) < str(b) else (b, a)


def enqueue_matching_job(
    session: Session,
    submission: FieldSubmission,
    *,
    trigger_reason: str = "created",
    idempotency_suffix: str | None = None,
) -> SimilarityMatchingJob:
    """Idempotently enqueue a background similarity matching job in PostgreSQL."""
    suffix = idempotency_suffix or trigger_reason
    if trigger_reason == "created":
        key = f"sub:{submission.id}:created"
    else:
        ts_bucket = int(_utcnow().timestamp())
        key = f"sub:{submission.id}:{suffix}:{ts_bucket}"

    existing = session.scalar(
        select(SimilarityMatchingJob).where(
            SimilarityMatchingJob.idempotency_key == key
        )
    )
    if existing is not None:
        return existing

    # Avoid stacking duplicate queued jobs for the same submission
    pending_existing = session.scalar(
        select(SimilarityMatchingJob)
        .where(
            SimilarityMatchingJob.submission_id == submission.id,
            SimilarityMatchingJob.status == MatchingJobStatus.QUEUED.value,
        )
        .order_by(SimilarityMatchingJob.created_at.desc())
    )
    if pending_existing is not None:
        return pending_existing

    submission.matching_status = MatchingStatus.PENDING.value
    job = SimilarityMatchingJob(
        organization_id=submission.organization_id,
        submission_id=submission.id,
        trigger_reason=trigger_reason,
        idempotency_key=key,
        status=MatchingJobStatus.QUEUED.value,
        attempts=0,
        max_attempts=3,
        scheduled_at=_utcnow(),
    )
    session.add(job)
    session.flush()
    return job


def _is_postgresql(session: Session) -> bool:
    bind = session.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def _try_acquire_reconciliation_lock(session: Session) -> bool:
    if not _is_postgresql(session):
        return True
    try:
        res = session.execute(
            text("SELECT pg_try_advisory_lock(:lock_id)"),
            {"lock_id": MATCHING_RECONCILIATION_LOCK_ID},
        ).scalar()
        return bool(res)
    except SQLAlchemyError as exc:
        logger.error("Failed to acquire matching reconciliation advisory lock: %s", exc)
        return False


def _release_reconciliation_lock(session: Session) -> None:
    if not _is_postgresql(session):
        return
    try:
        if not session.is_active:
            session.rollback()
        session.execute(
            text("SELECT pg_advisory_unlock(:lock_id)"),
            {"lock_id": MATCHING_RECONCILIATION_LOCK_ID},
        )
    except SQLAlchemyError as exc:
        logger.warning(
            "Failed to release matching reconciliation advisory lock: %s", exc
        )


def _load_candidates(
    session: Session,
    submission: FieldSubmission,
    *,
    cfg: Settings,
) -> list[tuple[FieldSubmission, float | None, float | None]]:
    """Load bounded candidate submissions in the same NGO within the configurable time window.

    On PostgreSQL with `pg_trgm`, computes indexed trigram similarities for landmark
    and locality alongside deterministic filters, falling back cleanly on SQLite.
    """
    cutoff = _utcnow() - timedelta(days=cfg.similarity_time_window_days)
    base_filters = [
        FieldSubmission.organization_id == submission.organization_id,
        FieldSubmission.id != submission.id,
        FieldSubmission.status != FieldSubmissionStatus.REJECTED.value,
        FieldSubmission.submitted_at >= cutoff,
    ]

    # Narrow candidate search using structured location/domain signals where available
    narrow_clauses: list[Any] = []
    if submission.pin_code:
        narrow_clauses.append(FieldSubmission.pin_code == submission.pin_code)
    if submission.city:
        narrow_clauses.append(
            func.lower(FieldSubmission.city) == submission.city.strip().lower()
        )
    if submission.category and submission.category != "other":
        narrow_clauses.append(FieldSubmission.category == submission.category)
    if submission.branch_id is not None:
        narrow_clauses.append(FieldSubmission.branch_id == submission.branch_id)

    if _is_postgresql(session):
        try:
            with session.begin_nested():
                lm_expr = (
                    func.similarity(
                        func.coalesce(FieldSubmission.landmark, ""),
                        submission.landmark.strip(),
                    )
                    if submission.landmark and submission.landmark.strip()
                    else text("NULL::double precision")
                )
                loc_expr = (
                    func.similarity(
                        func.coalesce(FieldSubmission.locality, ""),
                        submission.locality.strip(),
                    )
                    if submission.locality and submission.locality.strip()
                    else text("NULL::double precision")
                )
                pg_narrow = list(narrow_clauses)
                if submission.landmark and submission.landmark.strip():
                    pg_narrow.append(
                        FieldSubmission.landmark.op("%")(submission.landmark.strip())
                    )
                if submission.locality and submission.locality.strip():
                    pg_narrow.append(
                        FieldSubmission.locality.op("%")(submission.locality.strip())
                    )
                stmt = select(FieldSubmission, lm_expr, loc_expr).where(*base_filters)
                if pg_narrow:
                    stmt = stmt.where(or_(*pg_narrow))
                stmt = stmt.order_by(FieldSubmission.submitted_at.desc()).limit(
                    cfg.similarity_max_candidates
                )
                rows = session.execute(stmt).all()
                return [
                    (
                        row[0],
                        float(row[1]) if row[1] is not None else None,
                        float(row[2]) if row[2] is not None else None,
                    )
                    for row in rows
                ]
        except SQLAlchemyError as exc:
            logger.warning(
                "PostgreSQL pg_trgm query fallback triggered; using deterministic candidate load: %s",
                exc,
            )

    stmt = select(FieldSubmission).where(*base_filters)
    if narrow_clauses:
        stmt = stmt.where(or_(*narrow_clauses))
    stmt = stmt.order_by(FieldSubmission.submitted_at.desc()).limit(
        cfg.similarity_max_candidates
    )
    return [(cand, None, None) for cand in session.scalars(stmt).all()]


def _is_group_locked(group: AssessmentGroup) -> bool:
    return bool(group.is_finalized or group.status in _FINALIZED_GROUP_STATUSES)


def _find_groups_for_submissions(
    session: Session, submission_ids: list[UUID]
) -> dict[UUID, list[AssessmentGroup]]:
    if not submission_ids:
        return {}
    links = list(
        session.scalars(
            select(AssessmentGroupSubmission)
            .where(AssessmentGroupSubmission.submission_id.in_(submission_ids))
            .options(selectinload(AssessmentGroupSubmission.group))
        ).all()
    )
    result: dict[UUID, list[AssessmentGroup]] = {}
    for lnk in links:
        if lnk.group is not None:
            result.setdefault(lnk.submission_id, []).append(lnk.group)
    return result


def _upsert_suggested_cluster(
    session: Session,
    sub_a: FieldSubmission,
    sub_b: FieldSubmission,
    *,
    score: float,
    band: SimilarityConfidenceBand,
    explanations: list[str],
    conflicts: list[str],
    groups_map: dict[UUID, list[AssessmentGroup]],
) -> AssessmentGroup | None:
    """Create or update a machine-generated suggested cluster without touching finalized groups."""
    groups_a = groups_map.get(sub_a.id, [])
    groups_b = groups_map.get(sub_b.id, [])

    # Never mutate finalized or officer-created/reviewed locked groups automatically
    for grp in groups_b:
        if _is_group_locked(grp):
            return None

    # Reuse an existing open system-suggested cluster if one already holds sub_b or sub_a
    target_group: AssessmentGroup | None = None
    for grp in [*groups_b, *groups_a]:
        if (
            not _is_group_locked(grp)
            and grp.group_origin == GroupOrigin.SYSTEM_SUGGESTED.value
            and grp.human_review_decision != "rejected"
        ):
            target_group = grp
            break

    if target_group is None:
        # Also avoid duplicating if both are already in the same officer-managed group
        shared_ids = {g.id for g in groups_a} & {g.id for g in groups_b}
        if shared_ids:
            return None

        loc_label = sub_a.locality or sub_b.locality or sub_a.city
        cat_label = (sub_a.category or "community").replace("_", " ").title()
        cluster_title = f"Suggested: {cat_label} — {loc_label}"[:200]
        target_group = AssessmentGroup(
            organization_id=sub_a.organization_id,
            branch_id=sub_a.branch_id or sub_b.branch_id,
            title=cluster_title,
            locality=loc_label,
            primary_pin_code=sub_a.pin_code or sub_b.pin_code,
            primary_landmark=sub_a.landmark or sub_b.landmark,
            notes="Machine-suggested similarity cluster awaiting Needs Officer review.",
            status=AssessmentGroupStatus.SUGGESTED.value,
            group_origin=GroupOrigin.SYSTEM_SUGGESTED.value,
            is_finalized=False,
            cluster_version=1,
            cluster_eligibility_state=ClusterEligibilityState.CANDIDATE_CLUSTER.value,
            similarity_summary={
                "max_similarity_score": score,
                "confidence_band": band.value,
                "explanations": explanations[:6],
                "conflicts": conflicts[:6],
                "updated_at": _utcnow().isoformat(),
            },
            created_by_user_id=sub_a.submitted_by_user_id,
        )
        session.add(target_group)
        session.flush()
    else:
        existing_summary = dict(target_group.similarity_summary or {})
        prev_max = float(existing_summary.get("max_similarity_score") or 0.0)
        target_group.similarity_summary = {
            "max_similarity_score": max(prev_max, score),
            "confidence_band": band.value,
            "explanations": list(
                dict.fromkeys(
                    [*(existing_summary.get("explanations") or []), *explanations]
                )
            )[:8],
            "conflicts": list(
                dict.fromkeys([*(existing_summary.get("conflicts") or []), *conflicts])
            )[:8],
            "updated_at": _utcnow().isoformat(),
        }
        target_group.cluster_version = (target_group.cluster_version or 1) + 1
        invalidate_cluster_verification(
            target_group, reason="candidate_cluster_updated"
        )

    # Ensure both submissions are linked idempotently
    for idx, member_sub in enumerate((sub_b, sub_a)):
        existing_link = session.scalar(
            select(AssessmentGroupSubmission).where(
                AssessmentGroupSubmission.group_id == target_group.id,
                AssessmentGroupSubmission.submission_id == member_sub.id,
            )
        )
        if existing_link is None:
            session.add(
                AssessmentGroupSubmission(
                    group_id=target_group.id,
                    submission_id=member_sub.id,
                    relation_type=(
                        GroupSubmissionRelation.PRIMARY.value
                        if idx == 0
                        else GroupSubmissionRelation.SUPPORTING.value
                    ),
                    notes="Linked automatically by similarity engine (awaiting officer review).",
                    added_by_user_id=member_sub.submitted_by_user_id,
                )
            )
    session.flush()

    groups_map.setdefault(sub_a.id, [])
    if all(g.id != target_group.id for g in groups_map[sub_a.id]):
        groups_map[sub_a.id].append(target_group)
    groups_map.setdefault(sub_b.id, [])
    if all(g.id != target_group.id for g in groups_map[sub_b.id]):
        groups_map[sub_b.id].append(target_group)
    return target_group


def process_submission_matching(
    session: Session,
    submission: FieldSubmission,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run all 4 matching layers for one FieldSubmission idempotently."""
    cfg = settings or get_settings()
    submission.matching_status = MatchingStatus.PROCESSING.value
    session.flush()

    norm_a = build_normalized_matching_data(
        submission,
        settings=cfg,
        compute_embedding=cfg.semantic_matching_enabled,
        db=session,
    )
    submission.normalized_matching_data = norm_a
    session.flush()

    candidates = _load_candidates(session, submission, cfg=cfg)
    all_ids = [submission.id, *[c[0].id for c in candidates]]
    groups_map = _find_groups_for_submissions(session, all_ids)

    matches_created_or_updated = 0
    clusters_touched = 0
    finalized_alerts = 0
    ai_verifications_run = 0
    ai_cluster_verifications_run = 0
    touched_cluster_ids: list[UUID] = []

    for cand, pg_lm_sim, pg_loc_sim in candidates:
        norm_b = cand.normalized_matching_data
        if not norm_b:
            norm_b = build_normalized_matching_data(
                cand,
                settings=cfg,
                compute_embedding=cfg.semantic_matching_enabled,
                db=session,
            )
            cand.normalized_matching_data = norm_b

        evaluation = evaluate_submission_pair(
            submission,
            cand,
            norm_a=norm_a,
            norm_b=norm_b,
            settings=cfg,
            pg_landmark_sim=pg_lm_sim,
            pg_locality_sim=pg_loc_sim,
        )

        if evaluation.score < cfg.similarity_possible_threshold:
            continue

        src_id, tgt_id = _canonical_pair(submission.id, cand.id)
        existing_match = session.scalar(
            select(SubmissionSimilarityMatch).where(
                SubmissionSimilarityMatch.source_submission_id == src_id,
                SubmissionSimilarityMatch.target_submission_id == tgt_id,
            )
        )

        # Check if candidate belongs to a finalized group (must create review alert, never mutate group!)
        finalized_group_id: UUID | None = None
        for grp in groups_map.get(cand.id, []):
            if _is_group_locked(grp):
                finalized_group_id = grp.id
                break

        if existing_match is None:
            match_row = SubmissionSimilarityMatch(
                organization_id=submission.organization_id,
                branch_id=submission.branch_id or cand.branch_id,
                source_submission_id=src_id,
                target_submission_id=tgt_id,
                target_group_id=finalized_group_id,
                similarity_score=evaluation.score,
                confidence_band=evaluation.confidence_band.value,
                layer_scores=evaluation.layer_scores,
                explanations=evaluation.explanations,
                conflicts=evaluation.conflicts,
                decision_state=SimilarityDecisionState.SUGGESTED.value,
                match_eligibility_state=MatchEligibilityState.CANDIDATE_RANKED.value,
            )
            session.add(match_row)
            session.flush()
        else:
            match_row = existing_match
            match_row.similarity_score = evaluation.score
            match_row.confidence_band = evaluation.confidence_band.value
            match_row.layer_scores = evaluation.layer_scores
            match_row.explanations = evaluation.explanations
            match_row.conflicts = evaluation.conflicts
            if finalized_group_id is not None and match_row.target_group_id is None:
                match_row.target_group_id = finalized_group_id
            # Invalidate prior AI verification immediately if source context changed
            current_fp = compute_match_context_fingerprint(submission, cand)
            if (
                match_row.ai_context_fingerprint
                and match_row.ai_context_fingerprint != current_fp
                and match_row.decision_state == SimilarityDecisionState.SUGGESTED.value
            ):
                match_row.match_eligibility_state = MatchEligibilityState.STALE.value
            session.flush()

        # Phase 3: Task-specific AI context verification (disabled by default via feature flags)
        if (
            cfg.ai_enabled
            and cfg.ai_matching_verification_enabled
            and match_row.decision_state == SimilarityDecisionState.SUGGESTED.value
            and ai_verifications_run
            < cfg.ai_matching_verification_max_candidates_per_job
        ):
            current_fp = compute_match_context_fingerprint(submission, cand)
            needs_verification = (
                match_row.ai_context_fingerprint != current_fp
                or match_row.match_eligibility_state
                in (
                    MatchEligibilityState.CANDIDATE_RANKED.value,
                    MatchEligibilityState.STALE.value,
                    MatchEligibilityState.VERIFICATION_PENDING.value,
                )
            )
            if needs_verification:
                verify_candidate_match(
                    session,
                    match_row,
                    submission,
                    cand,
                    evaluation=evaluation,
                    settings=cfg,
                )
                ai_verifications_run += 1

        matches_created_or_updated += 1

        if finalized_group_id is not None:
            finalized_alerts += 1
            continue

        # Officer-decided rejected/separate pairs must NOT be auto-clustered
        if match_row.decision_state in (
            SimilarityDecisionState.REJECTED.value,
            SimilarityDecisionState.RELATED_BUT_SEPARATE.value,
        ):
            continue

        grp = _upsert_suggested_cluster(
            session,
            submission,
            cand,
            score=evaluation.score,
            band=evaluation.confidence_band,
            explanations=evaluation.explanations,
            conflicts=evaluation.conflicts,
            groups_map=groups_map,
        )
        if grp is not None:
            clusters_touched += 1
            if grp.id not in touched_cluster_ids:
                touched_cluster_ids.append(grp.id)

    # Phase 4: Task-specific AI group context verification (disabled by default via feature flags)
    if cfg.ai_enabled and cfg.ai_cluster_verification_enabled and touched_cluster_ids:
        for grp_id in touched_cluster_ids:
            if (
                ai_cluster_verifications_run
                >= cfg.ai_cluster_verification_max_clusters_per_job
            ):
                break
            grp_obj = session.scalar(
                select(AssessmentGroup)
                .where(AssessmentGroup.id == grp_id)
                .options(
                    selectinload(AssessmentGroup.submission_links).selectinload(
                        AssessmentGroupSubmission.submission
                    )
                )
            )
            if grp_obj is None or _is_group_locked(grp_obj):
                continue
            if grp_obj.human_review_decision in ("confirmed", "rejected"):
                continue
            links = list(grp_obj.submission_links or [])
            current_fp = compute_cluster_context_fingerprint(grp_obj, links)
            needs_cluster_verification = (
                grp_obj.ai_context_fingerprint != current_fp
                or grp_obj.cluster_eligibility_state
                in (
                    ClusterEligibilityState.CANDIDATE_CLUSTER.value,
                    ClusterEligibilityState.STALE.value,
                    ClusterEligibilityState.VERIFICATION_PENDING.value,
                )
            )
            if needs_cluster_verification:
                verify_candidate_cluster(
                    session,
                    grp_obj,
                    links=links,
                    settings=cfg,
                )
                ai_cluster_verifications_run += 1

    submission.matching_status = MatchingStatus.COMPLETED.value
    submission.matching_updated_at = _utcnow()
    session.flush()

    return {
        "submission_id": str(submission.id),
        "candidates_checked": len(candidates),
        "matches_found": matches_created_or_updated,
        "clusters_touched": clusters_touched,
        "finalized_group_alerts": finalized_alerts,
        "ai_verifications_run": ai_verifications_run,
        "ai_cluster_verifications_run": ai_cluster_verifications_run,
    }


def process_matching_job(
    session: Session,
    job_id: UUID,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Execute a queued/failed SimilarityMatchingJob idempotently with row locking on PostgreSQL."""
    stmt = select(SimilarityMatchingJob).where(SimilarityMatchingJob.id == job_id)
    if _is_postgresql(session):
        stmt = stmt.with_for_update(skip_locked=True)
    job = session.scalar(stmt)
    if job is None:
        return {"status": "locked_or_not_found", "job_id": str(job_id)}
    if job.status == MatchingJobStatus.COMPLETED.value:
        return {"status": "already_completed", "job_id": str(job_id)}
    if job.status == MatchingJobStatus.RUNNING.value:
        return {"status": "already_running", "job_id": str(job_id)}

    job.status = MatchingJobStatus.RUNNING.value
    job.attempts = (job.attempts or 0) + 1
    job.started_at = _utcnow()
    job.last_error = None
    session.flush()

    submission = session.get(FieldSubmission, job.submission_id)
    if submission is None:
        job.status = MatchingJobStatus.FAILED.value
        job.last_error = "FieldSubmission not found."
        session.flush()
        return {"status": "failed", "job_id": str(job_id)}

    try:
        result = process_submission_matching(session, submission, settings=settings)
        job.status = MatchingJobStatus.COMPLETED.value
        job.completed_at = _utcnow()
        job.last_error = None
        session.flush()
        return {"status": "completed", "job_id": str(job_id), **result}
    except Exception as exc:
        logger.exception("Similarity matching job %s failed", job_id)
        job.status = MatchingJobStatus.FAILED.value
        job.last_error = str(exc)[:1000]
        submission.matching_status = MatchingStatus.FAILED.value
        session.flush()
        return {"status": "failed", "job_id": str(job_id), "error": str(exc)}


def run_matching_job_in_background(job_id: UUID, bind: Any = None) -> None:
    """FastAPI BackgroundTasks entrypoint using a fresh DB session on the active engine."""
    if bind is not None:
        db = Session(bind=bind)
    else:
        from app.database.session import get_session_factory

        db = get_session_factory()()
    try:
        process_matching_job(db, job_id)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Background matching job %s raised unhandled error", job_id)
    finally:
        db.close()


def reconcile_stale_matching_jobs(
    session: Session,
    *,
    organization_id: UUID | None = None,
    limit: int = 50,
    settings: Settings | None = None,
    use_advisory_lock: bool = False,
) -> dict[str, int]:
    """Detect and reprocess missed, queued, failed-retryable, or stale matching jobs."""
    cfg = settings or get_settings()
    if use_advisory_lock and not _try_acquire_reconciliation_lock(session):
        logger.info(
            "Skipping matching reconciliation: another worker holds the advisory lock."
        )
        return {
            "enqueued": 0,
            "stale_reset": 0,
            "processed": 0,
            "succeeded": 0,
            "failed": 0,
        }

    try:
        stale_cutoff = _utcnow() - timedelta(minutes=cfg.similarity_stale_job_minutes)

        # 1. Enqueue jobs for submissions stuck in pending/stale without an active job
        sub_stmt = select(FieldSubmission).where(
            FieldSubmission.matching_status.in_(
                [MatchingStatus.PENDING.value, MatchingStatus.STALE.value]
            )
        )
        if organization_id is not None:
            sub_stmt = sub_stmt.where(
                FieldSubmission.organization_id == organization_id
            )
        pending_subs = list(session.scalars(sub_stmt.limit(limit)).all())
        enqueued_count = 0
        for sub in pending_subs:
            enqueue_matching_job(session, sub, trigger_reason="reconciliation")
            enqueued_count += 1

        # 2. Reset stale running jobs back to queued
        stale_stmt = select(SimilarityMatchingJob).where(
            SimilarityMatchingJob.status == MatchingJobStatus.RUNNING.value,
            SimilarityMatchingJob.started_at < stale_cutoff,
        )
        if organization_id is not None:
            stale_stmt = stale_stmt.where(
                SimilarityMatchingJob.organization_id == organization_id
            )
        stale_jobs = list(session.scalars(stale_stmt.limit(limit)).all())
        for sj in stale_jobs:
            sj.status = MatchingJobStatus.QUEUED.value
        session.flush()

        # 3. Process queued & retryable failed jobs
        run_stmt = select(SimilarityMatchingJob).where(
            or_(
                SimilarityMatchingJob.status == MatchingJobStatus.QUEUED.value,
                (SimilarityMatchingJob.status == MatchingJobStatus.FAILED.value)
                & (SimilarityMatchingJob.attempts < SimilarityMatchingJob.max_attempts),
            )
        )
        if organization_id is not None:
            run_stmt = run_stmt.where(
                SimilarityMatchingJob.organization_id == organization_id
            )
        jobs_to_run = list(
            session.scalars(
                run_stmt.order_by(SimilarityMatchingJob.scheduled_at.asc()).limit(limit)
            ).all()
        )

        processed = 0
        succeeded = 0
        failed = 0
        for job in jobs_to_run:
            res = process_matching_job(session, job.id, settings=cfg)
            processed += 1
            if res.get("status") in (
                "completed",
                "already_completed",
                "already_running",
                "locked_or_not_found",
            ):
                succeeded += 1
            else:
                failed += 1

        return {
            "enqueued": enqueued_count,
            "stale_reset": len(stale_jobs),
            "processed": processed,
            "succeeded": succeeded,
            "failed": failed,
        }
    finally:
        if use_advisory_lock:
            _release_reconciliation_lock(session)


if __name__ == "__main__":
    import sys

    from app.database.session import get_session_factory

    logging.basicConfig(level=logging.INFO)
    db = get_session_factory()()
    try:
        summary = reconcile_stale_matching_jobs(db, use_advisory_lock=True)
        db.commit()
        logger.info("Matching reconciliation complete: %s", summary)
        if summary["failed"] > 0:
            logger.error(
                "Matching reconciliation encountered %d failed job(s).",
                summary["failed"],
            )
            sys.exit(1)
    except Exception:
        db.rollback()
        logger.exception("Fatal error during matching reconciliation")
        sys.exit(1)
    finally:
        db.close()
