# UniteCare Phase 1 — Existing AI & Algorithmic Inventory Audit

**Audit Date:** 2026-12-09  
**Branch:** `unified_ai_gateway_foundation`  
**Scope:** Backend (`backend/app/`), Shared API Client (`packages/api-client/`), NGO Portal (`apps/ngo-portal/`), Platform Admin (`apps/platform-admin/`), Android App (`apps/android/`), Deployment (`render.yaml`, `docs/`).

---

## 1. Executive Summary

UniteCare currently has **two direct external AI provider integrations** (both calling Google Gemini REST endpoints directly via `urllib.request.urlopen`), **several deterministic / heuristic rule engines** labeled or surfaced alongside AI workflows, and **two client-side AI preference toggles** whose enforcement on the backend is incomplete.

Key findings from repository inspection:

1. **No centralized AI gateway exists today.** External HTTP calls to `generativelanguage.googleapis.com` live directly inside `backend/app/needs_officer/intake.py` (`_try_gemini_vision_ocr`) and `backend/app/needs_officer/matching.py` (`fetch_optional_embedding`). Neither goes through a shared gateway, task registry, capability check, cooldown/circuit-breaker, retry policy, or quota tracker.
2. **Client AI toggles are not enforced as backend execution gates:**
   - **NGO Portal (`apps/ngo-portal/src/lib/ai-preferences.ts`):** Defaults to `DEFAULT_PORTAL_AI_ASSIST_ENABLED = true` and persists solely to browser `localStorage` (`unitecare.ngo_portal.ai_assist_enabled.v1`). It is only checked in the UI (`NeedDraftEditor.tsx`) and does not sync to `worker_profiles.ai_assist_enabled` or check backend AI availability.
   - **Android (`apps/android/src/services/aiPreferences.ts` & `FieldReportForm.tsx`):** Defaults to `DEFAULT_AI_ASSIST_ENABLED = true`, persists per-user in `KeyValueStorage` (`unitecare.android.ai_assist_enabled.v1.<userId>`), and syncs best-effort to `PATCH /api/v1/members/me` (`worker_profiles.ai_assist_enabled`, server default `True` per migration `0018`). However, `POST /api/v1/needs-officer/intake/extract` does **not** verify `worker_profiles.ai_assist_enabled` or a global `AI_ENABLED` switch.
3. **Zero-billing / free-tier safeguards are ad-hoc:** `Settings` (`backend/app/core/config.py`) has `ai_provider` (default `"local"`), `ai_model` (`None`), `ai_embedding_model` (`"gemini-embedding-001"`), `semantic_matching_enabled` (`False`), `gemini_api_key` (`None`), and `ai_request_timeout_seconds` (`8.0`), plus hardcoded deprecated model blocklists. There are no explicit `AI_ENABLED`, `AI_ALLOW_PAID_MODELS=false`, `AI_ALLOW_BILLING_UPGRADE=false`, `AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false`, per-provider/per-task rate or token caps, or model allowlists.
4. **Algorithm + AI context verification rule gap:** `backend/app/needs_officer/matching.py` and `matching_worker.py` implement a 4-layer similarity engine (deterministic location/domain + fuzzy trigram + rare keywords + optional concept/embedding similarity) that automatically creates `SYSTEM_SUGGESTED` `AssessmentGroup` clusters and `SubmissionSimilarityMatch` records. There is **no** AI context-verification step between candidate generation and match suggestion today.
5. **Deterministic rule & flag engines are healthy and must be preserved:** Advisory review flags in `backend/app/needs/service.py` (`_compute_advisory_review_flags`, reused evidence SHA-256 checks) and NGO duplicate detection in `backend/app/onboarding/duplicate_detection.py` (`DuplicateDetectionEngine`) are purely deterministic and must not be replaced by AI.
6. **Schema placeholder found:** `FieldSubmission.ai_extraction_result` (`backend/app/needs_officer/models.py:332`) is defined in DB/schemas/UI (`NeedInvestigationWorkspace.tsx:1003`) and serialized in `FieldSubmissionDetailResponse`, but nothing in `create_field_submission` currently writes to it (it remains `None`; `intake_provenance` is stored instead).

