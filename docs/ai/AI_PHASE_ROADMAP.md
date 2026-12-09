# UniteCare AI Architecture Phase Roadmap

This roadmap sequences UniteCare's task-specific, multimodal AI rollout while preserving existing deterministic rules, privacy boundaries, zero-billing limits, and human review authority.

---

## Phase 1 (Completed — PR #60): AI Inventory, Multimodal Framework & Unified AI Gateway
- Audited all existing AI integrations, deterministic algorithms, schemas, and client AI toggles (`PHASE_1_AI_INVENTORY.md`).
- Implemented `backend/app/ai/` inside the FastAPI modular monolith (`TaskRegistry`, `ModelRegistry`, `CapabilityProfile`, `PrivacyPolicyEnforcer`, `CooldownManager`, `UsageAccountant`, `MockAIProvider`, `UnifiedAIGateway`).
- Enforced `AI_ENABLED=false` default, zero-billing validators, and `GET /api/v1/ai/status`.
- Gated existing direct Gemini calls in `intake.py` and `matching.py` behind `settings.ai_enabled`.

---

## Phase 2 (Completed): Persistent Reliability, Free-Tier Providers, Gateway Migration & Preference Sync
- Added PostgreSQL-backed persistent quota accounting (`ai_quota_counters`, `ai_usage_events`) and cross-worker circuit-breaker cooldowns (`ai_provider_cooldowns`) via reversible Alembic migration `0020_ai_gateway_persistent_accounting`, with concurrency-safe `SELECT ... FOR UPDATE` quota reservation.
- Implemented live provider adapters behind `AIProviderAdapter`:
  - **NVIDIA NIM** (`NvidiaNimProviderAdapter`)
  - **Groq** (`GroqProviderAdapter`)
  - **Cloudflare Workers AI** (`CloudflareWorkersAIAdapter`, free daily neuron tier)
  - **OpenRouter** (`OpenRouterFreeProviderAdapter`, explicit `:free` allowlist + `allow_fallbacks: false`)
  - **Google Gemini** (`GeminiProviderAdapter`, `x-goog-api-key` header auth, multimodal OCR & semantic embeddings)
- Migrated legacy direct Gemini calls in `backend/app/needs_officer/intake.py` and `backend/app/needs_officer/matching.py` behind `UnifiedAIGateway` (preserving deterministic parsing and local Tesseract OCR first).
- Enforced `worker_profiles.ai_assist_enabled` on backend AI paths and synchronized NGO Portal AI preference with `/api/v1/me/profile` while maintaining full Android compatibility.
- Enhanced `GET /api/v1/ai/status` with safe per-provider operational health and per-task availability/quota/cooldown reporting.
- Kept production AI disabled by default (`AI_ENABLED=false`) and kept matching/clustering AI inactive.
- See `docs/ai/PHASE_2_COMPLETION_REPORT.md` for full verification details.

---

## Phase 3 (Completed — Disabled by Default Pending Operational Approval): Need Matching & AI Context Verification
- Audited existing 4-layer matching & Needs Officer workflows (`docs/ai/PHASE_3_MATCHING_AUDIT.md`).
- Extended `MatchingCandidateSummary`, `MatchingVerificationInput`, and `MatchingVerificationOutput` with qualitative `EvidenceStrength`, `MatchEligibilityState`, resource/location/time compatibility, missing context, and anti-rubber-stamp checks.
- Implemented centralized deterministic match eligibility policy, hard exclusions, privacy-safe context minimization, gateway-backed `verify_candidate_match`, and live source-fingerprint + TTL staleness invalidation (`backend/app/needs_officer/matching_verification.py`).
- Added purely additive, reversible Alembic migration `0021_ai_matching_context_verification` on `submission_similarity_matches`, authorized `POST /api/v1/needs-officer/matches/{match_id}/verify`, and honest unverified vs AI-supported badges in the NGO Portal.
- Added dedicated `UNITECARE_AI_MATCHING_VERIFICATION_ENABLED=false` feature flag so production AI matching stays OFF by default until explicit operational approval.
- See `docs/ai/PHASE_3_COMPLETION_REPORT.md` for full verification details.

---

