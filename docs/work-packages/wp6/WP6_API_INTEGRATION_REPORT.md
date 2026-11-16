# UNITÉCARE — WORK PACKAGE 6 API INTEGRATION REPORT
## RESTful Namespace Consolidation, Dependency Wiring, Schema Mapping & SDK Alignment

- **API Architect / QA Lead:** Senior Integration & Quality Assurance Lead
- **Target Branch:** `integration/wp6-foundation`
- **Worktree Directory:** `/home/dev2/.gemini/antigravity/worktrees/UniteCare/wp6_integration`
- **Base Router:** `backend/app/api/v1/router.py`
- **SDK Package:** `packages/api-client`
- **Date:** November 15, 2026

---

## 1. Centralized API v1 Router Architecture

All API endpoints are mounted in `backend/app/api/v1/router.py` under the authoritative `/api/v1` namespace.

Each workstream owns a dedicated router module, guaranteeing clean separation of concerns and zero route collisions:

```
/api/v1
├── /health                                    (System Health, WP1)
├── /auth                                      (WP5 Credentials, Sessions, MFA)
│   └── /otp                                   (WP5-C / WP6-C Mobile OTP Authentication)
├── /organizations                             (WP6-A Organization Core)
│   └── /{organization_id}/branches            (WP6-A Branch Management)
├── /branches                                  (WP6-A Direct Branch Inquiries)
├── /onboarding                                (WP6-B Applicant Registration, Applications, Reviews)
│   ├── /auth                                  (Applicant Registration & Email Challenge)
│   ├── /applications                          (Draft, Documents, Submission, Tracking)
│   └── /admin/applications                    (Platform Admin Determination Workspace)
└── /governance                                (WP6-C Ownership, Administrators, Invitations, Policies)
    ├── /invitations                           (Invitation Inspection & Token Acceptance)
    └── /organizations/{org_id}/...            (Owners, Admins, Policy, Transfers)
```

---

## 2. Comprehensive Endpoint Catalog

### A. Organization Core (WP6-A: Krishnendu Chatterjee)
- `GET /api/v1/organizations` — Paginated directory of verified NGOs (supports `category`, `status`, `verification_status`, `search`).
- `GET /api/v1/organizations/{id}` — Full legal and contact profile of an organization.
- `GET /api/v1/organizations/{id}/summary` — Organizational operational summary and branch breakdown.
- `PUT /api/v1/organizations/{id}` — Update organization profile (requires `ngo_owner` or `ngo_hq_admin`).
- `GET /api/v1/organizations/{id}/branches` — List operational branches belonging to an organization.
- `POST /api/v1/organizations/{id}/branches` — Create a new operational branch (requires `ngo_owner` or `ngo_hq_admin`).
- `GET /api/v1/organizations/{id}/branches/{branch_id}` — Branch details and location.
- `PUT /api/v1/organizations/{id}/branches/{branch_id}` — Update branch details (requires branch admin or org admin).
- `PUT /api/v1/organizations/{id}/branches/{branch_id}/status` — Update branch status (active, standby, temporarily_closed).

### B. NGO Onboarding & Verification (WP6-B: Subhrangsu Sekhar Das)
- `POST /api/v1/onboarding/auth/register` — Public applicant registration challenge creation (enumeration-resistant).
- `POST /api/v1/onboarding/auth/verify-email` — Public email verification token redemption, canonical `UserAccount` provisioning.
- `POST /api/v1/onboarding/applications` — Create draft application (requires authenticated applicant).
- `GET /api/v1/onboarding/applications/mine` — List applicant's own applications.
- `GET /api/v1/onboarding/applications/{id}` — Full application bundle with documents, revisions, and reviews.
- `PUT /api/v1/onboarding/applications/{id}` — Update draft or correction application.
- `POST /api/v1/onboarding/applications/{id}/documents` — Upload compliance document with magic-byte and SHA-256 validation.
- `DELETE /api/v1/onboarding/applications/{id}/documents/{doc_id}` — Delete uploaded document.
- `GET /api/v1/onboarding/applications/{id}/documents/{doc_id}/download` — Authorized document stream download.
- `POST /api/v1/onboarding/applications/{id}/submit` — Lock application, generate immutable `ApplicationRevision` snapshot.
- `POST /api/v1/onboarding/applications/{id}/resubmit` — Resubmit application after corrections with revision increment.
- `POST /api/v1/onboarding/applications/{id}/withdraw` — Withdraw application.
- `GET /api/v1/onboarding/admin/applications` — Platform Admin review queue with filtering and pagination.
- `GET /api/v1/onboarding/admin/applications/{id}` — Platform Admin review bundle with duplicate detection signals.
- `POST /api/v1/onboarding/admin/applications/{id}/approve` — Approve application, activate organization, grant permissions.
- `POST /api/v1/onboarding/admin/applications/{id}/request-correction` — Request itemized corrections with instructions.
- `POST /api/v1/onboarding/admin/applications/{id}/reject` — Formally reject application with statutory justification.

