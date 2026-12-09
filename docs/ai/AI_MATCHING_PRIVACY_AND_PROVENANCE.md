# UniteCare AI Matching Privacy, Provenance & Staleness Architecture (Phase 3)

## 1. Privacy-Safe Context Minimization

Before any candidate pair is sent to `UnifiedAIGateway` for `TaskIdentifier.NEED_MATCHING_VERIFICATION`, `build_privacy_safe_matching_input` (`backend/app/needs_officer/matching_verification.py`) enforces strict field minimization:

### Permitted Minimized Fields
- Anonymized internal reference IDs (`SUB-<8-char-prefix>`, `BR-<8-char-prefix>` or `HQ`)
- Operational domain metadata: `category`, `urgency`, `submission_status`, `duplicate_indicator`
- Coarse geographic compatibility signals: `pin_code`, `locality`, `ward_or_gp`, `landmark`, `city`, `district`
- Operational scale & time signals: `affected_families_count`, `affected_people_count`, `submitted_date_utc`, `time_delta_days`
- Scrubbed operational summary (`title` + `description` + `additional_feedback` passed through `redact_pii_and_secrets`), extracted non-PII `resource_signals`, and `missing_fields`
- Deterministic signals & conflicts (for independent verification — never as authoritative proof)

### Strictly Excluded Data (Never Sent)
- `beneficiary_contact_name`, `beneficiary_contact_phone`, `beneficiary_contact_email`
- `address_line` (exact private street address)
- `beneficiary_family_info`, `clarification_*`, `review_notes`, raw attachments, and audit records
- Any credentials, session tokens, or provider API keys

### Defense-in-Depth Privacy Rejection
- Candidates whose operational text references restricted identity or confidential medical identifiers (`aadhaar`, `passport`, `pan`, `medical record number`, `confidential patient id`, etc.) are blocked by deterministic hard exclusion (`privacy_restricted_candidate`) AND classified as `DataClassification.CONFIDENTIAL_PII` so `PrivacyPolicyEnforcer` rejects any external dispatch.
- AI verification never mutates `FieldSubmission`, `CommunityNeed`, `AssessmentGroup`, or NGO operational records.

---

## 2. Provenance & Auditability

Verification results are stored separately from authoritative source submissions on `submission_similarity_matches` (Alembic migration `0021_ai_matching_context_verification`):

| Column | Type | Purpose |
|---|---|---|
| `ai_verification_status` | `VARCHAR(32)` nullable | Raw validated AI status (`supported`, `unsupported`, `insufficient_context`, `conflicting_context`, `needs_human_review`, `unavailable`, `pending`) |
| `match_eligibility_state` | `VARCHAR(32)` NOT NULL | Authoritative lifecycle state (`candidate_ranked`, `verification_supported`, `stale`, `human_confirmed`, etc.) |
| `ai_context_fingerprint` | `VARCHAR(64)` nullable | Canonical SHA-256 prefix (32 hex chars) of source & target non-PII fields at verification time |
| `ai_verified_at` | `TIMESTAMPTZ` nullable | UTC timestamp of last verification evaluation |
| `ai_verification_result` | `JSON` nullable | Validated `MatchingVerificationOutput` (explanation, supporting factors, conflicts, limitations, missing context, evidence strength) |
| `ai_verification_provenance` | `JSON` nullable | Sanitized metadata (`schema_version`, `request_id`, `task_id`, `provider_id`, `model_id`, `is_mock`, `fallback_used`, `verified_at`, `context_fingerprint`, `data_classification`, `redacted_fields_count`, `error_category`) |

- **Zero raw prompts or provider secrets** are persisted in `ai_verification_result`, `ai_verification_provenance`, or `NeedsOfficerAuditLog`.
- Every officer-triggered verification records an immutable `NeedsOfficerAuditLog` entry (`similarity.context_verification_evaluated`), and every human confirmation/rejection records `similarity.decision_recorded`.

---

## 3. Staleness & Invalidation Strategy

A verification becomes stale whenever either of two conditions occurs:

1. **Source Context Mutation (`source_context_changed`):**
   - `compute_match_context_fingerprint(sub_a, sub_b)` hashes all verification-relevant fields of both submissions in canonical ID order: `organization_id`, `branch_id`, `status`, `category`, `urgency`, `title`, `description`, `locality`, `pin_code`, `ward_or_gp`, `landmark`, `city`, `district`, `affected_families_count`, `affected_people_count`, `additional_feedback`, `duplicate_review_state`, `duplicate_of_submission_id`, `linked_need_id`, and `submitted_hour_utc`.
   - When `PATCH /api/v1/needs-officer/submissions/{id}/correct` mutates a submission, `invalidate_stale_matches_for_submission` proactively marks affected matches `STALE`.
   - Additionally, `evaluate_match_eligibility` recomputes the fingerprint **live on every read/serialization**, so any change to either submission immediately invalidates an old `supported` verification even before background workers re-run.
2. **TTL Expiration (`verification_ttl_expired`):**
   - Verifications older than `UNITECARE_AI_MATCHING_VERIFICATION_TTL_HOURS` (default 168 hours / 7 days) are automatically treated as `STALE` (`is_ai_supported_match=false`).
