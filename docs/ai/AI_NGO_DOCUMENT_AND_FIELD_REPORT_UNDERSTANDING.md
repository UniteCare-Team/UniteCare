# UniteCare Phase 6 — NGO Document & Field-Report Understanding

> **Status:** Implemented on `feature/phase-6-ngo-document-field-report-understanding` — **DISABLED by default in production (`UNITECARE_AI_ENABLED=false`, `UNITECARE_AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=false`)**.

## 1. Objective & Architectural Fit

Phase 6 delivers a privacy-safe, evidence-grounded AI understanding workflow that assists authorized NGO Needs Officers in interpreting submitted field reports and supporting NGO documents without ever replacing, mutating, merging, or approving the authoritative source records.

### End-to-End 5-Stage Workflow

```text
Stage A: Source Submission & Preservation
  FieldSubmission + FieldSubmissionAttachment (private storage)
  └─ Authoritative source fields & human review history NEVER overwritten by AI
        │
        ▼
Stage B: Document & Field-Report Understanding (UnifiedAIGateway)
  POST /api/v1/needs-officer/submissions/{submission_id}/understand
  ├─ Optional attachment text/PDF/local-OCR/gateway-OCR via `intake.py` (no fabricated OCR)
  ├─ Privacy minimization & restricted-content blocking BEFORE gateway invocation
  ├─ Dedicated registered tasks:
  │    • `TaskIdentifier.FIELD_REPORT_UNDERSTANDING`
  │    • `TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING`
  ├─ Strict Pydantic output validation + prohibited authority-claim rejection
  ├─ Evidence-grounding guards (quantities, localities, ISO dates checked against source)
  └─ Structured payload + `_phase6_meta` persisted on `FieldSubmission.ai_extraction_result`
        │
        ▼
Stage C: Related-Submission Suggestions (Phase 3 Integration)
  └─ Reuses `FieldSubmissionDetailResponse.similarity_matches` governed by
     `evaluate_match_eligibility()` (`TaskIdentifier.NEED_MATCHING_VERIFICATION`).
     Deterministic similarity alone NEVER produces an AI-supported match; AI rejection
     or unavailability is strictly honored.
        │
        ▼
Stage D: Needs Officer Review (NGO Portal)
  └─ `NeedInvestigationWorkspace` displays original source alongside AI suggestions,
     honest state badges, stale warnings, conflicts, and missing fields; officer
     explicitly clicks Accept / Save Edit / Reject per field (`ai_field_decisions`).
     Human edits are NEVER overwritten when AI understanding is regenerated.
        │
        ▼
Stage E: Phase 5 Need Draft Assistance Bridge
  └─ `extract_reviewed_phase6_evidence_for_draft()` feeds ONLY current, non-stale,
     officer-reviewed (accepted or human-edited, never rejected) Phase 6 evidence
     plus unresolved conflicts/missing fields into `POST /needs-officer/drafts/assist`.
     AI NEVER auto-submits, publishes, approves, verifies, or merges Needs.
```

## 2. Dedicated Task Contracts & Gateway Routing

Phase 6 reuses the Phase 1–2 `UnifiedAIGateway` exclusively. No direct provider API calls exist in routes, services, workers, or frontend code.

| Task Identifier | Purpose | Input Schema | Output Schema |
| :--- | :--- | :--- | :--- |
| `field_report_understanding` | Structured understanding of field reports and observations | `FieldReportUnderstandingInput` | `FieldReportUnderstandingOutput` |
| `ngo_document_understanding` | Structured extraction from supporting NGO documents / scans | `DocumentUnderstandingInput` | `DocumentUnderstandingOutput` |
| `image_document_ocr` (reused via `intake.py`) | Optional vision OCR only when local text/PDF/Tesseract cannot extract and AI + user preference allow it | `ImageOCRInput` | `ImageOCROutput` |

### Authoritative Server-Side States (`DocumentUnderstandingState`)

