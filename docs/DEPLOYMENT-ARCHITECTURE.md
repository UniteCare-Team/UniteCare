# UNITECARE — NATIVE DEPLOYMENT ARCHITECTURE SPECIFICATION
## Ubuntu Server Native Architecture, Systemd Process Topology & Network Routing

**Author:** Krishnendu Chatterjee (DevOps & Repository Recovery Lead — `dev4`)  
**Document Version:** 1.0.0  
**Date:** November 17, 2026  
**Status:** ACTIVE / OPERATIONAL IN STAGING  
**Reference Architecture:** Option B (Native Ubuntu Application Deployment — Strictly No Docker)

---

## 1. Architectural Philosophy & Constraints

In accordance with architectural decisions established by the engineering leadership team:
1. **Strictly No Docker / No Containerization:** UniteCare is deployed natively directly onto the host Ubuntu operating system. All processes, runtimes, and background daemons run as unprivileged native Linux services.
2. **Native Process Orchestration:** Process lifecycle, startup dependency ordering, auto-restart on crash, and logging are orchestrated natively via Linux `systemd` user service units.
3. **Defense-in-Depth File & Memory Permissions:** Process separation guarantees that runtime environments, storage directories, and secrets cannot be accessed across tenant boundaries or unprivileged user accounts.
4. **Environment Separation:** Staging and Production maintain independent systemd service definitions, database instances, storage roots, port bindings, and environment variables.

---

## 2. Infrastructure & Process Topology

```
                                  [ INTERNET ]
                                       │
                         ┌─────────────┴─────────────┐
                         │  Public Reverse Proxy     │
                         │  (Nginx / TLS 1.3 Term.)  │
                         └─────────────┬─────────────┘
                                       │
            ┌──────────────────────────┼──────────────────────────┐
            │ :3000                    │ :3001                    │ :8000
            ▼                          ▼                          ▼
 ┌──────────────────────┐   ┌──────────────────────┐   ┌──────────────────────┐
 │ Next.js NGO Portal   │   │ Next.js Admin Portal │   │ FastAPI Backend      │
 │ unitecare-ngo-portal │   │ unitecare-platform-  │   │ unitecare-backend    │
 │ (Node.js 22 runtime) │   │ admin (Node 22)      │   │ (Python 3.14 / uv)   │
 └──────────┬───────────┘   └──────────┬───────────┘   └──────────┬───────────┘
            │ Rewrites / API calls     │ Rewrites / API calls     │
            └──────────────────────────┴───────────┬──────────────┘
                                                   │
                                                   ▼
                                        ┌──────────────────────┐
                                        │ PostgreSQL 18.6 DB   │
                                        │ Localhost:5433       │
                                        │ (Sync SQLAlchemy 2.x)│
                                        └──────────▲───────────┘
                                                   │
                                        ┌──────────┴───────────┐
                                        │ Lifecycle Scheduler  │
                                        │ unitecare-scheduler  │
                                        │ (systemd Timer/Svc)  │
                                        └──────────────────────┘
```

### 2.1 Core Services Matrix

| Service Identifier | Unit Name | Runtime / Engine | Internal Port | Environment Root | Execution Path |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Central Backend** | `unitecare-backend.service` | Python 3.14 / uv / Uvicorn | `127.0.0.1:8000` | `/home/dev4/.config/unitecare/staging.env` | `uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000` |
| **NGO Web Portal** | `unitecare-ngo-portal.service` | Node.js 22 / pnpm / Next.js | `127.0.0.1:3000` | `apps/ngo-portal` | `pnpm start -p 3000` |
| **Platform Admin** | `unitecare-platform-admin.service` | Node.js 22 / pnpm / Next.js | `127.0.0.1:3001` | `apps/platform-admin` | `pnpm start -p 3001` |
| **Outbox Scheduler** | `unitecare-scheduler.service` | Python 3.14 / uv CLI | One-shot CLI | CLI sweep trigger | `uv run python -m app.lifecycle.scheduler` |
| **Scheduler Timer** | `unitecare-scheduler.timer` | systemd timer daemon | N/A | Periodic trigger | `OnCalendar=*-*-* 02:00:00 UTC` |
| **Primary Database** | `postgresql` | PostgreSQL 18.6 | `127.0.0.1:5433` | Native cluster `/var/lib/postgresql/18/main` | System-managed service |

---

## 3. Storage Hierarchy & Filesystem Permissions

To eliminate privilege escalation risks, private file leakage, and data corruption:

```
/home/dev4/
├── .config/
│   ├── systemd/user/
│   │   ├── unitecare-backend.service           [0644 dev4:dev4]
│   │   ├── unitecare-ngo-portal.service        [0644 dev4:dev4]
│   │   ├── unitecare-platform-admin.service    [0644 dev4:dev4]
│   │   ├── unitecare-scheduler.service         [0644 dev4:dev4]
│   │   └── unitecare-scheduler.timer           [0644 dev4:dev4]
│   └── unitecare/
│       └── staging.env                         [0600 dev4:dev4]  <-- SECRETS STORE
├── .cache/
│   └── unitecare/
│       ├── staging_storage/                    [0700 dev4:dev4]  <-- UPLOADED COMPLIANCE DOCS
│       │   └── documents/                      [0700 dev4:dev4]
│       └── staging_admin_totp.json             [0600 dev4:dev4]  <-- PLATFORM ADMIN MFA KEY
└── UniteCare-wp6-a/                            [0755 dev4:dev4]  <-- APPLICATION SOURCE & BUILDS
```

