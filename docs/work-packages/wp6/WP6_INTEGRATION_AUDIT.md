# UNITÉCARE — WORK PACKAGE 6 COMPREHENSIVE INTEGRATION AUDIT
## Technical Inventory, Branch Analysis & File-Overlap Matrix

- **Integration Architect / QA Lead:** Senior Integration & Quality Assurance Lead
- **Target Branch:** `integration/wp6-foundation`
- **Worktree Directory:** `/home/dev2/.gemini/antigravity/worktrees/UniteCare/wp6_integration`
- **Integration Baseline SHA:** `0ef589a63c799f0e82cf0749422fba2b1872ba34` (`origin/main`, PR #5 merge)
- **Date:** November 15, 2026

---

## 1. Executive Summary & Audit Scope

This document provides the foundational, evidence-based audit of all four Work Package 6 streams (WP6-A, WP6-B, WP6-C, and WP6-D) developed for the UniteCare platform.

In accordance with ADR 001 (Modular Monolith) and the Four-Developer Equal-Contributor Charter, this audit establishes:
1. Exact commit SHAs, base revisions, and branch lifecycles.
2. Complete inventory of modified, added, and overlapping files.
3. Precise classification of all overlapping artifacts (Foundation, Domain Feature, Contract, Migration, Configuration, Integration-only).
4. Structural analysis of database models, migrations, and schema convergence.
5. Review of REST API routers, prefix namespaces, and request/response contracts.
6. Unified inventory of shared frontend components, styling, package manifests, and mobile foundations.
7. Merge conflicts, technical risks, and reconciliation strategies.

---

## 2. Workstream Branch Inventory & Baseline Analysis

| Workstream | Assigned Contributor | Source Branch | Latest Commit SHA | Base Revision SHA | PR Reference | Current Status |
|---|---|---|---|---|---|---|
| **WP6-A: Organization Core** | Krishnendu Chatterjee | `feature/wp6-a-organization-core` | `6a1c128` | `0ef589a` | PR #7 | Ready for Integration |
| **WP6-B: NGO Onboarding & Verification** | Subhrangsu Sekhar Das | `feature/wp6-b-ngo-onboarding` | `1a329b6` | `0ef589a` | Local / Dedicated Worktree | Complete & Verified (369 backend tests passed) |
| **WP6-C: Governance & Invitations** | Akash Mondal | `feature/wp6-c-governance-invitations` | `6a767e8` | `0ef589a` | PR #6 | Ready for Integration (Remediated P0/P1) |
| **WP6-D: Lifecycle & Activity** | Sougata Ghosh | `feature/wp6-d-organization-lifecycle` | `0ef589a` | `0ef589a` | Worktree Established | Baseline aligned; implementation specs defined |

### Key Baseline Findings:
1. All three active branches (`WP6-A`, `WP6-B`, and `WP6-C`) branched directly from `0ef589a` (`origin/main`, which contains the fully verified WP5 integration repair from PR #5).
2. There are no dangling intermediate merge commits or outdated ancestry trees.
3. No branch has force-pushed or rewritten upstream history.
4. WP6-D branch exists at `0ef589a` with no independent commits pushed yet. The integration architecture provides the complete reconciled contracts, enums, interfaces, and migration hooks for Sougata's implementation.

---

## 3. Comprehensive File Overlap Matrix

Across all three completed branches, a total of **147 unique files** were created or modified. Of these, exactly **18 files overlap** across two or more branches.

The table below catalogs every overlapping file, its contributing branches, classification, and reconciliation strategy:

| # | Overlapping File Path | Branches | Classification | Reconciliation & Resolution Strategy |
|---|---|---|---|---|
| 1 | `.gitignore` | WP6-A, WP6-B, WP6-C | Configuration | Merge union: preserve `.next/`, `node_modules/`, `storage/`, `backend/storage/`, `*.pem`, `*.key`. |
| 2 | `apps/ngo-portal/next.config.js` | WP6-A, WP6-B, (WP6-C: `.mjs`) | Configuration | Standardize on canonical Next.js CJS config (`next.config.js`) supporting transpilePackages for `@unitecare/api-client`. |
| 3 | `apps/ngo-portal/package.json` | WP6-A, WP6-B, WP6-C | Foundation Manifest | Merge dependencies: Lucide icons (WP6-A), Tailwind CSS (WP6-A/C), Next.js 15, React 19, TypeScript, and `@unitecare/api-client` workspace reference. |
| 4 | `apps/ngo-portal/src/app/globals.css` | WP6-A, WP6-B, WP6-C | Shared Foundation / Styling | Canonical design system: Tailwind directives (`@tailwind base; @tailwind components; @tailwind utilities;`) + UniteCare design tokens (Navy `#0f172a`, Teal `#0d9488`, Amber `#d97706`). |
| 5 | `apps/ngo-portal/src/app/layout.tsx` | WP6-A, WP6-B, WP6-C | Shared Foundation | Unified root shell integrating `LanguageProvider` (i18n), `AuthProvider` (auth session state), and `AppShell` with responsive navigation. |
| 6 | `apps/ngo-portal/src/app/page.tsx` | WP6-A, WP6-B, WP6-C | Domain-Specific Feature | Authenticated role-aware dashboard router: redirects guests to landing/login, applicants to onboarding status, and approved NGO admins to HQ dashboard. |
| 7 | `apps/ngo-portal/src/components/Header.tsx` | WP6-B, WP6-C | Shared Foundation | Reconcile into WP6-A's canonical `apps/ngo-portal/src/components/layout/Header.tsx` with user menu, role pill, notification bell, and language switcher (`en`, `hi`, `bn`). |
| 8 | `apps/ngo-portal/src/lib/api.ts` | WP6-A, WP6-C | Shared Foundation | Unified client factory importing `UniteCareApiClient` from `@unitecare/api-client` with CSRF cookie sync and standard error toasts. |
| 9 | `apps/ngo-portal/tsconfig.json` | WP6-A, WP6-B, WP6-C | Configuration | Standardize compiler options with `"paths": { "@/*": ["./src/*"] }` and React JSX preserve. |
| 10 | `backend/app/api/v1/router.py` | WP6-A, WP6-B, WP6-C | Shared Contract / Routing | Linear additive registration: include `organizations_router` (`/organizations`), `branches_router` (`/organizations/{id}/branches`), `onboarding_router` (`/onboarding`), and `governance_router` (`/governance`). Zero URL collisions. |
| 11 | `backend/migrations/env.py` | WP6-A, WP6-B, WP6-C | Shared Contract / Alembic | Additive model registration in `Base.metadata`: import `app.organizations.models`, `app.onboarding.models`, `app.governance.models`. |
| 12 | `packages/api-client/package.json` | WP6-A, WP6-B, WP6-C | Foundation Manifest | Unified `@unitecare/api-client` manifest with build script (`tsc`) and test script. |
| 13 | `packages/api-client/src/client.test.ts` | WP6-A, WP6-C | Testing | Merge unit test suites covering organizations, branches, governance, invitations, ownership, and onboarding endpoints. |
| 14 | `packages/api-client/src/client.ts` | WP6-A, WP6-B, WP6-C | Shared Contract / SDK | Consolidated `UniteCareApiClient` class combining WP6-A (organizations, branches), WP6-B (applicant provisioning, applications, documents, reviews), and WP6-C (ownership, invitations, administrators, policies). |
| 15 | `packages/api-client/src/index.ts` | WP6-A, WP6-B, WP6-C | Shared Contract / Public API | Consolidated barrel export for all DTOs, enums, client classes, and error types. |
| 16 | `packages/api-client/src/types.ts` | WP6-A, WP6-B, WP6-C | Shared Contract / Types | Consolidated TypeScript type definitions with strict discrimination between organization, onboarding, and governance models. |
| 17 | `packages/api-client/tsconfig.json` | WP6-A, WP6-B, WP6-C | Configuration | Standardize library compilation targeting ES2022 and NodeNext module resolution. |
| 18 | `pnpm-lock.yaml` | WP6-A, WP6-C | Configuration / Lockfile | Consolidated lockfile regenerated through `pnpm install` once all workspace manifests are reconciled. |

---

## 4. Domain Model Ownership & Boundaries

```
┌────────────────────────────────────────────────────────────────────────┐
│                      ORGANIZATION CORE (WP6-A)                         │
│  • Organization (Canonical NGO & HQ Identity, Legal Profile, Address)   │
│  • OrganizationBranch (Subordinate Operational Offices)                │
└───────────────▲───────────────────────────▲────────────────────────────┘
                │                           │
                │                           │
┌───────────────┴───────────────┐ ┌─────────┴────────────────────────────┐
│      ONBOARDING (WP6-B)       │ │       GOVERNANCE (WP6-C)             │
│ • ApplicantEmailChallenge     │ │ • OrganizationOwner                  │
│ • OrganizationApplication     │ │ • OrganizationAdminInvitation        │
│ • ApplicationRevision         │ │ • OwnershipTransferRequest           │
│ • OrganizationDocument        │ │ • TransferApproverDecision           │
│ • OrganizationReview          │ │ • OrganizationGovernancePolicy       │
│ • ApplicationCorrection       │ │ • OrganizationGovernanceHistory      │
│ • DuplicateCandidate          │ │ • OrganizationOutboxEvent            │
└───────────────────────────────┘ └──────────────────────────────────────┘
                ▲                           ▲
                └───────────────┬───────────┘
                                │
┌───────────────────────────────┴────────────────────────────────────────┐
│                  LIFECYCLE & ACTIVITY (WP6-D)                          │
│  • OrganizationActivityLog (180-Day Inactivity Tracker)                │
│  • StandbyPeriod (Branch & HQ Standby / Reactivation)                  │
│  • BranchClosureReadiness (Dependency-driven Closure Verification)     │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 5. Database Schema & Migration Graph Analysis

### Existing Migrations in Baseline:
- `0001_initial_schema`
- `0002_user_identifiers`
- `0003_rbac_and_audit`
- `0004_auth_credentials`
- `0005_wp5_d_sessions`

### Target WP6 Linear Migration Chain:
To prevent competing Alembic heads and guarantee foreign-key referential integrity:
1. **`0006_wp6_a_organization_core`**:
   - Creates `organizations` and `organization_branches`.
   - Depends on: `0005_wp5_d_sessions`.
2. **`0007_wp6_b_onboarding_and_verification`**:
   - Creates `applicant_email_verification_challenges`, `organization_applications`, `application_revisions`, `organization_documents`, `organization_verification_reviews`, `application_correction_requests`, `duplicate_organization_candidates`.
   - Depends on: `0006_wp6_a_organization_core`.
3. **`0008_wp6_c_governance_and_invitations`**:
   - Creates `organization_owners`, `organization_admin_invitations`, `ownership_transfer_requests`, `transfer_approver_decisions`, `organization_governance_policies`, `organization_governance_history`, `organization_outbox_events`.
   - Depends on: `0007_wp6_b_onboarding_and_verification`.
4. **`0009_wp6_d_lifecycle_and_activity`**:
   - Creates `organization_activity_logs`, `organization_standby_periods`, `branch_closure_readiness_checks`.
   - Depends on: `0008_wp6_c_governance_and_invitations`.

Result: Exactly **ONE** linear Alembic head with 100% deterministic upgrades and downgrades.

---

## 6. API Namespace Inventory

All endpoints are registered under `/api/v1`:

| URL Prefix | Workstream | Primary Functionality |
|---|---|---|
| `/api/v1/auth` | WP5 Baseline | User login, password management, sessions, MFA |
| `/api/v1/auth/otp` | WP5 Baseline & WP6-C Mobile | Volunteer OTP requests and phone authentication |
| `/api/v1/organizations` | WP6-A (Org Core) | Organization profiles, legal details, HQ inquiries |
| `/api/v1/organizations/{id}/branches` | WP6-A (Org Core) | Branch directory, creation, status, and contact management |
| `/api/v1/onboarding` | WP6-B (Onboarding) | Applicant registration, email verification, application drafts, document uploads, submissions, Platform Admin review workspace |
| `/api/v1/governance` | WP6-C (Governance) | NGO owners, admin invitations, ownership transfers, governance policies |

No path prefixes collide. Each module exposes distinct sub-routes.

---

## 7. Frontend Applications Inventory

### 1. `apps/ngo-portal`
- Single shared web application serving NGO administrators, applicants, and staff.
- **WP6-A Foundation**: AppShell, responsive Sidebar, Header, Tailwind design tokens, UI component library (`Alert`, `Badge`, `Button`, `Card`, `Input`, `Modal`, `Select`), `/branches`, `/profile`.
- **WP6-B Routes**: `/register` (6-step registration wizard), `/verify-email`, `/login`, `/forgot-password`, `/reset-password`, `/invitation`, `/applications`, `/applications/[id]`.
- **WP6-C Routes**: `/administrators`, `/invitations`, `/ownership`, `/governance/policy`, `/invitation/accept`.
- **Internationalization**: Trilingual support (`en`, `hi`, `bn`) across all screens.

### 2. `apps/platform-admin`
- Dedicated administrative portal for Platform Administrators.
- Implemented in WP6-B with:
  - Scoped admin login (`/login`).
  - Mandatory MFA challenge screen (`/mfa`) with 6-digit TOTP and emergency recovery code support.
  - Verification review queue (`/applications`) with status badges, district filters, and keyword search.
  - Two-panel determination workspace (`/applications/[id]`) with duplicate detection warnings, secure document downloads, interactive 7-point verification checklist, and modal workflows for Approve, Request Correction, and Reject.

### 3. `apps/android`
- Mobile client for field volunteers and independent reporters.
- Implemented in WP6-C with:
  - Mobile UI component library (`MobileUI.tsx`).
  - Navigation shell (`NavigationShell.tsx`).
  - Trilingual localization (`i18n.ts`).
  - OTP login and verification screens (`OtpLoginScreen.tsx`, `OtpVerifyScreen.tsx`).
  - Session expiration handling (`SessionExpiredScreen.tsx`).
  - Zero web-only dependencies (operates purely via `@unitecare/api-client` contracts).

---

## 8. Merge Conflicts & Reconciliation Plan

1. **Routing and env.py**: Trivial additive merges.
2. **`packages/api-client`**: Combine DTOs, types, client methods, and error handlers into a unified package.
3. **`apps/ngo-portal` Layout & Pages**: Integrate WP6-A's AppShell as the master shell, wrapping routes with `LanguageContext` and `AuthProvider`. Embed navigation links in the Sidebar according to role capabilities.
4. **Status Enums**: Reconcile lifecycle and verification enums into canonical definitions across `app.organizations.enums`, `app.onboarding.enums`, and `packages/api-client/src/types.ts`.
5. **Organization Creation Contract**: Wire `OrganizationApplicationPort` to bridge WP6-B's application approval directly to WP6-A's `OrganizationService` and `OrganizationRepository`.

This audit establishes the blueprint for Phase 2 through Phase 17 integration execution.
