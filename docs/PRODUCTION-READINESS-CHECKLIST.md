# UniteCare — Production Readiness Checklist & Deployment Audit ($0/Month Free Tier)

This checklist distinguishes between components that are **Implemented & Tested in Code**, **Ready for Automated Deployment**, and **Pending External Infrastructure / Dashboard Authorization**.

---

## 1. Codebase, Architecture & Security Verification

| Item | Status | Verification Evidence |
|---|---|---|
| **Zero Committed Plaintext Secrets** | VERIFIED | No passwords, private keys, or credentials committed across code or documentation |
| **Strict $0.00/Month Budget Constraint** | VERIFIED | Zero paid compute plans, zero paid database subscriptions, zero paid cron services |
| **Fail-Closed Applicant Authentication** | VERIFIED | Strict `can_expose_test_tokens` check; zero raw token leakage in staging or production |
| **Volunteer Password Bypass Blocked** | VERIFIED | Mobile OTP principals rejected on password login route |
| **Role-less Applicant Access Blocked** | VERIFIED | Fail-closed session checks in NGO and Platform Admin portals |
| **Platform Admin MFA Enforcement** | VERIFIED | Strict `status === 200` and `data.success === true` validation for TOTP and recovery codes |
| **Tenant & Boundary Isolation** | VERIFIED | Cross-organization access forbidden; branch-level authorization enforced |
| **Path Traversal & Security in Storage** | VERIFIED | Local and R2 storage reject `../`, `..\`, absolute paths, empty keys, and mismatched MIME types |
| **Double-Submit CSRF Protection** | VERIFIED | Session-bound HMAC signed tokens verified on state-changing requests |
| **Cloudflare R2 Object Storage Adapter** | IMPLEMENTED | S3-compatible private storage with 15-min presigned PUT/GET URLs and magic-byte checks |
| **Render Blueprint Configuration** | IMPLEMENTED | `render.yaml` defining single Render Free Web Service with single worker and zero paid services |
| **Neon PostgreSQL Integration** | IMPLEMENTED | Serverless pooling (`pool_pre_ping=True`, `pool_recycle=300`, `pool_timeout=30`) for scale-to-zero |
| **Scheduled Processing Migration** | IMPLEMENTED | GitHub Actions scheduled workflow (`.github/workflows/lifecycle-scheduler.yml`) every 6 hours |
| **Vercel Project Configurations** | IMPLEMENTED | `vercel.json` and `next.config.js` rewrites for both `apps/ngo-portal` and `apps/platform-admin` |
| **Alembic Migration Serial Head** | VERIFIED | Single migration head verified at `0009_wp6_d_lifecycle_persistence` |
| **Full Backend Test Suite** | PASSED | 673 tests passing (unit, integration, security remediation, storage security, and honest delivery semantics) |
| **API Client Unit Suite** | PASSED | 13/13 tests passing |
| **Frontend Production Builds** | PASSED | `@unitecare/ngo-portal` and `@unitecare/platform-admin` build cleanly with Next.js 15 |
| **E2E Playwright Journeys A–H** | PASSED IN CI | 9/9 tests passed in 54.3s on GitHub Actions Ubuntu runners |

---

## 2. Managed Free Infrastructure Readiness

| Platform / Service | Plan | Status | Configuration Details | External Operator Setup Required |
|---|---|---|---|---|
| **Vercel: NGO Portal** | Hobby | READY | Root: `apps/ngo-portal`, Next.js 15, pnpm workspace | Connect GitHub repo in Vercel Dashboard; set `BACKEND_API_URL` |
| **Vercel: Platform Admin** | Hobby | READY | Root: `apps/platform-admin`, Next.js 15, pnpm workspace | Connect GitHub repo in Vercel Dashboard; set `BACKEND_API_URL` |
| **Render: Backend API** | Free | READY | Root: `backend`, Python 3.14, single worker, `render.yaml` | Connect GitHub repo in Render Dashboard; apply `render.yaml` (set `DATABASE_URL` and `MIGRATION_DATABASE_URL`) |
| **Neon: PostgreSQL** | Free | READY | PostgreSQL 16 serverless database (1 GB storage) | Create project on neon.tech; paste pooled string into Render `DATABASE_URL` and direct string into `MIGRATION_DATABASE_URL` |
| **GitHub: Scheduler** | Free | READY | Scheduled workflow (`17 */6 * * *`), direct connection, advisory lock | Add `SCHEDULER_DATABASE_URL` direct connection secret to GitHub repository secrets |
| **Cloudflare: R2 Storage** | Free | READY | Private bucket `unitecare-documents-free` (10 GB-mo) | Create bucket & API token in Cloudflare Dashboard; supply keys to Render |

---

## 3. External Dependencies & Blockers Pending Operator Setup

### 3.1 Domain & DNS Registrar Access
- **Intended Domain:** `unitecare.in` (`ngo.unitecare.in`, `admin.unitecare.in`, `api.unitecare.in`)
- **Current Status:** Resolves to third-party IP `93.127.173.44`.
- **Status:** Under $0 budget, do NOT purchase custom domains or DNS services.
- **Resolution:** Operate platforms directly on provider-assigned free domains (`*.vercel.app` and `*.onrender.com`).

### 3.2 Live SMS OTP & Email Gateway Credentials
- **SMS Delivery:** Real SMS delivery in India requires commercial DLT registration and usage fees. Under the $0 budget, mobile OTP delivery remains `unavailable` (fails closed safely). Mock providers are strictly restricted to isolated tests.
- **Email Delivery:** Configured for `console` backend for the student demonstration. Can be pointed to Resend's free tier (3,000/mo) if an API key and verified sender domain are provided.

### 3.3 Data Sensitivity & Demonstration Policy
- **Student Demonstration Environment:** The free-tier deployment is designated strictly for demonstration, testing, and academic evaluation.
- **Policy:** Real NGO registration certificates, statutory documents, or sensitive personal data must NOT be uploaded to the free deployment. Only synthetic or sanitized test records may be used.
