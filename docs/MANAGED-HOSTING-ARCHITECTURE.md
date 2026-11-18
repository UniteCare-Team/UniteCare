# UniteCare — $0/Month Free Managed Cloud Platform Architecture Specification
## Target Managed Infrastructure: Vercel Hobby + Render Free + Neon Free + Cloudflare R2 Free + GitHub Actions Free

> [!NOTE]
> **Architecture Decision & Strategy:**
> UniteCare has officially adopted a 100% managed, permanently free ($0.00/month recurring) cloud infrastructure model suitable for a student, non-commercial demonstration deployment. Self-managed VPS servers, manual systemd units, manual Nginx proxies, and paid cloud plans (Starter/Pro/Standard compute or paid databases) are completely eliminated.

---

## 1. Architectural Overview & Component Allocation

```
                                  [ Browser / Client Users ]
                                              │
                    ┌─────────────────────────┴─────────────────────────┐
                    ▼                                                   ▼
       ┌─────────────────────────┐                         ┌─────────────────────────┐
       │   Vercel Hobby Project  │                         │   Vercel Hobby Project  │
       │     `apps/ngo-portal`   │                         │  `apps/platform-admin`  │
       │   https://ngo-*.vercel  │                         │  https://admin-*.vercel │
       └────────────┬────────────┘                         └────────────┬────────────┘
                    │                                                   │
                    │ Next.js Same-Origin Reverse Proxy (`/api/v1/*`)   │
                    │ (Eliminates 3rd-party cookie issues)              │
                    └─────────────────────────┬─────────────────────────┘
                                              │
                                              ▼
                                 ┌─────────────────────────┐
                                 │    Render Free Service  │
                                 │   `unitecare-backend`   │
                                 │     (Python 3.14)       │
                                 │  512MB RAM, 1 worker    │
                                 └────────────┬────────────┘
                                              │
                      ┌───────────────────────┴───────────────────────┐
                      ▼                                               ▼
         ┌─────────────────────────┐                     ┌─────────────────────────┐
         │   Neon Free PostgreSQL  │                     │   Cloudflare R2 Bucket  │
         │  (1 GB storage, pooled) │                     │  (10 GB/mo Free Storage)│
         │  Scale-to-zero compute  │                     │  Private S3 Object Store│
         └─────────────────────────┘                     └─────────────────────────┘
                      ▲
                      │ PostgreSQL TLS Connection (Secret injected)
         ┌────────────┴────────────┐
         │  GitHub Actions Cron    │
         │ `.github/workflows/     │
         │  lifecycle-scheduler`   │
         │   (Every 6 hours)       │
         └─────────────────────────┘
```

### Component Responsibility Matrix

| Component | Platform | Plan / Tier | Cost | Purpose & Responsibilities | Free-Tier Constraints & Operational Behavior |
|---|---|---|---|---|---|
| **NGO Portal** | Vercel | Hobby (Personal) | $0.00 | Public NGO registration, document upload wizard, branch management. Root: `apps/ngo-portal`. | Non-commercial use only. Provider-assigned `*.vercel.app` domain. Serverless invocation limits. |
| **Platform Admin** | Vercel | Hobby (Personal) | $0.00 | Statutory review, TOTP MFA, lifecycle overview, NGO application approvals/rejections. Root: `apps/platform-admin`. | Non-commercial use only. Strict same-origin proxy to Render backend. |
| **FastAPI Backend** | Render | Free Web Service | $0.00 | Core REST API (`/api/v1`), Argon2id hashing, AES-256-GCM encryption, session issuance, CSRF defense. Root: `backend`. | 512 MB RAM, 750 free instance-hours/month. Spins down after 15 min inactivity (~50s cold start). Single worker. Ephemeral filesystem. |
| **Application Database** | Neon | Free Tier | $0.00 | Serverless PostgreSQL 16 compatible schema at migration head `0009_wp6_d_lifecycle_persistence`. | 1 GB storage, 100 compute-hours/month. Compute scales to zero when idle (~1-3s wakeup). Pooled connection string for API, direct for migrations. |
| **Document Storage** | Cloudflare R2 | Free Tier | $0.00 | S3-compatible private object store for NGO compliance documents (PDF, PNG, JPEG). | 10 GB-month storage, 1M Class A ops/mo, 10M Class B ops/mo, free egress. 10 MB upload limit. Public access permanently disabled. |
| **Scheduled Processing** | GitHub Actions | Free Allocation | $0.00 | Periodic standby resumption, 180-day inactivity evaluation, milestone reminders, outbox sweeps. File: `.github/workflows/lifecycle-scheduler.yml`. | Runs every 6 hours (`17 */6 * * *`) via default branch. Consumes ~120 min/mo out of 2,000 free minutes/mo (6%). PostgreSQL advisory lock prevents concurrency. |
| **Source Control & CI** | GitHub | Free (Private Repo) | $0.00 | Code repository, pull request reviews, automated CI testing (Backend, Frontend, Playwright Journeys A–H). | 2,000 free action minutes/month. |

---

## 2. Session, Authentication & Cross-Origin Security Model

### 2.1 Same-Origin Vercel Rewrites Architecture
Both Next.js frontends (`apps/ngo-portal/next.config.js` and `apps/platform-admin/next.config.js`) implement reverse-proxy rewrites:
```javascript
async rewrites() {
  return [
    {
      source: '/api/v1/:path*',
      destination: `${process.env.BACKEND_API_URL || 'http://localhost:8000'}/api/v1/:path*`,
    },
  ];
}
```

**Security Benefits:**
1. **1st-Party Cookie Scope:** Browser sessions (`uc_session`, `uc_csrf_token`) are issued as 1st-party cookies bound to the portal origin (`SameSite=Lax`, `Secure`, `HttpOnly`).
2. **Zero Third-Party Cookie Deprecation Vulnerability:** Immune to Safari ITP and Chrome third-party cookie restrictions.
3. **Zero Preflight Latency:** Standard requests do not require CORS `OPTIONS` round-trips.

### 2.2 Direct Cross-Origin API Compatibility
For scenarios where clients access the Render backend directly:
- **CORS Allowlist:** Configured strictly via `UNITECARE_CORS_ALLOWED_ORIGINS` (never wildcard `*`). Supports both comma-delimited strings and JSON lists.
- **Credentialed Transports:** `allow_credentials=True` enabled with exact origin matching.
- **CSRF Defense:** Double-submit cookie verification (`uc_csrf_token` cookie matching `X-CSRF-Token` header) with HMAC binding to the active session ID.

---

## 3. Database Architecture (Neon Free PostgreSQL)

- **Distinct Connection Modes & Endpoints:**
  - **Application Runtime (`DATABASE_URL`):** Connects via Neon pooled connection string (`-pooler` endpoint on port `6543`) with TLS (`?sslmode=require`).
  - **Schema Migrations (`MIGRATION_DATABASE_URL`):** Connects via Neon direct connection string (port `5432`) during deployment startup (`alembic upgrade head && uvicorn app.main:app ...`). Bypasses transaction pooler to allow schema DDL without pooler lock conflicts.
  - **Lifecycle Scheduler (`SCHEDULER_DATABASE_URL`):** Connects via Neon direct connection string (port `5432`) in GitHub Actions. Direct session connection is strictly required because Neon's PgBouncer transaction pooler does not preserve PostgreSQL session-level advisory locks across transactions.
- **SQLAlchemy Serverless Configuration:**
  - `pool_pre_ping=True`: Detects connections closed by Neon during scale-to-zero sleep and transparently reconnects.
  - `pool_recycle=300`: Recycles idle connections after 5 minutes, allowing Neon compute to suspend when inactive.
  - `pool_size=3` & `max_overflow=2`: Lean pool sizing tailored for Render Free's 512 MB memory limit and Neon compute constraints, preventing connection exhaustion and memory pressure.
  - `pool_timeout=30`: Allows up to 30 seconds for cold-start compute resumption.
- **Zero Plan Cost & Overage Notice:** Neon Free provides 1 GB storage and 100 compute-hours/month, which is permanently free (unlike Render Free PostgreSQL which expires after 30 days). Usage beyond 1 GB or 100 compute-hours requires upgrading or pauses until the next billing cycle.

---

## 4. Private Document Storage (Cloudflare R2 Free)

Compliance documents submitted by NGOs contain statutory materials.
- **Zero Public Access:** The R2 bucket is strictly private. Public URL access is disabled at the bucket level.
- **Authoritative Server-Mediated Upload/Download Flow:**
  - Uploads are sent directly to the authorized FastAPI endpoint (`POST /api/v1/onboarding/applications/{id}/documents`).
  - The backend synchronously validates magic bytes (PDF `%PDF-`, PNG `\x89PNG`, JPEG `\xFF\xD8\xFF`), enforces the 10 MB size limit, verifies allowed MIME types and extensions, and computes SHA-256 checksums.
  - Bytes are streamed privately to Cloudflare R2 using unguessable UUID storage keys (`applications/{application_id}/{uuid}.{ext}`).
  - Downloads are routed through the authorized API endpoint (`GET /api/v1/onboarding/applications/{id}/documents/{doc_id}/download`), enforcing ownership and Platform Admin RBAC.
- **Presigned URLs:**
  - Presigned GET download URLs (15-minute TTL) are available for restricted direct viewing.
  - Presigned PUT upload URLs are supported in the adapter but reserved for future client-direct upload work packages. Direct browser-to-R2 uploads are not invoked by client portals in this release.
- **Path Sanitization:** Enforces strict path normalization, rejecting `../`, `..\`, absolute paths, empty keys, and directory traversal attacks.
- **Overage Notice:** Cloudflare R2 includes 10 GB-month storage, 1M Class A operations, and 10M Class B operations for free with zero egress fees. Storage and requests above the free allowance are billable. R2 does not have an automatic spending ceiling.

---

## 5. Scheduled Processing (GitHub Actions Free Workflow)

- **Workflow File:** `.github/workflows/lifecycle-scheduler.yml`.
- **Execution Cadence:** Configured for every 6 hours (`17 */6 * * *`) and `workflow_dispatch`.
- **Default Branch Limitation:** In GitHub Actions, scheduled cron workflows run *only* from the repository's default branch (`main`). The workflow becomes active for automated scheduled execution only after PR #17 is merged to `main`. On feature/PR branches, the workflow can be tested manually via `workflow_dispatch`.
- **Fail-Closed Secret Validation:** If the required `SCHEDULER_DATABASE_URL` secret is missing from repository secrets, the workflow logs an error and exits with code 1 (fails closed; does not silently report success).
- **Tasks Handled Atomically:**
  1. `resume_expired_standbys()`: Restores organizations whose standby duration has elapsed.
  2. `check_inactive_organizations()`: Flags organizations with >180 days of inactivity.
  3. `send_milestone_notifications()`: Evaluates warning notices at 30, 14, 7, and 1 days before inactivity transition.
  4. `process_outbox()`: Sweeps pending transactional outbox events with idempotency keys.
- **Concurrency & Advisory Lock Safety:**
  - GitHub Actions concurrency group `lifecycle-scheduler` prevents overlapping workflow runs.
  - PostgreSQL session-level advisory lock (`LIFECYCLE_SCHEDULER_LOCK_ID = 849204820`) on the direct database session ensures mutual exclusion.
  - If another scheduler run holds the lock, the process logs a warning and performs a safe skip.
  - If a database error occurs during lock acquisition, it **fails closed** (records an error and terminates without executing lifecycle work).
- **Budget Consumption:** 120 runs/month &times; ~1 minute = ~120 minutes/month (6% of GitHub's 2,000 monthly free private repository minutes).

---

## 6. Email and SMS Demonstration Limitations Under $0 Budget

- **Email Delivery Limitation:** Configured for `console` backend for student demonstration. A console log line is NOT treated as successful email delivery. Staging and production strictly forbid test token exposure. Consequently, public self-registration returns HTTP 503 Service Unavailable in staging until an authoritative live email delivery provider (e.g. SMTP or Resend) is configured.
- **Synthetic Demonstration Accounts:** For evaluation and grading without a live email provider, pre-seeded synthetic administrative and NGO accounts are provided.
- **SMS / Mobile OTP Delivery Limitation:** Real SMS delivery in India requires commercial DLT gateway registration and per-message fees. Under the $0 budget, mobile SMS delivery remains `unavailable` (fails closed safely). Volunteer mobile OTP sign-in is unavailable until a live SMS gateway is configured.
- **Outbox Delivery Semantics:** The transactional outbox accurately distinguishes delivered, skipped, and unavailable channels. When all configured delivery channels are unavailable, outbox items are marked as failed with permanent status (avoiding endless rapid retry loops while preserving audit records). In-app notification persistence is deferred to a future work package.

---

## 7. Financial & Plan Summary (Overage and Spending Rules)

| Service | Provider | Plan | Monthly Cost | Overages / Limit Rules |
|---|---|---|---|---|
| **NGO Portal** | Vercel | Hobby | $0.00 | Non-commercial use only. Hard bandwidth/invocation limits. |
| **Platform Admin** | Vercel | Hobby | $0.00 | Non-commercial use only. Hard bandwidth/invocation limits. |
| **Backend API** | Render | Free Web Service | $0.00 | 512 MB RAM, 750 free hrs/mo. Outbound bandwidth/build overages billable if payment method attached; services suspended if no payment method. |
| **Application DB** | Neon | Free Tier | $0.00 | 1 GB storage, 100 compute-hrs/mo. Compute scales to zero when idle. |
| **Document Storage** | Cloudflare | R2 Free Tier | $0.00 | 10 GB-mo, 1M Class A, 10M Class B free. Usage above free allowance is billable (no automatic spending ceiling). |
| **Cron Scheduler** | GitHub | Actions Free | $0.00 | 2,000 free private repo min/mo (~120 min/mo consumed = 6%). |
| **Total Recurring Cost** | | | **$0.00 / month** | *Conditional on staying within free allowances* |
