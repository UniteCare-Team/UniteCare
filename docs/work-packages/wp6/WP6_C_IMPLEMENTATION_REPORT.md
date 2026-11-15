# Work Package 6-C: Implementation Report

## NGO Governance, Ownership, Administrator Management & Secure Invitation Workflow

**Developer:** Akash Mondal  
**Work Package:** WP6-C  
**Git Branch:** `feature/wp6-c-governance-invitations`  
**Repository:** `UniteCare-Team/UniteCare`  
**Working Directory:** `/home/dev3/UniteCare-wp6-c-governance-invitations`  
**Base Commit:** `0ef589a63c799f0e82cf0749422fba2b1872ba34` (Merge PR #5 from UniteCare-Team/fix/wp5-complete-integration)

---

## 1. Executive Summary

Work Package 6-C delivers the complete, production-grade NGO Governance, Ownership, Administrator Management, and Secure Invitation Workflow for the UniteCare platform. It implements a decoupled governance architecture where organizational ownership is distinct from technical role grants, supports multiple concurrent co-owners, primary representation, and audited ownership transfers with platform oversight.

Furthermore, it introduces a secure single-use invitation lifecycle with cryptographic SHA-256 token hashing, token rotation on resend, revocation controls, and unified redemption that seamlessly bridges first-time password setup with existing-account role claiming.

All backend workflows are backed by real database persistence, transactional integrity, outbox event generation, and comprehensive authorization guards. The frontend delivers a production Next.js 15 NGO Portal and an Expo Android mobile authentication foundation.

---

## 2. Architecture & Design Principles

```
+-----------------------------------------------------------------------------------+
|                                 UNITECARE CLIENTS                                 |
|                                                                                   |
|   +------------------------------+             +------------------------------+   |
|   |   Next.js 15 NGO Portal      |             |   Expo Android Mobile App    |   |
|   |     (apps/ngo-portal)        |             |       (apps/android)         |   |
|   +--------------+---------------+             +--------------+---------------+   |
+------------------|--------------------------------------------|-------------------+
                   |                                            |
                   +---------------------+----------------------+
                                         |
                                         v
                         +-------------------------------+
                         |     @unitecare/api-client     |
                         |     (packages/api-client)     |
                         +---------------+---------------+
                                         |  HTTP / REST (JSON)
                                         v
+-----------------------------------------------------------------------------------+
|                              FASTAPI MODULAR BACKEND                              |
|                                                                                   |
|   +---------------------------------------------------------------------------+   |
|   |                       FastAPI v1 Governance Router                        |   |
|   |                        (app/api/v1/governance.py)                         |   |
|   +-------------------------------------+-------------------------------------+   |
|                                         |                                         |
|                                         v                                         |
|   +---------------------------------------------------------------------------+   |
|   |                      WP6-C Governance Domain Service                      |   |
|   |                       (app/governance/service.py)                         |   |
|   +-------------------+-----------------+-------------------+-----------------+   |
|                       |                 |                   |                     |
|                       v                 v                   v                     v
|   +-----------------------+ +-----------------------+ +-----------+ +-------------+
|   | Governance Repository | |  WP6InvitationValidator| | Outbox &  | | Org/Branch  |
|   |  (Synchronous SQLA)   | |  (Bridges WP5-B & C)  | | Events    | | Validator   |
|   +-----------+-----------+ +-----------+-----------+ +-----+-----+ +------+------+
|               |                         |                   |              |      |
|               +-------------------------+---------+---------+--------------+      |
|                                                   |                               |
|                                                   v                               |
|   +---------------------------------------------------------------------------+   |
|   |                     WP5-A Identity & WP5-D Sessions                       |   |
|   |         (users, user_identifiers, user_role_grants, sessions)            |   |
|   +-------------------------------------+-------------------------------------+   |
+-----------------------------------------|-----------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                               POSTGRESQL 18 DATABASE                              |
|                                                                                   |
|   • organization_owners               • organization_admin_invitations            |
|   • ownership_transfer_requests       • governance_approvals                      |
|   • organization_governance_policies  • organization_governance_history           |
|   • organization_outbox_events        • users, user_identifiers, user_role_grants |
+-----------------------------------------------------------------------------------+
```

### Key Architectural Tenets:
1. **Decoupled Multi-Ownership:** Ownership reflects organizational governance in `organization_owners`, while technical permissions reside in WP5-A `user_role_grants`. NGOs may have multiple concurrent owners. Sole-owner protection prevents removing the last owner.
2. **Cryptographic Token Protection:** Raw 32-byte tokens generated via `secrets.token_urlsafe(32)` are never written to disk or logs. Only SHA-256 digests (`token_hash`) are persisted.
3. **Resend Token Rotation:** Resending an invitation invalidates prior raw tokens by generating and hashing a brand new token and resetting the expiration window.
4. **Single-Use Redemption:** Invitations can only be accepted once; concurrent redemption attempts are blocked by database row-level locking (`with_for_update`).
5. **Unified Redemption Bridge:** Invitee credential initialization is routed through `WP6InvitationValidator`, which validates the token, marks it accepted, verifies the recipient email identifier, and transactionally activates the intended role grant in a single database transaction.

---

## 3. Implemented Components

### 3.1 Backend Domain (`backend/app/governance/`)
- `enums.py`: Enumerations for `InvitationStatus`, `TransferStatus`, `ApprovalMode`, `ApprovalType`, `ApprovalDecision`, `OwnerStatus`.
- `contracts.py`: Protocols for `OrganizationValidator`, `NotificationDispatcher`, and data transfer classes (`AdministratorDTO`, `InvitationDTO`, `OrganizationOwnerDTO`, `OwnershipTransferDTO`, `ApprovalDTO`).
- `models.py`: Declarative SQLAlchemy 2.0 models inheriting `Base`:
  - `OrganizationOwner`
  - `OrganizationAdminInvitation`
  - `OwnershipTransferRequest`
  - `GovernanceApproval`
  - `OrganizationGovernancePolicy`
  - `OrganizationGovernanceHistory`
  - `OrganizationOutboxEvent`
- `repository.py`: Synchronous repository implementing clean transaction boundaries with `flush()` and row locks.
- `events.py`: Outbox event generator writing to `OrganizationOutboxEvent` and `OrganizationGovernanceHistory`, and `ConsoleNotificationDispatcher` for test token inspection.
- `org_adapter.py`: `DefaultOrganizationValidator` decoupled validation adapter for WP6-A organizations and branches.
- `invitation_validator.py`: `WP6InvitationValidator` implementing WP5-B `InvitationValidator` protocol with backward-compatible fallback for legacy mock fixtures.
- `service.py`: `GovernanceService` orchestrating owner appointments, revocations, primary representative designation, role/scope compatibility validation, invitation issuance, resend, revocation, existing-account acceptance, and multi-stage ownership transfer workflows.
- `schemas.py`: Pydantic v2 schemas for all requests and responses.
- `dependencies.py`: FastAPI dependency injection providers and authorization guards (`require_org_admin_or_owner`, `require_org_owner_or_platform_admin`, `require_platform_admin_role`).
- `backend/app/api/v1/governance.py`: Complete FastAPI router implementing 15 REST endpoints.
- `backend/app/api/v1/router.py`: Registered `governance_router`.
- `backend/app/auth/dependencies.py`: Wired `get_invitation_validator` to instantiate `WP6InvitationValidator`.
- `backend/migrations/env.py`: Registered `import app.governance.models` into `Base.metadata`.

### 3.2 Shared API Client (`packages/api-client/`)
- Complete TypeScript definitions and typed API client (`UniteCareApiClient`) with error unwrapping, query parameter serialization, and token authentication.
- Automated tests verifying methods, serialization, and error handling.

### 3.3 NGO Portal Frontend (`apps/ngo-portal/`)
- Next.js 15 App Router application with Tailwind CSS and Lucide icons.
- Agreed visual language: Navy sidebar (`#0f172a`), light grey background (`#f8fafc`), white cards, teal primary action (`#0d9488`), and amber accent (`#d97706`).
- Pages:
  - Overview / Dashboard (`/`)
  - Administrators Directory (`/administrators`) with search, scope filters, and revoke controls
  - Invite Administrator Dialog with confirmation step and separate delivery report
  - Invitations Management (`/invitations`) with tabs (Pending, Accepted, Expired, Revoked), Resend, Revoke, and Details modal
  - Ownership Workspace (`/ownership`) with active owners, primary representative indicator, appointment, removal, transfer lifecycle tracker, and review buttons
  - Governance Policy Workspace (`/governance/policy`) with approval mode selector and quorum setting
  - Public Invitation Acceptance Screen (`/invitation/accept?token=...`) with password policy validation and existing-account claiming.

### 3.4 Android Foundation (`apps/android/`)
- React Native / Expo foundation.
- Navigation shell (`NavigationShell.tsx`).
- Localization foundation (`i18n.ts`) supporting English, Hindi, and Bengali.
- Shared mobile UI components (`MobileButton`, `CountdownTimer`).
- Mobile OTP login screen (`OtpLoginScreen.tsx`) with E.164 phone formatting and validation.
- OTP verification screen (`OtpVerifyScreen.tsx`) with 30s resend timer and 5-attempt limit.
- Session-expired experience (`SessionExpiredScreen.tsx`).

---

## 4. Verification and Quality Summary

| Component | Test Suite | Result |
|---|---|---|
| Backend Domain | `test_governance_domain.py` | 9 Passed |
| Backend Invitations (P0 email binding) | `test_governance_invitations.py` | 16 Passed |
| Backend Authorization | `test_governance_authorization.py` | 5 Passed |
| Backend REST API | `test_governance_api.py` | 5 Passed |
| Backend 20-Step E2E | `test_governance_e2e_journey.py` | 1 Passed (20 steps) |
| Live PostgreSQL Integration Suite | `test_governance_postgresql_integration.py` | 9 Passed |
| Full Backend Test Suite | All backend tests | 417 Passed, 0 Failed, 24 Warnings |
| API Client Package | `client.test.ts` | 5 Passed |
| NGO Portal Frontend | `administrators.test.ts` | 3 Passed |
| Android Mobile Foundation | `mobile_auth.test.ts` | 2 Passed |
| Next.js Production Build | `pnpm --filter @unitecare/ngo-portal build` | 9/9 Routes Generated |
| Backend Lint & Format | `ruff check .` & `ruff format --check .` | 0 errors, 119 files formatted |
| Backend Compilation | `python -m compileall app` | 0 errors |

---

## 5. Remediation Conformance Summary

- **P0 — Authoritative Org/Branch Authorization:** `AuthoritativeOrganizationValidator` validates directly against live WP6-A `organizations` (verified, active) and `organization_branches` (matching org, active/standby). Production dependency defaults fail closed with `OrganizationServiceUnavailableError`. Mock validator defaults to `allow_all_in_dev=False`.
- **P0 — Secure Token Transport:** Raw invitation tokens removed from query strings (`GET /invitations/details?token=...` returns 400 Bad Request). Replaced with JSON request body `POST /api/v1/invitations/details` (`{ "token": "..." }`) and `POST /api/v1/invitations/accept` (`{ "token": "..." }`).
- **P0 — Exact Email Identifier Binding:** `WP6InvitationValidator` binds strictly to the exact normalized email matching the invitation recipient. Arbitrary first identifier fallbacks (`user.identifiers[0]`) are eliminated. Phone-only and mismatched email accounts are safely rejected.
- **P0 — Fail-Closed Notifications:** Unconditional console logging in production replaced with `FailClosedNotificationDispatcher` failing closed when unconfigured. Outbox events record pending delivery until confirmed by provider.
- **P1 — Zero Token Disclosure:** `raw_token` removed from standard issue and resend API responses (`InvitationCreationResponse`).
- **P1 — Truthful Mobile Classification:** `apps/android/README.md` explicitly classifies mobile package as a preliminary web-compatible prototype / authentication shell, documenting native compilation as scheduled for WP7/Mobile.
- **P1 — Live PostgreSQL Integration:** 9 comprehensive live PostgreSQL integration tests validating issuance, SHA-256 token hashing, expiry enforcement, token rotation, revocation, concurrent row locking (`FOR UPDATE`), atomic transaction rollback, cross-org authorization rejection, exact email binding, and real WP5 session integration.
- **P1 — Single-Parent Migration Coordination:** Avoided competing Alembic heads; documented foreign-key and constraint integration for coordinator Krishnendu.
- **CI Repair & Test Isolation Hardening:**
  - **WP6-A Test Schema Scaffolding:** Provided a dedicated test-only schema fixture in `test_governance_postgresql_integration.py` establishing authoritative `organizations` and `organization_branches` tables and check constraints without premature production migrations.
  - **Strict Dependency-Ordered Teardown:** Implemented non-destructive teardown order (`organization_outbox_events` -> `organization_governance_history` -> `governance_approvals` -> `ownership_transfer_requests` -> `organization_governance_policies` -> `organization_admin_invitations` -> `organization_owners` -> `organization_branches` -> `organizations`) without `DROP CASCADE`, eliminating foreign-key collisions against `users` during subsequent migration tests (`test_identity_migrations.py`).
  - **Comprehensive Fail-Closed Hardening:** Injected `org_validator` into `WP6InvitationValidator` to ensure unverified organizations or non-operational branches reject invitation validation and consumption even at the WP5 password setup bridge. Enforced active org and valid branch checks on `revoke_invitation`, `get_invitation_details`, and `accept_invitation_for_existing_account`.

- **No Credential Leakage:** Raw invitation tokens and OTPs are never stored in plaintext or logged.
- **Actor Provenance:** All governance mutations verify the authenticated principal extracted by WP5-D session middleware.
- **Scope Isolation:** Strict checks prevent cross-organization access, cross-branch access, and role escalation.
- **Migration Head Protection:** Avoided introducing competing Alembic migration heads; registered models in `Base.metadata` and submitted `WP6_C_MIGRATION_PROPOSAL.md` for Krishnendu's coordination.
- **Branch & Worktree Isolation:** All work was executed strictly within `/home/dev3/UniteCare-wp6-c-governance-invitations` on `feature/wp6-c-governance-invitations`.