---

## 2. Comprehensive Feature & Integration Inventory

| Feature/Task | Current Location | Current Status | Existing Provider/Model | Toggle/Flag | Risk/Gap | Phase |
|---|---|---|---|---|---|---|
| **Volunteer Field Intake Extraction (Text / PDF / Image OCR)** | `backend/app/needs_officer/intake.py` (`extract_intake_fields`, `_try_gemini_vision_ocr`, `_try_local_tesseract_ocr`, `_extract_text_from_pdf_bytes`); `backend/app/api/v1/needs_officer.py:292` (`POST /intake/extract`) | **Implemented** (deterministic text/PDF + local Tesseract + optional Gemini Vision REST call) | Local regex/PDF + optional `tesseract` CLI + optional Gemini `generateContent` (`UNITECARE_AI_PROVIDER=gemini`, `UNITECARE_AI_MODEL`) | `UNITECARE_AI_PROVIDER` (default `"local"`), `UNITECARE_AI_MODEL`, `GEMINI_API_KEY`; client UI toggle in `FieldReportForm.tsx` | Direct `urllib.request` call bypasses any gateway, cooldown, retry, or quota tracking; sends raw image/PDF bytes without pre-send privacy policy check or global `AI_ENABLED` kill switch; `POST /intake/extract` ignores `worker_profiles.ai_assist_enabled`. | Phase 1 (gateway boundary & kill switch) + Phase 2 / 5 (adapter & structured doc task) |
| **Semantic Similarity Embeddings for Field Submissions** | `backend/app/needs_officer/matching.py:491` (`fetch_optional_embedding`, `scrub_pii_for_embedding`); `matching_worker.py:392`; `backend/app/api/v1/needs_officer.py:988` (`/matching/status`) | **Implemented** (optional layer inside 4-layer similarity engine; disabled by default) | Optional Gemini `embedContent` (`ai_embedding_model="gemini-embedding-001"`) + local concept taxonomy | `UNITECARE_SEMANTIC_MATCHING_ENABLED` (default `False`), `UNITECARE_AI_PROVIDER` (default `"local"`), `UNITECARE_AI_EMBEDDING_MODEL`, `GEMINI_API_KEY` | Direct `urllib.request` call; no cooldown/circuit breaker on HTTP 429/5xx; no token/request accounting; PII scrubbing is regex-only (phone/email/12-digit ID) without centralized data classification. | Phase 1 (gateway & cooldown) + Phase 2 / 3 |
| **AI-Assisted Need Draft Synthesis** | `backend/app/needs_officer/service.py:5042` (`assist_need_draft_with_ai`), `:4388` (`generate_draft_from_finalized_group`); `backend/app/api/v1/needs_officer.py:1071` (`POST /drafts/assist`), `:945` (`POST /groups/{id}/generate-draft`) | **Partially implemented** (deterministic local synthesis labeled `assistive_local_synthesis`; no LLM call) | None (deterministic Python aggregation over non-PII submission fields) | NGO Portal `localStorage` key `unitecare.ngo_portal.ai_assist_enabled.v1` (`DEFAULT_PORTAL_AI_ASSIST_ENABLED=true`) | Endpoint responds even when user toggled AI Assist OFF in portal or `AI_ENABLED=false`; no LLM-backed summarization/drafting routed through gateway yet. | Phase 1 (audit & preference contract) + Phase 5 (field-report summarization task) |
| **Need Matching & Context Verification** | `backend/app/needs_officer/matching.py`, `matching_worker.py` (`evaluate_submission_pair`, `process_submission_matching`) | **Partially implemented** (4-layer deterministic/trigram/keyword + optional embedding candidate scoring; **no AI context verification**) | None for verification (uses deterministic scoring + optional `gemini-embedding-001`) | `UNITECARE_SEMANTIC_MATCHING_ENABLED` (default `False`), `similarity_*` weights/thresholds in `Settings` | Violates target rule if treated as final match authority without AI context verification; currently outputs `SimilarityMatchItem` and `SYSTEM_SUGGESTED` clusters awaiting human review, without an AI context-verification step returning `supported`/`unsupported`/`insufficient_context`/`conflicting_context`/`needs_human_review`. | Phase 1 (task registry contract) + Phase 3 (AI context verification) |
| **Need Clustering & Group Formation** | `backend/app/needs_officer/matching_worker.py:268` (`_upsert_suggested_cluster`), `AssessmentGroup` (`group_origin=SYSTEM_SUGGESTED`) | **Partially implemented** (deterministic pair-driven cluster creation; no AI group context verification) | None | Same as Need Matching | Group cohesion/conflicts are derived solely from deterministic pair scores and field equality; needs AI group context-verification task in later phase. | Phase 1 (task registry contract) + Phase 4 (group context verification) |
| **Field Submission `ai_extraction_result` Display & Storage** | `backend/app/needs_officer/models.py:332`, `schemas.py:590`, `service.py:2045`; `NeedInvestigationWorkspace.tsx:1003` | **Placeholder** (DB column, API field, and UI panel exist, but backend never populates `ai_extraction_result`) | None | None | UI renders `ai-suggestions-panel` when non-null, but `create_field_submission` only persists `intake_provenance`. | Phase 5 |
| **AI Provenance Tracking (`ai_provenance` / `intake_provenance`)** | `backend/app/needs/models.py:287`, `needs/service.py:158` (`_sanitize_ai_provenance`), `needs_officer/service.py:315`, `needs_officer/models.py` (`intake_provenance`) | **Implemented** (JSON provenance persisted separately from authoritative need fields) | N/A (metadata) | N/A | `needs/service.py:_sanitize_ai_provenance` uses a narrow allowlist (`source`, `model`, `used_ai`, `prefilled_fields`, `uncertain_fields`, `extracted_at`), while `needs_officer` stores richer dicts. Must stay separated from authoritative data. | Phase 1 (preserve) |
| **NGO Portal AI Assistance Preference** | `apps/ngo-portal/src/lib/ai-preferences.ts`, `NeedDraftEditor.tsx:135,679-760` | **Implemented (local-only)** | N/A (UI preference) | `localStorage` (`unitecare.ngo_portal.ai_assist_enabled.v1`), defaults `true` | Not persisted to backend `worker_profiles.ai_assist_enabled`; not enforced on backend endpoints (`POST /drafts/assist`); does not reflect backend `AI_ENABLED` status. | Phase 1 (document & minimal safe alignment) |
| **Android Centralized AI Preference** | `apps/android/src/services/aiPreferences.ts`, `capabilities.ts:335`, `FieldReportForm.tsx:135-157,804-816`; `backend/app/members/models.py:347`, `service.py:533-745`, migration `0018` | **Implemented** (client storage + synced to `worker_profiles.ai_assist_enabled`, default `True`) | N/A (user preference) | `worker_profiles.ai_assist_enabled` (DB default `true`), local `KeyValueStorage` | Backend `POST /intake/extract` does not inspect user's `ai_assist_enabled` or backend `AI_ENABLED`; offline reports store `intakeProvenance`. | Phase 1 (document & backend availability check) |
| **Deterministic Advisory Review Flags (Independent Reports)** | `backend/app/needs/service.py:790-899` (`_compute_advisory_review_flags`), `:1150` (`has_reused_evidence_checksum`) | **Implemented (Non-AI deterministic)** | None (pure deterministic rules) | Always active for independent reporters | Must **not** be deleted or replaced by AI; only advisory, human reviewers remain authoritative. | Preserve as-is |
| **Deterministic Duplicate NGO Detection** | `backend/app/onboarding/duplicate_detection.py` (`DuplicateDetectionEngine`) | **Implemented (Non-AI deterministic)** | None (normalized string/phone/reg matching) | Always active on NGO onboarding | Must **not** be replaced by AI; human Platform Admin review remains authoritative. | Preserve as-is |
| **Server-Side Document Format/Magic-Byte Validation** | `backend/app/onboarding/document_validation.py` | **Implemented (Non-AI deterministic)** | None | Always active | Preserve as-is; reusable before multimodal document AI calls. | Preserve as-is |
| **NGO Document Understanding (Compliance / KYC Verification Support)** | Not present (files validated/stored in `onboarding/` and `volunteers/` without content analysis) | **Not found / Planned** | None | None | Future AI assistance only (extraction/summary); never auto-approves or verifies legal identity. | Phase 1 (task definition) + Phase 5 |
| **Inventory Assistance & Resource Planning** | Not present (`CommunityNeed.required_resources` is manual JSON; `assist_need_draft_with_ai` uses min reported counts) | **Not found / Planned** | None | None | Needs dedicated task schema and non-authoritative recommendation flow. | Phase 1 (task definition) + Phase 6 |
| **Multilingual Translation (EN/HI/BN & Field Reports)** | Static i18n dictionaries only (`packages/api-client/src/i18n.ts`, `apps/android/src/localization/i18n.ts`, `SAFE_PLACE_REPLACEMENTS` in `matching.py`) | **Not found / Planned** (for dynamic AI translation) | None | None | Requires PII minimization before external translation and task-specific schema. | Phase 1 (task definition) + Phase 7 |
| **Audio / Speech Field Report Processing** | Not present | **Not found / Planned** | None | None | Requires multimodal audio capability check and provider compatibility verification. | Phase 1 (capability interface) + Phase 7 |
| **Unified AI Gateway, Task Registry, Quota & Cooldown** | Not present (being introduced in Phase 1 under `backend/app/ai/`) | **Planned -> Phase 1** | Mock provider + adapter interface | `UNITECARE_AI_ENABLED`, `UNITECARE_AI_ALLOW_PAID_MODELS=false`, etc. | Core deliverable of Phase 1. | Phase 1 |

