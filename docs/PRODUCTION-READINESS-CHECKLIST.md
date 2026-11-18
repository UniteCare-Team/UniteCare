# UniteCare — Deployment Readiness Checklist

This checklist separates code/CI readiness from provider setup and live deployment verification.

| Area | Current configuration | Operator action / acceptance evidence |
|---|---|---|
| NGO Portal | Cloudflare Worker `unitecare-ngo-portal` | Deploy from GitHub Actions; confirm workers.dev URL loads |
| Platform Admin | Cloudflare Worker `unitecare-platform-admin` | Deploy from GitHub Actions; confirm workers.dev URL loads |
| FastAPI backend | Render Free Web Service, `render.yaml` | Configure secrets, deploy, confirm health endpoint and migration logs |
| PostgreSQL | Neon | Configure pooled runtime and direct migration connection strings |
| Private documents | Supabase Storage bucket `unitecare-documents` | Keep bucket private; configure backend-only service-role key; verify authorized upload/download |
| Lifecycle scheduler | GitHub Actions | Add direct Neon connection secret and run workflow manually |
| CI | GitHub Actions | Confirm latest backend, frontend and browser acceptance checks pass |

## Required provider configuration

### Cloudflare Worker deployment
GitHub Actions secrets:
- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ACCOUNT_ID`

GitHub Actions variable:
- `BACKEND_API_URL` — Render backend base URL.

### Render backend
Configure `DATABASE_URL`, `MIGRATION_DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`, exact Worker origins for CORS/CSRF, and a deployment-specific MFA encryption keyring. The blueprint generates dedicated CSRF, rate-limit and OTP secrets.

### GitHub lifecycle scheduler
Configure `SCHEDULER_DATABASE_URL` with the Neon direct connection string, not the pooled endpoint.

## Strict $0 budget safeguards

- Do not attach a payment method or activate paid services/upgrades.
- Keep each provider on its free tier; free limits may pause or suspend services.
- Do not use real beneficiary health records, sensitive personal data, or real statutory NGO documents in the demonstration environment.
- Email remains console/demo-only and SMS OTP remains unavailable until separately configured with an appropriate provider.

## Deployment acceptance criteria

Do not mark deployment as live/ready until all of the following are evidenced:
1. Render backend is healthy and Alembic migrations completed.
2. Both Cloudflare Workers deploy successfully and their URLs load.
3. Both portals can reach the backend through their API routes.
4. A synthetic test document uploads and downloads through the authorized API while the Supabase bucket remains private.
5. A manual lifecycle scheduler run succeeds.

A passing CI run alone does not prove live provider integration.