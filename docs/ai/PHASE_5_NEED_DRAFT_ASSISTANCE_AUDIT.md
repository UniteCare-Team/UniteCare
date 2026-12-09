# UniteCare Phase 5 — Pre-Implementation Need Draft Assistance & Submission Readiness Audit

**Audit Date:** 2026-12-09  
**Repository:** `UniteCare-Team/UniteCare`  
**Base Commit:** `c5a862505b7da9f9ff0d0fdf5d28a06fa6087fb0` (`main`, after PR #60, #61, #62, and #63 merged)  
**Feature Branch:** `feature/phase-5-ai-assisted-need-drafting`  
**Current Alembic Head (Pre-Phase 5):** `0022_ai_cluster_context_verification`  

---

## 1. Phase 1–4 Dependency Verification

Verified directly from Git and GitHub before editing any files:

- **PR #60 (Phase 1 — Unified AI Gateway Foundation):** Merged into `main` (`d291bde1cbac916d105ffadf5c389f14e651e367`).
- **PR #61 (Phase 2 — Persistent AI Reliability & Provider Integration):** Merged into `main` (`3bd277654e13db00c9e297e0c9d7513c441aefce`).
- **PR #62 (Phase 3 — Need Matching & AI Context Verification):** Merged into `main` (`ae4370b8828928034bd088ad9ffc5efd2d977648`).
- **PR #63 (Phase 4 — Need Clustering & Group Context Verification):** Merged into `main` (`c5a862505b7da9f9ff0d0fdf5d28a06fa6087fb0`).

All Phase 1–4 commits are present in `main`.

---

## 2. Roadmap Alignment & Documented Scope Reconciliation

`docs/ai/AI_PHASE_ROADMAP.md` previously outlined Phase 5 as *"NGO Document & Field-Report Understanding"* (mentioning optional `POST /api/v1/needs-officer/drafts/assist` enhancement alongside `intake/extract` and `ngo_document_understanding`).

The current Phase 5 implementation directive explicitly prioritizes **AI-Assisted Final Need Drafting & Submission Readiness** (`TaskIdentifier.NEED_DRAFT_ASSISTANCE`), building directly on the existing `POST /api/v1/needs-officer/drafts/assist` synthesis flow, `NeedDraftEditor.tsx`, and Phases 1–4 gateway/matching/clustering foundations.

**Reconciliation:**
- Phase 5 implements **AI-Assisted Final Need Drafting & Submission Readiness** completely without redefining or deleting previously planned document/field-report understanding capabilities.
- `docs/ai/AI_PHASE_ROADMAP.md` is updated transparently to record Phase 5 as *AI-Assisted Final Need Drafting & Submission Readiness* and preserve *NGO Document & Field-Report Understanding* as a subsequent roadmap phase so no planned work is silently dropped.

---

## 3. Existing Workflow Map (Pre-Phase 5)

```text
Volunteer / Reporter Submission (Android or NGO Portal)
  -> Field Intake Extraction (backend/app/needs_officer/intake.py — deterministic regex/PDF/Tesseract + optional gateway Gemini OCR)
  -> FieldSubmission (field_submissions)
  -> Deterministic Matching & AssessmentGroup Clustering (matching_worker.py + Phase 3/4 verifiers)
  -> Deterministic Need Draft Synthesis (POST /api/v1/needs-officer/drafts/assist -> assist_need_draft_with_ai)
  -> NeedDraftEditor.tsx (NGO Portal /officer/drafts/new and /officer/drafts/[id])
  -> Explicit Human Review Modal + Confirmation Checkbox -> POST /api/v1/needs-officer/drafts/{id}/submit
```

### 3.1 Existing Backend Components Reused
- **`backend/app/needs_officer/service.py` — `assist_need_draft_with_ai()`:**
  - Enforces authentication, `enforce_unrestricted`, `enforce_officer_workspace_access`, and `enforce_entity_scope` (organization + branch) on both `AssessmentGroup` and every `FieldSubmission`.
  - Excludes duplicate and `kept_separate` links automatically.
  - Performs deterministic non-PII local synthesis (dominant category, highest urgency, conservative resource baseline without summing conflicting family/people counts, unverified report warnings, pending duplicate warnings, `AiSourceReportReference` list).
  - Resolves canonical `worker_profiles.ai_assist_enabled` via `resolve_user_ai_assist_enabled()`.
  - Records `draft.ai_assisted` audit log.
  - **Pre-Phase 5 Gap:** Never invoked `UnifiedAIGateway` (`external_ai_used` was hardcoded `False`), lacked a dedicated `TaskIdentifier.NEED_DRAFT_ASSISTANCE` task contract, lacked readiness-state classification (`ready_for_human_review`, `needs_clarification`, `conflicting_source_information`, `insufficient_evidence`, `ai_unavailable`, `stale_draft`, `human_edited`, `human_submitted`), lacked hallucination/evidence-grounding validation, lacked source fingerprinting and staleness detection, and lacked regeneration cooldown limits.
- **`backend/app/needs/models.py` — `CommunityNeed.ai_provenance` (`JSON`, nullable):**
  - Already exists on `community_needs` and is sanitized via `_sanitize_ai_provenance()` on create/update/detail responses.
  - **Migration Assessment:** Because `CommunityNeed.ai_provenance` already stores structured, sanitized provenance metadata on Need Drafts and `needs_officer_audit_logs` already tracks all draft actions, **no new database migration is required for Phase 5**. The single Alembic head remains cleanly at `0022_ai_cluster_context_verification`.
- **`backend/app/needs_officer/intake.py`:**
  - Already routes optional Gemini OCR through `UnifiedAIGateway` (`TaskIdentifier.IMAGE_DOCUMENT_OCR`) with deterministic baseline first; preserved intact.
- **`backend/app/ai/`:**
  - Reuses `UnifiedAIGateway`, `TaskRegistry`, `ModelRegistry`, `PrivacyPolicyEnforcer`, `redact_pii_and_secrets`, persistent PostgreSQL quota accounting (`ai_quota_counters`, `ai_usage_events`), persistent cooldowns (`ai_provider_cooldowns`), zero-billing policy enforcement, and `GET /api/v1/ai/status`.

### 3.2 Existing NGO Portal UI (`apps/ngo-portal/src/components/officer/NeedDraftEditor.tsx`)
- Already provides server-backed `AI Assist: ON/OFF` toggle (`worker_profiles.ai_assist_enabled`), `Assist with AI` trigger button, `ai-suggestion-warnings` panel, editable fields, and a mandatory human confirmation checkbox before submitting for approval.
- **Pre-Phase 5 Gap:**
  - `handleAssistWithAi()` blindly overwrote form state (`title`, `description`, `category`, `urgency`, `requiredResources`) even when the officer had already edited the draft.
  - No explicit "Reject AI Suggestion" or side-by-side compare/apply workflow for regeneration.
  - Did not distinguish `ai_disabled` vs `ai_unavailable` vs `quota_exhausted`/`cooldown_active` vs `ai_generated`, nor display structured readiness states (`stale_draft`, `conflicting_source_information`, `needs_clarification`, `insufficient_evidence`, `human_edited`, `ready_for_human_review`).

### 3.3 Android Impact Assessment (`apps/android/`)
- Inspected all references across `apps/android/src/`: Android only sends optional `ai_provenance: record.intakeProvenance ?? null` in `apps/android/src/services/offlineReports.ts` for field-report intake provenance and does not call `POST /api/v1/needs-officer/drafts/assist` (Need Draft authoring is an NGO Portal Needs Officer workspace workflow).
- Because all Phase 5 additions to `@unitecare/api-client` (`NeedDraftAiAssistRequest`, `NeedDraftAiAssistResponse`, `NeedDraftDetail`) are strictly additive and optional, Android remains 100% compatible with zero Android source changes required. Android compatibility, typecheck, and test suites will still be verified.
