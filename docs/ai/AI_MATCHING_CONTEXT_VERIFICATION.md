# UniteCare Need Matching & AI Context Verification (Phase 3)

## 1. Fundamental UniteCare Rule

> **Deterministic algorithms identify and rank candidate relationships, but they must NEVER independently publish an AI-supported match recommendation. Every candidate match must pass task-specific AI context verification (`TaskIdentifier.NEED_MATCHING_VERIFICATION`) through `UnifiedAIGateway`, strict structured-output validation, deterministic hard exclusions, privacy/authorization checks, and staleness checks before it may be presented as an AI-supported candidate — and human review remains mandatory.**

---

## 2. End-to-End Matching Pipeline

```text
Candidate Retrieval (matching_worker._load_candidates)
  -> Four-Layer Deterministic Ranking & Conflict Detection (matching.evaluate_submission_pair)
  -> Deterministic Hard Exclusions (matching_verification.evaluate_deterministic_exclusions)
  -> Privacy-Safe Context Minimization (matching_verification.build_privacy_safe_matching_input)
  -> Task-Specific AI Context Verification (UnifiedAIGateway -> TaskIdentifier.NEED_MATCHING_VERIFICATION)
  -> Strict Structured-Output Validation (MatchingVerificationOutput)
  -> Centralized Match Eligibility Policy (matching_verification.evaluate_match_eligibility)
  -> Authorized Presentation (SimilarityMatchItem + NGO Portal submission detail)
  -> Human Review & Decision (POST /api/v1/needs-officer/matches/{match_id}/decision)
```

---

## 3. Deterministic Hard Exclusions (Cannot Be Overridden by AI)

Implemented in `backend/app/needs_officer/matching_verification.py` (`evaluate_deterministic_exclusions`):
1. `same_submission` — Self-matching is prohibited.
2. `different_organization` — Cross-NGO internal submissions are strictly isolated.
3. `source_inactive_status:*` / `target_inactive_status:*` — Submissions already `rejected`, `processed`, or `duplicate_linked` cannot be promoted as supported matches.
4. `conflicting_branch_scope` — Submissions pinned to distinct non-null `branch_id`s are excluded from automatic cross-branch matching.
5. `time_window_exceeded` — Pairs separated by more than `UNITECARE_SIMILARITY_TIME_WINDOW_DAYS` (default 30 days) are excluded.
6. `below_deterministic_threshold` — Pairs below `UNITECARE_SIMILARITY_POSSIBLE_THRESHOLD` (default 0.42) cannot be promoted by AI speculation.
7. `human_excluded:*` — Pairs previously marked `rejected` or `related_but_separate` by a Needs Officer cannot be re-promoted.
8. `privacy_restricted_candidate` — Candidates containing restricted identity or confidential medical-record markers are excluded from external AI dispatch.

---

## 4. Structured Verification Output Schema (`MatchingVerificationOutput`)

Defined in `backend/app/ai/schemas.py`:
- `verification_status`: `supported | unsupported | insufficient_context | conflicting_context | needs_human_review`
- `candidate_reference`: optional pair reference
- `explanation`: concise evidence-based rationale (minimum 5 chars, max 2,000 chars)
- `supporting_factors`: list of concrete contextual alignment signals
- `conflicting_signals`: list of contradictions detected by AI
- `limitations`: list of caveats for the reviewing officer
- `missing_context`: list of missing operational details (e.g., quantities, units, category)
- `resource_compatibility`: `compatible | incompatible | uncertain | missing`
- `location_time_compatibility`: `compatible | incompatible | uncertain`
- `duplicate_or_overlap_concerns`: list of duplicate/overlap warnings
- `evidence_strength`: qualitative `EvidenceStrength` (`strong | moderate | weak | insufficient`) — avoids treating raw LLM numbers as calibrated probabilities
- `human_review_required`: must be `true`

---

## 5. Centralized Match Eligibility Policy (`MatchEligibilityState`)

Implemented in `evaluate_match_eligibility` (`backend/app/needs_officer/matching_verification.py`). Every candidate is classified into an explicit lifecycle state:

