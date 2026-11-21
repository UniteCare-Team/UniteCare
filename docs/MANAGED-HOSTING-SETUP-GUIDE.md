# UniteCare — Managed Hosting Setup Guide

## Target stack

- **Frontends:** Cloudflare Workers (two Next.js/OpenNext applications)
- **Backend:** Render Free Web Service
- **Database:** Neon PostgreSQL Free
- **Private document storage:** Supabase Storage Free
- **Lifecycle scheduler:** GitHub Actions

**Strict budget rule:** do not add a payment method, choose a paid plan, or enable a billable upgrade. Free-tier limits may cause pause/suspension. This guide does not promise unlimited free usage.

## 1. Neon PostgreSQL

Create a Neon project on the Free plan. Choose a region close to the Render service (Singapore if offered) and use a supported PostgreSQL version.

From the Neon dashboard, copy and store these two connection strings privately:
- **Pooled** connection string → Render `DATABASE_URL`.
- **Direct** connection string → Render `MIGRATION_DATABASE_URL` and GitHub `SCHEDULER_DATABASE_URL`.

Both must use TLS. Do not paste either connection string into chat, screenshots, commits, or issue comments.

## 2. Supabase private document bucket

In the existing Supabase project:
1. Open **Storage → Files**.
2. Create or confirm the bucket named `unitecare-documents`.
3. Keep **Public bucket** disabled.
4. Set a restrictive upload limit and allowed MIME types consistent with the application. The current implementation validates PDF, PNG, JPEG/JPG files and enforces its own upload-size limit.
5. Open **Project Settings → API** (or the current API keys page) and obtain the project URL and service-role/secret key.
6. Store these privately for the Render backend only:
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `SUPABASE_STORAGE_BUCKET=unitecare-documents`

Never put the service-role key in frontend configuration, Cloudflare Worker variables, GitHub repository variables, or source code. Keep the bucket private.

## 3. Render FastAPI backend

1. Sign in to Render and choose **New → Blueprint**.
2. Select repository `UniteCare-Team/UniteCare` and the deployment branch after its changes are merged into `main` (or select `main` once PR #17 is merged).
3. Render should detect the repository's `render.yaml` and define `unitecare-backend`.
4. Keep the service on the Free plan and do not add a payment method.
5. Configure these values in the Render service environment:

| Variable | Value |
|---|---|
| `DATABASE_URL` | Neon pooled connection string |
| `MIGRATION_DATABASE_URL` | Neon direct connection string |
| `UNITECARE_DOCUMENT_STORAGE_BACKEND` | `supabase` |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service-role key |
| `SUPABASE_STORAGE_BUCKET` | `unitecare-documents` |
| `UNITECARE_CORS_ALLOWED_ORIGINS` | Exact deployed NGO Portal and Platform Admin Worker origins |
| `UNITECARE_CSRF_TRUSTED_ORIGINS` | Same exact Worker origins |
| `UNITECARE_MFA_ENCRYPTION_KEYS` | Secure JSON keyring generated for this deployment |

The blueprint generates dedicated CSRF, rate-limit HMAC, and OTP HMAC secrets. Keep all secrets in Render's environment settings. Do not share their values in chat.

The start command applies Alembic migrations before starting Uvicorn. Confirm the deploy log shows successful migration and the service health check succeeds.

## 4. Cloudflare Workers — two frontends

The repository contains:
- NGO Portal: `apps/ngo-portal/wrangler.jsonc`, Worker name `unitecare-ngo-portal`.
- Platform Admin: `apps/platform-admin/wrangler.jsonc`, Worker name `unitecare-platform-admin`.

The GitHub Actions workflow `.github/workflows/deploy-cloudflare-workers.yml` builds and deploys both applications from `main`.

In GitHub repository **Settings → Secrets and variables → Actions**, add:

**Repository secrets**
- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ACCOUNT_ID`

**Repository variable**
- `BACKEND_API_URL` = public Render backend base URL (no trailing `/api/v1`).

Use a Cloudflare API token scoped only to the account and required Workers deployment permissions. Do not use the global API key.

After the required values are saved and PR #17 is merged to `main`, open **Actions → Deploy UniteCare Portals to Cloudflare Workers → Run workflow**. Confirm both matrix jobs complete successfully and note the two `workers.dev` URLs.

Then add those exact origins to Render's CORS and CSRF trusted-origin settings and redeploy the backend if needed.

## 5. GitHub Actions lifecycle scheduler

In GitHub repository **Settings → Secrets and variables → Actions**, add:
- `SCHEDULER_DATABASE_URL` = Neon **direct** connection string.

The workflow `.github/workflows/lifecycle-scheduler.yml` runs from the default branch. After PR #17 is merged to `main`, open **Actions → Lifecycle Scheduler → Run workflow** and confirm a successful run.

## 6. Initial staging admin and demonstration data

Use the repository's staging seed script only after the database is connected and migrations have completed. Follow the script's current usage and run it in a controlled environment. Do not put the admin password, TOTP secret, or generated credential file into GitHub, chat, or screenshots. Use synthetic demo data only.

## 7. What is not enabled under the $0 budget

- Real applicant email delivery is not active with the console email backend.
- **Controlled Staging/Demo Applicant Verification ($0 option):** Because `UNITECARE_EMAIL_BACKEND=console` cannot send emails, public registration fails closed with HTTP 503 (`VERIFICATION_UNAVAILABLE`) by default. To test the full self-registration → NGO onboarding → Platform Admin review lifecycle in **staging** without paid email infrastructure, you may explicitly set `UNITECARE_ALLOW_ADMIN_APPLICANT_VERIFICATION=true` in the Render staging environment. When enabled in staging:
  - New applicant registrations are queued in `applicant_email_verifications` with Argon2id-hashed passwords and zero token exposure in responses or logs.
  - An authenticated Platform Administrator (with AAL2 MFA) verifies the pending applicant account in the Platform Admin Verification Workspace (`/applications`), which provisions the canonical verified applicant account with an audit log entry (without granting NGO roles or activating any NGO).
  - The backend startup validator strictly forbids enabling `UNITECARE_ALLOW_ADMIN_APPLICANT_VERIFICATION=true` when `UNITECARE_ENVIRONMENT=production`.
- Volunteer SMS OTP delivery is unavailable until a compliant SMS provider is configured.
- A successful CI run does not verify live Neon, Supabase, Render, or Cloudflare credentials.
- Do not use real beneficiary health records or real statutory NGO documents in this demonstration environment.

## 8. Deployment acceptance

Call the deployment ready for demonstration only after:
- Render reports healthy and its migrations complete.
- Both Cloudflare Worker deployments succeed and their URLs load.
- Both portals can reach the backend through their same-origin API routes.
- A synthetic test document can be uploaded and downloaded through the authorized API while the Supabase bucket remains private.
- A manual lifecycle scheduler run succeeds.
