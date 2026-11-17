# UniteCare — Production Readiness Checklist & Deployment Audit

This checklist distinguishes between components that are **Implemented & Tested in Code**, **Ready for Automated Deployment**, and **Pending External Infrastructure / Dashboard Authorization**.

---

## 1. Codebase, Architecture & Security Verification

| Item | Status | Verification Evidence |
|---|---|---|
| **Zero Committed Plaintext Secrets** | VERIFIED | No passwords, private keys, or credentials committed across code or documentation |
| **Fail-Closed Applicant Authentication** | VERIFIED | Strict `can_expose_test_tokens` check; zero raw token leakage in staging or production |
| **Platform Admin MFA Enforcement** | VERIFIED | Strict `status === 200` and `data.success === true` validation for TOTP and recovery codes |
| **Tenant & Boundary Isolation** | VERIFIED | Cross-organization access forbidden; branch-level authorization enforced |
| **Double-Submit CSRF Protection** | VERIFIED | Session-bound HMAC signed tokens verified on state-changing requests |
| **Cloudflare R2 Object Storage Adapter** | IMPLEMENTED | Full S3-compatible private storage adapter with 15-min presigned URLs and magic-byte checks |
| **Render Blueprint Configuration** | IMPLEMENTED | `render.yaml` defining FastAPI Web Service, Cron Job, and PostgreSQL |
| **Vercel Project Configurations** | IMPLEMENTED | `vercel.json` and `next.config.js` rewrites for both `apps/ngo-portal` and `apps/platform-admin` |
| **Alembic Migration Serial Head** | VERIFIED | Single migration head verified at `0009_wp6_d_lifecycle_persistence` |
| **Full Backend Test Suite** | PASSED | 645 tests passing (100% of applicable unit/integration tests) |
| **API Client Unit Suite** | PASSED | 13/13 tests passing |
| **Frontend Production Builds** | PASSED | `@unitecare/ngo-portal` and `@unitecare/platform-admin` build cleanly with Next.js 15 |
| **E2E Playwright Journeys A–H** | READY FOR CI | Portable runner paths, ephemeral random credentials, fail-closed readiness probes |

---

## 2. Managed Infrastructure Readiness

| Platform / Service | Status | Configuration Details | External Setup Required |
|---|---|---|---|
| **Vercel: NGO Portal** | READY | Root: `apps/ngo-portal`, Next.js 15, pnpm lockfile | Connect GitHub repo in Vercel Dashboard; set `BACKEND_API_URL` |
| **Vercel: Platform Admin** | READY | Root: `apps/platform-admin`, Next.js 15, pnpm lockfile | Connect GitHub repo in Vercel Dashboard; set `BACKEND_API_URL` |
| **Render: Backend API** | READY | Root: `backend`, Python 3.14, `render.yaml` Blueprint | Connect GitHub repo in Render Dashboard; apply `render.yaml` |
| **Render: PostgreSQL** | READY | PostgreSQL 16 managed database | Automatic via Render Blueprint |
| **Render: Lifecycle Cron** | READY | Runs `python -m app.lifecycle.scheduler` every 15 min | Automatic via Render Blueprint |
| **Cloudflare R2 Storage** | READY | Private bucket `unitecare-documents-production` | Create R2 bucket & API token in Cloudflare Dashboard; supply keys to Render |

---

## 3. External Dependencies & Blockers Pending Administrative Action

### 3.1 Domain & DNS Registrar Access
- **Intended Domain:** `unitecare.in` (`ngo.unitecare.in`, `admin.unitecare.in`, `api.unitecare.in`)
- **Current Status:** Resolves to third-party IP `93.127.173.44`.
- **Blocker:** DNS control and domain registrar access have not yet been granted to the development team.
- **Immediate Mitigation:** Portals operate seamlessly on provider-assigned domains (`*.vercel.app` and `*.onrender.com`).

### 3.2 Live SMS OTP & Email Gateway Credentials
- **SMS Delivery:** Real SMS delivery requires live provider credentials (e.g. Twilio, MSG91, AWS SNS) configured in `UNITECARE_OTP_DELIVERY_PROVIDER`.
- **Email Delivery:** Real email delivery requires SMTP / Resend / SES credentials configured in `UNITECARE_EMAIL_BACKEND`.
- **Immediate Mitigation:** Console/mock delivery is used in non-production. Real credentials must be injected into Render dashboard prior to production user onboarding.

### 3.3 Paid Plan & Billing Approvals
- Render Starter Web Service ($7/mo) and Starter Managed PostgreSQL ($7/mo) require active team billing on Render.
- Cloudflare R2 includes 10 GB/month free storage (zero egress fees).
- Team approval is required before activating paid tiers.