- **Sensitive Config:** `staging.env` is restricted to `0600` (`-rw-------`). No group or world readability.
- **Compliance Storage:** All uploaded applicant PDFs (registration, FCRA, 80G, PAN) are written to directory `staging_storage` with strict `0700` (`drwx------`) permissions. Files are served exclusively through backend authenticated proxy streaming endpoints (`/api/v1/onboarding/documents/{id}/file`) verifying caller authorization before dispatch.
- **Admin MFA State:** The seed TOTP provisioning parameters are locked to `0600` (`-rw-------`).

---

## 4. Production Reverse Proxy Specification (Nginx Reference Template)

When public domain DNS and certificates are delegated, the following Nginx reverse proxy configuration template provides secure edge termination, HTTP/2, TLS 1.3, strict security headers, and WebSocket/rewrite routing.

```nginx
# /etc/nginx/sites-available/unitecare.conf

# Rate limiting zones
limit_req_zone $binary_remote_addr zone=api_ratelimit:10m rate=20r/s;
limit_req_zone $binary_remote_addr zone=auth_ratelimit:10m rate=5r/s;

# Common SSL Configuration
ssl_protocols TLSv1.2 TLSv1.3;
ssl_ciphers HIGH:!aNULL:!MD5;
ssl_prefer_server_ciphers on;
ssl_session_cache shared:SSL:10m;
ssl_session_timeout 1d;
ssl_session_tickets off;

# 1. NGO Portal (Public / NGO Operations)
server {
    listen 80;
    listen [::]:80;
    server_name portal.unitecare.in;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name portal.unitecare.in;

    ssl_certificate /etc/letsencrypt/live/portal.unitecare.in/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/portal.unitecare.in/privkey.pem;

    add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    client_max_body_size 25M;

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /api/ {
        limit_req zone=api_ratelimit burst=40 nodelay;
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# 2. Platform Admin Portal (Internal Governance & Approvals)
server {
    listen 80;
    listen [::]:80;
    server_name admin.unitecare.in;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name admin.unitecare.in;

    ssl_certificate /etc/letsencrypt/live/admin.unitecare.in/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/admin.unitecare.in/privkey.pem;

    add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    client_max_body_size 25M;

    location / {
        proxy_pass http://127.0.0.1:3001;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /api/ {
        limit_req zone=api_ratelimit burst=40 nodelay;
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## 5. Staging vs Production Environments Configuration Matrix

| Dimension | Staging Environment | Production Target Environment | Promotion Blocker / Condition |
| :--- | :--- | :--- | :--- |
| **Target Host** | Local Ubuntu Host (127.0.0.1) | Public Ubuntu Production Server | Production server provisioning |
| **Domain & DNS** | `localhost:3000` / `localhost:3001` | `portal.unitecare.in`, `admin.unitecare.in` | **BLOCKED:** `unitecare.in` resolves to third-party IP `93.127.173.44`. Domain control not transferred. |
| **TLS / SSL** | Self-contained localhost / cleartext | Let's Encrypt / Certbot TLS 1.3 | **BLOCKED:** Requires public DNS A-records pointing to server. |
| **PostgreSQL Database** | Port `5433`, DB `unitecare_test_db` | Dedicated PG 18 instance with SSL (`sslmode=require`) | Production DB instance setup |
| **Cookie Security** | `uc_session` (`HttpOnly: true`, `SameSite: lax`, `Secure: false`) | `uc_session` (`HttpOnly: true`, `SameSite: strict`, `Secure: true`) | Blocked by HTTPS requirement |
| **MFA Seed Storage** | File-backed JSON (`.cache/unitecare/...`) | Encrypted Vault / Cloud KMS parameter store | Key management integration |
| **Email Gateway (SMTP)** | Mock / Staging Raw Token pass-through | Production SendGrid / Amazon SES SMTP | API credentials unprovisioned |
| **SMS Gateway (OTP)** | Deterministic test verification | Production Twilio SMS gateway | Twilio Account SID & Auth Token unprovisioned |
| **Outbox Daemon** | Daily systemd timer (`02:00 UTC`) | Continuous queue worker + cron timer | Production worker activation |

---

## 6. Verification and Health Diagnostic Probes

All deployed instances provide automated liveness and readiness probes:
- **Liveness Probe:** `GET /api/v1/health/live`  
  - Return: `{"status":"alive"}` (HTTP 200)
  - Indicates process responsiveness.
- **Readiness Probe:** `GET /api/v1/health/ready`  
  - Return: `{"status":"ready","database":"connected","environment":"staging","version":"0.1.0"}` (HTTP 200)
  - Performs active database query (`SELECT 1`) to ensure pool availability.
