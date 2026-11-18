# UniteCare — $0-Budget Managed Hosting Architecture

## Current deployment target

**Cloudflare Workers + Render Free + Neon Free + Supabase Storage Free + GitHub Actions.**

This is a student/demo deployment target with a strict **no-payment-method / no-paid-upgrade** operating rule. Free-tier availability, quotas, and provider terms can change. A $0 target is not a promise of unlimited availability: services may pause, throttle, or stop when free limits are reached. Do not attach a payment method or enable paid services.

## 1. Component allocation

| Component | Provider | Configuration | Responsibility |
|---|---|---|---|
| NGO Portal | Cloudflare Workers | Worker `unitecare-ngo-portal`; OpenNext adapter | Next.js NGO-facing portal |
| Platform Admin | Cloudflare Workers | Worker `unitecare-platform-admin`; OpenNext adapter | Next.js platform administration portal |
| API | Render | `unitecare-backend`, Free Web Service, one Uvicorn worker | FastAPI REST API |
| Relational database | Neon | PostgreSQL; pooled runtime URL and direct migration URL | Application persistence |
| Private documents | Supabase Storage | Private bucket `unitecare-documents` | NGO onboarding/compliance document objects |
| Scheduled lifecycle work | GitHub Actions | `.github/workflows/lifecycle-scheduler.yml` | Lifecycle scheduler, every six hours |
| CI and source | GitHub Actions | Existing backend, frontend and E2E workflows | Build and automated checks |

The Cloudflare Workers are configured in:
- `apps/ngo-portal/wrangler.jsonc`
- `apps/platform-admin/wrangler.jsonc`

The deployment workflow is `.github/workflows/deploy-cloudflare-workers.yml`. It deploys both Workers from the default branch after the required repository secrets and variable are configured.

## 2. Request flow and browser security

1. A browser loads either Cloudflare Worker frontend.
2. The frontend sends API requests through its same-origin `/api/v1/*` route.
3. The frontend proxy forwards requests to the Render backend using `BACKEND_API_URL`.
4. FastAPI accesses Neon and Supabase using server-side credentials.

Use the exact deployed Worker origins in:
- `UNITECARE_CORS_ALLOWED_ORIGINS`
- `UNITECARE_CSRF_TRUSTED_ORIGINS`

Do not use wildcard origins when credentials/cookies are involved. Do not expose database URLs or the Supabase service-role key to browser code.

## 3. Neon PostgreSQL connection roles

Configure two different Neon connection strings in Render:

- `DATABASE_URL`: **pooled** connection string for application runtime connections.
- `MIGRATION_DATABASE_URL`: **direct** connection string for Alembic schema migrations.

The lifecycle scheduler uses a third secret in GitHub:
- `SCHEDULER_DATABASE_URL`: **direct** Neon connection string. PostgreSQL session advisory locks require a direct session connection rather than a transaction pooler.

All connection strings must use TLS. Keep them in provider secret stores; never paste them into source control or chat.

## 4. Supabase private document storage

The application is configured to use the Supabase Storage adapter:
- `UNITECARE_DOCUMENT_STORAGE_BACKEND=supabase`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SUPABASE_STORAGE_BUCKET=unitecare-documents`

The bucket must remain **private**. The service-role key is backend-only and must never be added to Cloudflare Worker frontend variables or exposed to clients.

The backend mediates document upload, download, and deletion. It validates supported document types and size before storage. The deployed provider integration still requires live credentials and a real upload/download check before it can be called operational.

## 5. Render backend behavior

The Render blueprint is `render.yaml`. It defines one Free Python web service in Singapore. Its start command runs Alembic migrations before Uvicorn; if migrations fail, the API does not start.

Free web services can spin down when idle and may have a cold start. Do not add artificial keep-alive traffic. Do not attach a payment method; if the service reaches a provider limit, accept suspension rather than billing.

## 6. Cloudflare Worker deployment settings

GitHub repository configuration required by the deployment workflow:

**Actions secrets**
- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ACCOUNT_ID`

**Actions variable**
- `BACKEND_API_URL` — the public Render backend base URL, for example `https://<your-render-service>.onrender.com`.

The Cloudflare API token should be scoped to the account and the Workers deployment permissions needed by Wrangler. Do not grant unrelated account-wide permissions.

Worker URLs are provider-assigned `*.workers.dev` addresses until a custom domain is configured.

## 7. Lifecycle scheduler

The workflow `.github/workflows/lifecycle-scheduler.yml` runs on the default branch. Add repository secret `SCHEDULER_DATABASE_URL` using the Neon **direct** connection string. After the workflow is on `main`, use **Actions → Lifecycle Scheduler → Run workflow** for its first manual run and inspect the result.

The scheduler uses a PostgreSQL advisory lock to prevent overlapping executions. A failed lock/database operation must fail closed rather than run duplicate lifecycle work.

## 8. Demonstration limitations and zero-billing safeguards

- Do not attach payment methods or activate paid plans on Cloudflare, Render, Neon, or Supabase.
- Check each provider's current free quota and account billing settings before deployment. Free tiers can change.
- When a free limit is reached, allow the service to pause or become unavailable; do not upgrade to restore it without explicit team approval.
- Email delivery remains console/demo-only unless a real email provider is separately configured.
- Volunteer SMS OTP remains unavailable unless a legitimate SMS provider and required Indian DLT arrangements are configured.
- Use synthetic demo accounts and sanitized documents only. Do not upload real beneficiary health records, sensitive personal data, or genuine statutory NGO documents to this demo deployment.
- A successful CI build is not proof that provider credentials, live storage, production authentication, or end-to-end deployment have been verified.
