# UniteCare Phase 6 — Pre-Implementation NGO Document & Field-Report Understanding Audit

**Audit Date:** 2026-12-09  
**Repository:** `UniteCare-Team/UniteCare`  
**Base Commit:** `28b72cb9be17590ded577d94bb2da60df253f88e` (`main`, after PR #60, #61, #62, #63, and #64 merged)  
**Feature Branch:** `feature/phase-6-ngo-document-field-report-understanding`  
**Current Alembic Head (Pre-Phase 6):** `0022_ai_cluster_context_verification`  

---

## 1. Phase 1–5 Dependency Verification

Verified directly from Git and GitHub before editing any files:

- **PR #60 (Phase 1 — Unified AI Gateway Foundation):** `MERGED` (`d291bde1cbac916d105ffadf5c389f14e651e367`).
- **PR #61 (Phase 2 — Persistent AI Reliability & Provider Integration):** `MERGED` (`3bd277654e13db00c9e297e0c9d7513c441aefce`).
- **PR #62 (Phase 3 — Need Matching & AI Context Verification):** `MERGED` (`ae4370b8828928034bd088ad9ffc5efd2d977648`).
- **PR #63 (Phase 4 — Need Clustering & Group Context Verification):** `MERGED` (`c5a862505b7da9f9ff0d0fdf5d28a06fa6087fb0`).
- **PR #64 (Phase 5 — AI-Assisted Final Need Drafting & Submission Readiness):** `MERGED` (`28b72cb9be17590ded577d94bb2da60df253f88e`).

All Phase 1–5 commits are present in `main`. Phase 6 aligns directly with `docs/ai/AI_PHASE_ROADMAP.md` (Phase 6: *NGO Document & Field-Report Understanding*).

---

## 2. Existing Components Audited & Reused (No Duplication)

### 2.1 Existing AI Gateway Task Definitions (`backend/app/ai/`)
- **`TaskIdentifier.FIELD_REPORT_UNDERSTANDING` (`"field_report_understanding"`)** and **`TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING` (`"ngo_document_understanding"`)** are **already registered** in `backend/app/ai/enums.py`, `backend/app/ai/registry.py`, `backend/app/ai/schemas.py`, and `backend/app/ai/providers/mock.py`.
- **`TaskIdentifier.IMAGE_DOCUMENT_OCR` (`"image_document_ocr"`)** is already registered and routed through `UnifiedAIGateway`.
- **Pre-Phase 6 Gap:** Neither `FIELD_REPORT_UNDERSTANDING` nor `NGO_DOCUMENT_UNDERSTANDING` was yet wired into `FieldSubmission` review, lacked structured understanding readiness states (`understood_for_human_review`, `needs_clarification`, `conflicting_information`, `insufficient_or_unreadable`, `ocr_unavailable`, `privacy_blocked`, `ai_unavailable`, `stale_extraction`, `human_reviewed`), lacked evidence-grounding hallucination guards, and lacked the dedicated `UNITECARE_AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=false` feature flag.

### 2.2 Existing Field Intake Extraction & OCR (`backend/app/needs_officer/intake.py`)
- `extract_intake_fields()` already implements the safe layered flow:
  1. Deterministic text & PDF text-stream extraction (`_extract_text_from_pdf_bytes`).
  2. Local zero-cost Tesseract OCR (`_try_local_tesseract_ocr`).
  3. Optional external Vision OCR strictly via `UnifiedAIGateway` (`TaskIdentifier.IMAGE_DOCUMENT_OCR`), enforcing `ai_enabled`, `user_ai_assist_enabled`, privacy classification, quota, and cooldown.
  4. Deterministic field parsing without inventing missing facts.
- **Reuse Decision:** Phase 6 reuses `intake.py` helpers for reading uploaded text/PDF/image attachments and never introduces a duplicate OCR engine or direct provider call.

### 2.3 Existing FieldSubmission Persistence & Officer Review UI
- **`FieldSubmission.ai_extraction_result` (`JSON`, nullable)** already exists on `field_submissions` (`backend/app/needs_officer/models.py`) and is already serialized on `FieldSubmissionDetailResponse`.
- **`FieldSubmission.domain_verification_data.ai_field_decisions`** already persists per-field human officer `accepted | edited | rejected` decisions with `human_value`, `decided_by_name`, and `decided_at`, audited under `submission.ai_suggestion_reviewed`.
- **`FieldSubmission.original_submission_snapshot`** already preserves original submission content before any officer correction.
- **`apps/ngo-portal/src/components/officer/NeedInvestigationWorkspace.tsx`** already renders `submission.ai_extraction_result` alongside original source data with per-field Accept / Save Edit / Reject controls.
- **Migration Assessment:** Because `FieldSubmission.ai_extraction_result`, `FieldSubmission.domain_verification_data`, `FieldSubmission.original_submission_snapshot`, `needs_officer_audit_logs`, and `CommunityNeed.ai_provenance` already exist, **no new database migration is required for Phase 6**. The single Alembic head stays cleanly at `0022_ai_cluster_context_verification`.

### 2.4 Existing Related-Submission Matching & Phase 5 Draft Assistance
- `SubmissionSimilarityMatch` + Phase 3 `evaluate_match_eligibility()` (`backend/app/needs_officer/matching_verification.py`) already implement deterministic candidate retrieval plus task-specific `TaskIdentifier.NEED_MATCHING_VERIFICATION` verification.
- Phase 5 `assist_draft_with_gateway()` (`backend/app/needs_officer/draft_assistance.py`) already transforms selected `FieldSubmission` records into privacy-safe, evidence-grounded Need Drafts.
- **Pre-Phase 6 Integration Gap:**
  - `FieldSubmissionDetailResponse` did not expose live Phase 6 understanding state, staleness status, sanitized extraction provenance, or live Phase 3 eligibility-checked related submission suggestions in one officer review view.
  - Phase 5 `draft_assistance.py` did not yet incorporate officer-reviewed (accepted/edited, non-rejected, non-stale) Phase 6 extraction summaries when an officer explicitly selects those submissions for drafting.

### 2.5 Android Impact Assessment (`apps/android/`)
- Android consumes `POST /api/v1/needs-officer/intake/extract` for volunteer intake extraction and stores offline drafts via `apps/android/src/services/offlineReports.ts`.
- Needs Officer submission investigation and document understanding review occur in the restricted NGO Portal Needs Officer workspace.
- Because all Phase 6 additions to `@unitecare/api-client` (`FieldSubmissionDetail` optional fields and `needsOfficer.understandSubmission`) are strictly additive, **zero Android source changes are required** while preserving full compatibility (verified by running Android compatibility, autolinking, typecheck, and test suites).
