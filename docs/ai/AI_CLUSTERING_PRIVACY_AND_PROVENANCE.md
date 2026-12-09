# UniteCare Phase 4 — Clustering Privacy, Provenance & Staleness Specification

## 1. Privacy Minimization & Data Classification

`TaskIdentifier.NEED_CLUSTERING_VERIFICATION` is classified as `DataClassification.MINIMIZED_NON_PII`.

Before constructing `ClusteringVerificationInput`, `build_privacy_safe_cluster_input()` strips and redacts all sensitive or unnecessary fields:

| Field Category | Handling |
|---|---|
| Beneficiary names (`beneficiary_contact_name`) | Excluded — never included in input |
| Phone numbers & email addresses | Excluded from structured fields and redacted via `redact_pii_and_secrets()` if present in free text |
| Exact private addresses (`address_line`) | Excluded — locality, city, district, and PIN code used only |
| Family & identity details (`beneficiary_family_info`, identity documents) | Excluded |
| Attachments & private geo photos | Excluded |
| Internal NGO notes (`review_notes`, `additional_notes`, `clarification_request_notes`) | Excluded |
| Authentication credentials & internal audit logs | Excluded |
| Restricted identity/medical markers (Aadhaar, passport, PAN, MRN, HIV status) | Detected by `_contains_privacy_restricted_content()`; cluster is blocked BEFORE invoking any external AI provider (`error_category=privacy_policy_blocked`) |

Source `FieldSubmission` records are never modified, merged, or overwritten by AI clustering verification.

---

## 2. Database Storage & Reversible Migration (`0022_ai_cluster_context_verification`)

Migration `0022_ai_cluster_context_verification` (revising `0021_ai_matching_context_verification`) extends `assessment_groups` additively without modifying unrelated tables or storing raw prompts:

| Column | Type | Purpose |
|---|---|---|
| `ai_verification_status` | `String(32)`, nullable | Last AI status (`supported`, `unsupported`, `insufficient_context`, `conflicting_context`, `needs_human_review`, `unavailable`, `pending`) |
| `cluster_eligibility_state` | `String(32)`, NOT NULL, default `'candidate_cluster'` | Persisted lifecycle state |
| `ai_context_fingerprint` | `String(64)`, nullable | 32-char SHA-256 prefix over group metadata, `cluster_version`, and all member fingerprints |
| `ai_verified_at` | `DateTime(timezone=True)`, nullable | UTC timestamp of last verification evaluation |
| `ai_verification_result` | `JSON`, nullable | Schema-validated `ClusteringVerificationOutput` only (never raw prompts or secrets) |
| `ai_verification_provenance` | `JSON`, nullable | Non-secret metadata (`task_id`, `schema_version`, `gateway_request_id`, `provider_id`, `model_id`, `is_mock`, `fallback_used`, `latency_ms`, `verified_at`, `expires_at`, `error_category`, `stale_reason`) |
| `human_review_decision` | `String(32)`, nullable | Explicit officer decision (`confirmed` or `rejected`) |
| `human_reviewed_by_user_id` | `UUID`, nullable (PostgreSQL FK `users.id ON DELETE SET NULL`) | Officer who recorded decision |
| `human_reviewed_at` | `DateTime(timezone=True)`, nullable | UTC timestamp of officer review |
| `human_review_notes` | `Text`, nullable | Officer rationale |

**Indexes:**
- `ix_assessment_groups_org_eligibility (organization_id, cluster_eligibility_state)`
- `ix_assessment_groups_verification_status (ai_verification_status)`

**PostgreSQL Check & FK Constraints:**
- `ck_assessment_groups_eligibility_valid`
- `ck_assessment_groups_ai_status_valid`
- `ck_assessment_groups_human_review_decision_valid`
- `fk_assessment_groups_human_reviewed_by_user`

API responses sanitize `ai_verification_provenance` to safe non-secret fields and never expose API keys, raw prompts, or internal billing/account details.

---

## 3. Source Fingerprinting & Staleness Invalidation

`compute_cluster_context_fingerprint(group, links)` computes a canonical SHA-256 prefix over:
- Schema version (`phase4.v1`)
- `group.id`, `group.organization_id`, `group.branch_id`, `group.cluster_version`
- Sorted member entries: each link's `relation_type` plus `_submission_fingerprint_payload(submission)` (status, category, urgency, title, description, locality, pin_code, ward_or_gp, landmark, city, district, affected counts, additional_feedback, duplicate state, linked need, submitted UTC hour).

**Staleness Triggers (Proactive + Live on Read):**
1. Any member submission is corrected (`correct_field_submission` calls `invalidate_stale_clusters_for_submission`).
2. Group metadata or membership changes (`update_assessment_group`, `add_submission_to_group`, `update_group_submission_relation`, `remove_submission_from_group`, `split_assessment_group`, `merge_assessment_groups`, `move_submission_between_groups`, `_upsert_suggested_cluster` call `invalidate_cluster_verification`).
3. Verification TTL expires (`now_utc - ai_verified_at > UNITECARE_AI_CLUSTER_VERIFICATION_TTL_HOURS`, default 168h).
4. Live read-time check in `_serialize_group_list_item()` runs `evaluate_cluster_eligibility()`, guaranteeing a stale cluster can NEVER be presented as `is_ai_supported_cluster=true` even if a direct DB update bypassed application hooks.

---

## 4. Auditability & Rollback

- **Audit Logs (`needs_officer_audit_logs`):**
  - `group.context_verification_evaluated` — records `cluster_eligibility_state`, `is_ai_supported_cluster`, `ai_verification_status`, `provider_id`, `model_id`, `cluster_version` (zero prompts/PII).
  - `group.cluster_review_recorded` — records explicit officer `confirmed` or `rejected` decision, status transition, and notes.
- **Immediate Safe Rollback:**
  1. Set `UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED=false` (and/or `UNITECARE_AI_ENABLED=false`) — instantly returns deterministic unverified candidates without downtime.
  2. If schema rollback is required: `cd backend && uv run alembic downgrade 0021_ai_matching_context_verification`.