---

## 3. Existing AI Configuration, Storage & Endpoints Mapped

### 3.1 Backend Configuration (`backend/app/core/config.py`)
Existing environment variables found in `Settings` (lines 397–445):
- `UNITECARE_AI_PROVIDER` / `AI_PROVIDER` (default `"local"`)
- `UNITECARE_AI_MODEL` / `AI_MODEL` (default `None`)
- `UNITECARE_AI_EMBEDDING_MODEL` / `AI_EMBEDDING_MODEL` (default `"gemini-embedding-001"`)
- `UNITECARE_AI_EMBEDDING_DIM` / `AI_EMBEDDING_OUTPUT_DIMENSIONALITY` (default `768`)
- `UNITECARE_SEMANTIC_MATCHING_ENABLED` / `SEMANTIC_MATCHING_ENABLED` (default `False`)
- `GEMINI_API_KEY` / `UNITECARE_GEMINI_API_KEY` (default `None`, `exclude=True`, `repr=False`)
- `ai_request_timeout_seconds` (default `8.0`, `ge=1.0`, `le=30.0`)
- `similarity_*` weights, thresholds, window, and reconciliation interval (`similarity_time_window_days=30`, `similarity_high_threshold=0.68`, `similarity_possible_threshold=0.42`, etc.)