| `MatchEligibilityState` | `is_ai_supported_match` | Presentation Label |
|---|---|---|
| `candidate_retrieved` / `candidate_ranked` | `false` | `Unverified Candidate (Deterministic)` |
| `verification_pending` | `false` | `Verification Pending — Unverified Candidate` |
| `verification_supported` | **`true`** *(only when all 8 rules pass)* | `AI-Supported Candidate (Human Review Required)` |
| `verification_unsupported` | `false` | `AI Verification Unsupported — Review Carefully` (or `Ineligible Candidate (Deterministic Exclusion)`) |
| `verification_insufficient` | `false` | `Insufficient Context — Unverified Candidate` |
| `verification_conflicting` | `false` | `Conflicting Context Detected — Human Review Required` |
| `verification_unavailable` | `false` | `Verification Unavailable — Unverified Candidate` |
| `human_review_required` | `false` | `Human Review Required — Unverified Candidate` |
| `stale` | `false` | `Stale Verification — Unverified Candidate` |
| `human_confirmed` | `false` *(human decision supersedes AI)* | `Human-Confirmed Match` |
| `human_rejected` | `false` | `Human-Rejected / Kept Separate` |

### Anti-Shortcut & Anti-Rubber-Stamp Safeguards
- No deterministic-only shortcut: even a `0.95` deterministic score stays `candidate_ranked` (`is_ai_supported_match=false`) when AI is disabled or unavailable.
- No blind score parroting: if AI returns `supported` while merely repeating the numeric similarity score without contextual `supporting_factors`, the policy downgrades it to `human_review_required` (`is_ai_supported_match=false`).
- No incompatible override: if `resource_compatibility == "incompatible"` or `location_time_compatibility == "incompatible"`, `supported` is downgraded even if the model claimed `supported`.
- No mock bypass in staging/production: provenance with `is_mock=true` is rejected in `staging`/`production`.

---

## 6. Feature Flags & Operational Posture

Phase 3 remains **disabled by default** in production:
- `UNITECARE_AI_ENABLED=false` (master gateway kill switch)
- `UNITECARE_AI_MATCHING_VERIFICATION_ENABLED=false` (dedicated Phase 3 matching activation flag)
- `UNITECARE_AI_MATCHING_VERIFICATION_TTL_HOURS=168` (7-day staleness TTL)
- `UNITECARE_AI_MATCHING_VERIFICATION_MAX_CANDIDATES_PER_JOB=5` (free-tier call ceiling per job)
- `UNITECARE_AI_ALLOW_PAID_MODELS=false`, `UNITECARE_AI_ALLOW_BILLING_UPGRADE=false`, `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false`

Matching verification runs through `UnifiedAIGateway` (`TaskIdentifier.NEED_MATCHING_VERIFICATION`) only when BOTH `AI_ENABLED=true` AND `AI_MATCHING_VERIFICATION_ENABLED=true` and an approved free-tier provider/model is explicitly enabled in `AI_ENABLED_PROVIDERS`.

---

## 7. API & UI Integration

- **Reused Endpoints:** `GET /api/v1/needs-officer/submissions/{id}`, `GET /api/v1/needs-officer/groups/{id}`, `POST /api/v1/needs-officer/matches/{match_id}/decision`, `GET /api/v1/needs-officer/matching/status` — extended with backward-compatible fields (`match_eligibility_state`, `is_ai_supported_match`, `presentation_label`, `human_review_required`, `ai_verification_status`, `ai_verification_stale`, `ai_verification_explanation`, `ai_supporting_factors`, `ai_conflicting_signals`, `ai_limitations`, `ai_missing_context`, `ai_evidence_strength`, `ai_verification_provenance`).
- **New Endpoint:** `POST /api/v1/needs-officer/matches/{match_id}/verify` — allows authorized Needs Officers (enforcing org/branch scope and canonical `worker_profiles.ai_assist_enabled`) to run/re-run context verification on a candidate match and logs `similarity.context_verification_evaluated`.
- **NGO Portal:** Submission detail (`apps/ngo-portal/src/app/(workspace)/officer/submissions/[id]/page.tsx`) renders the explicit eligibility badge (`Unverified Candidate (Deterministic)` vs `AI-Supported Candidate (Human Review Required)` vs `Conflicting` / `Stale` / `Human-Confirmed Match`) and structured explanations while keeping human confirmation buttons authoritative.
