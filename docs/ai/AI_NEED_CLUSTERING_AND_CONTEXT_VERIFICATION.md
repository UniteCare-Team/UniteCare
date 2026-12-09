# UniteCare Phase 4 — Need Clustering & AI Group Context Verification Architecture

## 1. Purpose & Core Rule

UniteCare organizes potentially related community field submissions into **Assessment Groups** (`assessment_groups` + `assessment_group_submissions`) so Needs Officers can coordinate scarce resources safely without merging or altering original source reports.

**Mandatory UniteCare Rule:**
> Deterministic similarity algorithms may discover, group, and rank candidate clusters, but they must **never** independently declare a cluster to be an AI-verified or AI-supported group. Every cluster surfaced as AI-supported must pass dedicated, task-specific AI group context verification (`TaskIdentifier.NEED_CLUSTERING_VERIFICATION`) through the Unified AI Gateway, strict structured-output validation, group-level (not merely pairwise) consistency checks, deterministic hard exclusions, privacy and authorization checks, staleness validation, and mandatory human review.

---

## 2. End-to-End Pipeline

```text
Deterministic Candidate Retrieval & Pairwise Ranking (matching_worker.py)
  -> Candidate Cluster Formation (_upsert_suggested_cluster, non-destructive)
  -> Hard Deterministic Group Exclusions (evaluate_cluster_deterministic_exclusions)
  -> Privacy-Safe Context Minimization (build_privacy_safe_cluster_input)
  -> Unified AI Gateway (TaskIdentifier.NEED_CLUSTERING_VERIFICATION)
  -> Strict Pydantic Schema Validation (ClusteringVerificationOutput)
  -> Centralized Deterministic Cluster Eligibility Policy (evaluate_cluster_eligibility)
  -> Authorized NGO/Branch-Scoped Presentation (NGO Portal + API)
  -> Explicit Human Officer Confirmation / Rejection / Finalization
```

---

## 3. Task-Specific AI Contract (`TaskIdentifier.NEED_CLUSTERING_VERIFICATION`)

Registered in `backend/app/ai/registry.py` and `backend/app/ai/schemas.py`:

- **Input (`ClusteringVerificationInput`):**
  - `cluster_reference_id` (anonymized `grp-<8-char>` prefix)
  - `members` (2..25 anonymized `MatchingCandidateSummary` entries)
  - `algorithm_cluster_signals` & `deterministic_group_conflicts`
  - `same_organization`, `branch_scope_consistent`, `time_span_days`, `member_count`, `cluster_version`, `context_fingerprint`
- **Output (`ClusteringVerificationOutput`):**
  - `verification_status`: `supported | unsupported | insufficient_context | conflicting_context | needs_human_review`
  - `explanation`, `supporting_factors`, `conflicting_signals`, `limitations`, `missing_context`, `duplicate_or_overlap_concerns`
  - `group_cohesion_assessment`: `cohesive | too_broad | contradictory | mixed | insufficient`
  - `resource_compatibility`: `compatible | incompatible | uncertain | missing`
  - `location_time_compatibility`: `compatible | incompatible | uncertain`
  - `recommended_action`: `keep_group | split_group | reject_group | needs_human_review`
  - `evidence_strength`: `strong | moderate | weak | insufficient`
  - `human_review_required`: must be `true`

---

## 4. Hard Deterministic Exclusions (AI Cannot Override)

Evaluated in `evaluate_cluster_deterministic_exclusions()` BEFORE any external AI call and AGAIN during live read-time eligibility evaluation:

1. `human_rejected_cluster` — Cluster was previously rejected by an officer.
2. `insufficient_active_members` — Fewer than 2 active non-duplicate, non-`kept_separate` submissions.
3. `cluster_exceeds_max_members` — Exceeds `UNITECARE_AI_CLUSTER_MAX_MEMBERS` (default `25`).
4. `different_organization` — Any active member belongs to another NGO.
5. `inactive_member_status:<status>` — Any active member is `rejected`, `processed`, or `duplicate_linked`.
6. `duplicate_member_in_active_cluster` — Any active member is merged/linked as a duplicate.
7. `privacy_restricted_member` — Any member contains restricted identity/medical markers (blocked before external AI).
8. `conflicting_branch_scope` — Members or group span incompatible branches.
9. `incompatible_resource_categories` — Active members span incompatible non-`other` domains (e.g., `healthcare` + `food_and_nutrition`), blocking transitive pairwise chaining.
10. `time_window_exceeded` — Time span across active members exceeds `similarity_time_window_days`.
11. `human_excluded_member_pair:<state>` — Any pair of active members was previously human-excluded (`rejected` or `related_but_separate`).

