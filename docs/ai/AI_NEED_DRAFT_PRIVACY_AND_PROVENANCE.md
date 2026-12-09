# UniteCare Phase 5 — Need Draft Privacy, Provenance & Staleness Specification

## 1. Privacy Minimization & Redaction

`TaskIdentifier.NEED_DRAFT_ASSISTANCE` operates strictly under `DataClassification.MINIMIZED_NON_PII`.

`build_privacy_safe_draft_input()` enforces the following before any external gateway invocation:

| Data Category | Enforcement |
|---|---|
| Beneficiary names (`beneficiary_contact_name`) | Excluded from input schema |
| Phone numbers & personal emails | Excluded from structured fields; redacted via `redact_pii_and_secrets()` if embedded in free text |
| Exact private addresses (`address_line`) | Excluded — only general locality, city, district, state, and PIN code permitted |
| Family/household details (`beneficiary_family_info`) | Excluded |
| Identity documents & restricted medical markers (Aadhaar, passport, PAN, MRN, HIV) | Detected by `_contains_privacy_restricted_content()`; external AI is blocked BEFORE calling the gateway (`ai_availability_state=privacy_blocked`, deterministic baseline returned) |
| Internal NGO notes (`review_notes`, `additional_notes`, `clarification_request_notes`) | Excluded |
| Private attachments & geo photos | Excluded (attachment counts only in local evidence summary) |
| Output text & provenance | Sanitized with `redact_pii_and_secrets()` and `_sanitize_ai_provenance()`; never logs raw prompts or API keys |

---

## 2. Provenance & Persistence (Zero New Migration Required)

Phase 5 reuses the existing `CommunityNeed.ai_provenance` (`JSON`, nullable) column and `needs_officer_audit_logs` table — **no database schema migration is required**, preserving the single Alembic head at `0022_ai_cluster_context_verification`.

Stored sanitized `ai_provenance` fields include:
- `task_id`: `"need_draft_assistance"`
- `schema_version`: `"phase5.v1"`
- `mode`: `"gateway_ai_assisted_draft"` or `"assistive_local_synthesis"`
- `external_ai_used`, `ai_availability_state`, `readiness_state`
- `gateway_request_id`, `provider_id`, `model_id`, `is_mock`, `fallback_used`, `latency_ms`, `error_category`
- `source_context_fingerprint`, `generated_at`, `expires_at`
- `source_submission_ids`, `assessment_group_id`, `pii_excluded`, `auto_submitted: false`, `requires_human_review: true`
- `human_edited`, `human_edited_at`, `human_edited_fields` (recorded on `PATCH /drafts/{id}`)
- `human_submitted`, `human_submitted_at` (recorded on explicit `POST /drafts/{id}/submit`)
- `stale`, `stale_reason`, `invalidated_at` (recorded on source correction)

Audit events (`draft.ai_assisted`, `draft.updated`, `need.submitted_for_approval`) record safe operational metadata only — never prompts, secrets, or PII.

---

## 3. Source Fingerprinting & Staleness Invalidation

`compute_draft_sources_fingerprint(subs, group)` computes a canonical 32-character SHA-256 prefix over sorted non-PII source fields (excluding circular `linked_need_id` so linking a draft to its sources does not falsely mark a newly saved draft stale) plus optional `group.id` and `group.cluster_version`.

**Staleness Detection (Proactive + Live Read-Time):**
1. When an officer corrects a linked `FieldSubmission` (`PATCH /submissions/{id}/correct`), `invalidate_stale_drafts_for_submission()` proactively flags all linked drafts (`workflow_status == "draft"`) with `stale=True`, `stale_reason="source_submission_corrected"`, and `readiness_state="stale_draft"`.
2. On every `GET /drafts/{id}` read, `_build_draft_detail()` runs `evaluate_persisted_draft_readiness()`, comparing the live fingerprint of linked source submissions against `ai_provenance.source_context_fingerprint` and checking `UNITECARE_AI_NEED_DRAFT_TTL_HOURS` (default 168h).

---

## 4. Deployment Prerequisites & Rollback

- **Why AI Remains Disabled by Default:** Zero-billing protection requires explicit operator approval, verified free-tier provider keys, and staging evaluation before enabling `UNITECARE_AI_ENABLED=true` and `UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=true`.
- **Zero-Downtime Rollback:** Set `UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=false` (or `UNITECARE_AI_ENABLED=false`). Deterministic synthesis and manual drafting continue uninterrupted with zero schema changes to revert.