| State | Meaning |
| :--- | :--- |
| `understood_for_human_review` | Structured extraction completed with no detected conflicts or missing fields; **requires human officer review (not verified or approved)**. |
| `needs_clarification` | Missing fields, ambiguities, or uncertain statements detected; officer clarification required. |
| `conflicting_information` | Contradictory figures or statements found across source text/document; preserved explicitly for officer resolution. |
| `insufficient_or_unreadable` | Empty, blank, or insufficient readable text; original document preserved for manual review. |
| `ocr_unavailable` | Local and gateway OCR unavailable for scanned image/PDF; zero OCR text fabricated; original document preserved. |
| `privacy_blocked` | Restricted identity or confidential medical markers/attachment detected before gateway invocation; external AI blocked. |
| `ai_unavailable` | AI disabled by feature flag, user AI preference OFF, quota exhausted, cooldown active, timeout, malformed output, or prohibited claim rejected. |
| `stale_extraction` | Source submission fields or attachments changed after extraction, or extraction TTL expired. |
| `human_reviewed` | Officer has recorded explicit per-field Accept / Save Edit / Reject decisions (`domain_verification_data.ai_field_decisions`) on a current extraction. |

## 3. Evidence-Grounding & Anti-Hallucination Safeguards

Implemented in `backend/app/needs_officer/document_understanding.py`:

1. **Prohibited Authority Claim Rejection (`has_prohibited_authority_claims`):** Outputs claiming a need is "officially verified", "already approved", "guaranteed aid", "aid is guaranteed", "verified delivery", or setting `human_review_required=False` are rejected as `OUTPUT_VALIDATION_ERROR`.
2. **Quantity Grounding:** Every extracted resource quantity must appear in source numeric signals (structured counts or source/document text). Fabricated numbers are stripped and flagged in warnings and `missing_fields`.
3. **Locality Grounding:** `general_locality` is accepted only when its tokens overlap with source locality/city/district/state/pin/landmark or extracted document text.
4. **Date Grounding:** ISO dates in `relevant_time_window` not present in `submitted_at` or source/document text are cleared and flagged as ambiguous.
5. **No Fabricated OCR:** When `extract_attachment_text_via_intake` returns no readable text for a scanned image/PDF, `OCR_UNAVAILABLE` or `INSUFFICIENT_OR_UNREADABLE` is returned and the original attachment remains untouched.

## 4. Configuration & Zero-Billing Safe Defaults

All production defaults remain strictly disabled (`backend/app/core/config.py`, `backend/.env.example`):

```env
UNITECARE_AI_ENABLED=false
UNITECARE_AI_ALLOW_PAID_MODELS=false
UNITECARE_AI_ALLOW_BILLING_UPGRADE=false
UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false
UNITECARE_AI_ALLOW_MOCK_PROVIDER=false
UNITECARE_AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=false
UNITECARE_AI_DOCUMENT_UNDERSTANDING_MAX_SOURCE_CHARS=12000
UNITECARE_AI_DOCUMENT_UNDERSTANDING_TTL_HOURS=168
UNITECARE_AI_DOCUMENT_UNDERSTANDING_REGENERATION_COOLDOWN_SECONDS=10
```

## 5. Database & Schema Impact

**No new database migration was required.** Phase 6 reuses existing columns and tables:
- `field_submissions.ai_extraction_result` (`JSON`, nullable) — stores structured extracted fields and internal provenance under `_phase6_meta` (filtered out of editable UI rows).
- `field_submissions.domain_verification_data["ai_field_decisions"]` (`JSON`) — preserves human officer Accept / Save Edit / Reject decisions across AI regenerations.
- `needs_officer_audit_logs` — records PII-free `submission.ai_understanding_evaluated` audit events.

The single Alembic head remains `0022_ai_cluster_context_verification`.

## 6. API Contract & Client Integration

- **Endpoint:** `POST /api/v1/needs-officer/submissions/{submission_id}/understand`
  - Request (`SubmissionUnderstandRequest`): `{ document_kind: "field_report" | "ngo_document", attachment_id?: UUID, language_hint?: string }`
  - Response (`FieldSubmissionDetailResponse`): existing detail contract extended with optional `ai_understanding_state`, `ai_understanding_stale`, `ai_understanding_stale_reason`, and `ai_understanding_provenance`.
- **Shared API Client:** `client.needsOfficer.understandSubmission(submissionId, payload?)` (`packages/api-client/src/client.ts` and `types.ts`).
- **NGO Portal:** `NeedInvestigationWorkspace.tsx` + `officer-utils.ts` provide on-demand "Analyze Report / Document" / "Refresh Understanding" controls, honest state badges, stale warnings, conflicts/missing-field callouts, and preserve all existing per-field officer review buttons.
- **Android Impact:** No Android source changes were required. Android field-report submission and offline intake flows remain 100% compatible with the additive optional fields on `FieldSubmissionDetailResponse`; Needs Officer document investigation is an NGO Portal workflow.
