# Phase 8 Audit — Multilingual & Multimodal Task Expansion

## 1. Repository Audit Summary

Before implementing Phase 8, we audited existing multilingual and multimodal components across `backend/`, `packages/api-client/`, `apps/ngo-portal/`, and `apps/android/` on verified `main` (`956eab0996960572a7608d17f072f619c6b18ee3`, merged PR #66).

| Capability / Component | Location | Pre-Phase 8 State | Disposition in Phase 8 |
| :--- | :--- | :--- | :--- |
| Static UI i18n (`en`, `hi`, `bn`) | `packages/api-client/src/i18n.ts`, `apps/android/src/localization/i18n.ts` | Implemented for UI chrome only; zero backend operational text translation | Preserved intact; UI chrome localization untouched |
| `multilingual_translation` Task | `backend/app/ai/registry.py`, `backend/app/ai/schemas.py`, `backend/app/ai/providers/mock.py` | Task ID & minimal `TranslationInput`/`TranslationOutput` registered, but zero prompt template, domain service, API endpoint, or UI integration | Extended schemas, prompt template, gateway-routed Needs Officer translation service, endpoints, client bindings, and NGO Portal panel |
| `audio_speech_processing` Task | `backend/app/ai/registry.py`, `backend/app/ai/schemas.py` | `enabled=False`, `allow_external_provider=False`, `primary_model="mock-audio-v1"` | **Deferred / Explicitly Disabled**: Zero compatible free-tier speech/audio provider adapter or privacy-approved audio upload flow exists in the repo |
| External Provider Adapters | `backend/app/ai/providers/{groq,nvidia_nim,cloudflare,gemini,openrouter}.py` | Text & structured JSON supported across all 5; `gemini.py` handles `IMAGE` and `DOCUMENT_PDF` only (never `AUDIO`); no Whisper / `/audio/transcriptions` adapter exists | Text adapters serve `multilingual_translation` when explicitly enabled; zero fake audio integration added |
| Feature Flags | `backend/app/core/config.py`, `backend/.env.example` | `UNITECARE_AI_ENABLED=false` + Phase 3–7 task flags (`false` by default) | Added `UNITECARE_AI_MULTILINGUAL_TRANSLATION_ENABLED=false` and `UNITECARE_AI_AUDIO_SPEECH_PROCESSING_ENABLED=false` |
| Database Schema | `backend/migrations/versions/0022_ai_cluster_context_verification.py` | Single Alembic head `0022_ai_cluster_context_verification`; `CommunityNeed.ai_provenance` and `FieldSubmission.ai_extraction_result` already exist | **Zero new DB migrations**; compact non-authoritative provenance stored inside existing JSON columns |

---

## 2. Audio & Speech Processing Blocker Analysis (`audio_speech_processing`)

Phase 8 evaluated whether `audio_speech_processing` could be safely activated under UniteCare's strict zero-billing and privacy policies:

1. **No Existing Audio Adapter:**
   - `OpenAICompatibleAdapter` (`groq.py`, `nvidia_nim.py`, `openrouter.py`) only calls `/chat/completions` for text payloads.
   - `CloudflareWorkersAIAdapter` allowlists only `@cf/meta/llama-3.1-8b-instruct` (no Whisper model configured or allowlisted).
   - `GeminiProviderAdapter` forwards only `Modality.IMAGE` and `Modality.DOCUMENT_PDF` in `_invoke_generate_content`; `gemini-2.5-flash` explicitly omits `Modality.AUDIO` and notes privacy/terms review pending.
2. **Privacy & Retention Constraints:** Field audio may contain unredacted beneficiary voices, phone numbers, exact addresses, or sensitive medical testimony, and no server-side audio redaction/retention pipeline exists yet.
3. **Existing Policy Tests:** `test_task_registry_routing_unknown_and_disabled_tasks` and `TaskConfig.enabled=False` explicitly enforce that `audio_speech_processing` remains disabled.

Accordingly, `audio_speech_processing` stays **disabled** (`enabled=False`, `allow_external_provider=False`, `UNITECARE_AI_AUDIO_SPEECH_PROCESSING_ENABLED=false`) and reports `deferred_no_approved_free_tier_provider` through `GET /api/v1/needs-officer/reference/translation-languages`.