## Phase 4 (Completed — Disabled by Default Pending Operational Approval): Need Clustering & Group Context Verification
- Audited existing `AssessmentGroup` and `matching_worker.py` clustering architecture (`docs/ai/PHASE_4_CLUSTERING_AUDIT.md`).
- Extended `ClusteringVerificationInput`, `ClusteringVerificationOutput`, `ClusterEligibilityState`, and `TaskIdentifier.NEED_CLUSTERING_VERIFICATION` prompt/validation contracts for full-group cohesion, resource/location/time compatibility, and split/reject recommendations.
- Implemented centralized deterministic cluster eligibility policy, group-level hard exclusions, privacy-safe cluster context builder, gateway-backed `verify_candidate_cluster`, and proactive + live-read staleness invalidation (`backend/app/needs_officer/clustering_verification.py`).
- Added purely additive, reversible Alembic migration `0022_ai_cluster_context_verification` on `assessment_groups`, authorized `POST /api/v1/needs-officer/groups/{group_id}/verify` and `POST /api/v1/needs-officer/groups/{group_id}/review` endpoints, API client bindings, and honest NGO Portal cluster eligibility & officer review UI.
- Added dedicated `UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED=false` feature flag so production AI clustering stays OFF by default until explicit operational approval.
- See `docs/ai/PHASE_4_COMPLETION_REPORT.md` for full verification details.

---

## Phase 5 (Completed — Disabled by Default Pending Operational Approval): AI-Assisted Final Need Drafting & Submission Readiness
- Audited existing Need Draft synthesis, intake extraction, `CommunityNeed.ai_provenance`, NGO Portal `NeedDraftEditor.tsx`, and Android compatibility (`docs/ai/PHASE_5_NEED_DRAFT_ASSISTANCE_AUDIT.md`).
- Added dedicated `TaskIdentifier.NEED_DRAFT_ASSISTANCE`, `NeedDraftReadinessState`, `NeedDraftAssistanceInput`, and `NeedDraftAssistanceOutput` contracts with strict evidence-grounding and prohibited-authority-claim checks.
- Implemented privacy-safe Need Draft assistance orchestration (`backend/app/needs_officer/draft_assistance.py`) routed exclusively through `UnifiedAIGateway`, with hallucination guards for fabricated quantities, localities, and dates, regeneration cooldowns, SHA-256 source fingerprinting, and proactive + live-read staleness invalidation (reusing `CommunityNeed.ai_provenance` with zero unnecessary migrations).
- Upgraded `POST /api/v1/needs-officer/drafts/assist`, `NeedDraftDetailResponse`, `@unitecare/api-client`, and NGO Portal `NeedDraftEditor.tsx` with side-by-side regeneration comparison (never overwriting human edits), explicit Reject AI Suggestion, readiness/availability badges, conflict & missing-field panels, and mandatory human confirmation before submission.
- Added `UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=false` feature flag and server-side input/output/attempt/TTL/regeneration-cooldown limits.
- See `docs/ai/PHASE_5_COMPLETION_REPORT.md` for full verification details.

---

## Phase 6 (Completed — Disabled by Default Pending Operational Approval): NGO Document & Field-Report Understanding
- Audited existing `intake.py` OCR/extraction, `FieldSubmission.ai_extraction_result`, `ai_field_decisions`, Phase 3 related-submission verification, Phase 5 drafting, and Android compatibility (`docs/ai/PHASE_6_DOCUMENT_FIELD_REPORT_UNDERSTANDING_AUDIT.md`).
- Extended `DocumentUnderstandingState`, `DocumentUnderstandingInput/Output`, and `FieldReportUnderstandingInput/Output` contracts with strict prohibited-authority-claim rejection, evidence-strength metadata, and backward-compatible structured fields.
- Implemented privacy-safe NGO document & field-report understanding service (`backend/app/needs_officer/document_understanding.py`) routed exclusively through `UnifiedAIGateway` (`TaskIdentifier.FIELD_REPORT_UNDERSTANDING`, `TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING`, and reused `intake.py` text/PDF/Tesseract/gateway OCR without fabricating missing OCR text).
- Enforced pre-gateway PII stripping & restricted identity/medical blocking (`privacy_blocked`), quantity/locality/date hallucination guards, dual proactive + live-read SHA-256 fingerprint & TTL staleness detection, preservation of officer `ai_field_decisions` across regenerations, Stage C Phase 3 related-submission safety, and Stage E non-stale officer-reviewed evidence bridge into Phase 5 drafting (zero unnecessary DB migrations; single Alembic head remains `0022_ai_cluster_context_verification`).
- Added authorized `POST /api/v1/needs-officer/submissions/{submission_id}/understand`, `@unitecare/api-client` `understandSubmission`, and NGO Portal `NeedInvestigationWorkspace` on-demand understanding controls with honest state, stale, conflict, and missing-field banners.
- Added `UNITECARE_AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED=false` feature flag and server-side source-size/TTL/regeneration-cooldown limits.
- See `docs/ai/PHASE_6_COMPLETION_REPORT.md` for full verification details.

---

