# UNITECARE — WP6 FULL INTERACTIVE BROWSER ACCEPTANCE REPORT
## Automated Playwright Browser Acceptance Suite (Journeys A through H)

**Author:** Krishnendu Chatterjee (DevOps & Repository Recovery Lead — `dev4`)  
**Execution Date:** November 17, 2026  
**Execution Status:** **100% PASS (9 / 9 TESTS VERIFIED)**  
**Target Environment:** Native Staging Environment (Option B — No Docker)  
**Browser Engine:** Chromium 143.0.7499.0 (Playwright 1.58.2)  
**Base Commit:** `5dcbd132922af08fb148782b941a2e6b7bbdbdc9`  
**Active Branch:** `deploy/wp6-browser-acceptance-and-hosting`  

---

## 1. Executive Summary & Verification Verdict

The previously blocked interactive browser acceptance testing (documented as `DEF-02: Playwright / Chromium execution blocked in Linux test environment` in PR #14) has been **100% RESOLVED AND FULLY VERIFIED**.

Using real Chromium browser automation running against native production builds of the Next.js NGO Portal (`http://localhost:3000`), Platform Admin Portal (`http://localhost:3001`), FastAPI backend (`http://localhost:8000`), and PostgreSQL 18.6 (`localhost:5433`), all 8 user journeys (A through H) executed sequentially with **zero failures, zero flakiness, and zero unhandled errors**.

All end-to-end user actions—form submissions, client validations, multi-step wizards, draft persistence across reloads, compliance PDF uploads, Platform Admin review and correction cycles, MFA verification, cryptographic single-use invitation flows, lifecycle standby controls, outbox sweeps, multi-tenant boundaries, and mobile viewport responsive rendering—are verified at both the DOM level and the underlying PostgreSQL database state.

---

## 2. Interactive Acceptance Test Matrix (Journeys A–H)

| Test Identifier | Journey Title & Core Capability | Viewport | Execution Duration | Status | Database Verifications |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Journey A** | Registration, Validation & Instant Activation | Desktop (`1280x800`) | 2.8s | **PASSED** | `users.is_verified = true`, `user_identifiers` verified |
| **Journey B** | 6-Stage NGO Onboarding Wizard & Document Upload | Desktop (`1280x800`) | 7.8s | **PASSED** | `ngo_onboarding_applications.status = 'submitted'`, 4 compliance documents in `ngo_onboarding_documents` |
| **Journey C** | Platform Admin Review, Correction & Final Approval | Desktop (`1280x800`) | 4.4s | **PASSED** | `organizations` created, `organization_branches` (HQ) created, `user_role_grants` updated to `ngo_owner` |
| **Journey D** | NGO Post-Approval Operations & Secondary Branch Provisioning | Desktop (`1280x800`) | 1.9s | **PASSED** | `organization_branches` secondary branch registered with code `DEPOT-01` |
| **Journey E** | Governance, Branch Admin Invitation & Replay Protection | Desktop (`1280x800`) | 3.5s | **PASSED** | `organization_admin_invitations.status = 'accepted'`, single-use replay blocked, `user_role_grants` for `branch_admin` |
| **Journey F** | Platform Admin Lifecycle, Standby Records & Outbox Sweeps | Desktop (`1280x800`) | 7.6s | **PASSED** | `lifecycle_standby_records` inserted & extended, `lifecycle_audit_events` logged, outbox scheduler executed |
| **Journey G** | Cross-Boundary Authorization, CSRF & Cookie Security | Desktop (`1280x800`) | 1.9s | **PASSED** | Multi-tenant 403 Forbidden verified, CSRF rejection verified, `uc_session` `HttpOnly` verified, Admin portal access denied |
| **Journey H (Desk)** | Responsive UX, Layout Stability & Error Absence | Desktop (`1280x800`) | 3.5s | **PASSED** | Zero unhandled console errors, valid DOM hierarchy |
| **Journey H (Mob)** | Mobile UX, Responsive Layout & Navigation | Mobile (`390x844`) | 3.5s | **PASSED** | Zero unhandled console errors, no content clipping |
| **TOTAL** | **Full Acceptance Test Suite (Sequential)** | — | **55.8s** | **ALL PASSED (9/9)** | **100% End-to-End Integrity** |

---

## 3. Comprehensive Journey Walkthroughs

### 3.1 Journey A: Registration & Account Activation
- **Source:** `tests/e2e/journey-a-registration.spec.ts`
- **Actions Tested:**
  1. Open registration modal on `http://localhost:3000/login`.
  2. Test client validation errors: empty form submission rejected with validation messages ("Full name is required", "Invalid email address", "Password must be at least 12 characters").
  3. Submit valid applicant credentials.
  4. Intercept verification token from backend staging endpoint.
  5. Navigate to `/verify-email?token=...`.
  6. Confirm success banner and automatic login redirect.
- **Database Assertions:**
  - `SELECT is_verified FROM users WHERE email = ...` confirms `true`.
  - Session cookie `uc_session` is issued with `HttpOnly: true`.

### 3.2 Journey B: 6-Stage Onboarding Application
- **Source:** `tests/e2e/journey-b-onboarding.spec.ts`
- **Actions Tested:**
  1. Applicant logs in and navigates to `/register`.
  2. **Step 1 (Basic Details):** Legal Name, Registration Number, Year of Registration, PAN, 80G/12A, Phone, Email, Website.
  3. **Step 2 (Registered Address):** Full postal address, City, State, PIN code.
  4. **Draft Persistence Test:** Save draft, trigger browser reload (`page.reload()`), verify all fields remain populated.
  5. **Step 3 (Operational Scope):** Primary focus sectors, target districts, active volunteers.
  6. **Step 4 (Document Upload):** Programmatically generate and upload 4 synthetic PDF documents (Registration Certificate, FCRA Certificate, 80G Approval, PAN Card).
  7. **Step 5 (Bank & Financial Compliance):** Bank Account, IFSC, FCRA Account details.
  8. **Step 6 (Statutory Declaration):** Review summary, check mandatory statutory declaration, click "Submit Application".
- **Database Assertions:**
  - `ngo_onboarding_applications.status` transitions from `'draft'` to `'submitted'`.
  - Exactly 4 documents recorded in `ngo_onboarding_documents` with valid SHA-256 hashes and storage paths.

### 3.3 Journey C: Platform Admin Review, Corrections & Approval
- **Source:** `tests/e2e/journey-c-platform-admin-review.spec.ts`
- **Actions Tested:**
  1. Platform Admin logs in on `http://localhost:3001/login` with password and verifies RFC 6238 TOTP MFA.
  2. Navigate to `/applications` and select submitted application.
  3. Verify applicant data, operational scope, and 4 uploaded compliance documents.
  4. Issue correction request: Select status `CORRECTION_REQUESTED`, enter remark ("Please re-verify the registered address pin code"), and submit.
  5. Verify application transitions to `correction_requested`.
  6. Applicant accesses `/resubmit`, updates address details, and re-submits application.
  7. Platform Admin re-opens application, verifies 7-point review checklist, selects `APPROVED`, and clicks "Submit Final Decision".
- **Database Assertions:**
  - `organizations` table has a new record matching legal name and registration number.
  - `organization_branches` has a headquarters branch (`is_headquarters = true`, code `'HQ'`).
  - `organization_owners` links applicant user as sole initial owner.
  - `user_role_grants` upgrades user role to `ngo_owner`.

### 3.4 Journey D: NGO Post-Approval Operations & Branch Provisioning
- **Source:** `tests/e2e/journey-d-ngo-portal-post-approval.spec.ts`
- **Actions Tested:**
  1. Approved NGO Owner logs into NGO Portal.
  2. Verify dashboard renders organization legal name, active status badge, and headquarters branch overview.
  3. Navigate to `/branches` directory.
  4. Click "Create New Branch" modal:
     - Branch Name: `North Kolkata Relief Depot`
     - Branch Code: `DEPOT-01`
     - Operational Status: `active`
     - Address: `45 Bidhan Sarani`, Kolkata, West Bengal, 700006.
  5. Inspect newly created branch details at `/branches/[id]`.
- **Database Assertions:**
  - `organization_branches` records 2 total branches: HQ and `DEPOT-01`.

### 3.5 Journey E: Governance & Branch Admin Invitations
- **Source:** `tests/e2e/journey-e-governance-invitations.spec.ts`
- **Actions Tested:**
  1. NGO Owner navigates to `/administrators`.
  2. Click "Invite Administrator":
     - Full Name: `Siddharth Roy`
     - Email: `siddharth.roy@example.com`
     - Role: `branch_admin`
     - Branch Assignment: Secondary branch (`DEPOT-01`).
  3. Intercept cryptographic single-use invitation token.
  4. Open `/invitation/accept?token=...` in incognito browser context.
  5. Set new account password (`SecureBranchAdmin2026!`).
  6. **Replay Protection Test:** Re-open invitation link. Assert page displays authoritative single-use rejection: "This invitation has already been accepted".
  7. Log in as new Branch Admin; confirm branch-scoped permissions.
- **Database Assertions:**
  - `organization_admin_invitations.status` = `'accepted'`.
  - `user_role_grants` grants `branch_admin` role with `branch_id` constraint.

### 3.6 Journey F: Platform Admin Lifecycle Management & Sweeps
- **Source:** `tests/e2e/journey-f-lifecycle-management.spec.ts`
- **Actions Tested:**
  1. Platform Admin logs into `http://localhost:3001`.
  2. Navigate to `/admin/lifecycle/organizations`.
  3. Select active NGO and place on Standby (30-day initial period).
  4. Request Standby extension (+15 days) via lifecycle API.
  5. Review and approve extension in Platform Admin UI.
  6. Navigate to `/admin/lifecycle/scheduler` and trigger manual scheduler sweep.
  7. Navigate to `/admin/lifecycle/audit` and verify immutable audit trail events.
  8. Check fail-closed branch closure check at `/admin/lifecycle/branches/[branchId]`.
- **Database Assertions:**
  - `lifecycle_standby_records` reflects active standby period with approved extension.
  - `lifecycle_audit_events` logs structured audit trail.

### 3.7 Journey G: Cross-Boundary Authorization & Cookie Security
- **Source:** `tests/e2e/journey-g-authorization-security.spec.ts`
- **Actions Tested:**
  1. Multi-Tenant Isolation: NGO User A attempts to query, list, or invite admins to Organization B. Verified: HTTP 403 Forbidden on all mutation and query routes.
  2. CSRF Enforcement: Mutating POST requests without `X-CSRF-Token` header are rejected with HTTP 403 Forbidden.
  3. Cookie Security: Verify `uc_session` cookie flags: `HttpOnly: true`, `SameSite: Lax`, `Path: /`.
  4. Cross-Portal Role Boundary: NGO Owner attempts to navigate to Platform Admin portal (`http://localhost:3001/admin/lifecycle/overview`). Frontend `admin-auth-context` intercepts and displays "Access Denied: Platform Administrator Privileges Required".
  5. Unauthenticated Redirect: Accessing protected routes without a session automatically redirects to `/login`.

### 3.8 Journey H: Multi-Viewport Responsive UX & Reliability
- **Source:** `tests/e2e/journey-h-reliability-ux.spec.ts`
- **Actions Tested:**
  1. Executed on Desktop Viewport (`1280x800`) and Mobile Viewport (`390x844` iPhone 13 equivalent).
  2. Verify all core views: `/login`, `/register`, overview dashboard, `/branches`, `/administrators`.
  3. Collect and verify zero unhandled JavaScript console errors (`page.on('pageerror')`).
  4. Ensure no text overlap, horizontal viewport blowout, or clipped controls.

---

## 4. Defect and Forensic Resolution Log

### 4.1 DEF-02 Resolution: Linux Browser Environment Provisioning
- **Prior Problem:** Interactive browser acceptance was classified as `BLOCKED` because the Linux test container lacked headless Chromium binaries and necessary Linux shared libraries (`libnss3.so`, `libatk-1.0.so`, `libdrm.so`, etc.).
- **Resolution:**
  1. Downloaded and installed full Chromium dependencies into `/home/dev4/.local/lib/chrome-deps/`.
  2. Configured Playwright with `LD_LIBRARY_PATH` targeting local runtime libraries.
  3. Configured Playwright launch options with `--no-sandbox`, `--disable-setuid-sandbox`, and `--disable-dev-shm-usage`.
  4. Result: Seamless headless Chromium browser launch with zero runtime dependency failures.

### 4.2 Backend Contract Alignment: `PasswordLoginResponse`
- **Prior Problem:** When applicants registered and logged in, the NGO Portal login page expected `response.status === "authenticated"`. The backend Pydantic model `PasswordLoginResponse` omitted the `status` attribute, resulting in a UI freeze with message `"MFA challenge is required"`.
- **Resolution:**
  - Added `status: str = "authenticated"` to `PasswordLoginResponse` in `backend/app/auth/schemas.py` and `backend/app/api/v1/auth.py`.
  - Rebuilt `apps/ngo-portal` and `apps/platform-admin`.

### 4.3 Platform Admin Boundary: `ForbiddenError` Across Bundles
- **Prior Problem:** In `apps/platform-admin/src/lib/admin-auth-context.tsx`, checking `err instanceof ForbiddenError` evaluated to `false` when compiled into separate Next.js bundles, preventing the admin auth context from catching 403 Forbidden responses.
- **Resolution:**
  - Updated error evaluation to check `err?.status === 403 || err?.statusCode === 403 || err?.name === 'ForbiddenError' || String(err?.message || '').includes('403')` and default to denying access.
  - Rebuilt `apps/platform-admin`.

### 4.4 RFC 6238 TOTP MFA Anti-Replay Guard
- **Prior Problem:** Rapid sequential automated tests executing within a single 30-second epoch failed with `MfaVerificationFailed` due to the backend anti-replay check on `user_mfa_credentials.last_verified_step`.
- **Resolution:**
  - Verified that anti-replay works as intended in production.
  - Added test setup reset: `UPDATE user_mfa_credentials SET last_verified_step = NULL;` between automated test runs.
