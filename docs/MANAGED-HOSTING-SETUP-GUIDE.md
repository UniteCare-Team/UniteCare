# UniteCare — $0/Month Free Managed Hosting Setup & Operations Guide
## Vercel Hobby + Render Free + Neon Free + Cloudflare R2 Free + GitHub Actions Runbook

This guide details the exact steps for deploying and operating UniteCare on fully managed free cloud platforms at **$0.00/month recurring cost**.

---

## 1. Prerequisites & Free Account Access

Ensure free accounts are registered:
1. **GitHub:** Repository `https://github.com/UniteCare-Team/UniteCare` with GitHub Actions Free allowance (2,000 min/mo).
2. **Neon:** [neon.tech](https://neon.tech) free account (1 GB database storage, 100 compute-hours/month).
3. **Render:** [render.com](https://render.com) free account (750 free instance-hours/month, 512MB RAM).
4. **Cloudflare:** [cloudflare.com](https://cloudflare.com) free account with R2 enabled (10 GB-mo free).
5. **Vercel:** [vercel.com](https://vercel.com) Hobby account (non-commercial personal use).

---

## 2. Step 1: Provision Neon Free PostgreSQL

1. Log in to the [Neon Console](https://console.neon.tech).
2. Click **Create Project**:
   - **Project Name:** `unitecare`
   - **Region:** `Asia Pacific (Singapore)` (`ap-southeast-1`) — matches Render Free region.
   - **Postgres Version:** `16`
3. In the project dashboard:
   - Copy the **Pooled connection string** (ends with `-pooler...` on port `6543` and `?sslmode=require`). This is used for `DATABASE_URL` in Render for runtime API requests.
   - Copy the **Direct connection string** (without `-pooler`, on port `5432`). This is used for `MIGRATION_DATABASE_URL` in Render (Alembic DDL) and `SCHEDULER_DATABASE_URL` in GitHub Actions (session-level advisory locks).
4. Scale-to-Zero Behavior:
   - Neon Free automatically suspends compute after 5 minutes of inactivity.
   - UniteCare's backend is pre-configured with `pool_pre_ping=True`, `pool_recycle=300`, and `pool_timeout=30`, ensuring seamless automatic reconnects upon compute wake-up (~1-3s).

---

## 3. Step 2: Provision Cloudflare R2 Free Object Storage

1. Log in to the [Cloudflare Dashboard](https://dash.cloudflare.com).
2. Navigate to **R2** → **Create bucket**:
   - **Bucket Name:** `unitecare-documents-free`
   - **Location:** `Automatic` (or nearest region)
3. Ensure **Public Access** is disabled (default). The bucket must remain completely private.
4. Navigate to **R2** → **Manage R2 API Tokens** → **Create API Token**:
   - **Token Name:** `unitecare-backend-token`
   - **Permissions:** `Object Read & Write`
   - **TTL:** Forever (or rotate periodically)
5. Save the credentials securely:
   - `Account ID`
   - `Access Key ID`
   - `Secret Access Key`
   - Endpoint: `https://<account_id>.r2.cloudflarestorage.com`

---

## 4. Step 3: Deploy Render Free Web Service (`render.yaml`)

1. Log in to the [Render Dashboard](https://dashboard.render.com).
2. Click **New** → **Blueprint**.
3. Connect repository `UniteCare-Team/UniteCare` on branch `deploy/managed-platforms-vercel-render` (or `main` after merge).
4. Render detects `render.yaml` and provisions:
   - **Service Name:** `unitecare-backend`
   - **Plan:** `free` ($0.00/mo)
   - **Region:** `singapore`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
5. Configure Environment Secrets in Render Dashboard:
   - `DATABASE_URL`: Paste the Neon pooled connection string (:6543 with `?sslmode=require`).
   - `MIGRATION_DATABASE_URL`: Paste the Neon direct connection string (:5432 with `?sslmode=require`) for Alembic migrations.
   - `R2_ACCOUNT_ID`: Cloudflare account ID.
   - `R2_ACCESS_KEY_ID`: Cloudflare R2 access key.
   - `R2_SECRET_ACCESS_KEY`: Cloudflare R2 secret key.
   - `R2_BUCKET_NAME`: `unitecare-documents-free`
   - `UNITECARE_CORS_ALLOWED_ORIGINS`: Comma-delimited Vercel URLs (e.g. `https://unitecare-ngo-portal.vercel.app,https://unitecare-platform-admin.vercel.app`).
   - `UNITECARE_CSRF_TRUSTED_ORIGINS`: Same as CORS origins.
   - `UNITECARE_MFA_ENCRYPTION_KEYS`: `{"v1": "<32-byte-base64-key>"}`
6. Click **Apply**.
7. Render Spending Safeguard:
   - To guarantee a $0 bill, do NOT attach a payment method to your Render personal workspace.
   - Without a payment method, any service that exceeds free bandwidth or build allowances is suspended/disabled rather than billed.
8. Verification:
   - Check build logs: `alembic upgrade head` applies revisions `0001` to `0009` cleanly using direct connection before starting Uvicorn.
   - Live endpoint check: `curl -I https://unitecare-backend.onrender.com/api/v1/health/live` returns `HTTP/1.1 200 OK`.

---

## 5. Step 4: Configure GitHub Actions Lifecycle Scheduler

Because Render Cron is a paid feature ($7/mo), UniteCare uses a free GitHub Actions scheduled workflow.

1. In the GitHub repository `UniteCare-Team/UniteCare`:
   - Navigate to **Settings** → **Secrets and variables** → **Actions**.
   - Click **New repository secret**:
     - **Name:** `SCHEDULER_DATABASE_URL`
     - **Value:** Paste the Neon direct PostgreSQL connection string (:5432 with `?sslmode=require`). Do NOT use a `-pooler` connection string, because session-level advisory locks require a direct database session.
2. The workflow [`.github/workflows/lifecycle-scheduler.yml`](file:///.github/workflows/lifecycle-scheduler.yml) will execute:
   - **Default Branch Requirement:** In GitHub Actions, scheduled cron workflows run *only* from the default branch (`main`). The scheduler becomes eligible for scheduled cron execution only after PR #17 is merged to `main`.
   - **Post-Merge Validation:** After merge and secret configuration, navigate to **Actions** → **Lifecycle Scheduler** → **Run workflow** to trigger an immediate test cycle via `workflow_dispatch`.
   - **Concurrency & Failure Protection:** Controlled by concurrency group `lifecycle-scheduler`. Mutual exclusion is enforced via PostgreSQL advisory lock `849204820`. If lock acquisition fails or database errors occur, it fails closed cleanly.
3. Budget impact:
   - 120 runs per month &times; ~1 minute = ~120 minutes/month.
   - Leaves 1,880 minutes out of GitHub's 2,000 monthly free allocation for CI.

---

## 6. Step 5: Deploy Frontends to Vercel Hobby

### Project A: NGO Portal (`unitecare-ngo-portal`)
1. In Vercel Dashboard, click **Add New** → **Project**.
2. Select repository `UniteCare-Team/UniteCare`.
3. Configure Project Settings:
   - **Project Name:** `unitecare-ngo-portal`
   - **Framework Preset:** `Next.js`
   - **Root Directory:** `apps/ngo-portal`
4. Configure Environment Variables:
   - `BACKEND_API_URL`: `https://unitecare-backend.onrender.com`
   - `NEXT_PUBLIC_APP_ENV`: `staging`
5. Click **Deploy**.

### Project B: Platform Admin (`unitecare-platform-admin`)
1. In Vercel Dashboard, click **Add New** → **Project**.
2. Select repository `UniteCare-Team/UniteCare`.
3. Configure Project Settings:
   - **Project Name:** `unitecare-platform-admin`
   - **Framework Preset:** `Next.js`
   - **Root Directory:** `apps/platform-admin`
4. Configure Environment Variables:
   - `BACKEND_API_URL`: `https://unitecare-backend.onrender.com`
   - `NEXT_PUBLIC_APP_ENV`: `staging`
5. Click **Deploy**.

---

## 7. Step 6: Initial Staging Seed

To seed the initial Platform Admin and staging NGO context:
```bash
ADMIN_PASSWORD="<HighEntropySecret12+>" \
UNITECARE_STATE_DIR="/tmp/unitecare_staging" \
DATABASE_URL="<NeonDirectPostgresURL>" \
python backend/scripts/seed_staging.py
```
This generates the initial Platform Admin credential and records the TOTP enrollment secret in `/tmp/unitecare_staging/admin_totp.json` with permissions `0600`.

---

## 8. Free-Tier Operational Constraints & Limitations

1. **Render Spin-Down:**
   - Free Web Services spin down after 15 minutes of zero traffic.
   - Cold starts take ~50-60 seconds. Subsequent requests respond in ~50-100ms.
2. **Neon Scale-to-Zero:**
   - Neon computes suspend after 5 minutes of inactivity.
   - First incoming query wakes the compute in ~1-3 seconds.
3. **Storage Limit & R2 Overage Exposure:**
   - Cloudflare R2 free tier includes 10 GB-month, 1M Class A operations, and 10M Class B operations with $0 egress.
   - Storage or request volume beyond the free tier is billable. R2 does not have an automatic spending ceiling.
   - Files are capped at 10 MB each, permitting ~1,000 compliance document uploads under the free tier.
4. **Applicant Registration Limitation:**
   - Live applicant self-registration requires an authoritative email delivery provider (e.g. SMTP or Resend).
   - In staging and production with `UNITECARE_EMAIL_BACKEND=console`, self-registration returns HTTP 503 Service Unavailable (fails closed honestly).
   - Use pre-seeded synthetic administrative and NGO accounts for demonstration and evaluation.
5. **Volunteer Mobile OTP Limitation:**
   - Indian mobile SMS OTP delivery requires commercial DLT registration.
   - Under the $0 budget, SMS delivery remains `unavailable` (fails closed).
6. **Data Sensitivity Policy:**
   - Free demo hosting is intended strictly for student non-commercial evaluation.
   - Do NOT upload sensitive production health records or real statutory certificates.
