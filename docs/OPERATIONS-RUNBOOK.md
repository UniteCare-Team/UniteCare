# UNITECARE — OPERATIONS & RUNTIME MAINTENANCE RUNBOOK
## Native Ubuntu Systemd Operations, Database Maintenance & Incident Response

**Author:** Krishnendu Chatterjee (DevOps & Repository Recovery Lead — `dev4`)  
**Document Version:** 1.0.0  
**Target Audience:** Site Reliability Engineers (SRE), DevOps Engineers, Platform Administrators  
**Hosting Architecture:** Option B — Native Ubuntu Processes (No Docker)  

---

## 1. Systemd Service Lifecycle Operations

All UniteCare services run as native user-level systemd units under the `dev4` account.

### 1.1 Service Management Commands

```bash
# Check status of all UniteCare services
systemctl --user status unitecare-backend unitecare-ngo-portal unitecare-platform-admin unitecare-scheduler.timer

# Start all services
systemctl --user start unitecare-backend unitecare-ngo-portal unitecare-platform-admin unitecare-scheduler.timer

# Stop all services
systemctl --user stop unitecare-ngo-portal unitecare-platform-admin unitecare-backend unitecare-scheduler.timer

# Restart individual services
systemctl --user restart unitecare-backend
systemctl --user restart unitecare-ngo-portal
systemctl --user restart unitecare-platform-admin

# Enable services to launch on boot (requires lingering user session: loginctl enable-linger dev4)
systemctl --user enable unitecare-backend unitecare-ngo-portal unitecare-platform-admin unitecare-scheduler.timer
```

### 1.2 Real-Time Log Inspection

All process output (stdout/stderr) is captured in `systemd-journald`:

```bash
# Stream live logs from the backend
journalctl --user -u unitecare-backend.service -f

# Stream live logs from the NGO portal
journalctl --user -u unitecare-ngo-portal.service -f

# Stream live logs from the Platform Admin portal
journalctl --user -u unitecare-platform-admin.service -f

# View the last 200 lines across all UniteCare services
journalctl --user -u unitecare-backend -u unitecare-ngo-portal -u unitecare-platform-admin -n 200 --no-pager
```

---

## 2. Health Monitoring & Diagnostic Probes

Automated monitoring systems (Prometheus, Nagios, Datadog, Uptime Kuma) should poll the following health endpoints:

### 2.1 Backend Liveness Probe
- **Endpoint:** `GET http://127.0.0.1:8000/api/v1/health/live`
- **Expected Status:** HTTP 200 OK
- **Expected Payload:** `{"status":"alive"}`
- **Action on Failure:** Restart `unitecare-backend.service`.

### 2.2 Backend Readiness Probe
- **Endpoint:** `GET http://127.0.0.1:8000/api/v1/health/ready`
- **Expected Status:** HTTP 200 OK
- **Expected Payload:** `{"status":"ready","database":"connected","environment":"staging","version":"0.1.0"}`
- **Action on Failure:** Verify PostgreSQL 18 service status and database connection credentials in `staging.env`.

### 2.3 Portal UI Probes
- **NGO Portal:** `GET http://127.0.0.1:3000/login` -> HTTP 200 OK
- **Platform Admin:** `GET http://127.0.0.1:3001/login` -> HTTP 200 OK

---

## 3. PostgreSQL Database Operations & Maintenance

### 3.1 Database Connection
```bash
# Interactive psql session
PGPASSWORD="testunitecare@123" psql -h 127.0.0.1 -p 5433 -U unitecare_test_user -d unitecare_test_db
```

### 3.2 Database Backup Procedures
Always take a snapshot before running schema migrations or application upgrades:

```bash
# Generate timestamped backup
BACKUP_FILE="/home/dev4/backups/unitecare_db_$(date +%Y%m%d_%H%M%S).sql.gz"
mkdir -p /home/dev4/backups
PGPASSWORD="testunitecare@123" pg_dump -h 127.0.0.1 -p 5433 -U unitecare_test_user -d unitecare_test_db | gzip > "$BACKUP_FILE"
chmod 0600 "$BACKUP_FILE"
echo "Backup generated: $BACKUP_FILE"
```

### 3.3 Database Restoration Procedure
In the event of database corruption or unrecoverable state:

