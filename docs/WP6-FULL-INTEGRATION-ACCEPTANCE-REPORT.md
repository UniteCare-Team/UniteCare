# UniteCare — WP6 Complete Cross-Module Integration & Final Acceptance Report

**Date:** 2026-11-17  
**Repository:** `https://github.com/UniteCare-Team/UniteCare`  
**Verified `main` Baseline SHA:** `2bab150a9c64a7657e1230fb83ac0a905b05ef6c` (PR #13 merge commit on `main`)  
**PR #12 Merge Commit:** `d3b89f2649ce93ad036e16a22fe4f574db6c81ed` (head `e8866d48aa89918685d326872e92175eeac6c513`, ancestor of `main`)  
**PR #13 Merge Commit:** `2bab150a9c64a7657e1230fb83ac0a905b05ef6c` (head `41c123fe58c8a1b9a8b8cedb1ad7e06d8ded9dd5`, ancestor of `main`)  
**Closure Audit Branch / Worktree:** `audit/wp6-final-acceptance-closure` (`UniteCare-wp6-final-acceptance-closure`)  
**Unified Alembic Head:** `0009_wp6_d_lifecycle_persistence`  
**Final Acceptance Verdict:** **`WP6 CODE-INTEGRATED, ACCEPTANCE EVIDENCE INCOMPLETE`**

---

## 1. Executive Summary & Evidence Classification Framework

Work Package 6 (`WP6-A` Organization & Branch Core, `WP6-B` NGO Onboarding & Verification, `WP6-C` Governance, Ownership & Invitations, and `WP6-D` Organization & Branch Lifecycle Management) is integrated on `main` via **PR #12** and **PR #13**.

This closure audit independently resolved historical CI evidence discrepancies (`637` vs `638` backend tests; PR #12 vs PR #13 checkout refs), hardened PostgreSQL E2E isolation so it never mutates shared `public` tables, re-executed full PostgreSQL 18.6 migrations and backend/frontend suites, applied genuine frontend integration fixes uncovered during live-stack preparation, attempted live Chrome DevTools browser verification, and reconciled `docs/UNITCARE-MASTER-PROJECT-TRACKER.md`.

Every verification area below is classified strictly under one of six categories:

- **Newly executed and verified during this closure**
- **Previously verified and supported by retained evidence**
- **Reported by the developer but not independently reproduced**
- **Blocked by an external dependency**
- **Deferred to a downstream work package**
- **Not tested**

### Summary Acceptance Matrix

| Subsystem / Verification Area | Evidence Classification | Verdict | Key Verification Notes |
|---|---|---|---|
| **PR #12 & PR #13 Ancestry on `main`** | Newly executed and verified during this closure | `VERIFIED` | Both `d3b89f2649ce93ad036e16a22fe4f574db6c81ed` (PR #12) and `2bab150a9c64a7657e1230fb83ac0a905b05ef6c` (PR #13) confirmed ancestors of `origin/main`. |
| **PR #13 & `main` CI Metadata Resolution** | Newly executed and verified during this closure | `VERIFIED` | PR #13 runs `44112682983` / `44112683062` (`refs/remotes/pull/13/merge`, `845f346`) and post-merge `main` push runs `44113302039` / `44113302366` (`2bab150`) all passed (`638` backend + `37` frontend tests). Historical `637 passed` log (`44081878690`) belonged to PR #12 (`f0fc1f7`). |
| **WP6-A / B / C / D Backend Pytest Suite** | Newly executed and verified during this closure | `VERIFIED` | `638 collected, 638 passed, 0 failed, 0 skipped` (`ruff check`, `ruff format --check`, `compileall`, and PostgreSQL `TEST_DATABASE_URL` run cleanly). |
| **PostgreSQL 18.6 Integrated E2E (`test_wp6_postgresql_full_cross_module_journey`)** | Newly executed and verified during this closure | `VERIFIED` | Executed against isolated ephemeral schema `wp6_e2e_{uuid}` in PostgreSQL 18.6 (`4 passed` in `test_wp6_integrated_journey.py`); shared `public` schema left untouched. |
| **SQLite Cross-Module E2E (`test_wp6_full_cross_module_e2e_journey`)** | Newly executed and verified during this closure | `VERIFIED` | Executed and passed (`test_self_verification_prevention` and `test_non_admin_cannot_access_verification_workspace` also passed). |
| **Alembic Migration Upgrade / Downgrade / Re-Upgrade** | Newly executed and verified during this closure | `VERIFIED` | Executed on disposable PostgreSQL 18.6 schema: `head` (`0009_wp6_d_lifecycle_persistence`) created 36 tables; downgrade to `0008` dropped 8 WP6-D tables; downgrade to `0007_wp6_b_onboarding` dropped 7 WP6-C tables; re-upgrade restored 36 tables cleanly. |
| **API Surface & OpenAPI Registration** | Newly executed and verified during this closure | `VERIFIED` | Verified 83 `/api/v1/*` API paths / 93 HTTP operations mounted on `create_app()` and exercised across backend test suites. |
| **Scheduler & Outbox Infrastructure** | Newly executed and verified during this closure | `VERIFIED` | `LifecycleScheduler`, `lifecycle_outbox_messages`, and `organization_outbox_events` persistence/dispatch verified in automated backend & PostgreSQL E2E suites. |
| **Frontend Suites, TypeScript & Production Builds** | Newly executed and verified during this closure | `VERIFIED` | `38 passed, 0 failed, 0 skipped` across `@unitecare/api-client` (13), `@unitecare/ngo-portal` (18), and `@unitecare/platform-admin` (7); `tsc --noEmit` and `next build` passed for both portals. Live server processes (`uvicorn` `:8000` with `/api/v1/health/live` & `/api/v1/health/ready`, `next start` `:3000` & `:3001`) booted cleanly. |
| **NGO Portal Interactive Browser Journeys** | Blocked by an external dependency | `BLOCKED` | Chrome DevTools MCP (`chrome_devtools`) could not connect (`DevToolsActivePort` missing) and no Chrome/Chromium/Playwright binaries exist in the workspace container. Requires manual/automated execution on a browser-enabled host (Section 8 checklist). |
| **Platform Admin Interactive Browser Journeys** | Blocked by an external dependency | `BLOCKED` | Same container browser unavailability (`DevToolsActivePort` missing / Playwright absent). Navigation session-refresh fix applied cleanly, compiled, and built. |
| **External Live Notification Delivery (SMTP / SMS / FCM)** | Blocked by an external dependency | `BLOCKED` | Provider credentials (SMTP, Twilio/SMS, FCM) are not provisioned in local/CI environments; outbox persistence and console dispatchers verified. |
| **Concrete Closure Obligation Adapters (Volunteers, Inventory, Assistance)** | Deferred to a downstream work package | `DEFERRED` | WP6-D fail-closed closure readiness snapshots and interfaces are verified; live domain tables/adapters depend on WP7 (Volunteers), WP8 (Inventory), and WP9 (Assistance). |
| **Mobile Android App (`apps/android`) Hardware / Runtime Testing** | Not tested | `NOT TESTED` | Outside WP6 closure runtime scope in this container; scaffold exists on `main`. |
| **Production Infrastructure & Hosting** | Deferred / Outside WP6 scope | `OUT OF SCOPE` | Multi-AZ DB, reverse proxy/TLS, secret management, object storage buckets, systemd/container runtime, and observability remain WP16 deployment tasks. |

---

## 2. GitHub `main`, PR #12 / PR #13 Ancestry & CI Evidence Forensic Resolution

### 2.1 Why Historical CI Evidence Caused Confusion

Earlier audit commentary cited GitHub Actions logs checking out `refs/remotes/pull/12/merge` (`f0fc1f7`) with `collected 637 items / 637 passed`. Forensic inspection of GitHub PR and workflow metadata confirmed:

- Run **`44081878690`** (job `134034251231`) belonged to **PR #12** (`headRefOid: e8866d48aa89918685d326872e92175eeac6c513` merged into `842176af0689176cbb2918a81ed255bec154fe8c`), prior to adding `test_wp6_postgresql_full_cross_module_journey`.
- **PR #13** (`https://github.com/UniteCare-Team/UniteCare/pull/13`, head `41c123fe58c8a1b9a8b8cedb1ad7e06d8ded9dd5`, base `d3b89f2649ce93ad036e16a22fe4f574db6c81ed`) executed its **own dedicated GitHub Actions runs** and subsequently ran post-merge CI on `main` (`2bab150a9c64a7657e1230fb83ac0a905b05ef6c`):

| Run Context | Run ID & URL | Event & Branch / Target | Checkout Ref & Actual Checked-Out Commit | Result & Test Summary | Evidence Classification |
|---|---|---|---|---|---|
| **PR #12 Backend CI (Historical)** | [`44081878690`](https://github.com/UniteCare-Team/UniteCare/actions/runs/44081878690) (job `134034251231`) | `pull_request` (PR #12) | `refs/remotes/pull/12/merge` (`f0fc1f7`) | `success`: `collected 637 items`, `637 passed, 31 warnings in 93.32s` | Previously verified and supported by retained evidence |
| **PR #13 Backend CI** | [`44112682983`](https://github.com/UniteCare-Team/UniteCare/actions/runs/44112682983) (job `134142248013`) | `pull_request` (`integration/wp6-full-acceptance-sougata` -> `main`) | `refs/remotes/pull/13/merge` (`845f346`, merging `41c123fe58c8a1b9a8b8cedb1ad7e06d8ded9dd5` into `d3b89f2649ce93ad036e16a22fe4f574db6c81ed`) | `success`: Ruff check passed, `192 files already formatted`, Alembic head `0009_wp6_d_lifecycle_persistence`, `collected 638 items`, `638 passed, 33 warnings in 86.10s` (includes PostgreSQL E2E journey `PASSED`) | Previously verified and supported by retained evidence (verified from downloaded GH logs during this closure) |
| **PR #13 Frontend CI** | [`44112683062`](https://github.com/UniteCare-Team/UniteCare/actions/runs/44112683062) (job `134142247594`) | `pull_request` (`integration/wp6-full-acceptance-sougata` -> `main`) | `refs/remotes/pull/13/merge` (`845f346`) | `success`: `@unitecare/api-client` `12 pass`, `@unitecare/ngo-portal` `18 pass`, `@unitecare/platform-admin` `7 pass` (`37` total), `tsc --noEmit` & Next.js builds passed | Previously verified and supported by retained evidence (verified from downloaded GH logs during this closure) |
| **`main` Post-Merge Backend CI** | [`44113302039`](https://github.com/UniteCare-Team/UniteCare/actions/runs/44113302039) (job `134144438165`) | `push` (`main`) | `2bab150a9c64a7657e1230fb83ac0a905b05ef6c` | `success`: `collected 638 items`, `638 passed, 33 warnings in 91.57s` | Previously verified and supported by retained evidence (verified from downloaded GH logs during this closure) |
| **`main` Post-Merge Frontend CI** | [`44113302366`](https://github.com/UniteCare-Team/UniteCare/actions/runs/44113302366) (job `134144439175`) | `push` (`main`) | `2bab150a9c64a7657e1230fb83ac0a905b05ef6c` | `success`: Frontend suites, typechecks, and production builds passed | Previously verified and supported by retained evidence (verified from downloaded GH logs during this closure) |

---

## 3. Closure Code & Test Fixes Applied on `audit/wp6-final-acceptance-closure`

During real PostgreSQL E2E safety review and live browser-stack startup preparation, the following genuine test and frontend-integration defects were repaired:

1. **Isolated Schema Execution for `test_wp6_postgresql_full_cross_module_journey` (`backend/tests/test_wp6_integrated_journey.py`):**
   - Previously ran `TRUNCATE TABLE ... RESTART IDENTITY CASCADE` against the default `public` schema in `TEST_DATABASE_URL`, risking interference with concurrent or shared test state.
   - Replaced with per-run ephemeral schema creation (`wp6_e2e_{uuid4().hex[:12]}`), `connect_args={"options": f"-csearch_path={schema_name}"}`, `Base.metadata.create_all(pg_engine)`, and deterministic `DROP SCHEMA IF EXISTS "{schema_name}" CASCADE` cleanup. Verified `public` schemas and tables remain untouched before and after execution.
2. **Same-Origin Next.js Rewrite Support (`packages/api-client/src/client.ts`, `client.test.ts`, removed `apps/ngo-portal/next.config.mjs`):**
   - `ApiClient` previously treated an explicit `baseUrl: ''` as falsy (`options.baseUrl || ...`), falling back to cross-origin `http://localhost:8000` without CORS middleware, while `apps/ngo-portal/next.config.mjs` shadowed `next.config.js`'s `/api/v1/:path*` rewrite rule.
   - Fixed `ApiClient` constructor to preserve explicit `baseUrl` (`options.baseUrl !== undefined`) and default browser environments to `''` when `NEXT_PUBLIC_API_URL` is unset; removed `apps/ngo-portal/next.config.mjs`; added regression unit test (`ApiClient` test count increased from `12` to **`13`**).
3. **Real Auth Session Sync & WP6-C Governance Integration (`apps/ngo-portal`, `apps/platform-admin`):**
   - Wrapped `apps/ngo-portal/src/app/layout.tsx` in `<LanguageProvider>`, updated `AuthProvider` and `AdminAuthProvider` to re-check session state across client-side `usePathname()` transitions (such as `/login` -> `/` or `/mfa` -> `/applications`), and updated `role-capabilities-ui.test.tsx` test mock to satisfy the updated `AuthContextType`.
   - Replaced `DEMO_CONTEXT.currentOrgId` (`'11111111-...'`) and static mock arrays/fallbacks across `Header.tsx`, `InviteAdministratorDialog.tsx`, `administrators/page.tsx`, `invitations/page.tsx`, `ownership/page.tsx`, `governance/policy/page.tsx`, and `invitation/accept/page.tsx` with real authenticated `useAuth().organization?.id` and live API calls.

---

## 4. Backend, PostgreSQL E2E & Alembic Migration Verification (Newly Executed)

| Check / Suite | Execution Environment | Result | Evidence Classification |
|---|---|---|---|
| **Static Syntax & Lint (`compileall`, `ruff check .`, `ruff format --check .`)** | Closure worktree, Python 3.14.10 (`uv`) | **Passed**: `0` lint errors, `192 files already formatted` | Newly executed and verified during this closure |
| **Full Backend Pytest (`uv run pytest -v` with `TEST_DATABASE_URL`)** | PostgreSQL 18.6 on `localhost:5433` + SQLite in-memory tests | **`638 collected, 638 passed, 0 failed, 0 skipped`** (`109.51s`, `33` upstream FastAPI/Starlette deprecation warnings) | Newly executed and verified during this closure |
| **SQLite Cross-Module Integrated Journey (`test_wp6_full_cross_module_e2e_journey`)** | SQLite in-memory (`tests/test_wp6_integrated_journey.py`) | **PASSED** (alongside `test_self_verification_prevention` and `test_non_admin_cannot_access_verification_workspace`) | Newly executed and verified during this closure |
| **PostgreSQL Cross-Module Integrated Journey (`test_wp6_postgresql_full_cross_module_journey`)** | Ephemeral schema `wp6_e2e_*` in PostgreSQL 18.6 | **PASSED** (`4 passed` in `tests/test_wp6_integrated_journey.py`; shared schemas unchanged after cleanup) | Newly executed and verified during this closure |
| **Alembic Head Check (`uv run alembic heads`)** | `backend/migrations` | Single linear head: `0009_wp6_d_lifecycle_persistence (head)` | Newly executed and verified during this closure |
| **Alembic Upgrade / Downgrade / Re-Upgrade** | Disposable schema `wp6_mig_0f2a01cd79` in PostgreSQL 18.6 | `0001_initial_baseline` -> `0009` (**36 tables**) -> downgrade `0008` (**8 WP6-D tables dropped**, 7 WP6-C tables intact) -> downgrade `0007_wp6_b_onboarding` (**7 WP6-C tables dropped**, WP6-A/B intact) -> re-upgrade `head` (**36 tables restored**); disposable schema dropped | Newly executed and verified during this closure |

### Mounted OpenAPI `/api/v1` Surface (Newly Executed & Verified via `create_app().openapi()`)

- `/api/v1/auth`: 19 paths, 19 operations (WP5-B/C/D password, MFA, OTP, session transport)
- `/api/v1/branches`: 4 paths, 5 operations (WP6-A branch directory, detail, capabilities, status sync)
- `/api/v1/health`: 2 paths, 2 operations (liveness and DB readiness)
- `/api/v1/invitations`: 2 paths, 2 operations (WP6-C public token validation via POST body & acceptance)
- `/api/v1/lifecycle`: 19 paths, 20 operations (WP6-D inactivity clocks, standby, reactivation, reverification, closure readiness, audit, admin overview & scheduler trigger)
- `/api/v1/onboarding`: 16 paths, 17 operations (WP6-B self-registration, email verification, 6-step drafts, uploads, revisions, platform admin review workspace)
- `/api/v1/organizations`: 21 paths, 28 operations (WP6-A org/HQ/branch CRUD + WP6-C owners, administrators, invitations, ownership transfers, governance policy & history)
- **Total Verified API Surface:** **83 distinct API paths / 93 HTTP operations**

---

## 5. Cross-Module Business Journeys, Scheduler, Outbox & Security Verification

### Verified Cross-Module Journeys (Newly Executed in `tests/test_wp6_integrated_journey.py` on SQLite & PostgreSQL 18.6)

- **Journey A (Onboarding & Core Provisioning):** Applicant email registration -> SHA-256 verification token consumption -> 6-step onboarding draft + PDF upload + submission -> Platform Admin correction request & NGO resubmission -> Platform Admin approval automatically provisions canonical WP6-A `Organization` (`active`, `verified`), Headquarters `OrganizationBranch` (`is_headquarters=True`, `branch_code='HQ'`), `NGO_OWNER` role grant, primary `OrganizationOwner`, and WP6-D `LifecycleEntityState` rows (`active`).
- **Journey B (Branch Creation & HQ Guardrails):** Authenticated `NGO_OWNER` creates operational branch `BR-NK-01`, validating HQ uniqueness (`uq_org_branches_one_hq_per_org`), org-scoped branch code uniqueness, and automatic WP6-D branch lifecycle state creation.
- **Journey C (Governance, Invitations & WP5 Auth Integration):** Multi-owner appointment, sole-owner removal block, dual-level ownership transfer review, cryptographic SHA-256 single-use administrator invitation (`POST /organizations/{id}/invitations`), strict normalized email binding rejecting wrong-user redemption (`HTTP 403`), and password initialization via `/api/v1/auth/invitation/setup-password`.
- **Journey D/E (Independent Activity Clocks, Reminders & 180-Day Inactivity):** Non-qualifying `user_login` events do not reset inactivity clocks; qualifying activities advance clocks and clear reminders; advancing beyond 150/180 days fires milestones (`day_30`, etc.) and transitions WP6-D `LifecycleEntityState` to `inactive`, WP6-A `Organization.status` to `inactive`, and WP6-B `OrganizationApplication.verification_status` to `reverification_required`.
- **Journey F (Fail-Closed Reactivation & Mandatory WP6-B Reverification):** Reactivation approval rejects `400 Bad Request` until `POST /api/v1/lifecycle/reactivations/{id}/reverify` completes with a non-self-approving Platform Admin and restores `OrganizationApplication.verification_status = 'verified'` and `Organization.verification_status = 'verified'`.
- **Journey G/H (Standby, Closure Readiness, Scheduler & Transactional Outbox):** Standby placement/extension/auto-resumption, fail-closed branch closure readiness (`ClosureCheckType.VOLUNTEER`, `INVENTORY`, `ASSISTANCE` blocking until cleared), immutable `lifecycle_audit_events`, and `LifecycleScheduler` emission into `lifecycle_outbox_messages` & `organization_outbox_events` (`OrganizationOutboxEvent`).

### Security Controls Verified (Newly Executed in 638-Test Backend Suite & UI Capability Matrix Tests)

- Argon2id password hashing + constant-time failure paths (`app/auth/`).
- Mandatory Platform Admin TOTP MFA + single-use recovery codes + encrypted secret storage (`AES-256-GCM`).
- Server-side `user_sessions` (SHA-256 digests), double-submit CSRF cookie + header validation + `csrf_trusted_origins` checking (`app/sessions/`).
- Anti-self-approval conflict-of-interest checks on onboarding approval, WP6-B reverification, and WP6-D reactivation review.
- Strict tenant, branch, and role-scope isolation (`PLATFORM_ADMIN`, `NGO_OWNER`, `NGO_HQ_ADMIN`, `BRANCH_ADMIN`).

---

## 6. Frontend Build, Test & Browser Acceptance Status

### Automated Frontend Verification (Newly Executed & Verified During This Closure)

| Package / Portal | Unit Tests | TypeScript (`tsc --noEmit`) | Production Build (`next build`) | Runtime Daemon Boot Check | Evidence Classification |
|---|---|---|---|---|---|
| **`@unitecare/api-client`** | **13 passed, 0 failed, 0 skipped** | **Passed** | N/A (workspace library) | N/A | Newly executed and verified during this closure |
| **`@unitecare/ngo-portal`** | **18 passed, 0 failed, 0 skipped** (capability matrix + governance rules) | **Passed** | **Passed** (`17` App Router pages compiled cleanly) | `next start -p 3000` booted (`Ready in 417ms`) against FastAPI `:8000` (`live`/`ready` OK) | Newly executed and verified during this closure |
| **`@unitecare/platform-admin`** | **7 passed, 0 failed, 0 skipped** | **Passed** | **Passed** (`12` App Router pages compiled cleanly) | `next start -p 3001` booted (`Ready in 463ms`) against FastAPI `:8000` (`live`/`ready` OK) | Newly executed and verified during this closure |
| **Total Frontend Automated Suite** | **38 passed, 0 failed, 0 skipped** | **All 3 packages passed** | **Both web portals built cleanly** | Live server health probes passed (`{"status":"alive"}`, `{"database":"connected"}`) | Newly executed and verified during this closure |

### Browser Acceptance Classification (`BLOCKED`)

Real browser interaction testing via Chrome DevTools (`browser` subagent `732698af-81a6-4c9d-89c5-385ba31cf30b`) was attempted against live servers (`:8000`, `:3000`, `:3001` backed by disposable PostgreSQL schema `wp6_browser_e2e`) and failed immediately because:

1. Chrome DevTools MCP reported: `Could not find DevToolsActivePort for chrome at /home/sougata_ghosh/.config/google-chrome/DevToolsActivePort (ENOENT)`.
2. Local host binary inspection confirmed neither `google-chrome`, `chromium`, `chromium-browser`, `firefox`, nor `playwright` / `~/.cache/ms-playwright` is installed in this Linux container.

Accordingly, **all interactive UI screens in both `@unitecare/ngo-portal` and `@unitecare/platform-admin` are explicitly classified as `BLOCKED`**, not `PASS`. Production builds and unit tests do not substitute for interactive browser verification.

---

## 7. Remaining Blockers & Downstream / Out-of-Scope Dependencies

1. **Interactive Chrome/Playwright Browser Verification (`BLOCKED` — Environment Dependency):** Must be executed in a Chrome- or Playwright-equipped desktop/CI environment using Section 8 below before promoting `WP6` to `WP6 FULLY ACCEPTED`.
2. **External Notification Delivery (`BLOCKED` — External Provider Credentials):** Live SMTP, Twilio/SMS, and FCM credentials remain unprovisioned; email/SMS/push delivery falls back to console/mock dispatchers and PostgreSQL outbox queues.
3. **Downstream WP7–WP12 Obligation Adapters (`DEFERRED`):** WP6-D branch closure readiness enforces fail-closed interfaces, while concrete live volunteer shifts (WP7), inventory batches (WP8), and community assistance obligations (WP9) are deferred to their respective work packages.
4. **Mobile React Native / Android Live Runtime (`NOT TESTED` in Closure):** `@unitecare/android` live device verification is outside this web/backend WP6 closure pass.
5. **Production Infrastructure & Deployment (`OUT OF SCOPE`):** Reverse proxy/TLS termination, Multi-AZ PostgreSQL topology, encrypted private object storage (S3/GCS), process supervision, and Prometheus/Grafana telemetry belong to WP16.

---

## 8. Reproducible Manual / Playwright Browser Acceptance Checklist (To Unblock Phase E)

Run the following checklist on a host with Google Chrome (`--remote-debugging-port=9222` or Chrome remote debugging enabled) or Playwright installed:

1. **Start Stack Against Isolated Schema:** Migrate a fresh schema (`alembic upgrade head`), seed a `PLATFORM_ADMIN` with an enrolled TOTP factor, start FastAPI (`uvicorn app.main:create_app --factory --port 8000` with `UNITECARE_ENVIRONMENT=development`, `UNITECARE_CSRF_SECRET_KEY`, and `UNITECARE_CSRF_TRUSTED_ORIGINS='["http://localhost:3000","http://localhost:3001"]'`), and run `pnpm --filter @unitecare/ngo-portal start` (`:3000`) + `pnpm --filter @unitecare/platform-admin start` (`:3001`).
2. **NGO Portal Onboarding (`http://localhost:3000`):**
   - [ ] `/register`: Register applicant via Account Modal; retrieve dev verification token from backend logs.
   - [ ] `/verify-email`: Verify token and confirm account activation.
   - [ ] `/register` (Steps 1–6): Save draft, reload page to verify PostgreSQL persistence, upload a valid `.pdf` in Step 5, and submit application.
   - [ ] `/applications` & `/applications/[id]`: Confirm submitted status and apply corrections when requested by Platform Admin.
3. **Platform Admin Verification & Lifecycle (`http://localhost:3001`):**
   - [ ] `/login` -> `/mfa`: Authenticate with Platform Admin password + valid 6-digit TOTP code (`uc_session` + `uc_csrf_token` cookies set via Next.js `/api/v1` proxy).
   - [ ] `/applications` & `/applications/[id]`: Open applicant submission, verify documents, request correction, then approve after NGO resubmission; confirm PostgreSQL provisions Organization, HQ Branch, and Lifecycle rows.
   - [ ] `/admin/lifecycle/overview`, `/admin/lifecycle/organizations/[orgId]`, `/admin/lifecycle/branches/[branchId]`, `/admin/lifecycle/audit`, `/admin/lifecycle/scheduler`: Place standby / extend / resume, inspect reactivation/reverification gates, inspect branch closure readiness, view audit events, and run manual scheduler trigger.
4. **Post-Approval NGO Portal & RBAC (`http://localhost:3000`):**
   - [ ] `/login` as NGO Owner -> `/`: Confirm `useAuth()` loads real `organization` & HQ dashboard without console errors.
   - [ ] `/profile`, `/branches`, `/branches/[id]`: Verify HQ branch (`HQ`) and create/manage secondary branch.
   - [ ] `/administrators`, `/invitations`, `/ownership`, `/governance/policy`: Issue invitation, inspect pending list, inspect ownership & policy views against real org UUID, and complete `/invitation/accept?token=...` as invitee.
   - [ ] Confirm NGO Owner session receives `403`/access denied on Platform Admin endpoints (`http://localhost:3001/applications` or `/api/v1/lifecycle/admin/overview`).
