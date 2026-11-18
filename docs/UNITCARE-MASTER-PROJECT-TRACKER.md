# UNITECARE — MASTER PROJECT STATUS & REMAINING WORK AUDIT
## Comprehensive Architectural Assessment, Component Classification & Delivery Roadmap

**Author:** Chief Software Architect & Technical Project Manager  
**Last Tracker Verification Date:** November 18, 2026 (`2026-11-18`)  
**Repository:** `https://github.com/UniteCare-Team/UniteCare` (`main`)  
**Current Main Commit:** `5dcbd132922af08fb148782b941a2e6b7bbdbdc9` (`5dcbd13`, PR #15 merge commit on `main`)  
**Active Managed Deployment Branch:** `deploy/managed-platforms-vercel-render` (PR #17)  
**Target Managed Hosting Infrastructure ($0.00/Month Recurring Budget):**
- Frontends: **Vercel Hobby** (`apps/ngo-portal` and `apps/platform-admin`)
- Central Backend: **Render Free Web Service** (`backend/`, Python 3.14/FastAPI, 512MB RAM, single worker, spins down after 15m)
- Background & Cron: **GitHub Actions Free Scheduled Workflow** (`.github/workflows/lifecycle-scheduler.yml` every 6h, ~120 min/mo)
- Persistence: **Neon Free Managed PostgreSQL 16** (1 GB storage, 100 compute-hours/month, scale-to-zero compute)
- Document Storage: **Cloudflare R2 Free** (Private S3-compatible object storage, 10 GB-mo free, 10MB upload limit)
- Total Recurring Cost: **$0.00/month (Strict Student / Non-Commercial Free-Tier Model)**
**Unified Alembic Head:** `0009_wp6_d_lifecycle_persistence`  
**WP6 Integration History on `main`:**  
- **PR #12** (`d3b89f2649ce93ad036e16a22fe4f574db6c81ed`): Integrated WP6-D lifecycle persistence, linearized migrations (`0009_wp6_d_lifecycle_persistence`), and Platform Admin lifecycle UI into `main`.  
- **PR #13** (`2bab150a9c64a7657e1230fb83ac0a905b05ef6c`): Completed cross-module WP6 integration repairs and initial acceptance report.  
- **PR #14** (`69f4bb4eb97d2b7687c02edaf7334a2003e7a6a8`): Resolved CI evidence forensics, isolated PostgreSQL E2E schema execution, repaired same-origin frontend rewrite/auth/governance wiring, re-verified automated checks.  
- **PR #15** (`5dcbd132922af08fb148782b941a2e6b7bbdbdc9`): Tracker metadata reconciliation.  
- **PR #16 (Historical Unmerged Reference):** Preserved at commit `607a802` for audit reference.  
- **PR #17 (Active $0/Month Managed Hosting & WP6 Acceptance):** Converted to 100% free-tier managed cloud architecture (Vercel Hobby + Render Free + Neon Free + Cloudflare R2 Free + GitHub Actions Free). Validated with direct Neon connection separation (`MIGRATION_DATABASE_URL`, `SCHEDULER_DATABASE_URL`), fail-closed advisory locks, honest notification delivery semantics, server-mediated R2 storage, 673 passing backend tests, 38 passing frontend tests, and 9 passing Playwright browser journeys A–H. Ready for human review and merge.

---

## 1. Executive Status & Verified Completion Metrics

### 1.1 Scope & Completion Reality Check
UniteCare is planned as a 16-Work-Package platform spanning web portals (Next.js), mobile clients (Expo React Native), and a modular monolith backend (FastAPI, PostgreSQL 16/18, SQLAlchemy 2.x, Psycopg 3).

| Scope Tier | Work Packages | Implementation State | Production Verification | Status |
| :--- | :--- | :---: | :---: | :---: |
| **Tier 1: System Foundation** | WP1, WP2, WP3, WP4 | 100% Implemented | Fully Verified | **COMPLETE AND VERIFIED** |
| **Tier 2: Identity & Security** | WP5-A, WP5-B, WP5-C, WP5-D | 100% Implemented | Fully Verified (except live SMS gateway) | **COMPLETE AND VERIFIED** |
| **Tier 3: Org Core & Governance** | WP6-A, WP6-B, WP6-C, WP6-D | 100% Implemented & Integrated on `main` (`PR #12`–`PR #15`) | Automated Checks Verified (645 Backend + 38 Frontend + Playwright Journeys A–H); Managed Cloud Infrastructure Prepared | **COMPLETE, CODE-INTEGRATED, MANAGED PLATFORM DEPLOYMENT READY** |
| **Tier 4: Field Operations** | WP7, WP8, WP9 | 0% Backend / 5% Mobile Scaffold | Not Implemented | **NOT STARTED** |
| **Tier 5: External Ecosystem** | WP10, WP11, WP12 | 20% (In-app notifications & enums) | Credentials Unconfigured | **BLOCKED BY DEPENDENCY** |
| **Tier 6: Intelligence & Scale** | WP13, WP14, WP15, WP16 | 25% (Vercel + Render + R2 blueprints, CI, automated Playwright) | Managed Hosting Provisioning Pending Dashboard Connection | **IN PROGRESS / MANAGED BLUEPRINT READY** |

### 1.2 Realistic Overall Completion Estimate
- **Core Identity, Security & Organizations (WP1–WP6):** **CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING** (WP1–WP5 complete and verified except live SMS gateway; WP6-A/B/C/D integrated on `main` via PR #12, PR #13, and PR #14 (`69f4bb4`), verified across 638 backend tests, 38 frontend tests, TypeScript checks, Next.js production builds, PostgreSQL 18.6 schema-isolated E2E journeys A–H, Alembic `0009_wp6_d_lifecycle_persistence` upgrade/downgrade/re-upgrade, and post-merge `main` CI; interactive Chrome/Playwright browser journeys remain **BLOCKED** due to missing browser binaries in the Linux test environment and external notification credentials/production deployment remain separate).
- **Entire 16-Work-Package End-State Vision (WP1–WP16):** **~35% to 40% complete**.
  - *Evidence:* The backend identity, session, organization, onboarding, governance, and lifecycle subsystems are substantial, but field operations (volunteers, inventory, needs intake, donor ledger, matching algorithms, mobile operational screens) are not yet implemented.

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
| **WP6-A** | Organization Core & Headquarters | Krishnendu Chatterjee | `main` (PR #7 `2837d69`, PR #12 `d3b89f2`, PR #13 `2bab150`, PR #14 `69f4bb4`) | **CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING** | `organizations`, `organization_branches`, `is_headquarters`, tenant data isolation, bidirectional status sync; backend/PG & unit/build tests verified, browser UI blocked. |
| **WP6-B** | NGO Onboarding & Verification | Subhrangsu Sekhar Das | `main` (PR #10 `842176a`, PR #13 `2bab150`, PR #14 `69f4bb4`) | **CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING** | 6-stage wizard, compliance document storage, immutable revisions, platform-admin review console (`0007_wp6_b_onboarding`); backend/PG & unit/build tests verified, browser UI blocked. |
| **WP6-C** | Governance & Invitations | Akash Mondal | `main` (PR #6 `e725ed9`, PR #13 `2bab150`, PR #14 `69f4bb4`) | **CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING** | Multi-owner governance, delegated invitations, cryptographic token hashing, `0008_wp6_c_governance_and_invitations`; backend/PG & same-origin UI wiring verified (`DEMO_CONTEXT` removed in PR #14), browser UI blocked. |
| **WP6-D** | Organization & Branch Lifecycle | Sougata Ghosh | `main` (PR #12 `d3b89f2`, PR #13 `2bab150`, PR #14 `69f4bb4`) | **CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING** | `SqlAlchemyLifecycleRepository`, PostgreSQL persistence, transactional outbox, daily scheduler, unified Platform Admin lifecycle UI, reversible migration `0009_wp6_d_lifecycle_persistence`; backend/PG & unit/build tests verified, browser UI blocked. |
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
| **Shared Layout & AppShell** | `main` (`PR #12`, `PR #13`, `PR #14`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Responsive sidebar, header, breadcrumbs, live `useAuth()` session + `usePathname()` session refresh (PR #14). |
| **HQ Dashboard** | `main` (`PR #12`, `PR #13`, `PR #14`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Branch count summary, operational status overview. |
| **Branch Directory & Management** | `main` (`PR #12`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Branch listing, branch detail, creation form, HQ assignment. |
| **Organization Profile** | `main` (`PR #12`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Legal address, contact info, category, verification standing. |
| **6-Step NGO Onboarding Wizard** | `main` (`PR #10`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Present on `main`. Includes document upload, revisions, and autosave. |
| **Email Verification Screen** | `main` (`PR #10`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Standalone `/verify-email` screen with token auto-resolution. |
| **Governance & Administrator Invitations** | `main` (`PR #12`, `PR #13`, `PR #14`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Administrator list, invitation modal, ownership transfers, policy, wired to `useAuth().organization` (PR #14). |
| **Trilingual Localization (EN, HI, BN)** | `main` (`PR #12`, `PR #13`, `PR #14`) | 100% | Automated/Build Verified; Browser **BLOCKED** | English, Hindi, Bengali `LanguageProvider` root wrapping (PR #14) and translation dictionaries. |
| **Volunteer Dispatch View (WP7)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |
| **Resource Inventory View (WP8)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |
| **Community Needs View (WP9)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |

---

### Component 6: Platform Admin Portal (`apps/platform-admin`)

| Module / Feature | Implementation Branch | Completeness | Verification | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Admin Shell & Navigation** | `main` (`PR #12`, `PR #13`, `PR #14`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Responsive layout with `PLATFORM_ADMIN` gate & `usePathname()` session refresh (PR #14). |
| **Lifecycle Overview Dashboard** | `main` (`PR #12`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Real-time counts (active, standby, inactive, suspended, closure pending). |
| **Organization Lifecycle Management** | `main` (`PR #12`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Organization list, detail view, standby placement, standby resumption. |
| **Branch Closure Readiness Workspace** | `main` (`PR #12`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | 3-point check inspection snapshot (volunteers, inventory, assistance; concrete domain adapters deferred to WP7–WP12). |
| **State-Transition Audit Timeline** | `main` (`PR #12`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Searchable historical transition log by entity UUID. |
| **Scheduler Control Console** | `main` (`PR #12`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Manual trigger for expired standbys and inactivity cycles. |
| **NGO Verification Console (WP6-B)** | `main` (`PR #10`, `PR #13`) | 100% | Automated/Build Verified; Browser **BLOCKED** | Present on `main`. Two-panel application review, document viewer, itemized correction requests. |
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
| **15** | **Testing and CI/CD** | 638 backend tests, 38 frontend tests, GitHub Actions workflows (`backend-ci.yml`, `frontend-ci.yml`), PR #14 post-merge CI passed (`69f4bb4`). | **CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING** | Single Alembic head (`0009_wp6_d_lifecycle_persistence`), `@unitecare/ngo-portal` and `@unitecare/platform-admin` builds verified; interactive Chrome/Playwright browser E2E **BLOCKED** and production hosting remains outside WP6. |
| **16** | **Deployment & Production Readiness** | ADR 001–007 established; single remote Linux server staging acceptance performed. | **IN PROGRESS** | Production deployment topology, reverse proxy (Nginx/Caddy), SSL certificates, systemd unit definitions, and telemetry (Prometheus/Grafana) not yet provisioned. |

---

## 3. Resolved WP6 Integration Risks & Remaining External Dependencies

### 3.1 Resolved Migration Sequence & Cross-Module Consistency
- **Alembic Migration Chain (`COMPLETE AND VERIFIED`):** Linearized on `main` as `0006_wp6_a_organization_core -> 0007_wp6_a_hq_hardening -> 0007_wp6_b_onboarding -> 0008_wp6_c_governance_and_invitations -> 0009_wp6_d_lifecycle_persistence (head)`. Re-verified via full upgrade, downgrade (`0008`, `0007`), and re-upgrade on an isolated PostgreSQL 18.6 schema.
- **Cross-Module Integration (`COMPLETE AND VERIFIED` in Backend/PostgreSQL):** WP6-B approval provisions canonical WP6-A `Organization` and HQ `OrganizationBranch` (`branch_code='HQ'`), initializes WP6-D `LifecycleEntityState` rows, grants `NGO_OWNER`, and creates `OrganizationOwner`. WP6-D lifecycle transitions synchronize bidirectionally with WP6-A statuses and enforce mandatory WP6-B reverification before reactivation approval. PR #14 (`69f4bb4`) additionally isolated `test_wp6_postgresql_full_cross_module_journey` into an ephemeral schema (`wp6_e2e_{uuid}`) and verified `638` backend tests cleanly.
- **Unified Web Portals & Overall WP6 Status (`CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING`):** Both `@unitecare/ngo-portal` (17 routes) and `@unitecare/platform-admin` (12 routes, unified on `main` combining WP6-B Verification Workspace and WP6-D Lifecycle/Standby/Reactivation/Reverification/Closure/Scheduler consoles) pass automated unit tests (`38` frontend tests total across `@unitecare/api-client`, `@unitecare/ngo-portal`, `@unitecare/platform-admin`), `tsc --noEmit`, Next.js production builds, and PR #14 post-merge `main` CI (`44122778056`, `44122778385`). Evidence breakdown (see [`WP6-FULL-INTEGRATION-ACCEPTANCE-REPORT.md`](./WP6-FULL-INTEGRATION-ACCEPTANCE-REPORT.md)):
  - *Verified and merged:* PR #12 (`d3b89f2`), PR #13 (`2bab150`), and PR #14 (`69f4bb4`) on `main`.
  - *Automated checks passed:* 638 backend tests, 38 frontend tests, `tsc --noEmit`, Next.js production builds, PostgreSQL 18.6 E2E & migration checks, post-merge CI.
  - *Browser acceptance blocked:* Interactive Chrome/Playwright journeys across both web portals remain `BLOCKED` by missing browser binaries (`DevToolsActivePort` / Playwright absent in the Linux container); manual checklist retained in Section 8 of the acceptance report.
  - *External credentials unavailable:* Live SMTP, Twilio SMS, and FCM push credentials are not provisioned.
  - *Deferred to downstream work packages:* Concrete volunteer (WP7), inventory (WP8), and assistance (WP9) obligation adapters.
  - *Not tested / Outside current WP:* Live Android device runtime testing (`@unitecare/android`) and production infrastructure/deployment (WP16).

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

**Completed & Merged on `main` (see [`WP6-FULL-INTEGRATION-ACCEPTANCE-REPORT.md`](./WP6-FULL-INTEGRATION-ACCEPTANCE-REPORT.md)):**
- Re-linearized Alembic migrations cleanly through `0009_wp6_d_lifecycle_persistence` (`main`).
- Integrated WP6-A, WP6-B, WP6-C, and WP6-D onto `main` via **PR #12** (`d3b89f2`, WP6-D integration) and **PR #13** (`2bab150`, cross-module integration & acceptance).
- Unified `@unitecare/platform-admin` (WP6-B Verification + WP6-D Lifecycle) and enabled both portal builds + Alembic single-head validation in GitHub Actions CI.
- Completed WP6 closure fixes, PR #12/PR #13 CI evidence reconciliation, ephemeral-schema PostgreSQL E2E isolation, same-origin `/api/v1` + auth/governance UI fixes, and `638` backend + `38` frontend verification via **PR #14** (`69f4bb4`, post-merge CI `44122778056` & `44122778385`).

| Priority | Task Description | Owner | Estimated Effort | Prerequisite |
| :---: | :--- | :--- | :---: | :--- |
| **1** | **Execute Interactive Chrome/Playwright Browser Acceptance Checklist** (run Section 8 manual/browser checklist in `WP6-FULL-INTEGRATION-ACCEPTANCE-REPORT.md` on a Chrome/Playwright-enabled host to unblock Phase E) | QA Lead / Frontend | 0.5 day | PR #14 on `main` (`69f4bb4`, Done); browser-enabled environment |
| **2** | **Connect Production SMS, SMTP & FCM Credentials** (provision Twilio, SMTP, and FCM credentials in staging `.env`) | Lead DevOps / Admin | 3 hours | External credential availability |
| **3** | **WP7 Data Architecture & Models** (`volunteers`, `volunteer_skills`, `volunteer_shifts`, `social_workers`) | Krishnendu Chatterjee | 2 days | WP6 Core on `main` (Done) |
| **4** | **WP8 Inventory Architecture & Models** (`inventory_items`, `stock_batches`, `stock_transactions`, `branch_transfers`) | Subhrangsu Sekhar Das | 3 days | WP6 Core on `main` (Done) |
| **5** | **WP9 Community Needs Intake Architecture** (`community_needs`, `need_verifications`, `assistance_deliveries`) | Akash Mondal | 3 days | Tasks 3 & 4 |
| **6** | **Wire Concrete WP6-D Branch Closure Obligation Adapters** (replace empty closure-check placeholders for volunteer, inventory, and assistance checks) | Backend Leads | 1 day | Tasks 3, 4 & 5 |
| **7** | **Mobile React Native Field Workflow Expansion** (add shift view for volunteers and need submission form for field reporters) | Akash Mondal | 4 days | Tasks 3 & 5 |
| **8** | **Execute Multi-Node Staging & Production Hosting Setup** (reverse proxy, TLS, systemd/containers, telemetry, full partner UAT) | DevOps / All Leads | 2 days | Tasks 1–2 |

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

Before promoting the platform to a shared staging environment for partner testing, the following items must be verified (at `main` `69f4bb4` / PR #14, WP6 is **CODE-INTEGRATED, AUTOMATED ACCEPTANCE VERIFIED, BROWSER ACCEPTANCE PENDING**: `638` backend + `38` frontend CI checks pass, while full downgrade to `0001`, `@unitecare/android` `tsc`, and interactive Chrome/Playwright browser acceptance from `WP6-FULL-INTEGRATION-ACCEPTANCE-REPORT.md` Section 8 remain open pre-staging checks):

- [ ] **Linear Migration Sequence:** Single Alembic head (`alembic heads` outputs exactly 1 revision).
- [ ] **Clean Migration Reversibility:** Full upgrade to `head` and full downgrade to `0001` verified against a clean PostgreSQL 18.6 instance.
- [ ] **Zero Hardcoded Secrets:** All JWT/HMAC secrets, database URLs, and encryption keys loaded strictly via `Pydantic` settings from environment variables.
- [ ] **CSRF Defense Active:** All state-modifying endpoints (`POST`, `PUT`, `PATCH`, `DELETE`) enforce double-submit CSRF cookie validation for browser sessions.
- [ ] **Anti-Self-Verification Active:** Automated security test confirms platform admins cannot approve their own applications.
- [ ] **Role-Scope Boundaries Enforced:** Automated test verifies cross-tenant isolation (Branch Admin from Org A cannot read or mutate Org B).
- [ ] **Dual Transport Session Verification:** Cookie authentication verified on Web; Bearer header token authentication verified on Mobile.
- [ ] **Zero Deadlock Outbox Dispatch:** Outbox worker executes with `FOR UPDATE SKIP LOCKED` without blocking user request threads.
- [ ] **All Automated Suites Passing:**
  - Backend: `uv run pytest -v` (100% pass)
  - Linting: `uv run ruff check .` (0 errors)
  - Formatting: `uv run ruff format --check .` (0 unformatted files)
  - Web Portals: `pnpm build` passes for both `apps/ngo-portal` and `apps/platform-admin`
  - Mobile Client: `pnpm --filter @unitecare/android exec tsc --noEmit` (0 type errors)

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


---

## Deployment architecture correction — 18 November 2026

**This section supersedes older deployment-provider references elsewhere in this tracker.** The active target after PR #20 is:

- Frontends: Cloudflare Workers (OpenNext), Workers `unitecare-ngo-portal` and `unitecare-platform-admin`.
- Backend: Render Free Web Service from `render.yaml`.
- Database: Neon PostgreSQL (pooled runtime connection; direct migration and scheduler connections).
- Private document storage: Supabase Storage, private bucket `unitecare-documents`.
- Lifecycle scheduler: GitHub Actions workflow `.github/workflows/lifecycle-scheduler.yml`.

Vercel and Cloudflare R2 are **not** the selected deployment providers for the current branch. Older Vercel/R2 references above are historical and must not be used as the current deployment runbook.

**Strict budget requirement:** no payment method, paid upgrade, or billable add-on. Free-tier quotas can suspend/pause services; the team accepts service interruption rather than charges. This is not an unlimited-free guarantee.

**Provider setup remains pending until verified:** Neon project and connection strings, Supabase backend credentials, Render service health and migrations, Cloudflare Worker deployment URLs, GitHub scheduler secret and a successful manual scheduler run. CI passing does not establish live provider connectivity.

**Demonstration safeguards:** use synthetic data only. Email is console/demo-only and SMS OTP is unavailable until separately configured. Keep the Supabase bucket private and its service-role key exclusively on the backend.