```bash
# Stop applications before restoring
systemctl --user stop unitecare-backend unitecare-ngo-portal unitecare-platform-admin

# Restore from snapshot
gunzip -c /home/dev4/backups/unitecare_db_<timestamp>.sql.gz | PGPASSWORD="testunitecare@123" psql -h 127.0.0.1 -p 5433 -U unitecare_test_user -d unitecare_test_db

# Restart services
systemctl --user start unitecare-backend unitecare-ngo-portal unitecare-platform-admin
```

### 3.4 Migration Management (Alembic)
```bash
cd /home/dev4/UniteCare-wp6-a/backend

# Verify current database version
uv run alembic current

# Verify that exactly one head exists
uv run alembic heads

# Apply pending migrations
DATABASE_URL="postgresql://unitecare_test_user:testunitecare%40123@127.0.0.1:5433/unitecare_test_db" uv run alembic upgrade head

# Rollback one migration step (if needed)
DATABASE_URL="postgresql://unitecare_test_user:testunitecare%40123@127.0.0.1:5433/unitecare_test_db" uv run alembic downgrade -1
```

---

## 4. Background Lifecycle Scheduler & Outbox Processing

The lifecycle scheduler processes organization inactivity periods, standby durations, reminder milestones, and outbox dispatch.

### 4.1 Automatic Daily Sweeps
- Orchestrated by `unitecare-scheduler.timer`.
- Schedule: Everyday at `02:00:00 UTC`.
- To inspect timer status:
  ```bash
  systemctl --user list-timers --all | grep unitecare-scheduler
  ```

### 4.2 Manual Scheduler Sweep Execution
To trigger a manual lifecycle sweep immediately:

**Option A (CLI Execution):**
```bash
cd /home/dev4/UniteCare-wp6-a/backend
set -a && source /home/dev4/.config/unitecare/staging.env && set +a
uv run python -m app.lifecycle.scheduler
```

**Option B (Admin Portal UI):**
1. Log into Platform Admin Portal: `http://localhost:3001/login`
2. Navigate to `/admin/lifecycle/scheduler`
3. Click "Trigger Manual Sweep Now"

---

## 5. Security & Credential Management

### 5.1 Storage & Secret Permissions
Maintain strict filesystem access rules:
```bash
# Staging Environment File
chmod 0600 /home/dev4/.config/unitecare/staging.env

# Compliance Document Storage
chmod 0700 /home/dev4/.cache/unitecare/staging_storage
chmod 0700 /home/dev4/.cache/unitecare/staging_storage/documents

# Platform Admin TOTP Credentials
chmod 0600 /home/dev4/.cache/unitecare/staging_admin_totp.json
```

### 5.2 Rate Limit Reset (Emergency Unblock)
If legitimate developers or automated test runs are temporarily blocked by IP rate limiting:
```bash
PGPASSWORD="testunitecare@123" psql -h 127.0.0.1 -p 5433 -U unitecare_test_user -d unitecare_test_db -c "TRUNCATE auth_rate_limit_buckets;"
```

---

## 6. Emergency Troubleshooting & Incident Response

| Incident Symptom | Probable Cause | Diagnostic Command | Remediation Action |
| :--- | :--- | :--- | :--- |
| **Backend 500 on Auth / Login** | Database pool exhaustion or rate limit lockout | `journalctl --user -u unitecare-backend -n 50` | Truncate `auth_rate_limit_buckets` or restart backend. |
| **MFA Verification Fails Immediately** | Anti-replay guard triggered within 30-second epoch | `SELECT last_verified_step FROM user_mfa_credentials;` | Wait 30 seconds for next epoch or set `last_verified_step = NULL;`. |
| **Next.js Portal 502 / Cannot Connect** | Port conflict or Node.js server crashed | `ss -tulpn \| grep -E '3000\|3001'` | Restart service: `systemctl --user restart unitecare-ngo-portal`. |
| **Document Upload Fails (500 Error)** | Filesystem permission mismatch on storage root | `ls -ld /home/dev4/.cache/unitecare/staging_storage` | Ensure owner is `dev4:dev4` and permissions are `0700`. |
| **CSRF Error 403 on Mutations** | Missing `X-CSRF-Token` header or expired cookie | Inspect request headers in browser network tab | Refresh page to re-issue `uc_csrf_token` cookie and header. |
