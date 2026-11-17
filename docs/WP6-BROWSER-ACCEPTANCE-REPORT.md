# UniteCare — WP6 Interactive Browser Acceptance Report
## Playwright End-to-End Acceptance Across NGO Portal & Platform Admin

---

## 1. Executive Summary

This report documents the interactive browser acceptance suite developed for **Work Package 6: Organization Core, Onboarding, Governance, and Lifecycle Management**.

The acceptance test suite consists of 8 comprehensive Playwright journeys (Journeys A through H) executed in a genuine Chromium browser engine across both user-facing applications:
1. **NGO Portal** (`apps/ngo-portal` on port 3000)
2. **Platform Admin Portal** (`apps/platform-admin` on port 3001)

The test suite interacts directly with real DOM elements, handles form inputs, validates responsive layouts, uploads synthetic compliance documents, completes multi-factor authentication (TOTP), and verifies state persistence through the central FastAPI backend and PostgreSQL database.

---

## 2. Journey Specifications & Coverage Matrix

| Journey | Spec File | Portals Tested | Core User Flows Verified |
|---|---|---|---|
| **Journey A** | `journey-a-registration.spec.ts` | NGO Portal | Self-service registration, client-side validation, email verification challenge handoff, account provisioning. |
| **Journey B** | `journey-b-onboarding.spec.ts` | NGO Portal | 6-step registration wizard, statutory declarations, synthetic compliance document uploads (PDF/image), submission to Platform Admin. |
| **Journey C** | `journey-c-platform-admin-review.spec.ts` | Platform Admin | Administrator password login, TOTP second-factor verification, review dashboard, statutory checklist approval, state transition to `active`. |
| **Journey D** | `journey-d-ngo-portal-post-approval.spec.ts` | NGO Portal | Post-approval portal unlock, organization overview, branch creation, headquarters enforcement, operational capabilities. |
| **Journey E** | `journey-e-governance-invitations.spec.ts` | Both Portals | Issuing cryptographic administrator invitations, token single-use enforcement, invite acceptance wizard, scoped RBAC verification. |
| **Journey F** | `journey-f-lifecycle-management.spec.ts` | Platform Admin | Standby status management, extension review, autonomous lifecycle scheduler trigger, audit trail verification, fail-closed closure check. |
| **Journey G** | `journey-g-authorization-security.spec.ts` | Both Portals | Multi-tenant organization data isolation, cross-portal access rejection, unauthenticated redirect enforcement, CSRF protection, secure cookie verification. |
| **Journey H** | `journey-h-reliability-ux.spec.ts` | Both Portals | Multi-viewport responsive rendering (Desktop, Tablet, Mobile), zero uncaught client-side JavaScript errors, zero unhandled 5xx HTTP responses. |

---

## 3. Security Remediations Applied to Acceptance Infrastructure

1. **Portable Test Environment:** Machine-specific absolute paths (`/home/dev4/...`) replaced with portable environment-driven directories (`${RUNNER_TEMP}/unitecare_state` or `~/.cache/unitecare`).
2. **Ephemeral Credentials:** CI runs generate high-entropy random administrator passwords on the fly and mask them via GitHub Actions secret masking (`::add-mask::`). Hardcoded passwords removed.
3. **Fail-Closed Readiness Probes:** Replaced indefinite polling with strict HTTP status-aware health probes (`/api/v1/health/live`, `/api/v1/health/ready`, `:3000/login`, `:3001/login`) that abort with non-zero exit codes if services fail to become healthy within 60 seconds.
4. **Targeted MFA Anti-Replay Resets:** Replaced global unqualified SQL updates (`UPDATE user_mfa_credentials SET last_verified_step = NULL`) with targeted account-scoped resets (`resetTestAdminMfaState(adminEmail)`), preventing cross-account state mutations.
5. **Disposable Database Guard:** Added runtime assertion (`assertDisposableTestDatabase`) preventing test execution against any shared staging or production databases.