Notice: `render.yaml` does **not** set any `GEMINI_API_KEY` or `UNITECARE_AI_PROVIDER`, so staging/production defaults to `ai_provider="local"` and `semantic_matching_enabled=False`.

### 3.2 Database Columns & Tables Related to AI
- `worker_profiles.ai_assist_enabled` (Boolean, server default `true`, added in `backend/migrations/versions/0018_reporter_distribution_verification_pool.py`).
- `community_needs.ai_provenance` (JSON, nullable, in `backend/app/needs/models.py:287`).
- `field_submissions.ai_extraction_result` (JSON, nullable, in `backend/app/needs_officer/models.py:332` — currently unpopulated).
- `field_submissions.intake_provenance` (JSON, nullable, in `backend/app/needs_officer/models.py`).
- `field_submissions.normalized_matching_data` (JSON, nullable — stores non-PII normalized text, keywords, semantic concepts, and optional embedding vector).
- `field_submissions.matching_status`, `matching_updated_at`
- `assessment_groups.group_origin` (`SYSTEM_SUGGESTED` vs `OFFICER_CREATED`), `similarity_summary`
- `submission_similarity_matches` table (pairwise scores, `confidence_band`, `layer_scores`, `explanations`, `conflicts`, `decision_state`).
- `similarity_matching_jobs` table (PostgreSQL-backed job queue with `idempotency_key`, `attempts`, `max_attempts`).

