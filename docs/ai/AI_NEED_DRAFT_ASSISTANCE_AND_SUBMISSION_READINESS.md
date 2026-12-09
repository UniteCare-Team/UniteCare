# UniteCare Phase 5 — AI-Assisted Final Need Drafting & Submission Readiness

## 1. Purpose & Core Rule

Phase 5 enables authorized NGO Needs Officers to transform reviewed field submissions and deterministic synthesis into clear, structured, actionable **Need Drafts** without ever transferring publication or verification authority to AI.

**Mandatory UniteCare Workflow:**
```text
Reviewed Source Submissions / Assessment Group
  -> Deterministic Synthesis Baseline (assist_need_draft_with_ai)
  -> Privacy-Safe Context Minimization (build_privacy_safe_draft_input)
  -> Optional Task-Specific AI Assistance (UnifiedAIGateway -> TaskIdentifier.NEED_DRAFT_ASSISTANCE)
  -> Evidence-Grounding & Hallucination Validation (draft_assistance.py)
  -> Server-Authoritative Readiness State Calculation
  -> NGO Portal NeedDraftEditor (Compare / Edit / Reject / Confirm)
  -> Explicit Human Submission (POST /api/v1/needs-officer/drafts/{id}/submit)
```

AI **never** submits, publishes, verifies, approves, closes, merges, or finalizes a Community Need automatically.

---

## 2. Task-Specific Contract (`TaskIdentifier.NEED_DRAFT_ASSISTANCE`)

Registered in `backend/app/ai/registry.py`, `backend/app/ai/enums.py`, and `backend/app/ai/schemas.py`:

- **Task Identifier:** `TaskIdentifier.NEED_DRAFT_ASSISTANCE` (`"need_draft_assistance"`)
- **Primary Model / Fallbacks:** `llama-3.3-70b-versatile` -> `meta/llama-3.1-8b-instruct` -> `mock-text-structured-v1` (mock strictly forbidden in staging/production).
- **Allowed Providers:** `groq`, `nvidia_nim`, `openrouter`, `mock` (subject to explicit provider/model allowlists and zero-billing enforcement).
- **Data Classification:** `DataClassification.MINIMIZED_NON_PII`.
- **Input (`NeedDraftAssistanceInput`):**
  - `draft_reference_id`, `sources` (1..25 non-PII `NeedDraftSourceSummary`), `deterministic_draft`, `deterministic_conflicts`, `deterministic_missing_fields`, `source_context_fingerprint`, `assessment_group_reference`.
- **Output (`NeedDraftAssistanceOutput`):**
  - `readiness_state`, `draft_title`, `need_description`, `resource_category`, `requested_resources`, `relevant_time_window`, `general_locality`, `source_references`, `missing_information`, `ambiguities`, `conflicting_evidence`, `evidence_strength`, `review_warnings`, `human_review_required=True`.

---

## 3. Draft Readiness & AI Availability States

### Readiness States (`NeedDraftReadinessState`)

| State | Meaning | Verified / Approved? |
|---|---|---|
| `ready_for_human_review` | Grounded draft with no detected conflicts or missing fields | **No** — human review & confirmation still mandatory |
| `needs_clarification` | Missing fields, ambiguities, unverified sources, or pending duplicate review | No |
| `conflicting_source_information` | Conflicting counts/details detected across source reports (never silently merged) | No |
| `insufficient_evidence` | Source material lacks enough detail to support a complete draft | No |
| `ai_unavailable` | External AI disabled, unavailable, quota-exhausted, cooled-down, or rejected; deterministic baseline returned | No |
| `stale_draft` | Linked source report(s) changed or verification TTL expired since generation | No |
| `human_edited` | Officer modified draft fields (edits preserved; pending explicit submission) | No |
| `human_submitted` | Officer explicitly submitted the Need Draft for approval | Enters formal NGO approval workflow |

### AI Availability States (`ai_availability_state`)
Explicitly distinguishes: `ai_disabled`, `ai_unavailable`, `quota_exhausted`, `cooldown_active`, `user_preference_disabled`, `privacy_blocked`, and `ai_generated`.

---

## 4. Evidence-Grounding & Hallucination Guards

Enforced server-side in `backend/app/needs_officer/draft_assistance.py`:

1. **Prohibited Authority Claims Rejected:** Any output claiming the need is "officially verified", "already approved", "auto-approved", "automatically submitted", "aid confirmed", "fulfilled", or "guaranteed aid" is rejected and reverted to the deterministic baseline.
2. **No Fabricated Quantities/Units:** Every AI-suggested resource quantity is checked against explicit numbers present in source submissions or deterministic baseline resources; unsupported quantities are stripped and flagged in `missing_information` and `review_warnings`.
3. **No Fabricated Localities:** Proposed `general_locality` must share verified location tokens with source reports or group metadata; otherwise the verified source locality is preserved.
4. **No Fabricated Concrete Dates:** Concrete `YYYY-MM-DD` dates in `relevant_time_window` that never appeared in any source report are cleared and flagged in `ambiguities`.
5. **Conflicts Never Silenced:** Deterministic conflicts are always unioned with AI `conflicting_evidence`, forcing `conflicting_source_information` even if the model returned `ready_for_human_review`.
6. **Human Edits Never Silently Overwritten:** Regenerating AI assistance on an edited draft in `NeedDraftEditor.tsx` opens a side-by-side comparison panel (`Apply Suggestion`, `Fill Empty Fields Only`, or `Keep My Edits`) rather than clobbering user edits.

---

## 5. Server-Side Configuration & Zero-Billing Posture

All AI and paid-billing flags remain strictly `false` by default in `backend/app/core/config.py` and `backend/.env.example`:

```env
UNITECARE_AI_ENABLED=false
UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED=false
UNITECARE_AI_NEED_DRAFT_MAX_SOURCE_CHARS=12000
UNITECARE_AI_NEED_DRAFT_MAX_OUTPUT_CHARS=4000
UNITECARE_AI_NEED_DRAFT_MAX_ATTEMPTS=2
UNITECARE_AI_NEED_DRAFT_TTL_HOURS=168
UNITECARE_AI_NEED_DRAFT_REGENERATION_COOLDOWN_SECONDS=10
UNITECARE_AI_ALLOW_PAID_MODELS=false
UNITECARE_AI_ALLOW_BILLING_UPGRADE=false
UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false
UNITECARE_AI_ALLOW_MOCK_PROVIDER=false
```
