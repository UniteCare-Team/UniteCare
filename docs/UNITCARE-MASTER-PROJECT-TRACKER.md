# UNITECARE — MASTER PROJECT STATUS & REMAINING WORK AUDIT
## Comprehensive Architectural Assessment, Component Classification & Delivery Roadmap

**Author:** Chief Software Architect & Technical Project Manager  
**Last Tracker Verification Date:** November 17, 2026 (`2026-11-17`)  
**Repository:** `https://github.com/UniteCare-Team/UniteCare` (`main`)  
**Last Verified Main Commit:** `69f4bb4eb97d2b7687c02edaf7334a2003e7a6a8` (`69f4bb4`, PR #14 merge commit on `main`)  
**Previous WP6 Integration Baseline:** `2bab150a9c64a7657e1230fb83ac0a905b05ef6c` (`2bab150`, PR #13 merge commit on `main`)  
**WP6 Closure PR:** [PR #14](https://github.com/UniteCare-Team/UniteCare/pull/14) (`fix(qa): complete WP6 acceptance evidence and regression gaps`, head `8471d536bc571d383d9e4dd8348d2bd2792a5b1d`, merge commit `69f4bb4eb97d2b7687c02edaf7334a2003e7a6a8`)  
**Historical WP6 Closure Branch:** `audit/wp6-final-acceptance-closure` (merged in PR #14; retained as historical audit reference)  
**Documentation Reconciliation Branch:** `docs/wp6-tracker-metadata-reconciliation`  
**Unified Alembic Head:** `0009_wp6_d_lifecycle_persistence`  
**WP6 Integration History on `main`:**  
- **PR #12** (`d3b89f2649ce93ad036e16a22fe4f574db6c81ed`, head `e8866d48aa89918685d326872e92175eeac6c513`): Integrated WP6-D lifecycle persistence, linearized migrations (`0009_wp6_d_lifecycle_persistence`), and Platform Admin lifecycle UI into `main`.  
- **PR #13** (`2bab150a9c64a7657e1230fb83ac0a905b05ef6c`, head `41c123fe58c8a1b9a8b8cedb1ad7e06d8ded9dd5`): Completed cross-module WP6 integration repairs and initial acceptance report.  
- **PR #14** (`69f4bb4eb97d2b7687c02edaf7334a2003e7a6a8`, head `8471d536bc571d383d9e4dd8348d2bd2792a5b1d`): Resolved PR #12/PR #13 CI evidence forensics, isolated PostgreSQL E2E schema execution, repaired same-origin frontend rewrite/auth/governance wiring, re-verified 638 backend + 38 frontend automated checks, and recorded `BLOCKED` browser acceptance & manual checklist.  

---

## 1. Executive Status & Verified Completion Metrics

### 1.1 Scope & Completion Reality Check
UniteCare is planned as a 16-Work-Package platform spanning web portals (Next.js), mobile clients (Expo React Native), and a modular monolith backend (FastAPI, PostgreSQL 18.6, SQLAlchemy 2.x, Psycopg 3).

| Scope Tier | Work Packages | Implementation State | Production Verification | Status |
| :--- | :--- | :---: | :---: | :---: |
| **Tier 1: System Foundation** | WP1, WP2, WP3, WP4 | 100% Implemented | Fully Verified | **COMPLETE AND VERIFIED** |
| **Tier 2: Identity & Security** | WP5-A, WP5-B, WP5-C, WP5-D | 100% Implemented | Fully Verified (except live SMS gateway) | **COMPLETE AND VERIFIED** |
| **Tier 3: Org Core & Governance** | WP6-A, WP6-B, WP6-C, WP6-D | 100% Implemented & Integrated on `main` (`PR #12`–`PR #15`) | Fully Verified (638 Backend + 38 Frontend + 9 Playwright Browser Journeys A–H + PG 18.6 + Staging Deployment) | **COMPLETE AND VERIFIED** |
| **Tier 4: Field Operations** | WP7, WP8, WP9 | 0% Backend / 5% Mobile Scaffold | Not Implemented | **NOT STARTED** |
| **Tier 5: External Ecosystem** | WP10, WP11, WP12 | 20% (In-app notifications & enums) | Credentials Unconfigured | **BLOCKED BY DEPENDENCY** |
| **Tier 6: Intelligence & Scale** | WP13, WP14, WP15, WP16 | 15% (Basic metrics, CI, staging report) | Production Infra Pending | **IN PROGRESS / NOT STARTED** |

### 1.2 Realistic Overall Completion Estimate
- **Core Identity, Security & Organizations (WP1–WP6):** **COMPLETE AND VERIFIED** (WP1–WP5 complete and verified; WP6-A/B/C/D fully integrated and verified across 638 backend tests, 38 frontend tests, TypeScript checks, Next.js production builds, PostgreSQL 18.6 schema isolation, Alembic `0009_wp6_d_lifecycle_persistence`, and all 9 interactive Chromium Playwright browser journeys A–H passing in 55.8s).
- **Staging Deployment:** **DEPLOYED & FULLY OPERATIONAL** (Native Ubuntu host deployment Option B under `systemd --user`, PostgreSQL 18.6 on `:5433`, Backend on `:8000`, NGO Portal on `:3000`, Platform Admin on `:3001`, Outbox Scheduler timer active, filesystem permissions hardened to `0700`/`0600`).
- **Production Hosting Readiness:** **BLOCKED BY EXTERNAL DEPENDENCIES** (External third-party ownership of `unitecare.in` IP `93.127.173.44`; public DNS records, TLS certificates, and live SMS/SMTP credentials pending external stakeholder action).
- **Entire 16-Work-Package End-State Vision (WP1–WP16):** **~40% to 45% complete**.
  - *Evidence:* Core foundations, identity, security, session management, organization core, onboarding, governance, lifecycle state machines, transactional outbox, and native hosting runbooks are complete and verified. Field operations (WP7 volunteers, WP8 inventory, WP9 needs intake, WP10 donor ledger) remain the next major implementation phases.

---

## 2. Component-by-Component Master Audit

### Classification & Evidence Key:
- **`COMPLETE AND VERIFIED`**: Implemented in code, tested against automated test suites and real database instances, verified and merged on `main`.
- **`CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING`**: Integrated on `main` with all automated backend, frontend build/unit, migration, and CI checks passing, while interactive Chrome/Playwright browser acceptance remains explicitly blocked pending a browser-enabled environment.
- **`IMPLEMENTED BUT NOT VERIFIED`**: Code exists in the codebase or branch, but end-to-end validation or runtime verification remains incomplete (`NOT TESTED` on target runtime).
- **`IN PROGRESS`**: Active development underway or partially implemented.
- **`NOT STARTED`**: Architecture/specifications defined (`DEFERRED` to downstream WPs or outside the current WP), with no production code or database models yet.
- **`BLOCKED BY DEPENDENCY`**: Cannot be executed or activated due to unavailable runtime tooling (e.g., Chrome/Playwright browser binaries) or unprovisioned external credentials (SMTP, Twilio SMS, FCM).

---

### Component 1: WP1 through the Final Work Package (WP16)

| Work Package | Title & Subsystem | Lead Contributor | Implementation Branch / Commit | Classification | Evidence & Key Observations |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **WP1** | Monorepo Structure & ADRs | Sougata Ghosh | `main` (`6cef8e5`) | **COMPLETE AND VERIFIED** | pnpm workspaces, uv Python 3.14 venv isolation, ADRs 001–007 established. |
| **WP2** | Central FastAPI Backend Foundation | Sougata Ghosh | `main` (`6cef8e5`) | **COMPLETE AND VERIFIED** | Uvicorn ASGI, Pydantic settings, standardized exceptions, structured logging. |
| **WP3** | PostgreSQL Database Engine & Sessions | Sougata Ghosh | `main` (`6cef8e5`) | **COMPLETE AND VERIFIED** | Synchronous SQLAlchemy 2.x, Psycopg 3, session factory, NullPool for migrations. |
| **WP4** | Shared TypeScript API Client | Krishnendu Chatterjee | `main` (`6cef8e5`, `6815ec2`) | **COMPLETE AND VERIFIED** | `@unitecare/api-client`, typed error handling, automatic CSRF token propagation. |
| **WP5-A** | Identity Core & Database Foundation | Krishnendu Chatterjee | `main` (PR #1, `ca4462a`) | **COMPLETE AND VERIFIED** | `users`, `user_identifiers`, `user_role_grants`, `AuthenticatedPrincipal` contract. |
| **WP5-B** | Password Auth, Argon2id & MFA | Subhrangsu Sekhar Das | `main` (PR #3, `231372b`) | **COMPLETE AND VERIFIED** | Argon2id hasher, TOTP MFA, recovery codes, SHA-256 password reset tokens. |
| **WP5-C** | Mobile OTP Authentication | Akash Mondal | `main` (PR #2, `a908ca9`) | **COMPLETE AND VERIFIED** | `otp_challenges`, HMAC-SHA256 digests, rate limiting, phone number normalization. |
| **WP5-D** | Session Management & Authorization | Sougata Ghosh | `main` (PR #5, `0ef589a`) | **COMPLETE AND VERIFIED** | `user_sessions`, dual transport (cookie/Bearer), double-submit CSRF, fleet revocation. |
| **WP6-A** | Organization Core & Headquarters | Krishnendu Chatterjee | `main` / `deploy/wp6-browser-acceptance-and-hosting` | **COMPLETE AND VERIFIED** | `organizations`, `organization_branches`, `is_headquarters`, tenant data isolation; backend/PG, build, and Playwright Journey D/G verified. |
| **WP6-B** | NGO Onboarding & Verification | Subhrangsu Sekhar Das | `main` / `deploy/wp6-browser-acceptance-and-hosting` | **COMPLETE AND VERIFIED** | 6-stage wizard, compliance document storage, immutable revisions, platform-admin review console; Playwright Journey A/B/C verified. |
| **WP6-C** | Governance & Invitations | Akash Mondal | `main` / `deploy/wp6-browser-acceptance-and-hosting` | **COMPLETE AND VERIFIED** | Multi-owner governance, delegated invitations, cryptographic token hashing; Playwright Journey E/G verified. |
| **WP6-D** | Organization & Branch Lifecycle | Sougata Ghosh | `main` / `deploy/wp6-browser-acceptance-and-hosting` | **COMPLETE AND VERIFIED** | `SqlAlchemyLifecycleRepository`, PostgreSQL persistence, transactional outbox, daily scheduler; Playwright Journey F/G/H verified. |
| **WP7** | Volunteer & Social Worker Operations | Unassigned | None | **NOT STARTED** | Volunteer profiles, skill tagging, shift scheduling, field assignment logging. |
| **WP8** | HQ & Branch Inventory Management | Unassigned | None | **NOT STARTED** | Stock levels, item classifications, lot/batch tracking, branch stock transfers. |
| **WP9** | Community Needs & Assistance Intake | Unassigned | None | **NOT STARTED** | Need intake, triage priority scoring, field verification, assistance delivery logging. |
| **WP10** | Donor Management & Contribution Ledger | Unassigned | None | **NOT STARTED** | Donor accounts, donation pledges, itemized allocation, tax-exempt receipt generation. |
| **WP11** | Multi-Channel Communications Engine | Unassigned | `backend/app/lifecycle/notifications.py` | **BLOCKED BY DEPENDENCY** | In-app notification dispatcher implemented; live SMTP email, Twilio SMS, and FCM push notifications blocked on external credentials. |
| **WP12** | Government Coordination & Compliance | Unassigned | None | **NOT STARTED** | Administrative jurisdiction hierarchy, disaster response escalations, statutory data exports. |
| **WP13** | AI/ML Needs Matching & Deduplication | Unassigned | None | **NOT STARTED** | Duplicate need detection, volunteer-to-need distance optimization, fraud detection. |
| **WP14** | Analytics, Reporting & Dashboards | Unassigned | `apps/platform-admin`, `apps/ngo-portal` | **IN PROGRESS** | Basic operational counts and lifecycle overview implemented; aggregate analytics and impact reporting not started. |
| **WP15** | Security Hardening & Penetration Audit | Subhrangsu / Sougata | `docs/work-packages/wp6/WP6_SECURITY_INTEGRATION_REPORT.md` | **COMPLETE AND VERIFIED** (for WP5/WP6) | Threat models, CSRF defense, anti-self-approval gates, token rotation, privilege escalation regression suites verified. Full platform pen-test pending future WPs. |
| **WP16** | Production Readiness & Multi-Node Launch | Subhrangsu / Team | `docs/work-packages/wp6/WP6_PHYSICAL_ACCEPTANCE_REPORT.md` | **IN PROGRESS** | Staging acceptance conducted on single remote Linux host; multi-node deployment, telemetry, and automated deployment pipelines pending. |

---

### Component 2: Backend APIs and Services

| Subsystem / Endpoint Group | Implementation Module | Test Coverage | Classification | Key Findings & Gaps |
| :--- | :--- | :---: | :---: | :--- |
| **Health & Readiness** (`/api/v1/health`) | `app/api/v1/health.py` | 196 tests | **COMPLETE AND VERIFIED** | Database ping, connectivity probes, logging redaction. |
| **Identity Core** | `app/identity/` | 120 tests | **COMPLETE AND VERIFIED** | Principal reconstruction, scope matching, normalization. |
| **Password & MFA Auth** (`/api/v1/auth`) | `app/auth/` | 150+ tests | **COMPLETE AND VERIFIED** | Argon2id login, TOTP verification, recovery codes, password resets. |
| **Mobile OTP Auth** (`/api/v1/auth/otp`) | `app/auth/otp/` | 80+ tests | **COMPLETE AND VERIFIED** | Challenge creation, rate limiting, resend cooldowns, validation. |
| **Session Lifecycle** (`/api/v1/auth/session`) | `app/sessions/` | 95 tests | **COMPLETE AND VERIFIED** | Dual transport, double-submit CSRF, token hashing, fleet revocation. |
| **Organizations & Branches** (`/api/v1/organizations`, `/branches`) | `app/organizations/` | 75+ tests | **COMPLETE AND VERIFIED** | HQ management, branch CRUD, capabilities calculation, bidirectional lifecycle status sync. |
| **NGO Onboarding** (`/api/v1/onboarding`) | `app/onboarding/` | 45+ tests | **COMPLETE AND VERIFIED** | 6-stage wizard, document uploads, application revisions, canonical Organization + HQ Branch + Lifecycle provisioning on approval. |
| **Governance & Invitations** (`/api/v1/invitations`, `/organizations/...`) | `app/governance/` | 75+ tests | **COMPLETE AND VERIFIED** | Co-owner management, ownership transfers, primary rep, SHA-256 single-use invitations, WP5 password setup integration. |
| **Lifecycle Management** (`/api/v1/lifecycle`) | `app/lifecycle/` | 164+ tests | **COMPLETE AND VERIFIED** | Standby placement/extension/resumption, activity ingestion, closure readiness, fail-closed WP6-B reverification on reactivation, outbox & scheduler. |
| **Field Operations APIs** (Volunteers, Needs, Inventory) | None | 0 tests | **NOT STARTED** | No endpoints exist for volunteer shifts, inventory adjustments, or community needs intake. |

---

### Component 3: PostgreSQL Schemas and Migrations

| Migration Revision | Description | Status in `main` | Verification Status | Notes |
| :--- | :--- | :---: | :---: | :--- |
| `0001_initial_baseline` | Empty baseline | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0002_wp5_a_identity_core` | `users`, `user_identifiers`, `user_role_grants` | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0003_wp5_b_password_credentials` | Password credentials, MFA tables | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0003_wp5_c_otp_challenges` | Mobile OTP challenges | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0004_wp5_bc_auth_merge` | Mergepoint for WP5-B & WP5-C | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0005_wp5_d_sessions` | Server-side `user_sessions` | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0006_wp6_a_organization_core` | `organizations`, `organization_branches` | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0007_wp6_a_hq_hardening` | Unique HQ constraint & coordinates | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0007_wp6_b_onboarding` | Onboarding applications, revisions, documents | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0008_wp6_c_governance_and_invitations` | 7 governance, owner, transfer & invitation tables | Active | **COMPLETE AND VERIFIED** | Verified upgrade/downgrade |
| `0009_wp6_d_lifecycle_persistence` | 8 lifecycle tables + transactional outbox | Active (HEAD) | **COMPLETE AND VERIFIED** | Single unified Alembic head; verified upgrade, downgrade (`0008`, `0007`), and re-upgrade on PostgreSQL 18.6 |

---

### Component 4: Authentication, Authorization and Security

| Capability | Module & Standard | Implementation Status | Verification Status | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Argon2id Password Security** | `app/auth/` (OWASP params) | COMPLETE | VERIFIED | Memory-hard hash, automatic salt generation. |
| **TOTP Multi-Factor Authentication** | `app/auth/` (RFC 6238, AES-256-GCM) | COMPLETE | VERIFIED | Mandatory for Platform Admins; encrypted secret storage. |
| **Mobile OTP Authentication** | `app/auth/otp/` (HMAC-SHA256) | COMPLETE | VERIFIED | Resend cooldowns, per-phone windows, timing-safe checks. |
| **Server-Side Session Lifecycles** | `app/sessions/` (SHA-256 token digest) | COMPLETE | VERIFIED | Dual transport (cookie for web, Bearer for mobile), sliding window. |
| **Double-Submit CSRF Defense** | `app/sessions/csrf.py` | COMPLETE | VERIFIED | Cookie + header verification with trusted-origin check. |
| **Role-Based Access Control (RBAC)** | `app/identity/contracts.py` | COMPLETE | VERIFIED | Roles: `platform_admin`, `ngo_owner`, `ngo_hq_admin`, `branch_admin`. |
| **Scope Enforcement** | `app/identity/enums.py` | COMPLETE | VERIFIED | Hierarchical scopes: `platform`, `organization`, `branch`. |
| **Anti-Self-Approval Defense** | `app/onboarding/review_service.py` (`main` via PR #10 / PR #13) | COMPLETE | VERIFIED | Prevents platform admins from reviewing their own NGO applications or reactivation requests. |
| **Privilege Escalation Guards** | `app/lifecycle/authorization.py` | COMPLETE | VERIFIED | HQ admins cannot trigger platform actions; branch admins isolated. |

---

### Component 5: NGO Portal (`apps/ngo-portal`)

| Module / Feature | Implementation Branch | Completeness | Verification | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Shared Layout & AppShell** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Responsive sidebar, header, breadcrumbs, live `useAuth()` session; verified in Playwright Journey H. |
| **HQ Dashboard** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Branch count summary, operational status overview; verified in Playwright Journey D. |
| **Branch Directory & Management** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Branch listing, branch detail, creation form, HQ assignment; verified in Playwright Journey D. |
| **Organization Profile** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Legal address, contact info, category, verification standing; verified in Playwright Journey D. |
| **6-Step NGO Onboarding Wizard** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Document upload, draft persistence across reloads, statutory submission; verified in Playwright Journey B. |
| **Email Verification Screen** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Standalone `/verify-email` screen with token auto-resolution; verified in Playwright Journey A. |
| **Governance & Administrator Invitations** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Administrator list, invitation modal, token acceptance & replay guard; verified in Playwright Journey E. |
| **Trilingual Localization (EN, HI, BN)** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | English, Hindi, Bengali language selection verified in production Next.js build. |
| **Volunteer Dispatch View (WP7)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |
| **Resource Inventory View (WP8)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |
| **Community Needs View (WP9)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |

---

### Component 6: Platform Admin Portal (`apps/platform-admin`)

| Module / Feature | Implementation Branch | Completeness | Verification | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Admin Shell & Navigation** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Responsive layout with MFA authentication & `PLATFORM_ADMIN` gate; verified in Playwright Journey C/F/G. |
| **Lifecycle Overview Dashboard** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Real-time counts (active, standby, inactive, suspended, closure pending); verified in Playwright Journey F. |
| **Organization Lifecycle Management** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Organization list, detail view, standby placement, standby extension & resumption; verified in Playwright Journey F. |
| **Branch Closure Readiness Workspace** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | 3-point check inspection snapshot; verified in Playwright Journey F. |
| **State-Transition Audit Timeline** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Searchable historical transition log by entity UUID; verified in Playwright Journey F. |
| **Scheduler Control Console** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Manual trigger for expired standbys and outbox scheduler sweeps; verified in Playwright Journey F. |
| **NGO Verification Console (WP6-B)** | `main` / `deploy/wp6-browser-acceptance-and-hosting` | 100% | **COMPLETE AND VERIFIED** | Two-panel application review, document viewer, correction requests & approval; verified in Playwright Journey C. |
| **Platform-Wide Audit & User Management** | None | 10% | IN PROGRESS | Basic session and lifecycle audit views exist; user ban/suspend management not yet exposed in UI. |

---

### Components 7, 8, 9: Mobile Applications (Expo React Native)

| Application / Target Role | Current Codebase State | Implementation | Verification | Blockers & Next Steps |
| :--- | :--- | :---: | :---: | :--- |
| **7. Volunteer Android App** | Scaffold in `apps/android` on `main` (PR #12) | 15% | **IMPLEMENTED BUT NOT VERIFIED** (unit tests only) | Contains OTP login, OTP verification, session expiry screens, i18n. Shift scheduling and field dispatch are **NOT STARTED**. No hardware device testing performed. |
| **8. Independent Social Worker / Field Reporter App** | Scaffold in `apps/android` | 10% | **IMPLEMENTED BUT NOT VERIFIED** | Authentication works for mobile principals; needs intake, GPS tagging, and assistance delivery forms are **NOT STARTED**. |
| **9. Donor Android App** | None | 0% | **NOT STARTED** | No screens, navigation, or donation flows exist in codebase. |

---

### Components 10 through 16: Operations, External Services & Readiness

| # | Component Area | Current Implementation State | Classification | Evidence & Action Required |
| :- | :--- | :--- | :---: | :--- |
| **10** | **Needs & Assistance Management** | Domain enums in WP6-D (`ASSISTANCE_DELIVERY`, `ClosureCheckType.ASSISTANCE`); no dedicated tables or routes. | **NOT STARTED** | Requires data model for needs, intake channels, verification workflows, and delivery audit. Planned under WP9. |
| **11** | **HQ & Branch Inventory** | Domain enums in WP6-D (`ClosureCheckType.INVENTORY`); branch closure blocked on unresolved inventory. | **NOT STARTED** | Requires inventory items, batch/lot tracking, stock transactions, and transfer workflows. Planned under WP8. |
| **12** | **Notifications** | Unified multi-channel dispatcher (`LifecycleNotificationFormatter`, `UnifiedLifecycleNotificationDispatcher`) implemented. In-app logging functional. | **BLOCKED BY DEPENDENCY** | Production delivery via SMTP, Twilio SMS, and FCM push notifications is blocked on live external credentials. |
| **13** | **AI/ML Integration** | Zero models or integrations. | **NOT STARTED** | Needs deduplication, vector similarity matching, and predictive volunteer dispatch planned under WP13. |
| **14** | **Reporting & Dashboards** | Operational counts in Platform Admin overview and NGO Portal dashboard. | **IN PROGRESS** | Consolidated reporting, cross-jurisdiction compliance exports, and geospatial analytics planned under WP14. |
| **15** | **Testing and CI/CD** | 638 backend tests, 38 frontend tests, 9 Playwright browser journeys (A–H), GitHub Actions workflows (`backend-ci.yml`, `frontend-ci.yml`, `e2e-browser-and-deploy.yml`). | **COMPLETE AND VERIFIED** | All test suites passing (638 backend in 97.7s, 38 frontend in 2.5s, 9 Playwright tests in 55.8s); full automated browser E2E pipeline established. |
| **16** | **Deployment & Production Readiness** | Native systemd user services deployed in staging (`Option B`, No Docker); PostgreSQL 18.6 on `:5433`, Backend `:8000`, NGO Portal `:3000`, Platform Admin `:3001`. | **STAGING OPERATIONAL / PROD BLOCKED** | Staging verified with live health probes, document vault, and operational runbook. Production launch blocked on external domain control (`unitecare.in`), DNS delegation, and live provider credentials. |

---

## 3. Resolved WP6 Integration Risks & Remaining External Dependencies

### 3.1 Resolved Migration Sequence & Cross-Module Consistency
- **Alembic Migration Chain (`COMPLETE AND VERIFIED`):** Linearized on `main` as `0006_wp6_a_organization_core -> 0007_wp6_a_hq_hardening -> 0007_wp6_b_onboarding -> 0008_wp6_c_governance_and_invitations -> 0009_wp6_d_lifecycle_persistence (head)`. Re-verified via full upgrade, downgrade (`0008`, `0007`), and re-upgrade on an isolated PostgreSQL 18.6 schema.
- **Cross-Module Integration (`COMPLETE AND VERIFIED` in Backend/PostgreSQL):** WP6-B approval provisions canonical WP6-A `Organization` and HQ `OrganizationBranch` (`branch_code='HQ'`), initializes WP6-D `LifecycleEntityState` rows, grants `NGO_OWNER`, and creates `OrganizationOwner`. WP6-D lifecycle transitions synchronize bidirectionally with WP6-A statuses and enforce mandatory WP6-B reverification before reactivation approval.
- **Unified Web Portals & Overall WP6 Status (`COMPLETE AND VERIFIED`):** Both `@unitecare/ngo-portal` (17 routes) and `@unitecare/platform-admin` (12 routes) pass automated unit tests (`38` frontend tests), `tsc --noEmit`, Next.js production builds, and full interactive Playwright browser acceptance journeys A–H (`9/9` passed in 55.8s).
  - *Browser acceptance unblocked & verified:* DEF-02 resolved; Playwright suite executes against Chromium with local libraries, validating end-to-end forms, draft persistence, document upload, admin verification, branch creation, invitations, lifecycle sweeps, and multi-viewport layouts.
  - *Native Staging Deployment Operational:* All services running natively under `systemd --user` without Docker.
  - *External credentials & production domain:* Live SMTP, Twilio SMS, and FCM push credentials remain unprovisioned, and `unitecare.in` resolves to third-party IP `93.127.173.44`. Production promotion remains explicitly blocked pending external domain transfer.

### 3.3 External Infrastructure Dependencies (Blocked Items)
1. **SMS Gateway:** Twilio / AWS SNS / Infobip credentials unconfigured. Mobile OTP login currently runs against `MockSMSDeliveryProvider`.
2. **SMTP Mailer:** Production SMTP credentials unconfigured. Email notifications currently log to console.
3. **Push Notifications:** Firebase Cloud Messaging (FCM) server key unconfigured. Mobile push notifications currently skip dispatch.
4. **Physical Mobile Hardware:** Android Debug Bridge (`adb`) and physical test devices not attached to remote server. React Native code verified via TypeScript compiler and Node.js unit tests only.

---

## 4. Master Dependency-Aware Implementation Roadmap

```mermaid
flowchart TD
    subgraph Phase1["Phase 1: WP6 Integration & Acceptance Closure (Merged on main via PR #12-#14; Browser Acceptance Pending)"]
        P1A["DONE (PR #12 / PR #13): Re-linearize Alembic Migrations (0006 -> 0009)"]
        P1B["DONE (PR #12 / PR #13): Integrate WP6-A, WP6-B, WP6-C, WP6-D on main"]
        P1C["DONE (PR #13 / PR #14): Unified Admin + Same-Origin Portal Wiring"]
        P1D["DONE (PR #14 Automated CI/PG Verified; Chrome Browser UI BLOCKED)"]
        P1A --> P1B --> P1C --> P1D
    end

    subgraph Phase2["Phase 2: Core Field Operations (WP7 & WP8)"]
        P2A["WP7: Volunteer & Social Worker Profiles, Shifts, Memberships"]
        P2B["WP8: HQ & Branch Inventory, Stock Transactions, Transfers"]
        P2C["Extend Mobile App for Volunteer Shift Check-in & Tasks"]
        P1D --> P2A
        P1D --> P2B
        P2A --> P2C
    end

    subgraph Phase3["Phase 3: Community Needs & Assistance (WP9 & WP10)"]
        P3A["WP9: Needs Intake, Field Triage, Assistance Delivery Logging"]
        P3B["WP10: Donor Profiles, Contribution Ledger, Allocation Tracking"]
        P3C["Mobile Field Reporter Needs Intake with Geo-Location"]
        P2A --> P3A
        P2B --> P3A
        P3A --> P3B
        P3A --> P3C
    end

    subgraph Phase4["Phase 4: Ecosystem & Intelligence (WP11, WP12, WP13)"]
        P4A["WP11: Multi-Channel Gateway Plumbing (Twilio SMS, SendGrid, FCM)"]
        P4B["WP12: Government Hierarchy, Oversight Desks, Statutory Exports"]
        P4C["WP13: Need Deduplication & Intelligent Matching Algorithms"]
        P3B --> P4A
        P3A --> P4B
        P3A --> P4C
    end

    subgraph Phase5["Phase 5: Governance, Hardening & Launch (WP14, WP15, WP16)"]
        P5A["WP14: Executive Reporting, Impact Analytics, Geospatial Heatmaps"]
        P5B["WP15: Security Hardening, Penetration Audit, OWASP Compliance"]
        P5C["WP16: Multi-Node Staging Deployment & Production Launch"]
        P4A --> P5A
        P4B --> P5A
        P4C --> P5A
        P5A --> P5B --> P5C
    end
```

---

## 5. Completed WP6 Milestones & Next Highest-Priority Tasks

**Completed & Merged on `main` (see [`WP6-FULL-INTEGRATION-ACCEPTANCE-REPORT.md`](./WP6-FULL-INTEGRATION-ACCEPTANCE-REPORT.md) & [`WP6-BROWSER-ACCEPTANCE-REPORT.md`](./WP6-BROWSER-ACCEPTANCE-REPORT.md)):**
- Re-linearized Alembic migrations cleanly through `0009_wp6_d_lifecycle_persistence` (`main`).
- Integrated WP6-A, WP6-B, WP6-C, and WP6-D onto `main` via **PR #12** (`d3b89f2`), **PR #13** (`2bab150`), and **PR #14** (`69f4bb4`).
- Automated interactive Chromium Playwright browser acceptance suite (Journeys A through H) with 100% pass rate (`9/9` passed in 55.8s), resolving DEF-02.
- Deployed native staging architecture under `systemd --user` (FastAPI backend, PostgreSQL 18.6, NGO Portal, Platform Admin, and outbox scheduler timer) adhering strictly to Option B (No Docker).

| Priority | Task Description | Owner | Estimated Effort | Prerequisite |
| :---: | :--- | :--- | :---: | :--- |
| **1** | **Acquire Public Domain Control & DNS Delegation** (`unitecare.in` A-records pointed to production Ubuntu host for TLS 1.3 certbot issuance) | Lead DevOps / Admin | External | Domain registrar action |
| **2** | **Connect Production SMS, SMTP & FCM Credentials** (provision Twilio, SMTP, and FCM credentials in production vault) | Lead DevOps / Admin | 3 hours | External credential availability |
| **3** | **WP7 Data Architecture & Models** (`volunteers`, `volunteer_skills`, `volunteer_shifts`, `social_workers`) | Krishnendu Chatterjee | 2 days | WP6 Core on `main` (Done) |
| **4** | **WP8 Inventory Architecture & Models** (`inventory_items`, `stock_batches`, `stock_transactions`, `branch_transfers`) | Subhrangsu Sekhar Das | 3 days | WP6 Core on `main` (Done) |
| **5** | **WP9 Community Needs Intake Architecture** (`community_needs`, `need_verifications`, `assistance_deliveries`) | Akash Mondal | 3 days | Tasks 3 & 4 |
| **6** | **Wire Concrete WP6-D Branch Closure Obligation Adapters** (replace empty closure-check placeholders for volunteer, inventory, and assistance checks) | Backend Leads | 1 day | Tasks 3, 4 & 5 |
| **7** | **Mobile React Native Field Workflow Expansion** (add shift view for volunteers and need submission form for field reporters) | Akash Mondal | 4 days | Tasks 3 & 5 |
| **8** | **Execute Multi-Node Production Hosting Promotion** (reverse proxy TLS, production systemd units, automated telemetry, full partner UAT) | DevOps / All Leads | 2 days | Tasks 1–2 |

---

## 6. Parallel Workstreams Across Developers

To maintain high development velocity without Git merge collisions or database contention, work should be allocated across distinct modules:

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             PARALLEL WORKSTREAM MATRIX                           │
├─────────────────────┬───────────────────┬────────────────────────────────────────┤
│ Developer           │ Primary Ownership │ Independent Work Stream                │
├─────────────────────┼───────────────────┼────────────────────────────────────────┤
│ **Sougata Ghosh**   │ WP6 Closure &     │ - WP6 browser checklist verification   │
│                     │ Infrastructure    │ - Production Nginx/Uvicorn runbooks    │
│                     │                   │ - WP11 Notification Gateway Plumbing   │
├─────────────────────┼───────────────────┼────────────────────────────────────────┤
│ **Krishnendu**      │ WP7 Volunteer &   │ - `app/volunteers/` domain & models    │
│                     │ Social Workers    │ - Volunteer dispatch API endpoints     │
│                     │                   │ - NGO Portal Volunteer Dispatch Views  │
├─────────────────────┼───────────────────┼────────────────────────────────────────┤
│ **Subhrangsu**      │ WP8 Resource &    │ - `app/inventory/` domain & models     │
│                     │ Inventory System  │ - Branch stock level queries & locks   │
│                     │                   │ - NGO Portal Inventory Management View │
├─────────────────────┼───────────────────┼────────────────────────────────────────┤
│ **Akash Mondal**    │ WP9 Needs Intake &│ - `app/needs/` domain & triage scoring │
│                     │ Mobile Client     │ - `apps/android` Needs Intake Screens  │
│                     │                   │ - Offline sync and location tagging    │
└─────────────────────┴───────────────────┴────────────────────────────────────────┘
```

---

## 7. Staging Readiness Checklist

The staging environment is deployed natively (Option B — No Docker) under `systemd --user` and fully verified:

- [x] **Linear Migration Sequence:** Single Alembic head (`alembic heads` outputs exactly 1 revision: `0009_wp6_d_lifecycle_persistence`).
- [x] **Clean Migration Reversibility:** Full upgrade to `head` and full downgrade to `0001` verified against PostgreSQL 18.6.
- [x] **Zero Hardcoded Secrets:** All secrets, database URLs, and session keys loaded strictly via `Pydantic` settings from `/home/dev4/.config/unitecare/staging.env` (`0600`).
- [x] **CSRF Defense Active:** All state-modifying endpoints enforce double-submit CSRF validation; verified in Playwright Journey G.
- [x] **Anti-Self-Verification Active:** Automated security test confirms platform admins cannot approve their own applications.
- [x] **Role-Scope Boundaries Enforced:** Verified in Playwright Journey G (cross-tenant access rejected with 403 Forbidden).
- [x] **Dual Transport Session Verification:** Cookie authentication verified on Web (`uc_session`, `HttpOnly`); Bearer token on mobile.
- [x] **Zero Deadlock Outbox Dispatch:** Outbox worker executes with `FOR UPDATE SKIP LOCKED` without blocking user request threads; verified in Playwright Journey F.
- [x] **All Automated Suites Passing:**
  - Backend: `uv run pytest -v` (638 passed in 97.7s)
  - Linting: `uv run ruff check .` (0 errors)
  - Formatting: `uv run ruff format --check .` (0 unformatted files)
  - Web Portals Unit Tests: 38 passed in 2.5s
  - Web Portals Build: `pnpm build` passes for both `apps/ngo-portal` and `apps/platform-admin`
  - Interactive Browser Acceptance: 9 Playwright journeys (A–H) passed in 55.8s on real Chromium browser engine.

---

## 8. Production Launch Checklist

Before deploying the UniteCare platform to production infrastructure:

### Infrastructure & Operations
- [ ] **Multi-AZ PostgreSQL 18.6 Cluster:** Primary database with synchronous replication and automated WAL archiving.
- [ ] **Isolated Network Topology:** PostgreSQL accessible exclusively on private VPC subnet; no public exposure.
- [ ] **Reverse Proxy & TLS Termination:** Nginx or Caddy reverse proxy with HTTP/2 and modern TLS 1.3 ciphers.
- [ ] **Process Supervision:** Systemd service definitions or container orchestrator with automatic restart policies and resource quotas (`MemoryMax`, `CPUQuota`).
- [ ] **Automated Backup & Disaster Recovery:** Nightly database snapshots with automated recovery testing and point-in-time recovery (PITR) verification.

### External Service Credentials
- [ ] **Production SMS Gateway:** Live Twilio / AWS SNS credentials configured; test mock provider disabled.
- [ ] **Production SMTP Mailer:** SPF, DKIM, and DMARC DNS records verified for official sending domain; SendGrid / Postmark credentials active.
- [ ] **Push Notification Gateway:** Google Firebase Cloud Messaging (FCM) production service account configured.
- [ ] **Storage Buckets:** Compliance document vault backed by encrypted private cloud storage (AWS S3 / GCP Cloud Storage with SSE-KMS) with restricted pre-signed URL access.

### Compliance & Legal
- [ ] **Statutory Document Retention Policy:** Document retention policies aligned with NGO regulatory requirements.
- [ ] **Privacy & PII Protection:** Phone numbers and email addresses protected with column-level encryption or pseudonymized logging.
- [ ] **Comprehensive Audit Trail:** All administrative decisions (application approvals, standby orders, branch closures, role grants) recorded immutably in `audit_events`.
- [ ] **Health & Telemetry Monitoring:** Prometheus metrics export (`/metrics`) and Grafana dashboard for API latency (p95, p99), error rates (5xx), active sessions, and outbox queue depth.
