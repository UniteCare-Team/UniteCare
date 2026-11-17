# UniteCare — Provider Environment Variable Matrix
## Comprehensive Configuration & Secret Inventory

> [!CAUTION]
> **Zero Plaintext Credentials:** Real secrets, passwords, encryption keys, and private credentials must never be committed to source control or markdown documentation. Use this matrix to configure providers securely through their native dashboards or secret managers.

---

## 1. Render FastAPI Backend (`unitecare-backend`)

| Variable Name | Required | Secret | Default / Example Value | Description |
|---|---|---|---|---|
| `DATABASE_URL` | Yes | Yes | `postgresql://user:pass@host/db` | Provided automatically by Render PostgreSQL via blueprint |
| `UNITECARE_ENVIRONMENT` | Yes | No | `production` | Active runtime environment (`production`, `staging`, `test`, `development`) |
| `UNITECARE_LOG_LEVEL` | No | No | `INFO` | Logging severity threshold (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `UNITECARE_STORAGE_BACKEND` | Yes | No | `r2` | Storage engine: `r2` (production/staging) or `local` (dev/test) |
| `UNITECARE_CORS_ALLOWED_ORIGINS` | Yes | No | `https://unitecare-ngo-portal.vercel.app,https://unitecare-platform-admin.vercel.app` | Comma-separated list of permitted web origins for CORS |
| `UNITECARE_CSRF_TRUSTED_ORIGINS` | Yes | No | `https://unitecare-ngo-portal.vercel.app,https://unitecare-platform-admin.vercel.app` | Permitted origins for state-changing double-submit CSRF verification |
| `UNITECARE_CSRF_SECRET_KEY` | Yes | Yes | `[min 32 random characters]` | High-entropy key used to sign and bind CSRF tokens to active sessions |
| `UNITECARE_RATE_LIMIT_HMAC_SECRET` | Yes | Yes | `[min 32 random characters]` | Secret for anonymized IP/target rate limit bucketing |
| `UNITECARE_OTP_HMAC_SECRET` | Yes | Yes | `[min 32 random characters]` | HMAC secret for mobile OTP challenge generation and verification |
| `UNITECARE_MFA_ENCRYPTION_KEYS` | Yes | Yes | `{"v1": "<base64-32-byte-key>"}` | AES-256-GCM key ring for encrypting TOTP authenticator secrets in DB |
| `UNITECARE_EXPOSE_TEST_TOKENS` | No | No | `false` | Strictly forbidden in production/staging; permits debug tokens in test |
| `R2_ACCOUNT_ID` | Yes | Yes | `<cloudflare-account-id>` | Cloudflare account identifier |
| `R2_ACCESS_KEY_ID` | Yes | Yes | `<r2-token-access-key>` | Cloudflare R2 S3-compatible API access key ID |
| `R2_SECRET_ACCESS_KEY` | Yes | Yes | `<r2-token-secret-key>` | Cloudflare R2 S3-compatible API secret access key |
| `R2_BUCKET_NAME` | Yes | No | `unitecare-documents-production` | Name of private compliance document bucket |
| `R2_ENDPOINT_URL` | No | No | `https://<account-id>.r2.cloudflarestorage.com` | R2 S3 endpoint URL (defaults from account ID if omitted) |
| `R2_REGION` | No | No | `auto` | Cloudflare R2 region (always `auto`) |
| `UNITECARE_EMAIL_BACKEND` | Yes | No | `console` / `smtp` / `resend` | Active email dispatch engine |
| `UNITECARE_OTP_DELIVERY_PROVIDER` | Yes | No | `unavailable` / `twilio` | Active SMS OTP delivery provider |

---

## 2. Render Scheduled Cron Job (`unitecare-lifecycle-cron`)

| Variable Name | Required | Secret | Default / Example Value | Description |
|---|---|---|---|---|
| `DATABASE_URL` | Yes | Yes | Injected from Managed Postgres | Used by `LifecycleScheduler` to update standby/inactivity records |
| `UNITECARE_ENVIRONMENT` | Yes | No | `production` | Runtime mode |
| `UNITECARE_LOG_LEVEL` | No | No | `INFO` | Logging severity |

---

## 3. Vercel NGO Portal (`unitecare-ngo-portal`)

| Variable Name | Required | Secret | Default / Example Value | Description |
|---|---|---|---|---|
| `BACKEND_API_URL` | Yes | No | `https://unitecare-backend.onrender.com` | Destination URL for Next.js same-origin `/api/v1/*` proxy rewrites |
| `NEXT_PUBLIC_APP_ENV` | No | No | `production` | Client-accessible environment identifier |

---

## 4. Vercel Platform Admin Portal (`unitecare-platform-admin`)

| Variable Name | Required | Secret | Default / Example Value | Description |
|---|---|---|---|---|
| `BACKEND_API_URL` | Yes | No | `https://unitecare-backend.onrender.com` | Destination URL for Next.js same-origin `/api/v1/*` proxy rewrites |
| `NEXT_PUBLIC_APP_ENV` | No | No | `production` | Client-accessible environment identifier |

---

## 5. GitHub Actions CI Workflows

| Variable Name | Required | Secret | Default / Example Value | Description |
|---|---|---|---|---|
| `DATABASE_URL` | Yes | No | `postgresql://unitecare_test_user:...@127.0.0.1:5433/unitecare_test_db` | Disposable PostgreSQL service container |
| `ADMIN_PASSWORD` | Yes | Yes | Ephemeral random string generated in CI (`add-mask`) | High-entropy password for test admin user |
| `ADMIN_TOTP_FILE` | Yes | No | `${{ runner.temp }}/unitecare_state/admin_totp.json` | Ephemeral test runner path for TOTP secret JSON |
| `UNITECARE_STATE_DIR` | Yes | No | `${{ runner.temp }}/unitecare_state` | Ephemeral test state root |
| `STORAGE_ROOT_DIR` | Yes | No | `${{ runner.temp }}/unitecare_state/storage` | Ephemeral test document storage path |
| `UNITECARE_EXPOSE_TEST_TOKENS` | Yes | No | `true` | Allows browser acceptance suite to capture verification tokens |