### 3.3 Existing Logging, Audit, Rate-Limiting, and Testing Patterns
- **Logging:** `backend/app/core/logging.py` (`configure_logging`, `SensitiveDataFormatter`, `SensitiveDataFilter`, `redact_sensitive_data`) automatically masks URLs with passwords, `Bearer` tokens, and `api_key`/`secret`/`token`/`password` key-value pairs.
- **Exception Handling:** `backend/app/core/exceptions.py` registers FastAPI exception handlers and sanitizes credentials and phone numbers (`_mask_phone_in_text`, `_sanitize_text`).
- **Rate Limiting:** `backend/app/auth/rate_limit.py` uses PostgreSQL-backed sliding windows for auth endpoints; no AI rate limiting or quota accounting exists yet.
- **Backend Tests:** `pytest` + `httpx` + SQLite in-memory / PostgreSQL tests under `backend/tests/`. Existing tests do not make real external AI API calls (mocking/monkeypatching or testing local deterministic paths).
- **Frontend/Mobile Tests:** Node/tsx/Vitest or custom test runners in `apps/ngo-portal/src/*.test.ts(x)`, `apps/android/src/tests/*.test.ts`, `packages/api-client/src/*.test.ts`, and Playwright E2E in `tests/e2e/`.

---

## 4. Key Gaps Addressed in Phase 1 vs. Deferred Phases

1. **Addressed in Phase 1:**
   - Introduce `backend/app/ai/` Unified AI Gateway inside the FastAPI modular monolith (no microservices, no Docker, no mandatory Redis).
   - Define task-specific AI clusters (`TaskRegistry`), multimodal capability metadata (`Modality`, `CapabilityProfile`), and compatibility verification.
   - Establish the `need_matching_verification` and `need_clustering_verification` task contracts enforcing the **Algorithm + AI Context Verification** rule (deterministic candidates cannot be published as AI-supported matches without structured context verification returning `supported | unsupported | insufficient_context | conflicting_context | needs_human_review`, and mock/fallback bypasses are forbidden in production).
   - Implement strict zero-billing & free-tier controls (`ai_enabled=False` by default, `ai_allow_paid_models=False`, `ai_allow_billing_upgrade=False`, `ai_allow_automatic_credit_purchase=False`, explicit model allowlists, per-provider/per-task limits).
   - Implement privacy boundary & data minimization (`DataClassification`, PII redaction/rejection before external calls, no raw prompt/body logging).
   - Implement timeout, bounded retry, cooldown/circuit-breaker, lightweight usage accounting, and deterministic `MockAIProvider`.
   - Expose read-only backend AI gateway availability/status metadata (and safe integration hooks) without enabling external AI in production or breaking manual workflows.
2. **Deferred to Phases 2–7:**
   - Live external HTTP adapters for NVIDIA NIM, Groq, Cloudflare Workers AI, OpenRouter free tier, and migrating existing Gemini calls behind the gateway (Phase 2).
   - Activating AI context verification on Need Matching and Clustering pipelines (Phases 3–4).
   - Document/OCR/Field Report LLM extraction and `ai_extraction_result` population (Phase 5).
   - Inventory assistance, multilingual translation, and audio/speech tasks (Phases 6–7).
