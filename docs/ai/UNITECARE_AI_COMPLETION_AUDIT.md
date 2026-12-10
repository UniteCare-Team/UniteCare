# UniteCare AI Completion Audit, Provider Configuration & Manual Validation Plan

**Audit Date:** 2026-12-10 (Updated Post-PR #68 & Post-MT-01–MT-05 Stabilization)  
**Authoritative Repository:** `UniteCare-Team/UniteCare` (shared Linux SSH development environment, `/workspace/UniteCare`)  
**Audited Baseline Commit:** `main` @ `bfba7d0a9e5c84d27d25d417cd335444d7c965cb` (PR #68 merged; stabilization branch `fix/post-mt-manual-workflow-stabilization`)  
**Scope:** Independent source-code, configuration, test, CI, and documentation audit of Phases 1–8 plus post-MT-01–MT-05 manual workflow stabilization prior to any live external provider enablement or Phase 9 work.

> **Status Legend Used Throughout This Audit:**
> - **Verified complete** — implementation and automated/local evidence inspected directly in source code
> - **Implemented, not live-tested** — source code and offline mocked tests exist, but no real external provider or deployed website test has been executed
> - **Partially implemented** — core implementation exists, but concrete bugs, wiring gaps, or scope gaps remain
> - **Blocked** — requires external account, provider credential, deployment setting, or human team decision
> - **Deferred** — intentionally not implemented yet
> - **Not found** — implementation could not be located

---

## 1. Repository State

- **Authoritative Branch & Commit:** `main` at `bfba7d0a9e5c84d27d25d417cd335444d7c965cb` (`Merge pull request #68 from UniteCare-Team/fix/ai-pre-live-stabilization`, fixing `BUG-1`–`BUG-4` with 5/5 CI checks green).
- **Post-MT Stabilization Branch:** `fix/post-mt-manual-workflow-stabilization` branched directly from `origin/main` (`bfba7d0a9e5c84d27d25d417cd335444d7c965cb`).
- **Alembic Migration Head:** Single coherent head — `0022_ai_cluster_context_verification` (`0020_ai_gateway_persistent_accounting` → `0021_ai_matching_context_verification` → `0022_ai_cluster_context_verification`). Zero new migrations added in PR #68 or the MT-05 stabilization branch (`CommunityNeed.pin_code` already existed in schema).
- **Key Implementation Directories & Files Confirmed in `main`:**
  - Gateway core: `backend/app/ai/` (`enums.py`, `schemas.py`, `registry.py`, `gateway.py`, `privacy.py`, `accounting.py`, `persistence.py`, `models.py`, `dependencies.py`, `exceptions.py`)
  - Provider adapters: `backend/app/ai/providers/` (`base.py`, `openai_compatible.py`, `groq.py`, `nvidia_nim.py`, `openrouter.py`, `cloudflare.py`, `gemini.py`, `mock.py`)
  - AI status route: `backend/app/api/v1/ai.py` (`GET /api/v1/ai/status`)
  - Task services: `backend/app/needs_officer/` (`intake.py`, `matching.py`, `matching_worker.py`, `matching_verification.py`, `clustering_verification.py`, `draft_assistance.py`, `document_understanding.py`, `catalog.py`, `inventory_assistance.py`, `multilingual.py`, `service.py`, `schemas.py`)
  - Needs Officer API routes: `backend/app/api/v1/needs_officer.py`
  - Configuration: `backend/app/core/config.py`, `backend/.env.example`, `render.yaml`
  - Shared API client: `packages/api-client/src/types.ts`, `client.ts`, `client.test.ts`
  - NGO Portal UI: `apps/ngo-portal/src/components/officer/` (`NeedInvestigationWorkspace.tsx`, `NeedDraftEditor.tsx`, `WorkOrderPane.tsx`, `InventoryAssistancePanel.tsx`, `MultilingualTranslationPanel.tsx`, `officer-utils.ts`)
  - Offline AI tests: `backend/tests/test_ai*.py` (8 files, 97 tests) and `apps/ngo-portal/src/phase{4,5,6,7,8}-*.test.tsx` (5 files, 17 tests)
  - Documentation: `docs/ai/` (29 markdown documents)

### Contradictions Identified Between Reports and Actual Merged State
1. `docs/ai/PHASE_5_COMPLETION_REPORT.md`, `PHASE_6_COMPLETION_REPORT.md`, `PHASE_7_COMPLETION_REPORT.md`, and `PHASE_8_COMPLETION_REPORT.md` still stated their PRs (#64, #65, #66, #67) were `OPEN / NOT MERGED`, whereas GitHub confirms all four were merged into `main` on 2026-12-09.
2. `docs/ai/AI_PROVIDER_CONFIGURATION.md` (Phase 2) documented `AI_REQUEST_TIMEOUT_SECONDS` as an alias for `UNITECARE_AI_REQUEST_TIMEOUT_SECONDS`, but `backend/app/core/config.py:933` defines no `AliasChoices` for `ai_request_timeout_seconds` (only `UNITECARE_AI_REQUEST_TIMEOUT_SECONDS` is accepted via `env_prefix="UNITECARE_"`). It also referenced only migration `0020` instead of `0020–0022` and omitted Phase 3–8 feature flags.
3. `docs/ai/PHASE_8_COMPLETION_REPORT.md` marked Phase 8 translation endpoints as tested offline, yet `backend/app/needs_officer/multilingual.py:707` contains a positional-argument bug (`resolve_ai_gateway(session, cfg)`) that crashes live requests when no mock gateway is injected (see Section 11, **BUG-1**).

---

## 2. AI Phases Verified Against `main`

| Phase | PR & Merge Commit | Merged At (UTC) | Source Verified | Audit Status | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Phase 1** — AI Gateway Foundation | PR #60 (`d291bde1`) | 2026-12-09 11:04:53Z | Yes (`backend/app/ai/`) | **Verified complete** | Offline gateway, task/model registries, privacy enforcer, mock provider, zero-billing defaults |
| **Phase 2** — Persistent Reliability & Providers | PR #61 (`3bd27765`) | 2026-12-09 11:34:23Z | Yes (`persistence.py`, `providers/*.py`, mig `0020`) | **Implemented, not live-tested** | Persistent PostgreSQL quota/cooldown + 5 external provider adapters implemented; **0 live external provider HTTP calls executed** |
| **Phase 3** — Need Matching Context Verification | PR #62 (`ae4370b8`) | 2026-12-09 11:59:42Z | Yes (`matching_verification.py`, mig `0021`) | **Implemented, not live-tested** | Deterministic candidate vs AI-supported policy enforced; disabled by default (`UNITECARE_AI_MATCHING_VERIFICATION_ENABLED=false`) |
| **Phase 4** — Need Clustering Context Verification | PR #63 (`c5a86250`) | 2026-12-09 12:34:17Z | Yes (`clustering_verification.py`, mig `0022`) | **Implemented, not live-tested** | Full-group verification + officer confirm/reject; disabled by default (`UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED=false`) |
| **Phase 5** — AI-Assisted Final Need Drafting | PR #64 (`28b72cb9`) | 2026-12-09 13:00:52Z | Yes (`draft_assistance.py`, `NeedDraftEditor.tsx`) | **Implemented, not live-tested** | Grounding guards, edit preservation, staleness, human confirmation; disabled by default (`UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=false`) |
| **Phase 6** — NGO Document & Field-Report Understanding | PR #65 (`1fb0fc9e`) | 2026-12-09 13:40:49Z | Yes (`document_understanding.py`, `NeedInvestigationWorkspace.tsx`) | **Implemented, not live-tested** | Needs Officer report/attachment understanding + Phase 5 bridge; Platform Admin NGO doc UI not wired; disabled by default |
| **Phase 7** — Inventory Assistance | PR #66 (`956eab09`) | 2026-12-09 14:20:01Z | Yes (`catalog.py`, `inventory_assistance.py`, `InventoryAssistancePanel.tsx`) | **Implemented, not live-tested** | Catalog-grounded only (`stock_verified=False`; no live warehouse ledger exists); disabled by default |
| **Phase 8** — Multilingual & Multimodal Expansion | PR #67 (`cd78de0a`) | 2026-12-09 14:56:48Z | Yes (`multilingual.py`, `MultilingualTranslationPanel.tsx`) | **Implemented, not live-tested** | `BUG-1` (`resolve_ai_gateway` positional crash) fixed on `fix/ai-pre-live-stabilization` with offline regression tests; live translation remains untested; frontend language list still hardcoded (`BUG-5`); **Audio/Speech explicitly Deferred** |

---

## 3. Complete AI Task Inventory (Exact Identifiers from `backend/app/ai/enums.py`)

All 11 registered `TaskIdentifier` values in `backend/app/ai/registry.py`:

| # | Exact `TaskIdentifier` | Purpose | Service / Module | API Endpoint | Frontend UI | Default Primary → Fallbacks (`allowed_providers`) | Privacy Class | Human Review | Automated Offline Tests | Default State (Prod) | Live Provider Tested? | Audit Status & Remaining Work |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `need_matching_verification` | Independently verify context compatibility between deterministic candidate submission pairs | `backend/app/needs_officer/matching_verification.py`, `matching_worker.py` | `POST /api/v1/needs-officer/matches/{match_id}/verify` | NGO Portal submission similarity match cards (`NeedInvestigationWorkspace.tsx`) | `llama-3.3-70b-versatile` → `meta/llama-3.1-8b-instruct`, `meta-llama/llama-3.3-70b-instruct:free`, mock (`groq`, `nvidia_nim`, `openrouter`, `mock`) | `minimized_non_pii` | Required (`True`) | 8 backend tests (`test_ai_phase3_*`) + API client | **Disabled** (`AI_ENABLED=false` & `AI_MATCHING_VERIFICATION_ENABLED=false`) | **No** | **Implemented, not live-tested** — sync flag into `/ai/status` (`BUG-2`); run live test |
| 2 | `need_clustering_verification` | Verify full-group cohesion & conflicts across candidate `AssessmentGroup` members | `backend/app/needs_officer/clustering_verification.py`, `matching_worker.py` | `POST /api/v1/needs-officer/groups/{group_id}/verify` (+ `/review`) | NGO Portal Assessment Groups UI (`phase4-cluster-verification.test.tsx`) | `llama-3.3-70b-versatile` → `meta/llama-3.1-8b-instruct`, mock (`groq`, `nvidia_nim`, `openrouter`, `mock`) | `minimized_non_pii` | Required (`True`) | 18 backend tests (`test_ai_phase4_*`) + 3 portal tests | **Disabled** (`AI_ENABLED=false` & `AI_CLUSTER_VERIFICATION_ENABLED=false`) | **No** | **Implemented, not live-tested** — missing OpenRouter model in fallback list (`BUG-3`); sync `/ai/status` (`BUG-2`); run live test |
| 3 | `need_draft_assistance` | Improve clarity, structure, missing-field & conflict detection for Need Drafts | `backend/app/needs_officer/draft_assistance.py` | `POST /api/v1/needs-officer/drafts/assist` | NGO Portal `NeedDraftEditor.tsx` (`phase5-need-draft-assistance.test.tsx`) | `llama-3.3-70b-versatile` → `meta/llama-3.1-8b-instruct`, mock (`groq`, `nvidia_nim`, `openrouter`, `mock`) | `minimized_non_pii` | Required (`True`) | 6 backend tests (`test_ai_phase5_*`) + 4 portal tests | **Disabled** (`AI_ENABLED=false` & `AI_NEED_DRAFT_ASSISTANCE_ENABLED=false`) | **No** | **Implemented, not live-tested** — missing OpenRouter fallback (`BUG-3`); sync `/ai/status` (`BUG-2`); run live test |
| 4 | `ngo_document_understanding` | Structured extraction from supporting NGO documents / scans | `backend/app/needs_officer/document_understanding.py` | `POST /api/v1/needs-officer/submissions/{submission_id}/understand` (`document_kind="ngo_document"`) | NGO Portal `NeedInvestigationWorkspace.tsx` (note: UI button sends `field_report`; no Platform Admin UI caller yet) | `gemini-2.5-flash` → `meta/llama-3.1-8b-instruct`, mock vision/text (`gemini`, `groq`, `nvidia_nim`, `openrouter`, `mock`) | `minimized_non_pii` | Required (`True`) | Covered in 16 backend tests (`test_ai_phase6_*`) + 4 portal tests | **Disabled** (`AI_ENABLED=false` & `AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=false`) | **No** | **Partially implemented** — no Groq/OpenRouter fallback in `registry.py` (`BUG-3`); UI button only triggers `field_report` (no per-attachment `ngo_document` trigger yet); `registry.py` purpose text still mentions Platform Admins |
| 5 | `field_report_understanding` | Structure field worker observations into editable review suggestions | `backend/app/needs_officer/document_understanding.py` | `POST /api/v1/needs-officer/submissions/{submission_id}/understand` (`document_kind="field_report"`) | NGO Portal `NeedInvestigationWorkspace.tsx` (`submission-run-understanding-btn`) | `gemini-2.5-flash` → `llama-3.3-70b-versatile`, mock vision/text (`gemini`, `groq`, `nvidia_nim`, `openrouter`, `mock`) | `minimized_non_pii` | Required (`True`) | 16 backend tests (`test_ai_phase6_*`) + 4 portal tests | **Disabled** (`AI_ENABLED=false` & `AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=false`) | **No** | **Implemented, not live-tested** — no NVIDIA NIM/OpenRouter fallback in `registry.py` (`BUG-3`); sync `/ai/status` (`BUG-2`); run live test |
| 6 | `inventory_assistance` | Suggest verified catalog resource items/kits without inventing stock balances | `backend/app/needs_officer/inventory_assistance.py`, `catalog.py` | `POST /api/v1/needs-officer/inventory/recommend` (+ `GET /reference/inventory-catalog`) | NGO Portal `InventoryAssistancePanel.tsx` in `NeedDraftEditor` & `WorkOrderPane` | `meta/llama-3.1-8b-instruct` → `@cf/meta/llama-3.1-8b-instruct`, mock (`nvidia_nim`, `cloudflare_workers_ai`, `groq`, `mock`) | `minimized_non_pii` | Required (`True`) | 15 backend tests (`test_ai_phase7_*`) + 3 portal tests | **Disabled** (`AI_ENABLED=false` & `AI_INVENTORY_ASSISTANCE_ENABLED=false`) | **No** | **Implemented, not live-tested** — **no Groq model in fallback list despite `GROQ` in `allowed_providers`** (`BUG-3`); no live warehouse stock ledger exists (`stock_verified=False`) |
| 7 | `multilingual_translation` | Translate minimized operational text across `en`, `hi`, `bn` (+ configured regional codes) | `backend/app/needs_officer/multilingual.py` | `POST /api/v1/needs-officer/translate` (+ `GET /reference/translation-languages`) | NGO Portal `MultilingualTranslationPanel.tsx` in `NeedInvestigationWorkspace` & `NeedDraftEditor` | `@cf/meta/llama-3.1-8b-instruct` → `llama-3.3-70b-versatile`, `meta/llama-3.1-8b-instruct`, `gemini-2.5-flash`, `meta-llama/llama-3.3-70b-instruct:free`, mock (all 5 external + `mock`) | `minimized_non_pii` | Required (`True`) | 8 backend tests (`test_ai_phase8_*`) + 3 portal tests | **Disabled** (`AI_ENABLED=false` & `AI_MULTILINGUAL_TRANSLATION_ENABLED=false`) | **No** | **Partially implemented** — **CRITICAL `BUG-1`** (`resolve_ai_gateway(session, cfg)` crashes live calls with `TypeError`); frontend dropdown hardcodes `en`/`hi`/`bn` (`BUG-5`); `AI_MULTILINGUAL_ADDITIONAL_LANGUAGES` rejects CSV (`BUG-4`) |
| 8 | `text_summarization` | Summarize minimized non-PII field reports and assessment discussions | *None in `backend/app/`* | *None* | *None* | `meta/llama-3.1-8b-instruct` → `@cf/meta/llama-3.1-8b-instruct`, mock (`nvidia_nim`, `cloudflare_workers_ai`, `groq`, `mock`) | `minimized_non_pii` | Required (`True`) | Gateway registry/mock tests only (`test_ai_gateway_foundation.py`) | Registered `enabled=True` in `registry.py`, gated by `AI_ENABLED=false` | **No** | **Not found (caller/UI)** — registered in gateway only; no service, endpoint, or UI invokes it |
| 9 | `image_document_ocr` | Extract readable text from uploaded field survey photos / scanned PDFs when local Tesseract fails | `backend/app/needs_officer/intake.py` (`_try_gemini_vision_ocr`) | `POST /api/v1/needs-officer/intake/extract` (and reused by Phase 6 `understand`) | NGO Portal & Android volunteer intake upload (local deterministic + Tesseract run first) | `gemini-2.5-flash` → mock vision (`gemini`, `mock`) | `minimized_non_pii` (or `restricted_identity` if filename matches ID patterns → blocked) | Required (`True`) | Tested via mocked gateway in `test_ai_phase2_*` & `test_ai_phase6_*` | **Disabled** (`AI_ENABLED=false`) | **No** | **Implemented, not live-tested** — Gemini-only external OCR route; live Gemini OCR not verified |
| 10 | `audio_speech_processing` | Transcribe field voice memos (deferred) | *None* | *None* (status reported as deferred on `GET /reference/translation-languages`) | *None* | `mock-audio-v1` → none (`mock` only) | `minimized_non_pii` | Required (`True`) | Tested disabled/rejected in `test_ai_gateway_foundation.py` & `test_ai_phase8_multilingual.py` | **Disabled & Deferred** (`enabled=False`, `allow_external_provider=False`, `AI_AUDIO_SPEECH_PROCESSING_ENABLED=false`) | **No** | **Deferred** — zero external audio provider adapter or audio PII redaction exists |
| 11 | `semantic_embedding` | Compute optional non-PII embeddings for candidate similarity pre-scoring (never final match authority) | `backend/app/needs_officer/matching.py` (`fetch_optional_embedding`), `matching_worker.py` | Internal worker / matching helper (no direct public AI endpoint) | Transparent to UI; deterministic 4-layer engine always runs as baseline | `gemini-embedding-001` → mock embedding (`gemini`, `mock`) | `minimized_non_pii` | `False` (pre-scoring signal only; cannot publish matches) | Tested via mocked gateway in `test_ai_phase2_*` | **Disabled** (`AI_ENABLED=false` & `SEMANTIC_MATCHING_ENABLED=false`) | **No** | **Implemented, not live-tested** — Gemini-only external route; live embedding call not verified |

### Domain-Specific Verification Notes (Section 5 Deep-Dive)
- **Need Matching (`matching_verification.py`):** Confirmed deterministic similarity alone NEVER produces `is_ai_supported_match=True`. `evaluate_match_eligibility()` requires non-stale verified output, explicit `supported` status, zero hard exclusions, valid task provenance, no blind score parroting, and no mock provider in staging/production.
- **Need Clustering (`clustering_verification.py`):** Confirmed AI never merges authoritative `FieldSubmission` or `CommunityNeed` records automatically. Groups remain reviewable candidates (`keep_group`, `split_group`, `reject_group`, `needs_human_review`) with explicit officer confirmation/rejection via `POST /groups/{id}/review`.
- **Final Need Drafting (`draft_assistance.py`):** Confirmed AI produces editable suggestions only (`NeedDraftReadinessState.READY_FOR_HUMAN_REVIEW` explicitly does NOT mean approved/verified/submitted). Hallucination guards strip fabricated quantities, localities, and ISO dates; human edits are never overwritten on regeneration; submission still requires explicit human `POST /drafts/{id}/submit`.
- **Document & Field-Report Understanding (`document_understanding.py`):** Confirmed supported attachment types (`text/plain`, `application/pdf`, `image/*`), reuse of `intake.py` without fabricating OCR text (`ocr_unavailable` / `insufficient_or_unreadable`), SHA-256 source+attachment fingerprinting, 168-hour TTL staleness, preservation of original `FieldSubmission` fields and `ai_field_decisions`, and Stage E filtering so stale/rejected extractions never enter Phase 5 drafting.
- **Inventory Assistance (`catalog.py`, `inventory_assistance.py`):** Confirmed recommendations are validated deterministically against `RESOURCE_ITEM_CATALOG_DEFINITIONS` and `RESOURCE_KIT_CATALOG_DEFINITIONS` (`is_active=True`, `is_verified=True`), rejecting unknown codes, fabricated quantities, stock/expiry/batch/price/guarantee claims, and permanently enforcing `stock_verified=False` because UniteCare has no live warehouse stock ledger.
- **Multilingual Translation (`multilingual.py`, `MultilingualTranslationPanel.tsx`):** Confirmed original text is preserved (`auto_applied=False`), human confirmation is required before copying into a draft, ASCII + Devanagari (`०-९`) + Bengali (`০-৯`) numeric fidelity is checked, PII/restricted content is blocked/redacted, staleness is checked on edits and TTL, and failure preserves original text. **However**, live execution is blocked by `BUG-1` (`resolve_ai_gateway(session, cfg)`).

---

## 4. AI Gateway Audit (`backend/app/ai/`)

| Gateway Capability | Source Location | Verification Result | Status |
| :--- | :--- | :--- | :--- |
| Explicit task registry (`TaskRegistry`) | `registry.py:65–851` | 11 tasks registered with explicit input/output schemas, modalities, limits, and prompts | **Verified complete** |
| Explicit provider/model routing & capability check | `gateway.py:172–328, 450–478` | Validates registration, deprecation, `allowed_providers`, free-tier/paid policy, input/output modalities, structured JSON/embedding support, `AI_ALLOWED_MODELS` allowlist, privacy classification, cooldown, and quota before dispatch | **Verified complete** |
| Task-specific model overrides | `gateway.py:451–460` | `UNITECARE_AI_TASK_MODEL_OVERRIDES` JSON map overrides primary model while still enforcing registry, allowlist, and capability checks | **Verified complete** |
| Zero direct external provider calls outside gateway | Verified via `grep` across `backend/app/`, `apps/`, `packages/` | All 5 external provider URLs appear exclusively inside `backend/app/ai/gateway.py` and `backend/app/ai/providers/*.py` | **Verified complete** |
| Disabled task rejection | `gateway.py:125–155, 415–423` | Rejects `AI_DISABLED_TASKS`, `task.enabled=False` (`audio_speech_processing`), and all Phase 3–8 / semantic feature flags consistently across `execute()` and `/api/v1/ai/status` (`BUG-2` fixed on `fix/ai-pre-live-stabilization`) | **Verified complete** |
| Manual fallback on AI failure | `gateway.py:136–170` + all Phase 3–8 services | Every failure returns `AIResponse(success=False, fallback_to_manual=True)` with sanitized error; manual workflows continue unaffected | **Verified complete** |
| Bounded retries | `gateway.py:511–513, 680–698` | `max_retries = min(task.retry_policy.max_retries, settings.ai_max_retries)` (default `1`, max `3`); never retries 429, quota exhaustion, billing blocks, or open cooldowns | **Verified complete** |
| Persistent cooldown & circuit breaker | `persistence.py:101–320`, mig `0020` | PostgreSQL `ai_provider_cooldowns` with `SELECT ... FOR UPDATE`, `CLOSED → OPEN → HALF_OPEN`, UTC wall-clock expiry, `Retry-After` & `x-ratelimit-reset-*` support | **Verified complete** (CI PostgreSQL) / **Not live-tested** |
| Concurrency-safe persistent quota accounting | `persistence.py`, `models.py`, mig `0020` | Atomic `reserve_quota()` in short committed transactions with `SELECT ... FOR UPDATE` on `ai_quota_counters` + sanitized `ai_usage_events` telemetry (zero prompts/PII/secrets) | **Verified complete** (CI PostgreSQL) / **Not live-tested** |
| Request/response schema validation | `gateway.py:330–381, 425–436` | Pydantic `model_validate` on both input and structured JSON output; rejects malformed JSON, missing keys, and `human_review_required != True` on verification tasks | **Verified complete** |

---

## 5. Privacy & Human-Control Audit

### Privacy & Data-Minimization Trace (Verified Directly in Code)
1. **Gateway Boundary (`backend/app/ai/privacy.py`):**
   - `_BLOCKED_EXTERNAL_CLASSIFICATIONS` strictly blocks `DataClassification.CONFIDENTIAL_PII` and `DataClassification.RESTRICTED_IDENTITY` before calling any external adapter (`AIPrivacyViolationError`).
   - `_FORBIDDEN_PII_FIELD_NAMES` (27 keys: beneficiary contact name/phone/email, `gov_id`, `aadhaar`, `pan`, `passport_number`, `address_line`, `exact_address`, `medical_record_number`, passwords, tokens, `api_key`, `secret`) are stripped recursively from payloads.
   - `redact_pii_and_secrets()` scrubs inline Indian/international phone numbers, emails, 12-digit national IDs, and API key prefixes (`AIza`, `sk-`, `gsk_`, `nvapi-`).
   - Serialized payload + attachment bytes are enforced against `max_input_bytes` before dispatch.
2. **Service-Layer Pre-Gateway Guards (Phases 3–8):**
   - `matching_verification.py`, `clustering_verification.py`, `draft_assistance.py`, `document_understanding.py`, `inventory_assistance.py`, and `multilingual.py` construct dedicated minimized inputs using anonymized reference IDs (`sub-<8hex>`, `need-<8hex>`) and general locality (block/city/district/state/pin) — **explicitly excluding** `beneficiary_contact_name`, `beneficiary_contact_phone`, `beneficiary_contact_email`, `address_line`, `beneficiary_family_info`, and internal `review_notes`.
   - `_contains_privacy_restricted_content()` and `_PRIVACY_RESTRICTED_MARKERS_RE` block restricted identity/medical markers (Aadhaar, passport, PAN, voter ID, HIV/confidential clinical records) **before** calling `UnifiedAIGateway` (`0` external calls). Phase 6 additionally blocks restricted attachment filenames (`_RESTRICTED_ATTACHMENT_FILENAME_RE`) before reading/sending OCR or text.
   - `intake.py:_infer_intake_classification` classifies identity-document filenames as `DataClassification.RESTRICTED_IDENTITY`, blocking external Vision OCR.
3. **Audit & Telemetry Hygiene:**
   - `ai_usage_events` (`backend/app/ai/models.py`) stores only counters, latency, token counts, provider/model/task IDs, and error categories — zero prompt text, zero payloads, zero beneficiary PII.
   - `needs_officer_audit_logs` records only structured non-PII status/provenance metadata for Phases 3–8.

### Human-Control Verification (All 8 Prohibitions Confirmed in Source)
| Prohibited Autonomous AI Action | Verified Blocked in Source? | Mechanism |
| :--- | :--- | :--- |
| Approve an NGO | **Yes** | No AI endpoint exists in onboarding or Platform Admin approval routes (`ngo_document_understanding` is not wired to approval actions). |
| Approve or publish a beneficiary need | **Yes** | Draft assistance only returns/persists draft suggestions (`NeedWorkflowStatus.DRAFT`); publication requires explicit human `POST /drafts/{id}/submit` and human approval queue decisions. |
| Confirm live stock availability | **Yes** | `inventory_assistance.py` permanently sets `stock_verified=False` and rejects AI text claiming live stock or guaranteed availability. |
| Reserve or dispatch inventory | **Yes** | `InventoryAssistancePanel.tsx` only appends a suggested item to an editable form via explicit officer click ("Add to Supply List"); zero inventory mutation APIs exist in AI paths. |
| Confirm delivery of assistance | **Yes** | Prohibited-claims regex rejects `"verified delivery"`, `"need fulfilled"`, `"aid confirmed"`; no AI path touches delivery/fulfillment transitions. |
| Transfer ownership | **Yes** | Zero AI touchpoints in governance/ownership modules. |
| Assign volunteers or social workers automatically | **Yes** | Zero AI touchpoints in volunteer assignment routes. |
| Mutate verified authoritative records | **Yes** | Phases 3–8 persist AI metadata only in separate provenance columns/keys (`ai_verification_provenance`, `ai_provenance`, `ai_extraction_result._phase6_meta`, `_phase8_translation`), never mutating authoritative `FieldSubmission` fields or officer `ai_field_decisions`. |

---

## 6. Provider Configuration Matrix (Verified from `config.py`, `gateway.py`, `providers/*.py`)

> **Important:** Setting a provider API key alone **NEVER** enables that provider. Operators must also set `UNITECARE_AI_ENABLED=true`, include the provider ID in `UNITECARE_AI_ENABLED_PROVIDERS`, enable the specific Phase 3–8 task flag(s), and ensure allowed models match `ModelRegistry`.

| Provider ID | Adapter & Endpoint | Required Backend Secrets / IDs | Default Approved Models in Code | Default Daily Cap | Enabled by Default? | Live Request Tested? | Tasks Covered by Default Fallbacks (`registry.py`) | Billing / Free-Tier Risk Assessment |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `groq` | `GroqProviderAdapter` (`https://api.groq.com/openai/v1/chat/completions`) | `GROQ_API_KEY` (alias `UNITECARE_GROQ_API_KEY`) | `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` (override via `UNITECARE_AI_GROQ_ALLOWED_MODELS`) | `200` (override `UNITECARE_AI_GROQ_DAILY_REQUEST_LIMIT`) | **No** | **No** | Matching, Clustering, Drafting, Field Report, Multilingual (**NOT** Inventory, NGO Doc, Summarization unless `UNITECARE_AI_TASK_MODEL_OVERRIDES` is set) | Free developer tier requires no credit card; enforces strict RPM/RPD/TPM/TPD limits (429/413 → cooldown). **Verify live Groq Console tier = Free (no billing card attached) before enabling.** |
| `nvidia_nim` | `NvidiaNimProviderAdapter` (`https://integrate.api.nvidia.com/v1/chat/completions`) | `NVIDIA_NIM_API_KEY` (alias `UNITECARE_NVIDIA_NIM_API_KEY`) | `meta/llama-3.1-8b-instruct`, `meta/llama-3.3-70b-instruct` (override via `UNITECARE_AI_NVIDIA_NIM_ALLOWED_MODELS`) | `200` (override `UNITECARE_AI_NVIDIA_NIM_DAILY_REQUEST_LIMIT`) | **No** | **No** | Matching, Clustering, Drafting, NGO Doc, Inventory, Multilingual, Summarization (**NOT** Field Report unless overridden) | NVIDIA Developer Program free hosted endpoints require no credit card, **restricted by NVIDIA terms to prototyping/dev/testing/research** (not commercial production). **Verify current account quota/terms before enabling.** |
| `cloudflare_workers_ai` | `CloudflareWorkersAIAdapter` (`https://api.cloudflare.com/client/v4/accounts/{id}/ai/run/{model}`) | `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_AI_API_TOKEN` (separate from deployment `CLOUDFLARE_API_TOKEN`) | `@cf/meta/llama-3.1-8b-instruct` (override via `UNITECARE_AI_CLOUDFLARE_ALLOWED_MODELS`) | `200` (override `UNITECARE_AI_CLOUDFLARE_DAILY_REQUEST_LIMIT`) | **No** | **No** | Inventory, Multilingual, Summarization only (**NOT** Matching, Clustering, Drafting, Doc/Field Report) | **BILLING RISK IF PAID PLAN:** 10,000 free Neurons/day; **Workers Free plan** hard-blocks without billing, **Workers Paid plan bills overages per 1,000 Neurons**. Confirm account is strictly Free plan before enabling. |
| `openrouter` | `OpenRouterFreeProviderAdapter` (`https://openrouter.ai/api/v1/chat/completions`) | `OPENROUTER_API_KEY` (optional non-secret `UNITECARE_AI_OPENROUTER_SITE_URL`, `UNITECARE_AI_OPENROUTER_APP_NAME`) | `meta-llama/llama-3.3-70b-instruct:free` (explicit `:free` only; meta-routers blocked) | `50` (`UNITECARE_AI_OPENROUTER_DAILY_REQUEST_LIMIT=50`) | **No** | **No** | Matching, Multilingual (**NOT** Clustering, Drafting, Doc/Field Report unless overridden) | Free `:free` routes capped (~20 RPM / 50 RPD for < \$10 credits); adapter sends `provider.allow_fallbacks=false` and blocks HTTP 402/model substitution. **Verify model route is still free on OpenRouter before enabling.** |
| `gemini` | `GeminiProviderAdapter` (`https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` / `:embedContent`) | `GEMINI_API_KEY` (`x-goog-api-key` header) | `gemini-2.5-flash`, `gemini-embedding-001` (retired 1.5/2.0/text-embedding-004 blocked) | `200` (override `UNITECARE_AI_GEMINI_DAILY_REQUEST_LIMIT`) | **No** (`UNITECARE_AI_PROVIDER=local`) | **No** | NGO Doc, Field Report, Multilingual, Image OCR, Semantic Embedding (**NOT** Matching, Clustering, Drafting, Inventory) | **BILLING RISK IF LINKED TO PAID GCP BILLING:** Google AI Studio free tier has zero billing only when the API key's GCP project has **no active billing account** (and free-tier data/terms must be reviewed). Also note legacy `UNITECARE_AI_PROVIDER=gemini` auto-enables Gemini in `gateway.py:1086`. |

---

## 7. Zero-Billing Safety Review

- **Confirmed Safe Production Defaults (`backend/app/core/config.py`, `backend/.env.example`, `render.yaml`):**
  - `UNITECARE_AI_ENABLED=false`
  - `UNITECARE_AI_MATCHING_VERIFICATION_ENABLED=false`
  - `UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED=false`
  - `UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=false`
  - `UNITECARE_AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=false`
  - `UNITECARE_AI_INVENTORY_ASSISTANCE_ENABLED=false`
  - `UNITECARE_AI_MULTILINGUAL_TRANSLATION_ENABLED=false`
  - `UNITECARE_AI_AUDIO_SPEECH_PROCESSING_ENABLED=false`
  - `UNITECARE_SEMANTIC_MATCHING_ENABLED=false`
  - `UNITECARE_AI_ALLOW_PAID_MODELS=false`
  - `UNITECARE_AI_ALLOW_BILLING_UPGRADE=false` (startup validator raises `ValueError` if `true`)
  - `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false` (startup validator raises `ValueError` if `true`)
  - `UNITECARE_AI_ALLOW_MOCK_PROVIDER=false` (startup validator raises `ValueError` if `true` in `staging` or `production`)
  - `UNITECARE_AI_ENABLED_PROVIDERS=[]`, `UNITECARE_AI_ALLOWED_MODELS=[]`
- **Secret Hygiene Verified:** Zero API keys, tokens, or secrets found in `apps/`, `packages/`, `.github/`, `render.yaml`, or git-tracked files. All 6 secret fields in `config.py` use `repr=False, exclude=True`.
- **Two Zero-Billing Hardening Notes:**
  1. `config.py:936` (`validate_ai_zero_billing_and_mock_safety`) raises on `ai_allow_paid_models=True` (in `staging` and `production` — added via `BUG-4` fix on `fix/ai-pre-live-stabilization`), `ai_allow_mock_provider=True` (in `staging` and `production`), `ai_allow_billing_upgrade=True`, and `ai_allow_automatic_credit_purchase=True`. Non-production test/dev overrides remain compatible without enabling paid models by default.
  2. `gateway.py:1084–1087` enables Gemini if EITHER `gemini` is in `UNITECARE_AI_ENABLED_PROVIDERS` OR legacy `UNITECARE_AI_PROVIDER=gemini`. Keep `UNITECARE_AI_PROVIDER=local` unless explicitly enabling Gemini.

---

## 8. AI Status Endpoint Audit (`GET /api/v1/ai/status`)

- **Implementation:** `backend/app/api/v1/ai.py:20–37` → `UnifiedAIGateway.get_status()` (`backend/app/ai/gateway.py:872–970`).
- **Authentication:** Requires a valid authenticated session (`Depends(get_current_principal)` — returns `401 Unauthorized` if unauthenticated).
- **Authorization:** Accessible to any authenticated UniteCare principal (intentionally exposes only non-secret operational availability plus the caller's own `worker_profiles.ai_assist_enabled`).
- **Secret Leakage Check:** **Pass.** `AIGatewayStatusResponse`, `ProviderHealthStatus`, and `TaskAvailabilityItem` expose only booleans (`configured`, `enabled`, `operational_available`), counts (`requests_today`, `daily_limit`), enum strings, and model IDs. Zero API keys, account IDs, base URLs, or internal stack traces are returned.
- **No Live External Probes:** Confirmed `get_status()` never initiates outbound HTTP calls to providers.
- **Task-Flag Consistency (`BUG-2` Fixed on `fix/ai-pre-live-stabilization`):** `_is_task_enabled()` and `_evaluate_task_availability()` now share `_TASK_SETTINGS_FLAGS`, enforcing every Phase 3–8 and `semantic_matching_enabled` feature flag consistently across `GET /api/v1/ai/status` and `UnifiedAIGateway.execute()`:
  - When `UNITECARE_AI_ENABLED=false`: accurately reports `available: false, unavailable_reason: "ai_disabled"` for enabled tasks and `"task_disabled"` for disabled ones.
  - When `UNITECARE_AI_ENABLED=true` with a provider configured for a single task: only that task reports `enabled: true, available: true`; disabled Phase 3–8 tasks report `enabled: false, available: false, unavailable_reason: "task_disabled"`; `audio_speech_processing` stays `enabled: false, available: false`.

### Safe Manual Procedure to Check `GET /api/v1/ai/status`
*(For an authorized team member using their own browser session — NEVER share cookies, tokens, passwords, or API keys in chat/issues.)*

1. Sign in to the deployed UniteCare NGO Portal using your own authorized Needs Officer / NGO Admin account.
2. Open Browser DevTools → **Network** tab (or run in DevTools Console while signed into the portal origin if same-origin `/api/v1` proxy is active):
   ```js
   fetch('/api/v1/ai/status', { credentials: 'include' })
     .then(r => r.json())
     .then(data => console.log(JSON.stringify(data, null, 2)));
   ```
   *(Or via `curl` from your own terminal using your own session cookie/bearer token without pasting the token anywhere.)*
3. Verify the JSON output contains:
   - `ai_enabled` (expected `false` before provider activation; `true` after controlled activation)
   - `zero_billing_enforced: true`, `allow_paid_models: false`, `allow_billing_upgrade: false`, `allow_automatic_credit_purchase: false`
   - `multi_instance_accounting_scope: "database_persistent"` (confirms migration `0020` tables exist in Neon PostgreSQL)
   - `providers[]`: confirm `mock` has `enabled: false, operational_available: false`; confirm only the chosen free-tier provider shows `configured: true, enabled: true, operational_available: true` once configured
   - `tasks[]`: confirm `audio_speech_processing` has `enabled: false, available: false`
4. To share the output with the team for verification, copy **only the JSON response body** (never copy Request Headers, `Cookie`, `Authorization`, or `Set-Cookie`).

---

## 9. Automated Test Evidence & Real-World Validation Gaps

| Category | Verified Evidence on `main` (`cd78de0`) | Honest Gap Assessment |
| :--- | :--- | :--- |
| **1. Backend Unit Tests (AI)** | Re-executed on `main` during this audit: `cd backend && uv run pytest -q tests/test_ai*.py` → **97 passed, 0 failed** (`test_ai_gateway_foundation`: 12, `phase2`: 14, `phase3`: 8, `phase4`: 18, `phase5`: 6, `phase6`: 16, `phase7`: 15, `phase8`: 8). | All 97 tests use `MockAIProvider` or mocked `urllib.request.urlopen`; none exercise real vendor APIs or live `resolve_ai_gateway` in Phase 8 (`BUG-1` slipped through). |
| **2. Backend Integration Tests** | Phase 8 completion report + GitHub Actions `Backend CI` (run `48330104331`, `cd78de0`, **success**) executed full `pytest -v` against PostgreSQL 18 (`TEST_DATABASE_URL` set). | Validates DB migrations (`0001–0022`), persistent quota/cooldown SQL locks, and FastAPI `TestClient` routes in CI, **not** against live Render/Neon deployment. |
| **3. API Client Tests** | `@unitecare/api-client`: 37 tests reported passing in Phase 8 + verified green in GitHub Actions `Frontend CI` (`48330104529`, `cd78de0`). | Uses mocked `fetchFn` only; does not validate live CORS, CSRF, cookies, or deployed Render responses. |
| **4. Frontend Component Tests** | Re-executed Phase 4–8 NGO Portal AI suites on `main` during audit: **17 passed, 0 failed** (`phase4`: 3, `phase5`: 4, `phase6`: 4, `phase7`: 3, `phase8`: 3). Full `Frontend CI` green on `cd78de0`. | Component tests stub `apiClient.*` in jsdom; do not test live browser rendering, auth redirects, or real backend payloads. |
| **5. Type Checks & Production Builds** | Verified green on `cd78de0` in GitHub Actions `Frontend CI` and `Deploy UniteCare Portals to Cloudflare Workers` (`48330104524`, **success**). | Proves clean compilation and Cloudflare Workers bundle deploy; does **not** prove Render backend env vars or AI API keys are set. |
| **6. Database-Dependent Tests Skipped Locally** | Local runs without `TEST_DATABASE_URL` skip **26** PostgreSQL-specific tests; GitHub Actions `Backend CI` runs them against `postgres:18-alpine`. | Local dev SQLite cannot test `SELECT ... FOR UPDATE` row locks; live Neon PgBouncer (`:6543`) + direct migration (`:5432`) behavior with `ai_quota_counters` has not been manually load-verified. |
| **7. Real External-Provider Tests** | **0 executed.** | **Major Gap:** Zero real HTTP requests have been sent to Groq, NVIDIA NIM, Cloudflare Workers AI, OpenRouter, or Gemini through `UnifiedAIGateway`. Real JSON-mode adherence, latency vs `8.0s` timeout, and free-tier rate limits are unproven. |
| **8. Deployed Website Manual Tests** | **0 executed for AI features.** Note: `tests/e2e/` Playwright Journeys A–M cover onboarding/auth/needs only and contain **0 AI test cases**. | **Major Gap:** No human has verified the deployed NGO Portal AI panels, Render `alembic upgrade head` (`0020–0022`), or `/api/v1/ai/status` on the live deployment. |
| **9. Team Acceptance Tests** | **0 executed.** | **Major Gap:** All four contributors have not yet completed end-to-end acceptance sign-off on deployed staging/production. |

---

## 10. Practical Manual Website Test Plan (Deployed UniteCare NGO Portal)

> **Instructions for Team Testers:** Execute tests in order. First run **MT-01 through MT-06** with AI still **DISABLED** (`UNITECARE_AI_ENABLED=false`) to verify zero regression and safe manual fallback. Only after fixing `BUG-1`/`BUG-2` and configuring **one** free-tier provider key in Render backend env (with `UNITECARE_AI_ENABLED=true` and one task flag at a time) execute **MT-07 through MT-16**. Leave no real beneficiary PII in test inputs — use synthetic test data only.

| Test ID | Workflow / Area | Starting Page or Endpoint | Preconditions | Exact User Action | Expected Result | Actual Result | Pass / Fail / Blocked | Notes / Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **MT-01** | Public Landing & Navigation | `/` (NGO Portal) | Signed out | Load `/`; verify hero links, Sign In, Apply as NGO, Apply as Volunteer; navigate directly to `/officer/overview` | Public page loads cleanly; `/officer/overview` blocks unauthenticated access and redirects to `/login` without leaking data | Deployed staging manual test passed | **PASS** | Confirmed in team staging manual testing (AI disabled) |
| **MT-02** | Auth & Role Authorization | `/login` → `/overview` / `/officer/overview` | Authorized Needs Officer account (plus optional non-officer/second-NGO test account) | Sign in as Needs Officer; open `/officer/overview`; verify unauthorized account cannot access another NGO's submission URL | Officer lands in authorized workspace scoped to own NGO/branch; cross-NGO or unauthorized requests return `403`/`404` | Deployed staging manual test passed | **PASS** | Confirmed in team staging manual testing (AI disabled) |
| **MT-03** | NGO Application / Status Workflow | `/applications` | Active NGO or applicant session | Open `/applications` and verify application status/metadata renders without errors | Existing onboarding/application tracking renders normally; zero AI interference or approval shortcuts | Deployed staging manual test passed | **PASS** | Confirmed in team staging manual testing (AI disabled) |
| **MT-04** | AI Status Baseline (AI Disabled) | `GET /api/v1/ai/status` | Signed-in session; `UNITECARE_AI_ENABLED=false` | Run DevTools `fetch('/api/v1/ai/status', { credentials: 'include' })` | `200 OK`; `ai_enabled: false`, `effective_ai_available: false`, `zero_billing_enforced: true`, `multi_instance_accounting_scope: "database_persistent"`, `mock.enabled: false`, zero secrets in JSON | Deployed staging baseline confirmed with AI disabled | **PASS** | All external AI flags remain `false`, zero live calls |
| **MT-05** | Manual Fallback When AI Disabled | `/officer/submissions/{id}` & `/officer/drafts/new` | `UNITECARE_AI_ENABLED=false`; 1 synthetic field submission exists | Click **Analyze Report / Document**, **Generate AI Draft**, **Get Catalog Suggestions**, and **Translate** | Every AI panel degrades gracefully with an honest "AI disabled / unavailable" message; original submission text & manual editing/saving/submitting continue working normally | Found 5 defects (`BUG-MT05-01`–`05`): AI review prefix in description, notices leaking into translation view, unavailable translation UI mislabeled without manual entry, missing PIN code field on draft form, unclear suggested-vs-edited field distinction. Standalone Inventory module not available/implemented. | **FAIL → FIXED OFFLINE (Staging Retest Required)** | All 5 defects fixed on `fix/post-mt-manual-workflow-stabilization` with backend/API/UI regression tests; see `docs/ai/POST_MT_STABILIZATION_REPORT.md` |
| **MT-06** | User AI Preference OFF Enforcement | `/officer/profile` (or `/profile`) → `/officer/submissions/{id}` | `UNITECARE_AI_ENABLED=true` (when testing live) | Toggle user AI assistance preference **OFF**, reload page, and trigger an AI action | Backend enforces `worker_profiles.ai_assist_enabled=false`; returns `user_preference_disabled`; zero external provider calls | Not yet executed on deployed staging (AI disabled; no recorded team evidence) | **NOT RUN** | Pending controlled live-provider test phase |
| **MT-07** | AI Status With 1 Provider Configured | `GET /api/v1/ai/status` | Backend configured with 1 free-tier provider (e.g., Groq), `UNITECARE_AI_ENABLED=true`, 1 task flag `true` | Call `GET /api/v1/ai/status` | Chosen provider shows `configured: true, enabled: true, operational_available: true`; `mock.operational_available: false`; `audio_speech_processing.enabled: false` | Not yet executed (no live provider configured) | **NOT RUN** | Requires team approval & Render secret config |
| **MT-08** | Need Investigation & Document/Field-Report Understanding | `/officer/submissions/{id}` | Synthetic non-PII submission; `UNITECARE_AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=true` | Click **Analyze Report / Document**; then Accept 1 field, Edit 1 field, Reject 1 field; then click **Refresh Understanding** | Structured suggestions appear with honest human-review badge (never "Verified/Approved"); original submission unchanged; officer Accept/Edit/Reject decisions preserved after Refresh | Not yet executed with live provider | **NOT RUN** | Pending MT-05 staging retest & provider activation |
| **MT-09** | Context Verification (Need Matching) | `/officer/submissions/{id}` (Similarity tab) | 2 synthetic similar submissions with similarity match; `UNITECARE_AI_MATCHING_VERIFICATION_ENABLED=true` | Inspect unverified candidate badge first; click **Verify Context with AI** | Before verification: clearly labeled unverified candidate; after verification: shows structured status, supporting/conflicting signals, limitations, and human review required (never auto-confirmed) | Not yet executed with live provider | **NOT RUN** | Pending MT-05 staging retest & provider activation |
| **MT-10** | Need Clustering & Group Verification | `/officer/groups/{id}` | Synthetic Assessment Group with ≥2 submissions; `UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED=true` | Click **Verify Cluster Context**, inspect group cohesion & recommendation, then test human **Confirm** or **Reject** | Shows group-level assessment (`keep_group`/`split_group`/`reject_group`), never merges underlying submissions automatically; human confirm/reject persists cleanly | Not yet executed with live provider | **NOT RUN** | Pending MT-05 staging retest & provider activation |
| **MT-11** | Draft Generation, Edit Preservation & Human Submission | `/officer/drafts/new` or `/officer/drafts/{id}` | Synthetic submission(s); `UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=true` | Click **Generate AI Draft**, edit title/description manually, click regenerate (verify side-by-side comparison doesn't overwrite edits), then explicitly confirm & submit | Draft shows readiness state (`ready_for_human_review` / `needs_clarification` / `conflicting_source_information`), never auto-submits; manual edits preserved; explicit human Submit succeeds | Not yet executed with live provider | **NOT RUN** | Pending MT-05 staging retest & provider activation |
| **MT-12** | Inventory Assistance (Catalog-Grounded Only) | `/officer/drafts/{id}` & Work Order pane | `UNITECARE_AI_INVENTORY_ASSISTANCE_ENABLED=true` | Click **Get Catalog Suggestions**, inspect badges, click **Add to Supply List** on one item | Displays `Catalog Verified` + `Stock Not Checked (No Live Stock)` badges; zero invented stock counts; item added to form only after explicit human click | Not yet executed with live provider. Note: standalone NGO Inventory management module is **not implemented**; Phase 7 is embedded catalog assistance only (`stock_verified=False`). | **NOT RUN** | Pending MT-05 staging retest & provider activation |
| **MT-13** | Multilingual Translation (EN / HI / BN) | `/officer/submissions/{id}` & `/officer/drafts/{id}` | `UNITECARE_AI_MULTILINGUAL_TRANSLATION_ENABLED=true` | Translate a synthetic English description containing numbers (`35 kits`, `2026-07-12`) to Hindi (`hi`) and Bengali (`bn`); edit source text to verify staleness | Original text preserved untouched; separate translated pane shown; numbers/dates preserved or flagged; editing source marks translation stale; copying requires explicit human confirmation | Not yet executed with live provider (`BUG-1` merged in PR #68; `BUG-MT05-02`/`03` fixed on stabilization branch) | **NOT RUN** | Pending MT-05 staging retest & provider activation |
| **MT-14** | Privacy-Blocked Request Behavior | `/officer/submissions/{id}` & `/officer/translate` | Synthetic submission/text containing marker like `Aadhaar 1234-5678-9012` or `HIV clinic record` | Trigger Understanding and Translation on restricted synthetic text | Blocked **before** external AI call with `privacy_blocked` state; `requests_today` in `/api/v1/ai/status` does NOT increment; manual workflow remains usable | Not yet executed with live provider | **NOT RUN** | Pending provider activation |
| **MT-15** | Rate-Limit / Quota / Cooldown Behavior | `/officer/drafts/{id}` or `/officer/submissions/{id}` + `GET /api/v1/ai/status` | Set low test cap (e.g., `UNITECARE_AI_TASK_DAILY_REQUEST_LIMIT=2`) or trigger rapid regeneration within 10s | Click AI action rapidly within cooldown window, then exceed daily cap of 2 | Regeneration cooldown returns `cooldown_active` without provider call; exhausting cap returns `quota_exhausted`, persists across page reload/restart, does not fall back to paid models | Not yet executed with live provider | **NOT RUN** | Pending provider activation |
| **MT-16** | Provider Unavailable Behavior | Any enabled AI panel | Temporarily remove provider from `UNITECARE_AI_ENABLED_PROVIDERS` or simulate invalid/unreachable config | Trigger AI action | Returns controlled `ai_unavailable` error with zero raw stack traces or key leakage; manual form entry and submission work uninterrupted | Not yet executed with live provider | **NOT RUN** | Pending provider activation |

---

## 11. Known Bugs & Inconsistencies Found During Audit

| ID | Severity | Status | File & Line | Concrete Defect & Resolution |
| :--- | :--- | :--- | :--- | :--- |
| **BUG-1** | **CRITICAL** | **Merged to `main` (PR #68, `bfba7d0a`) — live test pending** | `backend/app/needs_officer/multilingual.py:707` | Called `resolve_ai_gateway(session, cfg)` positionally against keyword-only `resolve_ai_gateway(*, settings=None, db=None, gateway=None)`. **Fixed & merged** to `resolve_ai_gateway(db=session, settings=cfg, gateway=gateway)` with service + HTTP route regression tests. |
| **BUG-2** | **HIGH** | **Merged to `main` (PR #68, `bfba7d0a`) — live test pending** | `backend/app/ai/gateway.py:125–155, 785–870` | `_is_task_enabled()` and `_evaluate_task_availability()` ignored Phase 3–8 / semantic feature flags. **Fixed & merged** with unified `_TASK_SETTINGS_FLAGS` mapping so `GET /api/v1/ai/status` and `execute()` match service enforcement across all tasks. |
| **BUG-3** | **MEDIUM** | **Merged to `main` (PR #68, `bfba7d0a`) — live test pending** | `backend/app/ai/registry.py` | Tasks listed providers in `allowed_providers` without including eligible free-tier models in `fallback_models`. **Fixed & merged** across all affected tasks with Groq-only eligibility tests. |
| **BUG-4** | **MEDIUM** | **Merged to `main` (PR #68, `bfba7d0a`) — live test pending** | `backend/app/core/config.py:322–340, 648, 933–955` | **Fixed & merged:** added `ai_multilingual_additional_languages` CSV/JSON parsing, `AI_REQUEST_TIMEOUT_SECONDS` alias with `0.1–30.0s` bounds, and staging/production startup rejection for `ai_allow_paid_models=True`. |
| **BUG-MT05-01** | **HIGH** | **Fixed offline (`fix/post-mt-manual-workflow-stabilization`) — pending PR review & staging retest** | `backend/app/needs_officer/service.py:6306–6415`, `NeedDraftEditor.tsx` | Deterministic fallback prepended `"[AI-suggested draft summary — requires human verification]\n"` into `problem_summary` and embedded `"(AI suggested baseline from reported count)"` in resource names. **Fixed** by stripping all AI status/review notices from operational content and rendering a dedicated non-content fallback notice banner in the AI Assist panel. |
| **BUG-MT05-02** | **HIGH** | **Fixed offline (`fix/post-mt-manual-workflow-stabilization`) — pending PR review & staging retest** | `backend/app/needs_officer/service.py`, `MultilingualTranslationPanel.tsx` | Contaminated draft descriptions leaked AI review notices into translation `original_text`, and translation status needed strict separation from editable text. **Fixed** with clean content flow and independent original/translated text areas verified across repeated save/edit/reopen cycles. |
| **BUG-MT05-03** | **HIGH** | **Fixed offline (`fix/post-mt-manual-workflow-stabilization`) — pending PR review & staging retest** | `apps/ngo-portal/src/components/officer/MultilingualTranslationPanel.tsx` | Right-hand pane always showed `"AI-Assisted Translation (Human Review Required)"` even when AI was disabled and no translation occurred, with no manual translation entry option. **Fixed** to display `"Translation Unavailable — Manual Entry Optional"` with an empty manual human-translation editor and explicit apply button whenever AI translation is unavailable or disabled. |
| **BUG-MT05-04** | **HIGH** | **Fixed offline (`fix/post-mt-manual-workflow-stabilization`) — pending PR review & staging retest** | `backend/app/needs_officer/schemas.py`, `service.py`, `packages/api-client/src/types.ts`, `NeedDraftEditor.tsx`, `officer/approvals/[id]/page.tsx` | Final Need Officer draft form lacked the PIN / postal code input even though `CommunityNeed.pin_code` already existed in PostgreSQL (zero migration needed). **Fixed** end-to-end with optional Indian 6-digit PIN validation (`^[1-9][0-9]{5}$`), draft create/update/reopen/preview/approval wiring, and zero fabrication when absent in source reports. |
| **BUG-MT05-05** | **MEDIUM** | **Fixed offline (`fix/post-mt-manual-workflow-stabilization`) — pending PR review & staging retest** | `backend/app/needs_officer/service.py`, `apps/ngo-portal/src/components/officer/NeedDraftEditor.tsx` | Automatically populated fallback/AI fields lacked per-field review indicators distinguishing suggested values from human-confirmed edits. **Fixed** with per-field `"Fallback Suggested — Review Required"` / `"Edited by Officer"` badges, edit-preservation on refresh/Fill Empty Only, and unreviewed-field reminders in the explicit submission confirmation modal. |
| **BUG-5** | **LOW** | **Open (deferred UI/metadata polish)** | `MultilingualTranslationPanel.tsx:35–39`, `NeedInvestigationWorkspace.tsx:1043`, `registry.py:488,680`, `gateway.py:165,623` | (a) `MultilingualTranslationPanel` hardcodes `en`/`hi`/`bn` instead of fetching `/reference/translation-languages`; (b) `NeedInvestigationWorkspace` button only sends `document_kind="field_report"` (no per-attachment `ngo_document` UI button yet); (c) `text_summarization` is registered `enabled=True` with zero callers; (d) `ngo_document_understanding` purpose text still mentions Platform Admins; (e) `gateway.py` provenance still stamps `"phase": "phase_2"`. |

---

## 12. Audio & Speech Processing Status

- **Status:** **Deferred** (confirmed strictly disabled across source code and configuration).
- **Evidence:**
  - `backend/app/ai/registry.py:739–767`: `TaskIdentifier.AUDIO_SPEECH_PROCESSING` has `enabled=False`, `allow_external_provider=False`, `allowed_providers=(AIProviderId.MOCK,)`, `primary_model=MOCK_AUDIO_MODEL`.
  - `backend/app/core/config.py:655`: `UNITECARE_AI_AUDIO_SPEECH_PROCESSING_ENABLED=false`.
  - Provider adapters inspected: `OpenAICompatibleAdapter` (`/chat/completions` text only), `CloudflareWorkersAIAdapter` (`@cf/meta/llama-3.1-8b-instruct` text only), `GeminiProviderAdapter` (excludes `Modality.AUDIO`). Zero external audio/speech adapters and zero audio PII redaction pipelines exist.
  - `GET /api/v1/needs-officer/reference/translation-languages` explicitly reports `audio_speech_enabled: false` and `audio_speech_status: "deferred_no_approved_free_tier_provider"`.
- **Recommendation:** Keep **Deferred & Disabled** until an approved zero-billing, privacy-compatible speech provider and audio redaction policy are established.

---

## 13. Exact Remaining Actions (Prioritized)

1. **Code Fix PR (Before Live Translation / Multi-Task Testing):**
   - Fix **BUG-1** (`backend/app/needs_officer/multilingual.py:707`: change `resolve_ai_gateway(session, cfg)` to `resolve_ai_gateway(db=session, settings=cfg)` and add a regression test calling `POST /api/v1/needs-officer/translate` without injecting `gateway`).
   - Fix **BUG-2** (`backend/app/ai/gateway.py`: incorporate Phase 3–8 `ai_*_enabled` settings into `_is_task_enabled()` so `/api/v1/ai/status` matches actual service enforcement).
   - Fix **BUG-3** (`backend/app/ai/registry.py`: ensure every provider in `allowed_providers` has an eligible free-tier model in `primary_model`/`fallback_models`, or document explicit `UNITECARE_AI_TASK_MODEL_OVERRIDES`).
   - Fix **BUG-4** (`backend/app/core/config.py`: add `ai_multilingual_additional_languages` to `_parse_string_list` and add `AliasChoices` to `ai_request_timeout_seconds`).
2. **Baseline Manual Check (No Secrets Needed Yet — Can Run Immediately):**
   - Authorized team member runs **MT-01 through MT-05** on the deployed website while `UNITECARE_AI_ENABLED=false` and shares a **redacted** `GET /api/v1/ai/status` response to verify Neon migrations `0020–0022` (`multi_instance_accounting_scope: "database_persistent"`) and zero regressions.
3. **Controlled Single-Provider Live Validation (Human Team Decision & Secret Setup):**
   - Team selects **one** free-tier provider with verified zero-billing account status (recommended first pilot: **Groq** on a no-credit-card Free account with `llama-3.3-70b-versatile` and `llama-3.1-8b-instant`, and conservative `UNITECARE_AI_GROQ_DAILY_REQUEST_LIMIT=50`).
   - Authorized Render operator sets backend-only environment variables in Render Dashboard (never in git, chat, or Cloudflare Workers frontend env):
     - `GROQ_API_KEY=<stored only in Render secret env>`
     - `UNITECARE_AI_ENABLED=true`
     - `UNITECARE_AI_ENABLED_PROVIDERS=["groq"]`
     - `UNITECARE_AI_ALLOWED_MODELS=["llama-3.3-70b-versatile","llama-3.1-8b-instant"]`
     - `UNITECARE_AI_GROQ_DAILY_REQUEST_LIMIT=50`
     - Enable **only ONE** Phase task flag first (e.g., `UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=true`), leaving all others `false`.
     - Confirm `UNITECARE_AI_ALLOW_PAID_MODELS=false`, `UNITECARE_AI_ALLOW_BILLING_UPGRADE=false`, `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false`, `UNITECARE_AI_ALLOW_MOCK_PROVIDER=false`.
   - Execute **MT-06 through MT-16** incrementally (one task flag at a time) using synthetic non-PII data, recording actual latency, structured JSON reliability, and provider quota headers.
4. **Team Acceptance Review:**
   - Record Pass/Fail/Blocked outcomes in Section 10 before deciding on broad rollout or any future phase.

---

## 14. Recommended Next Step

**Execute the single safest immediate action:** Have an authorized team member run **MT-01 through MT-05** on the currently deployed website (with `UNITECARE_AI_ENABLED=false`) and share the **redacted** JSON output of `GET /api/v1/ai/status` — while simultaneously approving a small targeted bug-fix PR for **BUG-1** (`multilingual.py:707` `TypeError`) and **BUG-2** (`/api/v1/ai/status` task-flag sync) **before** configuring the first free-tier provider key (`GROQ_API_KEY`) in Render.