---

## 5. Centralized Cluster Eligibility Policy (`ClusterEligibilityState`)

Evaluated centrally in `evaluate_cluster_eligibility()` both at verification time and live on every API read:

| State | `is_ai_supported_cluster` | Human Review Required | Presentation Label |
|---|---|---|---|
| `candidate_cluster` | `false` | `true` | Deterministic Candidate Cluster — Not AI Verified |
| `verification_pending` | `false` | `true` | Verification Pending — Unverified Candidate Cluster |
| `verification_supported` | `true` | `true` | AI-Supported Candidate Cluster — Human Review Required |
| `verification_unsupported` | `false` | `true` | Unsupported Cluster — Human Review Required (or Deterministic Exclusion) |
| `verification_insufficient` | `false` | `true` | Insufficient Context — Unverified Candidate Cluster |
| `verification_conflicting` | `false` | `true` | Conflicting Context — Human Review Required |
| `verification_unavailable` | `false` | `true` | Verification Unavailable — Unverified Candidate Cluster |
| `human_review_required` | `false` | `true` | Human Review Required — Unverified Candidate Cluster |
| `human_confirmed` | `false` | `false` | Human-Confirmed Cluster / Human-Confirmed & Finalized Cluster |
| `human_rejected` | `false` | `false` | Human-Rejected Cluster |
| `stale` | `false` | `true` | Stale Verification — Unverified Candidate Cluster |

**Rejected Shortcuts (Always Enforced):**
- High deterministic score, same category, or same locality never authorizes `verification_supported`.
- Pairwise compatibility never authorizes a cluster whose group-level cohesion is `too_broad`, `contradictory`, `mixed`, or `insufficient`, or whose `recommended_action` is `split_group`/`reject_group`/`needs_human_review`.
- Blind score parroting (repeating similarity scores or category labels without substantive evidence) is rejected.
- Missing `supporting_factors`, incompatible resource/location/time compatibility, malformed JSON, quota exhaustion, cooldown, timeout, wrong `task_id` provenance, or mock provider provenance in staging/production never authorizes `verification_supported`.

---

## 6. API Surface & Authorization

All endpoints require authentication (`get_current_principal`), `enforce_unrestricted`, `enforce_officer_workspace_access`, and `enforce_entity_scope` (NGO + branch):

- `GET /api/v1/needs-officer/groups` & `GET /api/v1/needs-officer/groups/{group_id}`:
  - Evaluate live cluster eligibility on read, immediately flagging stale verifications.
  - Return structured eligibility state, explanation, supporting/conflicting factors, limitations, missing context, recommended action, sanitized provenance, and human review metadata.
- `POST /api/v1/needs-officer/groups/{group_id}/verify`:
  - Enforces canonical `worker_profiles.ai_assist_enabled` and Phase 4 feature flags.
  - Invokes `verify_candidate_cluster()` via `UnifiedAIGateway`.
  - Records `group.context_verification_evaluated` audit log.
- `POST /api/v1/needs-officer/groups/{group_id}/review`:
  - Records explicit human officer `confirmed` or `rejected` decision (`AssessmentGroupReviewRequest`) with audit log `group.cluster_review_recorded`.
  - Never auto-finalizes, auto-merges, deletes source submissions, commits inventory, or guarantees aid.
  - Rejecting an already finalized group returns `409 Conflict`.
- `GET /api/v1/needs-officer/matching/status`:
  - Reports `ai_cluster_verification_enabled` (false by default).

---

## 7. Feature Flags & Zero-Billing Configuration

All production AI and paid-billing flags remain strictly `false` by default:

```env
UNITECARE_AI_ENABLED=false
UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED=false
UNITECARE_AI_CLUSTER_VERIFICATION_TTL_HOURS=168
UNITECARE_AI_CLUSTER_VERIFICATION_MAX_CLUSTERS_PER_JOB=3
UNITECARE_AI_CLUSTER_MAX_MEMBERS=25
UNITECARE_AI_ALLOW_PAID_MODELS=false
UNITECARE_AI_ALLOW_BILLING_UPGRADE=false
UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false
UNITECARE_AI_ALLOW_MOCK_PROVIDER=false
```
