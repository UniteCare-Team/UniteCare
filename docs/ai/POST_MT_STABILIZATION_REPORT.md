# UniteCare Post-MT-01–MT-16 Stabilization & MT-05 Defect Fix Report

**Date:** 2026-12-10  
**Repository:** `UniteCare-Team/UniteCare` (shared Linux SSH workspace `/workspace/UniteCare`)  
**Base Branch & Commit:** `main` @ `bfba7d0a9e5c84d27d25d417cd335444d7c965cb` (PR #68 `fix/ai-pre-live-stabilization` merged)  
**Feature Branch:** `fix/post-mt-manual-workflow-stabilization`  
**Alembic Migration Head:** `0022_ai_cluster_context_verification` (unchanged — zero new migrations needed)  
**AI & Billing Posture:** `UNITECARE_AI_ENABLED=false`, all Phase 3–8 task flags `false`, `UNITECARE_AI_ENABLED_PROVIDERS=[]`, zero API keys configured, zero live external AI provider calls executed, zero Render/deployment secrets modified.

---

## 1. Executive Summary

Following the merge of PR #68 (`bfba7d0a9e5c84d27d25d417cd335444d7c965cb`, fixing `BUG-1`–`BUG-4`), deployed staging manual testing with AI disabled (**MT-01 through MT-05**) confirmed that public navigation, authentication/RBAC, application tracking, and baseline `/api/v1/ai/status` work cleanly, while identifying **five concrete manual-workflow defects in MT-05** (`BUG-MT05-01` through `BUG-MT05-05`) during Need Officer draft creation and translation fallback.

This stabilization PR resolves all five MT-05 defects at the root cause across backend schemas/services, the shared `@unitecare/api-client`, and the Next.js NGO Portal, adds offline unit/component/14-step end-to-end integration tests, and keeps all external AI providers strictly disabled pending team review and staging retest.

---

## 2. MT-01–MT-16 Test Results Matrix (Honest Evidence Record)

> **Evidence Rule:** Only tests explicitly observed and recorded by the team are marked `PASS` or `FAIL`. Tests **MT-06 through MT-16** require controlled live-provider activation and have **not yet been executed** on deployed staging; they are recorded honestly as `NOT RUN`.

| Test ID | Area | Recorded Deployed Staging Result | Status | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **MT-01** | Public Landing & Navigation | Public landing loads; `/officer/overview` redirects unauthenticated users cleanly | **PASS** | Confirmed with AI disabled |
| **MT-02** | Auth & Role Authorization | Needs Officer login & org/branch scoping behave as expected | **PASS** | Confirmed with AI disabled |
| **MT-03** | NGO Application / Status Workflow | Application tracking renders cleanly with no AI interference | **PASS** | Confirmed with AI disabled |
| **MT-04** | AI Status Baseline (`GET /api/v1/ai/status`) | Returns AI disabled, zero-billing enforced, zero secret exposure | **PASS** | `UNITECARE_AI_ENABLED=false` |
| **MT-05** | Manual Fallback When AI Disabled | Exposed `BUG-MT05-01` through `BUG-MT05-05` in Need Draft & Translation UI | **FAIL → FIXED OFFLINE** | Fixed in this PR; **requires deployed staging retest** |
| **MT-06** | User AI Preference OFF Enforcement | No recorded team staging execution yet | **NOT RUN** | Pending controlled live-provider testing |
| **MT-07** | AI Status With 1 Provider Configured | No recorded team staging execution yet | **NOT RUN** | No live provider configured |
| **MT-08** | Document & Field-Report Understanding | No recorded team staging execution yet | **NOT RUN** | No live provider configured |
| **MT-09** | Context Verification (Need Matching) | No recorded team staging execution yet | **NOT RUN** | No live provider configured |
| **MT-10** | Need Clustering & Group Verification | No recorded team staging execution yet | **NOT RUN** | No live provider configured |
| **MT-11** | Draft Generation, Edits & Human Submit | No recorded team staging execution yet | **NOT RUN** | No live provider configured |
| **MT-12** | Inventory Assistance (Catalog-Grounded) | No recorded team staging execution yet | **NOT RUN** | See Section 4 (no standalone Inventory module) |
| **MT-13** | Multilingual Translation (EN/HI/BN) | No recorded team staging execution yet | **NOT RUN** | `BUG-1` merged; `BUG-MT05-02`/`03` fixed here |
| **MT-14** | Privacy-Blocked Request Behavior | No recorded team staging execution yet | **NOT RUN** | No live provider configured |
| **MT-15** | Rate-Limit / Quota / Cooldown Behavior | No recorded team staging execution yet | **NOT RUN** | No live provider configured |
| **MT-16** | Provider Unavailable Behavior | No recorded team staging execution yet | **NOT RUN** | No live provider configured |

---

## 3. Root-Cause Fixes Implemented (BUG-MT05-01 to BUG-MT05-05)

| Defect ID | Root Cause Confirmed in Source | Implemented Fix | Files Changed |
| :--- | :--- | :--- | :--- |
| **BUG-MT05-01** | `service.py:6362–6365` hardcoded `"[AI-suggested draft summary — requires human verification]\n"` into `problem_summary`, line `6413` injected `"[Officer-reviewed Phase 6 extraction notes]"`, and lines `6306/6317` appended `"(AI suggested baseline from reported count)"` into resource item names — all copied directly into `NeedDraftEditor` inputs and persisted to `CommunityNeed`. | Removed all operational AI-status/review prefixes from `problem_summary` and deterministic resource names at the data source. Added a dedicated non-content status banner (`data-testid="draft-deterministic-fallback-notice"`) in `NeedDraftEditor.tsx` outside the description textarea. | `backend/app/needs_officer/service.py`, `apps/ngo-portal/src/components/officer/NeedDraftEditor.tsx` |
| **BUG-MT05-02** | Contaminated draft descriptions flowed via `sourceText={description}` into `MultilingualTranslationPanel.tsx`, displaying AI review notices inside `original_text`. | Eliminated notice contamination at the source (`service.py`), preserved `original_text` verbatim in backend & UI, and kept all translation availability/warning notices strictly outside editable original and translated text values. | `backend/app/needs_officer/service.py`, `apps/ngo-portal/src/components/officer/MultilingualTranslationPanel.tsx` |
| **BUG-MT05-03** | `MultilingualTranslationPanel.tsx:258–277` unconditionally displayed `"AI-Assisted Translation (Human Review Required)"` on the right pane even when `translated_text` was `null` (`ai_unavailable`/`disabled`), and offered no manual human translation input. | Distinguished four explicit states: **Original Text (Preserved)**, **AI-Assisted Translation (Human Review Required)** (only when an actual distinct translation succeeded), **Translation Unavailable — Manual Entry Optional**, and **Manual Translation (Human Entered)** with an empty editable textarea (`data-testid="manual-translation-input"`) and explicit apply button (`data-testid="use-manual-translation-btn"`), also accessible when AI is disabled. | `apps/ngo-portal/src/components/officer/MultilingualTranslationPanel.tsx` |
| **BUG-MT05-04** | `CommunityNeed.pin_code` (`String(16), nullable=True`) already existed in `backend/app/needs/models.py:352` (zero DB migration required), but was omitted from Need Draft create/update/detail/assist schemas, service persistence, `@unitecare/api-client`, `NeedDraftEditor.tsx`, preview modal, and approval detail view. | Wired optional `pin_code` end-to-end across Pydantic schemas (with Indian 6-digit validation `^[1-9][0-9]{5}$` when supplied for `IN`, normalizing blank/`None` cleanly for backward compatibility), `service.py` (propagating `primary_sub.pin_code` only when present — never fabricating), `@unitecare/api-client`, `NeedDraftEditor.tsx` (`data-testid="draft-pin-code-input"`, inline validation, preview modal, reopen hydration), and `officer/approvals/[id]/page.tsx`. | `backend/app/needs_officer/schemas.py`, `backend/app/needs_officer/service.py`, `packages/api-client/src/types.ts`, `apps/ngo-portal/src/components/officer/NeedDraftEditor.tsx`, `apps/ngo-portal/src/app/(workspace)/officer/approvals/[id]/page.tsx` |
| **BUG-MT05-05** | Auto-populated fallback/AI fields (`title`, `description`, location/PIN, `urgency`, `category`, `required_resources`) had no per-field visual review distinction from officer-edited values. | Added accurate `suggested_fields` tracking on backend provenance and per-field `Fallback Suggested — Review Required` / `Suggested — Review Required` vs `Edited by Officer` badges in `NeedDraftEditor.tsx`. Editing transitions the badge cleanly; `Fill Empty Fields Only` and comparison refreshes never overwrite officer edits; preview/submission modal highlights unreviewed suggested fields and preserves explicit human confirmation. | `backend/app/needs_officer/service.py`, `apps/ngo-portal/src/components/officer/NeedDraftEditor.tsx` |

---

## 4. Inventory Module Status Clarification

During manual testing, the team noted that an NGO **Inventory** module was not available. Codebase inspection confirms:

- UniteCare currently has **no standalone NGO Inventory / warehouse stock ledger module**.
- Phase 7 (`InventoryAssistancePanel.tsx`) is an embedded, catalog-grounded supply-suggestion assistant inside `NeedDraftEditor` and `WorkOrderPane` backed by static verified catalog definitions (`backend/app/needs_officer/catalog.py`) with `stock_verified=False` permanently enforced.
- In accordance with stabilization scope, no synthetic or ad-hoc Inventory module was invented in this PR.

---

## 5. Automated Verification Evidence (Executed Offline, Zero Live Provider Calls)

- **Backend Lint, Format, Compile & Alembic Head:**
  - `uv run ruff check .` → **All checks passed**
  - `uv run ruff format --check .` → **310 files already formatted**
  - `uv run python -m compileall -q app` → **Pass (exit 0)**
  - `uv run alembic heads` → **`0022_ai_cluster_context_verification (head)`** (single head, zero new migrations)
- **Backend Pytest Suites (`-o cache_dir=/tmp/pytest_cache`):**
  - `tests/test_post_mt05_manual_workflow_stabilization.py` (18 tests: PIN validation, BUG-MT05-01–05 API/DB checks, and full 14-step end-to-end manual workflow integration test with all AI flags `false`) + `tests/test_ai*.py` + `tests/test_config.py` + `tests/test_wp7_needs_officer_workspace.py` + `tests/test_needs*.py` → **163 passed, 1 skipped, 0 failed** (the 1 local skip is the PostgreSQL-only concurrency test requiring `TEST_DATABASE_URL`, executed in GitHub Actions `Backend CI`).
- **Shared API Client (`@unitecare/api-client`):**
  - `pnpm --filter @unitecare/api-client test` → **38 passed, 0 failed** (including new `BUG-MT05-04` PIN code contract test)
  - `pnpm --filter @unitecare/api-client exec tsc --noEmit` → **Pass (0 errors)**
- **NGO Portal (`@unitecare/ngo-portal`):**
  - `pnpm --filter @unitecare/ngo-portal test` → **154 passed, 0 failed** (including new `src/post-mt05-stabilization.test.tsx`)
  - `pnpm --filter @unitecare/ngo-portal exec tsc --noEmit` → **Pass (0 errors)**
  - `pnpm --filter @unitecare/ngo-portal build` → **Pass (41/41 routes compiled cleanly)**

---

## 6. Deployed Staging Retest Checklist (After PR Review & Merge)

1. Confirm `UNITECARE_AI_ENABLED=false` and all task flags `false` on staging.
2. Submit a synthetic manual field report (with a known 6-digit Indian PIN code such as `743370`, and one without a PIN code).
3. Open **Prepare Formal Community Need** from the submission and trigger deterministic fallback:
   - Verify Need Description contains clean operational text with **zero** `[AI-suggested...]` or availability notices.
   - Verify the separate non-content fallback notice appears in the AI Assist panel.
   - Verify populated fields display `Fallback Suggested — Review Required` badges and editing a field changes its badge to `Edited by Officer`.
   - Verify PIN / Postal Code field is present, validates invalid Indian PINs (e.g., `123` / `012345`), accepts blank or valid 6-digit PIN (`743370`), never fabricates a missing PIN, appears in Draft Preview, persists across Save/Reopen, and appears on the Approval Detail screen.
4. Open the **Operational Text Translation** panel with AI disabled:
   - Verify `Original Text (Preserved)` matches the description verbatim with zero appended notices.
   - Verify the right pane states `Translation Unavailable — Manual Entry Optional` (never `AI-Assisted Translation`).
   - Verify manual human translation can be typed and applied cleanly without altering original text or duplicating notices on save/reopen.
5. Only after **MT-05** passes cleanly on staging should the team decide on controlled single-provider activation for **MT-06 through MT-16**.

> **Follow-up Workflow Simplification:** See [`NEEDS_OFFICER_WORKFLOW_SIMPLIFICATION.md`](./NEEDS_OFFICER_WORKFLOW_SIMPLIFICATION.md) for subsequent Assessment Group deletion, sensitivity-only approval correction, direct Return-for-Correction navigation, active incoming Field Submissions queue rules, and Need Officer UX simplification. MT-05 remains pending live staging manual acceptance.
