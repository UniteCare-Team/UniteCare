# UniteCare Phase 3 — Existing Need Matching System Audit

**Audit Date:** 2026-12-09  
**Branch:** `feature/phase-3-ai-need-matching-verification`  
**Base Commit:** `3bd2776` (`main` after PR #60 Phase 1 and PR #61 Phase 2 merged)  
**Scope:** `backend/app/needs_officer/`, `backend/app/needs/`, `backend/app/ai/`, `backend/app/api/v1/needs_officer.py`, `packages/api-client/`, `apps/ngo-portal/`.

---

## 1. Executive Summary

UniteCare currently operates a mature, deterministic four-layer candidate matching and clustering pipeline inside `backend/app/needs_officer/`. Phase 1 established the `TaskIdentifier.NEED_MATCHING_VERIFICATION` contract and schemas (`MatchingVerificationInput`, `MatchingVerificationOutput`, `ContextVerificationStatus`), and Phase 2 delivered PostgreSQL-backed persistent quotas, cross-worker cooldowns, live free-tier provider adapters, and migrated legacy Gemini OCR/embeddings behind `UnifiedAIGateway`.

**Core Gap Addressed by Phase 3:**
- `SubmissionSimilarityMatch` records are currently produced purely by the deterministic 4-layer similarity engine and surfaced directly as `Suggested Related Reports` in the Needs Officer workspace without an AI context-verification stage, centralized match eligibility lifecycle, provenance tracking, or staleness invalidation when source submission fields change.
- Phase 3 integrates `TaskIdentifier.NEED_MATCHING_VERIFICATION` into the existing candidate workflow without rewriting the deterministic engine or auto-confirming any match.

---

## 2. Detailed Inventory of Existing Matching Components

### 2.1 Candidate Retrieval Logic (`backend/app/needs_officer/matching_worker.py`)
- `_load_candidates(session, submission, cfg)`:
  - Scopes strictly to the same `organization_id`, excludes `submission.id`, excludes `FieldSubmissionStatus.REJECTED`, and restricts to `submitted_at >= utcnow() - similarity_time_window_days` (default 30 days).
  - Applies narrowing `OR` filters on `pin_code`, lowercased `city`, non-`other` `category`, and `branch_id` (plus PostgreSQL `pg_trgm` `%` operator on `landmark` and `locality` when running on PostgreSQL, falling back gracefully on SQLite).
  - Bounds retrieval to `similarity_max_candidates` (default 100), ordered by `submitted_at DESC`.

### 2.2 Four-Layer Similarity Ranking & Conflict Detection (`backend/app/needs_officer/matching.py`)
- `build_normalized_matching_data(sub, settings, compute_embedding, db)`:
  - Computes normalized PIN code, transliterated/normalized locality, ward/GP, landmark, city, district, rare weighted keywords (English + Bengali stopwords), local semantic concept taxonomy, and optional embedding vector via `fetch_optional_embedding` (already routed through `UnifiedAIGateway` in Phase 2).
  - Explicitly excludes `beneficiary_contact_name`, `beneficiary_contact_phone`, `beneficiary_contact_email`, and `address_line`.
- `evaluate_submission_pair(sub_a, sub_b, ...)`:
  - **Layer 1 (Location & Domain, weight 0.35):** PIN code (+0.45), ward/GP (+0.25), locality (+0.30) or city (+0.15) or district (+0.10), same non-`other` domain (+0.20).
  - **Layer 2 (Fuzzy Place, weight 0.25):** PostgreSQL `pg_trgm` or pure-Python trigram similarity on normalized landmark and locality.
  - **Layer 3 (Rare Keywords, weight 0.25):** Cosine-weighted overlap over extracted non-stopword terms.
  - **Layer 4 (Semantic Context, weight 0.15):** Max of local concept overlap and optional embedding cosine similarity.
  - **Time Modulation:** Configurable decay over `similarity_time_window_days` (0.85..1.05 multiplier).
  - **Explicit Conflict Detection & Penalty:** Flags different PIN codes, different need domains (-0.18), conflicting family counts (ratio >= 2.0: -0.06), conflicting people counts (-0.04), and different urgencies.
  - **Confidence Bands:** `high_similarity` (>= 0.68), `possible_relationship` (>= 0.42), `low_similarity` (< 0.42).

### 2.3 Background Worker & Job Queue (`backend/app/needs_officer/matching_worker.py`)
- `enqueue_matching_job`: Idempotently inserts `SimilarityMatchingJob` rows on submission creation (`created`) and matching-field correction (`corrected`).
- `process_submission_matching`: Runs Layers 1–4, upserts canonical `SubmissionSimilarityMatch` rows (`source_submission_id < target_submission_id`) for pairs `>= similarity_possible_threshold`, creates finalized-group alerts without mutating locked groups, and calls `_upsert_suggested_cluster` for non-rejected pairs.
- `reconcile_stale_matching_jobs`: Recovers stuck `pending`/`stale` submissions and timed-out `running` jobs using PostgreSQL advisory lock `MATCHING_RECONCILIATION_LOCK_ID`.

### 2.4 Persistence (`backend/app/needs_officer/models.py`)
- `submission_similarity_matches`:
  - Stores `organization_id`, `branch_id`, `source_submission_id`, `target_submission_id`, `target_group_id`, `similarity_score`, `confidence_band`, `layer_scores`, `explanations`, `conflicts`, `decision_state` (`suggested`, `confirmed_same_need`, `related_but_separate`, `rejected`, `confirmed_duplicate`), `decided_by_user_id`, `decided_at`, `decision_notes`.
  - **Missing prior to Phase 3:** `ai_verification_status`, `match_eligibility_state`, `ai_context_fingerprint`, `ai_verified_at`, `ai_verification_result`, `ai_verification_provenance`.
- `field_submissions`:
  - Stores `matching_status` (`pending`, `processing`, `completed`, `failed`, `stale`), `matching_updated_at`, `normalized_matching_data`, `original_submission_snapshot`, plus private PII fields (`beneficiary_contact_name`, `beneficiary_contact_phone`, `beneficiary_contact_email`, `address_line`, `beneficiary_family_info`).

### 2.5 Existing Endpoints, Permissions & Audit Logging (`backend/app/api/v1/needs_officer.py`, `service.py`)
- `GET /api/v1/needs-officer/submissions/{submission_id}` — returns `FieldSubmissionDetailResponse` including `similarity_matches: list[SimilarityMatchItem]`.
- `GET /api/v1/needs-officer/groups/{group_id}` — returns `AssessmentGroupDetailResponse` including `finalized_group_alerts: list[SimilarityMatchItem]`.
- `POST /api/v1/needs-officer/matches/{match_id}/decision` — records Needs Officer human decision (`confirmed_same_need`, `related_but_separate`, `rejected`, `confirmed_duplicate`), enforces `enforce_unrestricted`, `enforce_officer_workspace_access`, `enforce_entity_scope`, and writes an immutable `NeedsOfficerAuditLog` entry (`similarity.decision_recorded`).
- `PATCH /api/v1/needs-officer/submissions/{submission_id}/correct` — mutates matching-relevant fields, sets `sub.matching_status = "stale"`, enqueues re-matching, and logs `submission.corrected`.
- `GET /api/v1/needs-officer/matching/status` and `POST /api/v1/needs-officer/matching/reconcile` — operational status and reconciliation endpoints.

### 2.6 Existing Deterministic Safeguards to Preserve Untouched
- `backend/app/needs/service.py` (`_compute_advisory_review_flags`, reused evidence SHA-256 checksums) — purely deterministic advisory flags on independent reporter submissions.
- `backend/app/onboarding/duplicate_detection.py` (`DuplicateDetectionEngine`) — purely deterministic NGO duplicate detection.
- `apps/ngo-portal/src/app/(workspace)/officer/submissions/[id]/page.tsx` — existing 4 officer decision buttons (`Same Need`, `Keep Separate`, `Duplicate`, `Reject`) remain human-authoritative.

### 2.7 Existing AI Gateway Configuration (Phases 1 & 2)
- `TaskIdentifier.NEED_MATCHING_VERIFICATION` is already registered in `backend/app/ai/registry.py`:
  - Input/output modalities: `(TEXT, STRUCTURED_JSON)` with `requires_structured_json=True`, `requires_context_verification=True`, `requires_human_review=True`, `allows_mock_in_production=False`, `data_classification=DataClassification.MINIMIZED_NON_PII`.
  - Primary model: `llama-3.3-70b-versatile` (Groq); fallbacks: `meta/llama-3.1-8b-instruct` (NVIDIA NIM), `meta-llama/llama-3.3-70b-instruct:free` (OpenRouter), `mock-text-structured-v1` (offline test/dev only).
  - Protected by global `AI_ENABLED=false` default, `AI_ALLOW_PAID_MODELS=false`, persistent PostgreSQL quotas (`ai_quota_counters`), and cross-worker cooldowns (`ai_provider_cooldowns`).
- **Phase 3 Feature Flag Addition:** Add dedicated `UNITECARE_AI_MATCHING_VERIFICATION_ENABLED` (default `false`) so Need Matching AI remains explicitly disabled even if global `AI_ENABLED=true` is enabled for another task.