### C. Governance & Invitations (WP6-C: Akash Mondal)
- `POST /api/v1/invitations/details` — Inspect invitation token details (pre-acceptance validation).
- `POST /api/v1/invitations/accept` — Accept invitation and activate organization permissions.
- `GET /api/v1/organizations/{id}/administrators` — List active and revoked administrators.
- `POST /api/v1/organizations/{id}/administrators/{user_id}/revoke` — Revoke administrator permissions.
- `POST /api/v1/organizations/{id}/invitations` — Issue single-use invitation.
- `GET /api/v1/organizations/{id}/invitations` — List pending, accepted, expired, and revoked invitations.
- `GET /api/v1/organizations/{id}/invitations/{invitation_id}` — Get invitation details.
- `POST /api/v1/organizations/{id}/invitations/{invitation_id}/resend` — Resend invitation notification.
- `POST /api/v1/organizations/{id}/invitations/{invitation_id}/revoke` — Revoke unredeemed invitation.
- `GET /api/v1/organizations/{id}/owners` — List active organization owners.
- `POST /api/v1/organizations/{id}/owners` — Appoint co-owner.
- `POST /api/v1/organizations/{id}/owners/remove` — Remove owner.
- `POST /api/v1/organizations/{id}/owners/primary` — Designate primary representative.
- `GET /api/v1/organizations/{id}/ownership-transfers` — List ownership transfer requests.
- `POST /api/v1/organizations/{id}/ownership-transfers` — Initiate ownership transfer.
- `POST /api/v1/organizations/{id}/ownership-transfers/{transfer_id}/approvals` — Record transfer approval/rejection.
- `POST /api/v1/organizations/{id}/ownership-transfers/{transfer_id}/withdraw` — Withdraw pending transfer.
- `GET /api/v1/organizations/{id}/governance-policy` — Get governance approval policy.
- `PUT /api/v1/organizations/{id}/governance-policy` — Update governance approval policy (quorum, approval mode).
- `GET /api/v1/organizations/{id}/governance-history` — Paginated audit log of governance actions.

---

## 3. Dependency Injection & Transaction Management

1. **Caller-Owned Transactions**:
   - Repositories (`OrganizationRepository`, `OnboardingRepository`, `GovernanceRepository`) execute queries and flushes without committing or rolling back.
   - Endpoint handlers control explicit transaction boundaries via `session.commit()` on success and `session.rollback()` on exception.
2. **Authoritative Dependency Wiring**:
   - `get_invitation_validator`: Authoritatively bound to `WP6InvitationValidator` in `backend/app/auth/dependencies.py`.
   - `get_onboarding_service`: Injects `AuthoritativeOrganizationCoreAdapter` providing live database operations against Krishnendu's Organization Core.
   - `get_review_service`: Injects conflict-of-interest validation ensuring applicants cannot review or approve their own submissions.

---

## 4. TypeScript Client SDK Alignment (`packages/api-client`)

The unified `@unitecare/api-client` package mirrors 100% of the backend REST contracts:
- `client.organizations.*` — Fully typed methods matching WP6-A schemas.
- `client.branches.*` — Fully typed methods matching WP6-A schemas.
- `client.onboarding.*` — Fully typed methods matching WP6-B schemas.
- `client.governance.*` — Fully typed methods matching WP6-C schemas.
- Canonical error hierarchy (`ApiError`, `UnauthorizedError`, `ForbiddenError`, `NotFoundError`, `ConflictError`, `ValidationError`).
- Automatic CSRF token injection and bearer authentication token handling.
