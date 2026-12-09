# UniteCare Phase 6 — Document & Field-Report Privacy, Authorization, Staleness & Provenance

## 1. Strict Pre-Gateway Privacy Minimization

Before any external AI provider is considered, `build_privacy_safe_understanding_input()` (`backend/app/needs_officer/document_understanding.py`) enforces data minimization and restricted-content blocking:

### Excluded Authoritative Fields (Never Sent to External AI)
- `beneficiary_contact_name`
- `beneficiary_contact_phone`
- `beneficiary_contact_email`
- `address_line` (exact private residential address)
- `beneficiary_family_info` (family / household identity details)
- `review_notes` (internal NGO review notes)

### Automated Text Redaction
All remaining operational text (`title`, `description`, `additional_feedback`, extracted document text) passes through `app.ai.privacy.redact_pii_and_secrets()` to scrub inline phone numbers, email addresses, credentials, and secret patterns before payload construction. Only anonymized reference IDs (`sub-<8hex>`, `att-<8hex>`) and general locality (block/city/district/state/pin) are included.

### Pre-Gateway Privacy Blocking (`DocumentUnderstandingState.PRIVACY_BLOCKED`)
External AI invocation is blocked **before** calling `UnifiedAIGateway` (0 gateway calls, 0 provider requests) whenever:
1. `_contains_privacy_restricted_content(sub)` detects restricted identity or confidential medical markers (e.g., Aadhaar, passport, PAN, voter ID, HIV/confidential clinical records) in the submission.
2. `_PRIVACY_RESTRICTED_MARKERS_RE` matches extracted attachment text.
3. `_RESTRICTED_ATTACHMENT_FILENAME_RE` matches any attached file's filename, caption, or kind (e.g., `aadhaar`, `passport`, `pan_card`, `gov_id`, `voter_id`, `identity_doc`, `medical_record`, `hiv`).

When blocked, the submission and attachments remain intact and available for normal authorized manual review by the Needs Officer.

## 2. Backend Authorization & Tenant Isolation

`POST /api/v1/needs-officer/submissions/{submission_id}/understand` enforces every check server-side inside `NeedsOfficerService.understand_field_submission`:

1. **Authentication:** Unauthenticated requests receive `401 Unauthorized`.
2. **Role & Capability Check:** Caller must hold an authorized Needs Officer / NGO operational role (`can_review_submissions`).
3. **Organization Scope:** Submissions belonging to another NGO return `403` / `404` without leaking metadata.
4. **Branch Scope:** Branch-scoped officers cannot invoke understanding on submissions outside their assigned branch (`403` / `404`).
5. **User AI Preference:** `resolve_user_ai_assist_enabled(db, principal.user_id)` is checked server-side; when `worker_profiles.ai_assist_enabled` is `false`, external AI is never called (`ai_availability_state="user_preference_disabled"`).
6. **Private Evidence Storage:** Attachment bytes are read strictly through backend private storage (`self._storage.read_file`), never exposed via public URLs or Need Pool endpoints.

## 3. Provenance & Auditability

Every Phase 6 execution records sanitized metadata under `FieldSubmission.ai_extraction_result["_phase6_meta"]` and returns a whitelisted projection in `ai_understanding_provenance`:

- `task_id` (`field_report_understanding` or `ngo_document_understanding`)
- `schema_version` (`phase6.v1`)
- `understanding_state` and `understanding_label`
- `ai_availability_state` and `external_ai_used`
- `human_review_required` (always `True`)
- `provider_id`, `model_id`, `is_mock`, `fallback_used` (never secrets or keys)
- `source_context_fingerprint` (SHA-256 prefix over non-PII submission fields and attachment checksums/metadata)
- `generated_at` and `expires_at` (UTC ISO-8601)
- `ocr_status` (`text_extracted`, `pdf_text_extracted`, `local_tesseract_ocr`, `gateway_ocr`, `ocr_unavailable`, `empty_document`, `privacy_blocked`)
- `evidence_strength`, `evidence_references`, `missing_fields`, `uncertain_fields`, `ambiguities`, `conflicting_statements`, `warnings`
- `generation_count`

### Audit Trail (`needs_officer_audit_logs`)
Action `submission.ai_understanding_evaluated` logs only non-PII operational metadata (`document_kind`, `attachment_id`, `understanding_state`, `ai_availability_state`, `external_ai_used`, `task_id`, `provider_id`, `model_id`, `ocr_status`). Raw prompts, provider payloads, beneficiary PII, and private document text are **never** written to audit logs or server logs.

## 4. Dual Staleness Detection & Human-Edit Preservation

### Proactive Invalidation
`invalidate_submission_understanding()` flags existing Phase 6 metadata as `stale=True` immediately when:
- `correct_field_submission()` modifies source submission fields (`reason="submission_corrected"`).
- `upload_submission_attachment()` adds a new attachment (`reason="attachment_uploaded"`).
- `update_submission_verification()` updates operational fields (`category`, `urgency`, `affected_people_count`, `affected_families_count`; `reason="submission_verification_fields_updated"`). Note: saving only per-field `ai_field_decisions` does **not** invalidate the extraction and instead transitions live state to `human_reviewed`.

### Live Read-Time Verification
`evaluate_submission_understanding_status()` recomputes `compute_submission_understanding_fingerprint(sub, attachments)` and checks `expires_at` / `ai_document_understanding_ttl_hours` (default 168 hours) on every read, ensuring stale output is never presented as current and is never passed into Phase 5 Need Draft Assistance.

### Human-Edit Preservation
Officer decisions stored in `FieldSubmission.domain_verification_data["ai_field_decisions"]` (`accepted`, `edited` + `human_value`, `rejected`) are completely decoupled from `ai_extraction_result`. Regenerating AI understanding updates `ai_extraction_result` and `_phase6_meta` without ever overwriting or clearing officer decisions.
