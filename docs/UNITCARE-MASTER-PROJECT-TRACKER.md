# UNITECARE — MASTER PROJECT STATUS & REMAINING WORK AUDIT
## Comprehensive Architectural Assessment, Component Classification & Delivery Roadmap

**Author:** Chief Software Architect & Technical Project Manager  
**Date:** November 16, 2026  
**Repository:** `UniteCare-Team/UniteCare`  
**Current Evaluated Commit:** `6815ec238f1133659f04f69fce3df1010a1ac00c` (`6815ec2`)  
**Current Working Branch:** `feature/wp6-d-organization-lifecycle`  
**Base Alembic Head (Current Branch):** `0008_wp6_d_lifecycle_persistence`  
**Reconciled Staging Branch (Remote Reference):** `origin/integration/wp6-foundation` (commit `00a00fc`)  

---

## 1. Executive Status & Verified Completion Metrics

### 1.1 Scope & Completion Reality Check
UniteCare is planned as a 16-Work-Package platform spanning web portals (Next.js), mobile clients (Expo React Native), and a modular monolith backend (FastAPI, PostgreSQL 18.6, SQLAlchemy 2.x, Psycopg 3).

| Scope Tier | Work Packages | Implementation State | Production Verification | Status |
| :--- | :--- | :---: | :---: | :---: |
| **Tier 1: System Foundation** | WP1, WP2, WP3, WP4 | 100% Implemented | Fully Verified | **COMPLETE AND VERIFIED** |
| **Tier 2: Identity & Security** | WP5-A, WP5-B, WP5-C, WP5-D | 100% Implemented | Fully Verified (except live SMS gateway) | **COMPLETE AND VERIFIED** |
| **Tier 3: Org Core & Governance** | WP6-A, WP6-B, WP6-C, WP6-D | 100% Implemented across branches | Locally Verified; Re-integration Pending | **IMPLEMENTED BUT NOT VERIFIED** (as a unified package) |
| **Tier 4: Field Operations** | WP7, WP8, WP9 | 0% Backend / 5% Mobile Scaffold | Not Implemented | **NOT STARTED** |
| **Tier 5: External Ecosystem** | WP10, WP11, WP12 | 20% (In-app notifications & enums) | Credentials Unconfigured | **BLOCKED BY DEPENDENCY** |
| **Tier 6: Intelligence & Scale** | WP13, WP14, WP15, WP16 | 15% (Basic metrics, CI, staging report) | Production Infra Pending | **IN PROGRESS / NOT STARTED** |

### 1.2 Realistic Overall Completion Estimate
- **Core Identity, Security & Organizations (WP1–WP6):** **~85% complete** (all code implemented, local tests pass, cross-branch reconciliation of WP6-D with WP6-B/C outstanding).
- **Entire 16-Work-Package End-State Vision (WP1–WP16):** **~35% to 40% complete**.
  - *Evidence:* The backend identity, session, organization, onboarding, governance, and lifecycle subsystems are substantial, but field operations (volunteers, inventory, needs intake, donor ledger, matching algorithms, mobile operational screens) are not yet implemented.

---

## 2. Component-by-Component Master Audit