## Phase 7 (Completed — Disabled by Default Pending Operational Approval): Inventory Assistance & Task-Specific Recommendations
- Audited existing `catalog.py`, Need/Work Order resource flows, `InventoryObligationChecker`, and NGO Portal resource UI (`docs/ai/PHASE_7_INVENTORY_ASSISTANCE_AUDIT.md`).
- Extended `backend/app/needs_officer/catalog.py` with a deterministic **Verified Resource Item & Kit Catalog** (`ResourceItemDefinition`, `ResourceKitDefinition`, `get_verified_resource_catalog`, `filter_candidate_catalog_for_context`, `compute_resource_catalog_fingerprint`), preserving 100% of existing Category & Skill catalog APIs.
- Extended `InventoryAssistanceState`, `InventoryAssistanceInput`/`InventoryAssistanceOutput`, `CatalogCandidateItemSummary`, `InventoryCommitmentSnapshotItem`, `InventoryRecommendedEntry`, `InventoryIncompatibleEntry`, and prohibited stock/authority claim checks in `backend/app/ai/`, plus `TaskIdentifier.INVENTORY_ASSISTANCE` prompt & offline `MockAIProvider` support.
- Implemented privacy-safe, catalog-grounded inventory assistance orchestration (`backend/app/needs_officer/inventory_assistance.py`) routed exclusively through `UnifiedAIGateway`, strictly separating `catalog_verified` (`True`) from `stock_verified` (`False`), stripping fabricated quantities/stock/expiry/batch/price/guarantee claims, detecting catalog incompatibilities, and enforcing proactive + live-read staleness invalidation (zero new DB migrations; single Alembic head remains `0022_ai_cluster_context_verification`).
- Added authorized `GET /api/v1/needs-officer/reference/inventory-catalog` and `POST /api/v1/needs-officer/inventory/recommend`, `@unitecare/api-client` bindings, and NGO Portal `InventoryAssistancePanel` inside `NeedDraftEditor` and `WorkOrderPane` with explicit human "Add to Supply List" confirmation and zero automatic inventory mutations.
- Added `UNITECARE_AI_INVENTORY_ASSISTANCE_ENABLED=false` feature flag and server-side item/source/TTL/regeneration-cooldown limits.
- See `docs/ai/PHASE_7_COMPLETION_REPORT.md` for full verification details.

---

## Phase 8 (Completed — Disabled by Default Pending Operational Approval; Audio Explicitly Deferred): Multilingual & Multimodal Task Expansion
- Audited existing static i18n dictionaries (`packages/api-client`, `apps/android`), `multilingual_translation` & `audio_speech_processing` task stubs, and live provider multimodal capabilities (`docs/ai/PHASE_8_MULTILINGUAL_MULTIMODAL_AUDIT.md`).
- Activated task-specific `multilingual_translation` contracts, system prompt template, and offline `MockAIProvider` support across English (`en`), Hindi (`hi`), Bengali (`bn`), and explicitly configured regional languages only (`AI_MULTILINGUAL_ADDITIONAL_LANGUAGES`), rejecting prohibited authority assertions and requiring `human_review_required=True`.
- Implemented privacy-safe operational translation service (`backend/app/needs_officer/multilingual.py`) routed exclusively through `UnifiedAIGateway`, preserving original text (`auto_applied=False`), normalizing ASCII and Indic (`०-९` / `০-৯`) numerals for quantity/date fidelity checks, blocking restricted identity/medical text (`privacy_blocked`), and detecting staleness on edits and TTL expiry (zero new DB migrations; single Alembic head remains `0022_ai_cluster_context_verification`).
- Added authorized `GET /api/v1/needs-officer/reference/translation-languages` and `POST /api/v1/needs-officer/translate`, `@unitecare/api-client` methods (`getTranslationLanguages`, `translateOperationalText`), and NGO Portal `MultilingualTranslationPanel` integrated into `NeedInvestigationWorkspace` and `NeedDraftEditor` with explicit human confirmation before copying translated text into drafts.
- **Audio & Speech Deferral:** Confirmed no privacy-approved zero-billing free-tier speech/audio provider adapter exists in the codebase; kept `TaskIdentifier.AUDIO_SPEECH_PROCESSING` strictly **disabled** (`enabled=False`, `allow_external_provider=False`, `UNITECARE_AI_AUDIO_SPEECH_PROCESSING_ENABLED=false`) without inventing fake audio routes.
- Added `UNITECARE_AI_MULTILINGUAL_TRANSLATION_ENABLED=false` and bounded char/TTL/cooldown limits (`docs/ai/PHASE_8_COMPLETION_REPORT.md`).
