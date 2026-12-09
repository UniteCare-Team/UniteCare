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

## Phase 6: NGO Document & Field-Report Understanding (Re-sequenced from Earlier Roadmap)
- Route `POST /api/v1/needs-officer/intake/extract` optional LLM field structuring through `field_report_understanding` (preserving deterministic regex/PDF/Tesseract baseline).
- Populate `FieldSubmission.ai_extraction_result` cleanly.
- Add optional non-authoritative `ngo_document_understanding` assistance for Platform Admin document review (never auto-approving NGOs or verifying legal identity).

---

## Phase 7: Inventory Assistance & Task-Specific Recommendations
- Activate `inventory_assistance` task cluster to suggest non-authoritative resource/kit breakdowns grounded strictly in verified item catalogs (`backend/app/needs_officer/catalog.py`) without hallucinating stock or quantities.

---

## Phase 8: Multilingual & Multimodal Task Expansion
- Activate `multilingual_translation` for minimized operational descriptions across English, Hindi, Bengali, and regional languages.
- Activate `audio_speech_processing` only where a compatible free-tier speech/audio model is configured and privacy-approved.
