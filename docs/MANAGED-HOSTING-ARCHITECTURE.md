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

- **Connection Modes:**
  - **Application Runtime:** Connects via Neon pooled connection string (`-pooler` endpoint) with TLS (`?sslmode=require`).
  - **Schema Migrations:** Executed during deployment build/startup via `alembic upgrade head` before Uvicorn starts.
- **SQLAlchemy Serverless Configuration:**
  - `pool_pre_ping=True`: Detects connections closed by Neon during scale-to-zero sleep and transparently reconnects.
  - `pool_recycle=300`: Recycles idle connections after 5 minutes, allowing Neon compute to suspend when inactive.
  - `pool_size=5` & `max_overflow=5`: Prevents exceeding Neon Free connection limits.
  - `pool_timeout=30`: Allows up to 30 seconds for cold-start compute resumption.
- **Zero Plan Cost:** Neon Free provides 1 GB storage and 100 compute-hours/month, which is permanently free (unlike Render Free PostgreSQL which expires after 30 days).

---

## 4. Private Document Storage (Cloudflare R2 Free)

Compliance documents submitted by NGOs contain statutory materials.
- **Zero Public Access:** The R2 bucket is strictly private. Public URL access is disabled at the bucket level.
- **Active Upload/Download Flow:**
  - Uploads are sent to the authorized FastAPI endpoint (`/api/v1/onboarding/applications/{id}/documents`).
  - The backend validates magic bytes (PDF `%PDF-`, PNG `\x89PNG`, JPEG `\xFF\xD8\xFF`), enforces the 10 MB size limit, verifies allowed MIME types and extensions, and computes SHA-256 checksums.
  - Stored privately in Cloudflare R2 using unguessable UUID storage keys (`applications/{application_id}/{uuid}.{ext}`).
  - Downloads are routed through the authorized API endpoint (`/api/v1/onboarding/applications/{id}/documents/{doc_id}/download`), enforcing ownership and Platform Admin RBAC.
- **Presigned URLs:**
  - Presigned PUT upload URLs and presigned GET download URLs (15-minute TTL) are supported for direct S3 operations. Presigned HTML POST forms are deliberately not used (unsupported by Cloudflare R2).
- **Path Sanitization:** Enforces strict path normalization, rejecting `../`, `..\`, absolute paths, empty keys, and directory traversal attacks.

---

## 5. Scheduled Processing (GitHub Actions Free Workflow)

- **Execution Cadence:** Runs every 6 hours (`17 */6 * * *`) via `.github/workflows/lifecycle-scheduler.yml`.
- **Tasks Handled Atomically:**
  1. `resume_expired_standbys()`: Restores organizations whose standby duration has elapsed.
  2. `check_inactive_organizations()`: Flags organizations with &gt;180 days of inactivity.
  3. `send_milestone_notifications()`: Issues warning notices at 30, 14, 7, and 1 days before inactivity transition.
  4. `process_outbox()`: Sweeps pending transactional outbox events with idempotency keys.
- **Concurrency & Advisory Lock:**
  - GitHub Actions concurrency group `lifecycle-scheduler` prevents overlapping runs.
  - PostgreSQL session-level advisory lock (`LIFECYCLE_SCHEDULER_LOCK_ID = 849204820`) prevents duplicate execution across multiple processes or environments.
- **Budget Consumption:** 120 runs/month &times; ~1 minute = 120 minutes/month (6% of GitHub's 2,000 monthly free private repository minutes).

---

## 6. Email and SMS Architecture Under $0 Budget

- **Email Delivery:** Configured for `console` backend for the student demo deployment. Supports Resend free tier (3,000 emails/month, 100/day) via HTTPS API when an API key and verified sender domain are provided.
- **SMS / Mobile OTP Delivery:** Real SMS in India requires paid commercial DLT gateway registration and usage fees. Under the strict $0 budget, real SMS delivery is not enabled and is marked as `unavailable`.
- **Fail-Closed Mobile OTP:** In staging and production, `UnavailableSMSDeliveryProvider` safely fails closed (`SMS delivery provider is not configured. Failing closed.`). Mobile OTP volunteers cannot log in with mock passwords. Test mock providers are strictly restricted to isolated test environments.

---

## 7. Financial & Plan Summary

| Service | Provider | Plan | Monthly Cost | Overages Allowed? |
|---|---|---|---|---|
| NGO Portal | Vercel | Hobby | $0.00 | No |
| Platform Admin | Vercel | Hobby | $0.00 | No |
| Backend API | Render | Free Web Service | $0.00 | No |
| Application DB | Neon | Free Tier | $0.00 | No |
| Document Storage | Cloudflare | R2 Free Tier | $0.00 | No |
| Cron Scheduler | GitHub | Actions Free | $0.00 | No |
| **Total Recurring Cost** | | | **$0.00 / month** | |
