# UniteCare — Provider Environment Variable Master Matrix ($0/Month Free Tier)
## Comprehensive Configuration & Secret Inventory for Vercel + Render + Neon + R2 + GitHub Actions

> [!CAUTION]
> **Zero Plaintext Credentials:** Real secrets, passwords, encryption keys, and private credentials must never be committed to source control or markdown documentation. Use this matrix to configure providers securely through their native dashboards or secret managers.

---

## 1. Render FastAPI Backend (`unitecare-backend` — Free Web Service)

| Variable Name | Required | Secret | Default / Example Value | Description |
|---|---|---|---|---|
| `DATABASE_URL` | Yes | Yes | `postgresql://user:pass@ep-...-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require` | Neon pooled connection string (:6543) for runtime API queries |
| `MIGRATION_DATABASE_URL` | Yes | Yes | `postgresql://user:pass@ep-...ap-southeast-1.aws.neon.tech/neondb?sslmode=require` | Neon direct connection string (:5432) for Alembic DDL migrations |
| `UNITECARE_ENVIRONMENT` | Yes | No | `staging` | Active runtime environment (`staging`, `production`, `test`, `development`) |
| `UNITECARE_LOG_LEVEL` | No | No | `INFO` | Logging severity threshold (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `UNITECARE_STORAGE_BACKEND` | Yes | No | `r2` | Storage engine: `r2` (cloud) or `local` (dev/test) |
| `UNITECARE_CORS_ALLOWED_ORIGINS` | Yes | No | `https://unitecare-ngo-portal.vercel.app,https://unitecare-platform-admin.vercel.app` | Comma-separated or JSON list of permitted web origins for CORS |
| `UNITECARE_CSRF_TRUSTED_ORIGINS` | Yes | No | `https://unitecare-ngo-portal.vercel.app,https://unitecare-platform-admin.vercel.app` | Permitted origins for state-changing double-submit CSRF verification |
| `UNITECARE_CSRF_SECRET_KEY` | Yes | Yes | `[min 32 random characters]` | High-entropy key used to sign and bind CSRF tokens to active sessions |
| `UNITECARE_RATE_LIMIT_HMAC_SECRET` | Yes | Yes | `[min 32 random characters]` | Secret for anonymized IP/target rate limit bucketing |
| `UNITECARE_OTP_HMAC_SECRET` | Yes | Yes | `[min 32 random characters]` | HMAC secret for mobile OTP challenge generation and verification |
| `UNITECARE_MFA_ENCRYPTION_KEYS` | Yes | Yes | `{"v1": "<base64-32-byte-key>"}` | AES-256-GCM key ring for encrypting TOTP authenticator secrets in DB |
| `UNITECARE_EXPOSE_TEST_TOKENS` | No | No | `false` | Strictly forbidden in production/staging; permits debug tokens only in test |
| `R2_ACCOUNT_ID` | Yes | Yes | `<cloudflare-account-id>` | Cloudflare account identifier |
| `R2_ACCESS_KEY_ID` | Yes | Yes | `<r2-token-access-key>` | Cloudflare R2 S3-compatible API access key ID |
| `R2_SECRET_ACCESS_KEY` | Yes | Yes | `<r2-token-secret-key>` | Cloudflare R2 S3-compatible API secret access key |
| `R2_BUCKET_NAME` | Yes | No | `unitecare-documents-free` | Name of private compliance document bucket |
| `R2_ENDPOINT_URL` | No | No | `https://<account-id>.r2.cloudflarestorage.com` | R2 S3 endpoint URL (defaults from account ID if omitted) |
| `R2_REGION` | No | No | `auto` | Cloudflare R2 region (always `auto`) |
| `UNITECARE_EMAIL_BACKEND` | Yes | No | `console` | Active email dispatch engine (`console` for student demo) |
| `UNITECARE_OTP_DELIVERY_PROVIDER` | Yes | No | `unavailable` | Active SMS OTP delivery provider (`unavailable` fail-closed under $0 budget) |

---

## 2. GitHub Actions Secrets (Repository Settings → Secrets and Variables → Actions)

| Secret Name | Required | Description |
|---|---|---|
| `SCHEDULER_DATABASE_URL` | Yes | Direct Neon connection string (`:5432` with `?sslmode=require`) used by `.github/workflows/lifecycle-scheduler.yml`. Must NOT use `-pooler` because transaction poolers do not preserve PostgreSQL session-level advisory locks across transactions. |

---

## 3. Vercel NGO Portal (`unitecare-ngo-portal` — Hobby Tier)

| Variable Name | Required | Secret | Default / Example Value | Description |
|---|---|---|---|---|
| `BACKEND_API_URL` | Yes | No | `https://unitecare-backend.onrender.com` | Destination URL for Next.js same-origin `/api/v1/*` proxy rewrites |
| `NEXT_PUBLIC_APP_ENV` | No | No | `staging` | Client-accessible environment identifier |

---

## 4. Vercel Platform Admin Portal (`unitecare-platform-admin` — Hobby Tier)

| Variable Name | Required | Secret | Default / Example Value | Description |
|---|---|---|---|---|
| `BACKEND_API_URL` | Yes | No | `https://unitecare-backend.onrender.com` | Destination URL for Next.js same-origin `/api/v1/*` proxy rewrites |
| `NEXT_PUBLIC_APP_ENV` | No | No | `staging` | Client-accessible environment identifier |
