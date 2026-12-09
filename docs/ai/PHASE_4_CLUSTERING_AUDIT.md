# UniteCare Phase 4 — Pre-Implementation Need Clustering & Group Formation Audit

**Audit Date:** 2026-12-09  
**Repository:** `UniteCare-Team/UniteCare`  
**Base Commit:** `ae4370b8828928034bd088ad9ffc5efd2d977648` (`main`, after PR #60, PR #61, and PR #62 merged)  
**Current Alembic Head (Pre-Phase 4):** `0021_ai_matching_context_verification`  

---

## 1. Phase 1–3 Dependency Verification

Before any Phase 4 code edits, GitHub PR status and branch ancestry were verified:

- **PR #60 (Phase 1 — Unified AI Gateway Foundation):** `MERGED` into `main` (`d291bde1cbac916d105ffadf5c389f14e651e367`).
- **PR #61 (Phase 2 — Persistent AI Reliability & Provider Integration):** `MERGED` into `main` (`3bd277654e13db00c9e297e0c9d7513c441aefce`).
- **PR #62 (Phase 3 — Need Matching & AI Context Verification):** `MERGED` into `main` (`ae4370b8828928034bd088ad9ffc5efd2d977648`).

All Phase 1–3 commits are present directly on `main`. Phase 4 is therefore branched directly from updated `main` as `feature/phase-4-ai-need-clustering-verification`.

---

## 2. Existing Clustering & Assessment Group Architecture

UniteCare already models related community needs as **Assessment Groups** (`assessment_groups` + `assessment_group_submissions`) inside the Needs Officer Workspace (`backend/app/needs_officer/`).

### 2.1 Database Models (`backend/app/needs_officer/models.py`)

1. **`AssessmentGroup` (`assessment_groups`)**:
   - Multi-tenant & branch scope: `organization_id` (FK `organizations.id`), `branch_id` (nullable FK `organization_branches.id`).
   - Descriptive metadata: `title`, `locality`, `primary_pin_code`, `primary_landmark`, `notes`.
   - Lifecycle fields:
     - `status`: `suggested | open | in_review | finalized | draft_created | closed`
     - `group_origin`: `system_suggested | officer_reviewed | officer_created`
     - `is_finalized`, `finalized_at`, `finalized_by_user_id`
     - `cluster_version` (integer incremented on every mutation)
     - `similarity_summary` (JSON storing deterministic `max_similarity_score`, `confidence_band`, `explanations`, `conflicts`, `updated_at`)
   - **Pre-Phase 4 Gap:** No columns exist on `assessment_groups` for AI group context verification status, centralized cluster eligibility state, source-context staleness fingerprint, validated structured output, non-secret verification provenance, or explicit human cluster confirmation/rejection metadata.

2. **`AssessmentGroupSubmission` (`assessment_group_submissions`)**:
   - Non-destructive join table linking `group_id` and `submission_id` (`uq_group_submission`).
   - `relation_type`: `primary | supporting | follow_up | duplicate | kept_separate`.
   - Original `FieldSubmission` records are never merged or deleted when grouped.

### 2.2 Deterministic Candidate-Cluster Generation (`backend/app/needs_officer/matching_worker.py`)

- `process_submission_matching()` runs the four-layer deterministic similarity engine (`evaluate_submission_pair` across location/PIN/city, landmark/locality trigram, keyword/concept overlap, and optional gateway-backed semantic embeddings).
- When a pair exceeds `similarity_possible_threshold` (default `0.42`) and is not rejected/kept separate by an officer and the candidate does not belong to a locked finalized group:
  - `_upsert_suggested_cluster()` creates or updates a `SYSTEM_SUGGESTED` `AssessmentGroup` (`status="suggested"`, `is_finalized=False`), links both submissions idempotently, increments `cluster_version`, and writes deterministic `similarity_summary`.
  - Finalized groups (`is_finalized=True` or status in `finalized`, `draft_created`, `closed`) are never mutated automatically; instead, a finalized-group alert is recorded on `SubmissionSimilarityMatch.target_group_id`.
- **Pre-Phase 4 Gap:**
  - Candidate cluster formation runs purely from pairwise deterministic scores without evaluating full-group consistency (e.g., transitive chaining of conflicting categories, branch scopes, or time windows across 3+ members).
  - `_upsert_suggested_cluster` does not invoke `TaskIdentifier.NEED_CLUSTERING_VERIFICATION` or invalidate prior cluster verification when a new member is added.

### 2.3 Existing Group Lifecycle, Mutations & Authorization (`backend/app/needs_officer/service.py`, `backend/app/api/v1/needs_officer.py`)

Existing authenticated officer endpoints under `/api/v1/needs-officer/groups`:
- `GET /groups` — Lists groups in authorized `organization_id` and `branch_id` scope with operational summary, priority ranking, and conflict indicators.
- `POST /groups` — Officer creates a manual group (`group_origin="officer_created"`).
- `GET /groups/{group_id}` — Returns full group detail, members, explicit non-auto-summed conflicting figures (`_compute_group_conflicts`), finalized-group alerts, and audit history.
- `PATCH /groups/{group_id}` — Updates title/locality/notes/status; increments `cluster_version`.
- `POST /groups/{group_id}/submissions` — Adds a submission; increments `cluster_version`.
- `PATCH /groups/{group_id}/submissions/{submission_id}` — Updates `relation_type`; increments `cluster_version`.
- `DELETE /groups/{group_id}/submissions/{submission_id}` — Removes a submission without deleting the original record and marks suggested pairwise matches as `rejected`.
- `POST /groups/{group_id}/finalize` — Human officer finalizes and locks group membership.
- `POST /groups/{group_id}/split` — Splits selected submissions into a new `officer_reviewed` group.
- `POST /groups/merge` — Merges non-finalized source groups into a target group.
- `POST /groups/{group_id}/move-submission` — Moves a submission between non-finalized groups.
- `POST /groups/{group_id}/generate-draft` — Generates a non-authoritative Need Draft from a finalized group.

All endpoints enforce authentication (`get_current_principal`), `enforce_officer_workspace_access`, `enforce_unrestricted` (on writes), and `enforce_entity_scope` (org + branch).

- **Pre-Phase 4 Gap:**
  - No endpoint exists to request/refresh task-specific AI group context verification (`POST /groups/{group_id}/verify`).
  - No dedicated human confirm/reject review endpoint exists for candidate clusters prior to finalization (`POST /groups/{group_id}/review`).
  - Mutations (`correct_field_submission`, `add_submission_to_group`, `remove_submission_from_group`, `update_group_submission_relation`, `split_assessment_group`, `merge_assessment_groups`, `move_submission_between_groups`) do not invalidate stored cluster AI verification state.

### 2.4 Existing AI Gateway & Task Registry (`backend/app/ai/`)

- `TaskIdentifier.NEED_CLUSTERING_VERIFICATION` (`"need_clustering_verification"`) is **already registered** in:
  - `backend/app/ai/enums.py`
  - `backend/app/ai/registry.py` (`primary_model="llama-3.3-70b-versatile"`, fallback models `meta/llama-3.1-8b-instruct` and `mock-text-structured-v1`, allowed providers `groq`, `nvidia_nim`, `openrouter`, `mock`, `data_classification=DataClassification.MINIMIZED_NON_PII`, `requires_human_review=True`, `requires_context_verification=True`, `allows_mock_in_production=False`, `max_daily_requests=100`, `timeout_seconds=10.0`).
  - `backend/app/ai/schemas.py` (`ClusteringVerificationInput` and `ClusteringVerificationOutput`).
  - `backend/app/ai/providers/mock.py` (offline deterministic mock response).
- **Pre-Phase 4 Gap:**
  - `ClusteringVerificationInput` and `ClusteringVerificationOutput` lack group-cohesion, missing-context, resource/location-time compatibility, recommended-action (`keep_group | split_group | reject_group | needs_human_review`), evidence-strength, and `is_presentable_as_ai_supported_cluster()` helper methods needed for strict Phase 4 validation.
  - No `UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED` feature flag or cluster verification limits (`ttl_hours`, `max_clusters_per_job`, `max_members`) exist in `backend/app/core/config.py`.

### 2.5 Existing NGO Portal Group UI (`apps/ngo-portal/src/app/(workspace)/officer/groups/`)

- `groups/page.tsx`: Displays group cards with urgency, category, status, `Auto-Suggested Cluster` origin badge, `Finalized` badge, finalized alerts, conflicts, and deterministic `Why grouped:` summary.
- `groups/[id]/page.tsx`: Displays group header badges, actions (Add Submission, Split, Finalize, Generate/Create Draft), finalized-group alerts panel, non-auto-summed conflicting figures panel, and member submission list.
- **Pre-Phase 4 Gap:**
  - Neither page distinguishes deterministic unverified candidate clusters from AI-supported candidate clusters (human review required), unsupported/insufficient/conflicting/unavailable/stale verification states, or human-confirmed/rejected cluster review states.
  - No UI surface displays AI group verification evidence, limitations, missing context, or explicit Refresh Verification / Confirm Cluster / Reject Cluster controls.

---

## 3. Reusable Phase 3 Foundations

Phase 4 directly reuses and aligns with Phase 3 (`backend/app/needs_officer/matching_verification.py`):
- `_submission_fingerprint_payload(sub)` for canonical, non-PII source-record hashing.
- `_build_candidate_summary(sub, ...)` and `redact_pii_and_secrets(...)` for strict zero-PII context minimization (no beneficiary names, phone numbers, email addresses, private addresses, identity docs, confidential medical records, or internal NGO notes).
- `_contains_privacy_restricted_content(sub)` to block restricted records from external providers.
- `_is_blind_score_parroting(...)` pattern to reject AI responses that merely repeat deterministic similarity scores.
- `resolve_user_ai_assist_enabled(session, user_id)` for canonical backend enforcement of `worker_profiles.ai_assist_enabled`.
- Zero-billing defaults (`UNITECARE_AI_ENABLED=false`, `UNITECARE_AI_ALLOW_PAID_MODELS=false`, `UNITECARE_AI_ALLOW_BILLING_UPGRADE=false`, `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false`, `UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED=false`).