### Classification Key:
- **`COMPLETE AND VERIFIED`**: Implemented in code, tested against automated test suites and real database instances, free of unresolved defects.
- **`IMPLEMENTED BUT NOT VERIFIED`**: Code exists in one or more feature branches, but cross-branch integration, physical end-to-end validation, or regression testing across the entire system remains incomplete.
- **`IN PROGRESS`**: Active development underway or partially committed across worktrees.
- **`NOT STARTED`**: Architecture/specifications defined, but no production code or database models exist.
- **`BLOCKED BY DEPENDENCY`**: Cannot be verified or activated due to missing external credentials, third-party infrastructure, or prerequisite work package deliverables.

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
| **WP6-A** | Organization Core & Headquarters | Krishnendu Chatterjee | `feature/wp6-a-organization-core` (PR #7) | **COMPLETE AND VERIFIED** | `organizations`, `organization_branches`, `is_headquarters`, tenant data isolation. |
| **WP6-B** | NGO Onboarding & Verification | Subhrangsu Sekhar Das | `feature/wp6-b-ngo-onboarding` / `fix/wp6-ngo-onboarding-ui` | **IMPLEMENTED BUT NOT VERIFIED** | 6-stage wizard, compliance document storage, immutable revisions, platform-admin review console. Verified on `integration/wp6-foundation`, but not yet merged into `main` or Sougata's WP6-D branch. |
| **WP6-C** | Governance & Invitations | Akash Mondal | `feature/wp6-c-governance-invitations` (PR #6) | **IMPLEMENTED BUT NOT VERIFIED** | Multi-owner governance, delegated invitations, cryptographic token hashing, mobile auth scaffold. Verified on `integration/wp6-foundation`, but not yet merged into `main` or Sougata's WP6-D branch. |
| **WP6-D** | Organization & Branch Lifecycle | Sougata Ghosh | `feature/wp6-d-organization-lifecycle` (`6815ec2`) | **COMPLETE AND VERIFIED** (locally) | `SqlAlchemyLifecycleRepository`, PostgreSQL persistence, transactional outbox, daily scheduler, Platform Admin lifecycle UI. Reversible migration `0008` verified on PostgreSQL 18.6. |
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
| **Organizations & Branches** (`/api/v1/organizations`, `/branches`) | `app/organizations/` | 75+ tests | **COMPLETE AND VERIFIED** | HQ management, branch CRUD, capabilities calculation, isolation. |
| **NGO Onboarding** (`/api/v1/onboarding`) | `app/onboarding/` (on `integration/wp6-foundation`) | 29 physical staging tests | **IMPLEMENTED BUT NOT VERIFIED** (in WP6-D worktree) | 6-stage wizard, document uploads, application revisions. Merged on integration branch, missing in WP6-D branch. |
| **Governance & Invitations** (`/api/v1/governance`) | `app/governance/` (on `integration/wp6-foundation`) | 45+ tests | **IMPLEMENTED BUT NOT VERIFIED** (in WP6-D worktree) | Co-owner management, primary rep, secure single-use invitations. Merged on integration branch, missing in WP6-D branch. |
| **Lifecycle Management** (`/api/v1/lifecycle`) | `app/lifecycle/` | 164 tests | **COMPLETE AND VERIFIED** | Standby placement/resumption, activity ingestion, closure readiness, reactivation workflow, audit trail. |
| **Field Operations APIs** (Volunteers, Needs, Inventory) | None | 0 tests | **NOT STARTED** | No endpoints exist for volunteer shifts, inventory adjustments, or community needs intake. |

---

### Component 3: PostgreSQL Schemas and Migrations

| Migration Revision | Description | Status in WP6-D Branch | Status in `integration/wp6-foundation` | Risk / Reconciliation Required |
| :--- | :--- | :---: | :---: | :--- |
| `0001_initial_baseline` | Empty baseline | Active | Active | None |
| `0002_wp5_a_identity_core` | `users`, `user_identifiers`, `user_role_grants` | Active | Active | None |
| `0003_wp5_b_password_credentials` | Password credentials, MFA tables | Active | Active | None |
| `0003_wp5_c_otp_challenges` | Mobile OTP challenges | Active | Active | None |
| `0004_wp5_bc_auth_merge` | Mergepoint for WP5-B & WP5-C | Active | Active | None |
| `0005_wp5_d_sessions` | Server-side `user_sessions` | Active | Active | None |
| `0006_wp6_a_organization_core` | `organizations`, `organization_branches` | Active | Active | None |
| `0007_wp6_a_hq_hardening` | Unique HQ constraint & coordinates | Active | Active (as `0010`) | **CRITICAL MIGRATION NUMBERING DIVERGENCE**: On WP6-D branch, `0007` is HQ hardening. On `integration/wp6-foundation`, `0007` is WP6-B onboarding! |
| `0008_wp6_d_lifecycle_persistence` | 8 lifecycle tables + outbox | Active (HEAD) | Missing | **RECONCILIATION REQUIRED**: Must be placed at the head of the unified migration chain after WP6-B and WP6-C migrations. |
| `0007_wp6_b_onboarding_and_verification` | Onboarding applications, revisions, documents | Not in branch | Active | Present only on `integration/wp6-foundation`. |
| `0008_wp6_c_governance_and_invitations` | Organization owners, invitations | Not in branch | Active | Present only on `integration/wp6-foundation`. |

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
| **Anti-Self-Approval Defense** | `app/onboarding/review_service.py` | COMPLETE | VERIFIED (on integration branch) | Prevents platform admins from reviewing their own NGO applications. |
| **Privilege Escalation Guards** | `app/lifecycle/authorization.py` | COMPLETE | VERIFIED | HQ admins cannot trigger platform actions; branch admins isolated. |

---

### Component 5: NGO Portal (`apps/ngo-portal`)

| Module / Feature | Implementation Branch | Completeness | Verification | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Shared Layout & AppShell** | Both branches | 100% | VERIFIED | Responsive sidebar, header, breadcrumbs, user session display. |
| **HQ Dashboard** | Both branches | 100% | VERIFIED | Branch count summary, operational status overview. |
| **Branch Directory & Management** | Both branches | 100% | VERIFIED | Branch listing, branch detail, creation form, HQ assignment. |
| **Organization Profile** | Both branches | 100% | VERIFIED | Legal address, contact info, category, verification standing. |
| **6-Step NGO Onboarding Wizard** | `integration/wp6-foundation` | 100% | VERIFIED (on staging) | Missing from WP6-D branch. Includes document upload and autosave. |
| **Email Verification Screen** | `integration/wp6-foundation` | 100% | VERIFIED (on staging) | Standalone `/verify-email` screen with token auto-resolution. |
| **Governance & Administrator Invitations** | `integration/wp6-foundation` | 100% | VERIFIED (on staging) | Administrator list, invitation modal, role assignments. |
| **Trilingual Localization (EN, HI, BN)** | `integration/wp6-foundation` | 100% | VERIFIED (on staging) | English, Hindi, Bengali language switchers and translation dictionaries. |
| **Volunteer Dispatch View (WP7)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |
| **Resource Inventory View (WP8)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |
| **Community Needs View (WP9)** | None | 0% | NOT STARTED | Displayed as disabled placeholder badge in sidebar navigation. |

---

### Component 6: Platform Admin Portal (`apps/platform-admin`)

| Module / Feature | Implementation Branch | Completeness | Verification | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Admin Shell & Navigation** | Both branches | 100% | VERIFIED | Responsive layout with PLATFORM_ADMIN authorization gate. |
| **Lifecycle Overview Dashboard** | `feature/wp6-d-organization-lifecycle` | 100% | VERIFIED | Real-time counts (active, standby, inactive, suspended, closure pending). |
| **Organization Lifecycle Management** | `feature/wp6-d-organization-lifecycle` | 100% | VERIFIED | Organization list, detail view, standby placement, standby resumption. |
| **Branch Closure Readiness Workspace** | `feature/wp6-d-organization-lifecycle` | 100% | VERIFIED | 3-point check inspection snapshot (volunteers, inventory, assistance). |
| **State-Transition Audit Timeline** | `feature/wp6-d-organization-lifecycle` | 100% | VERIFIED | Searchable historical transition log by entity UUID. |
| **Scheduler Control Console** | `feature/wp6-d-organization-lifecycle` | 100% | VERIFIED | Manual trigger for expired standbys and inactivity cycles. |
| **NGO Verification Console (WP6-B)** | `integration/wp6-foundation` | 100% | VERIFIED (on staging) | Two-panel application review, document viewer, itemized correction requests. Present only on integration branch. |
| **Platform-Wide Audit & User Management** | None | 10% | IN PROGRESS | Basic session and lifecycle audit views exist; user ban/suspend management not yet exposed in UI. |

---

### Components 7, 8, 9: Mobile Applications (Expo React Native)

| Application / Target Role | Current Codebase State | Implementation | Verification | Blockers & Next Steps |
| :--- | :--- | :---: | :---: | :--- |
| **7. Volunteer Android App** | Scaffold in `apps/android` on `integration/wp6-foundation` | 15% | **IMPLEMENTED BUT NOT VERIFIED** (unit tests only) | Contains OTP login, OTP verification, session expiry screens, i18n. Shift scheduling and field dispatch are **NOT STARTED**. No hardware device testing performed. |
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
| **15** | **Testing and CI/CD** | 554 backend tests, 16 frontend tests, GitHub Actions workflows (`backend-ci.yml`, `frontend-ci.yml`). | **COMPLETE AND VERIFIED** (for WP5/WP6) | CI workflow currently hardcodes `0007_wp6_a_hq_hardening` check and omits `@unitecare/platform-admin` build step. Update required upon branch merge. |
| **16** | **Deployment & Production Readiness** | ADR 001–007 established; single remote Linux server staging acceptance performed. | **IN PROGRESS** | Production deployment topology, reverse proxy (Nginx/Caddy), SSL certificates, systemd unit definitions, and telemetry (Prometheus/Grafana) not yet provisioned. |

---

## 3. Critical Risks, Gaps and Conflicts Identified

### 3.1 Critical Migration Sequence Divergence
There are currently two diverging Alembic migration sequences across branches:
```
Branch: feature/wp6-d-organization-lifecycle (Sougata)
0005_wp5_d_sessions -> 0006_wp6_a_organization_core -> 0007_wp6_a_hq_hardening -> 0008_wp6_d_lifecycle_persistence (HEAD)

Branch: integration/wp6-foundation (Subhrangsu / Dev2)
0005_wp5_d_sessions -> 0006_wp6_a_organization_core -> 0007_wp6_b_onboarding_and_verification -> 0008_wp6_c_governance_and_invitations -> 0009_wp6_d_lifecycle_and_activity (stub) -> 0010_wp6_a_hq_hardening (HEAD)
```
- **Consequence:** If merged naively, Git will produce conflicting revision IDs and duplicate schema alterations.
- **Resolution Plan:**
  1. Re-linearize the canonical migration sequence into a single definitive chain:
     ```
     0006_wp6_a_organization_core
             │
             ▼
     0007_wp6_a_hq_hardening
             │
             ▼
     0008_wp6_b_onboarding_and_verification
             │
             ▼
     0009_wp6_c_governance_and_invitations
             │
             ▼
     0010_wp6_d_lifecycle_persistence (HEAD)
     ```
  2. Replace the stub `0009_wp6_d_lifecycle_and_activity.py` on the integration branch with the full 8-table persistence migration created and verified in WP6-D (`6815ec2`).

### 3.2 Frontend App Fragmentation
- In `feature/wp6-d-organization-lifecycle`, `apps/platform-admin` has the complete lifecycle management workspace, but lacks the WP6-B onboarding verification console.
- In `integration/wp6-foundation`, `apps/platform-admin` has the WP6-B verification console, but lacks the WP6-D lifecycle overview, audit log, and scheduler control.
- **Resolution Plan:** Merge the page routes under `apps/platform-admin/src/app/admin/`:
  - `/admin/verification/...` (from WP6-B)
  - `/admin/lifecycle/...` (from WP6-D)

### 3.3 External Infrastructure Dependencies (Blocked Items)
1. **SMS Gateway:** Twilio / AWS SNS / Infobip credentials unconfigured. Mobile OTP login currently runs against `MockSMSDeliveryProvider`.
2. **SMTP Mailer:** Production SMTP credentials unconfigured. Email notifications currently log to console.
3. **Push Notifications:** Firebase Cloud Messaging (FCM) server key unconfigured. Mobile push notifications currently skip dispatch.
4. **Physical Mobile Hardware:** Android Debug Bridge (`adb`) and physical test devices not attached to remote server. React Native code verified via TypeScript compiler and Node.js unit tests only.

---

## 4. Master Dependency-Aware Implementation Roadmap

```mermaid
flowchart TD
    subgraph Phase1["Phase 1: WP6 Integration & Unified Staging (Current Sprint)"]
        P1A["Re-linearize Alembic Migrations (0006 -> 0010)"]
        P1B["Merge WP6-B, WP6-C, WP6-D into integration/wp6-foundation"]
        P1C["Unified Platform Admin: Combine Verification + Lifecycle"]
        P1D["Run Full Staging Regression (Backend + Web + Mobile)"]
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

## 5. Next 10 Highest-Priority Tasks

| Priority | Task Description | Owner | Estimated Effort | Prerequisite |
| :---: | :--- | :--- | :---: | :--- |
| **1** | **Re-linearize Alembic Migration Chain** (reconcile `0007_wp6_a` through `0010_wp6_d`) | Sougata & Subhrangsu | 4 hours | Commit `6815ec2` and `00a00fc` |
| **2** | **Merge WP6-D into `integration/wp6-foundation`** (unify backend models, repos, services) | Sougata Ghosh | 6 hours | Task 1 |
| **3** | **Unify Platform Admin Portal** (integrate WP6-B Verification Console with WP6-D Lifecycle Workspace) | Sougata & Subhrangsu | 4 hours | Task 2 |
| **4** | **Update CI/CD Pipeline** (add `@unitecare/platform-admin` build and update migration head check in GitHub Actions) | Akash Mondal | 2 hours | Task 2 |
| **5** | **Connect Production SMS & Email Credentials** (provision Twilio and SMTP accounts in staging `.env`) | Lead DevOps / Admin | 3 hours | External credential availability |
| **6** | **WP7 Data Architecture & Models** (`volunteers`, `volunteer_skills`, `volunteer_shifts`, `social_workers`) | Krishnendu Chatterjee | 2 days | Task 2 |
| **7** | **WP8 Inventory Architecture & Models** (`inventory_items`, `stock_batches`, `stock_transactions`, `branch_transfers`) | Subhrangsu Sekhar Das | 3 days | Task 2 |
| **8** | **WP9 Community Needs Intake Architecture** (`community_needs`, `need_verifications`, `assistance_deliveries`) | Akash Mondal | 3 days | Task 6 & Task 7 |
| **9** | **Mobile React Native Field Workflow Expansion** (add shift view for volunteers and need submission form for field reporters) | Akash Mondal | 4 days | Task 6 & Task 8 |
| **10** | **Execute Integrated Staging Acceptance** (full multi-contributor regression against live staging services) | All Developers / QA Lead | 1 day | Tasks 1–5 |

---

## 6. Parallel Workstreams Across Developers

To maintain high development velocity without Git merge collisions or database contention, work should be allocated across distinct modules:

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             PARALLEL WORKSTREAM MATRIX                           │
├─────────────────────┬───────────────────┬────────────────────────────────────────┤
│ Developer           │ Primary Ownership │ Independent Work Stream                │
├─────────────────────┼───────────────────┼────────────────────────────────────────┤
│ **Sougata Ghosh**   │ WP6 Reconciliation│ - Lead WP6 final migration unification  │
│                     │ & Infrastructure  │ - Production Nginx/Uvicorn runbooks    │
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

Before promoting the platform to a shared staging environment for partner testing, the following items must be verified:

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
