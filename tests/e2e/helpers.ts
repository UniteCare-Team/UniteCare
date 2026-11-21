import crypto from 'crypto';
import fs from 'fs';
import path from 'path';
import os from 'os';
import { execFileSync } from 'child_process';

export const NGO_PORTAL_URL = process.env.NGO_PORTAL_URL || 'http://localhost:3000';
export const PLATFORM_ADMIN_URL = process.env.PLATFORM_ADMIN_URL || 'http://localhost:3001';
export const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000';

export const ADMIN_EMAIL = process.env.ADMIN_EMAIL || 'platform.admin@unitecare.gov.in';
export const ADMIN_PASSWORD = process.env.ADMIN_PASSWORD || '';
export const TOTP_SECRET_FILE =
  process.env.ADMIN_TOTP_FILE ||
  path.join(
    process.env.RUNNER_TEMP || path.join(os.homedir(), '.cache', 'unitecare'),
    'staging_admin_totp.json'
  );

export function getAdminTotpSecret(): string {
  if (process.env.ADMIN_TOTP_SECRET) {
    return process.env.ADMIN_TOTP_SECRET.trim();
  }
  if (fs.existsSync(TOTP_SECRET_FILE)) {
    const data = JSON.parse(fs.readFileSync(TOTP_SECRET_FILE, 'utf-8'));
    if (data.totp_secret) return data.totp_secret;
  }
  throw new Error(
    `Admin TOTP secret not configured. Set ADMIN_TOTP_SECRET or ensure valid JSON at ${TOTP_SECRET_FILE}`
  );
}

export function generateTotp(secretBase32: string, timeStepSeconds = 30): string {
  const base32chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const clean = secretBase32.replace(/=+$/, '').toUpperCase();
  let bits = '';
  for (let i = 0; i < clean.length; i++) {
    const val = base32chars.indexOf(clean.charAt(i));
    if (val === -1) throw new Error('Invalid Base32 character: ' + clean.charAt(i));
    bits += val.toString(2).padStart(5, '0');
  }
  const bytes = [];
  for (let i = 0; i + 8 <= bits.length; i += 8) {
    bytes.push(parseInt(bits.substr(i, 8), 2));
  }
  const key = Buffer.from(bytes);

  const epoch = Math.floor(Date.now() / 1000);
  const time = Math.floor(epoch / timeStepSeconds);
  const timeBuffer = Buffer.alloc(8);
  timeBuffer.writeBigInt64BE(BigInt(time));

  const hmac = crypto.createHmac('sha1', key);
  hmac.update(timeBuffer);
  const digest = hmac.digest();

  const offset = digest[digest.length - 1] & 0xf;
  const code =
    ((digest[offset] & 0x7f) << 24) |
    ((digest[offset + 1] & 0xff) << 16) |
    ((digest[offset + 2] & 0xff) << 8) |
    (digest[offset + 3] & 0xff);

  return (code % 1000000).toString().padStart(6, '0');
}

function assertDisposableTestDatabase(dbTarget: string): void {
  const lower = dbTarget.toLowerCase();
  if (
    lower.includes('prod') ||
    lower.includes('production') ||
    lower.includes('staging') ||
    (!lower.includes('test') && !lower.endsWith('_test_db'))
  ) {
    throw new Error(
      `CRITICAL DATABASE SAFETY GUARD: E2E tests refused to execute queries against target '${dbTarget}'. ` +
      `Target database must be explicitly disposable and contain 'test'.`
    );
  }
}

export function queryDb(sql: string): string {
  const dbUrl =
    process.env.TEST_DATABASE_URL ||
    process.env.DATABASE_URL ||
    'postgresql://unitecare_test_user:testunitecare%40123@127.0.0.1:5433/unitecare_test_db';

  assertDisposableTestDatabase(dbUrl);

  const env = { ...process.env };
  const parsed = new URL(dbUrl);
  if (parsed.password) {
    env.PGPASSWORD = decodeURIComponent(parsed.password);
  }

  const args = [
    '-h',
    parsed.hostname || '127.0.0.1',
    '-p',
    parsed.port || '5432',
    '-U',
    decodeURIComponent(parsed.username || 'postgres'),
    '-d',
    parsed.pathname.replace(/^\//, ''),
    '-t',
    '-A',
    '-c',
    sql,
  ];

  try {
    return execFileSync('psql', args, { env, encoding: 'utf8', timeout: 15000 }).trim();
  } catch (err: any) {
    throw new Error(`queryDb failed: ${err.message}`);
  }
}

export function clearTestRateLimits(): void {
  queryDb('TRUNCATE auth_rate_limit_buckets;');
}

export function resetTestAdminMfaState(adminEmail = ADMIN_EMAIL): void {
  const escapedEmail = adminEmail.replace(/'/g, "''");
  queryDb(`
    UPDATE user_mfa_credentials
    SET last_verified_step = NULL
    WHERE user_id = (
      SELECT user_id
      FROM user_identifiers
      WHERE normalized_value = '${escapedEmail}'
        AND identifier_type = 'email'
      LIMIT 1
    );
  `);
}

export function createSyntheticPdfBuffer(): Buffer {
  const content = `%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >> endobj
4 0 obj << /Length 56 >> stream
BT /F1 12 Tf 72 712 Td (UniteCare Synthetic Compliance Document) ET
endstream
endobj
xref
0 5
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000214 00000 n 
trailer << /Size 5 /Root 1 0 R >>
startxref
320
%%EOF`;
  return Buffer.from(content, 'utf-8');
}

export function createSyntheticDocFile(filename = 'compliance_test.pdf'): string {
  const userSuffix = typeof process.getuid === 'function' ? `_${process.getuid()}` : `_${process.pid}`;
  const tmpDir = path.resolve(
    process.env.RUNNER_TEMP || os.tmpdir(),
    `unitecare_test_docs${userSuffix}`
  );
  fs.mkdirSync(tmpDir, { recursive: true });
  const filePath = path.join(tmpDir, filename);
  fs.writeFileSync(filePath, createSyntheticPdfBuffer());
  return filePath;
}

export function extractCookieMap(headersArray: { name: string; value: string }[]): {
  cookieHeader: string;
  csrfToken: string | null;
} {
  const cookies = headersArray.filter((h) => h.name.toLowerCase() === 'set-cookie');
  const cookiePairs: string[] = [];
  let csrfToken: string | null = null;
  for (const c of cookies) {
    const part = c.value.split(';')[0];
    cookiePairs.push(part);
    if (part.startsWith('uc_csrf_token=')) {
      csrfToken = part.substring('uc_csrf_token='.length);
    }
  }
  return { cookieHeader: cookiePairs.join('; '), csrfToken };
}

export function extractCookieHeader(headersArray: { name: string; value: string }[]): string {
  return extractCookieMap(headersArray).cookieHeader;
}

export interface ApprovedNgoFixture {
  applicantEmail: string;
  applicantPassword: string;
  applicantUserId: string;
  orgId: string;
  orgName: string;
  applicationId: string;
  hqBranchId: string;
}

export async function provisionApprovedNgo(
  request: import('@playwright/test').APIRequestContext,
  prefix = 'org'
): Promise<ApprovedNgoFixture> {
  const timestamp = Date.now();
  const applicantName = `Director ${prefix.toUpperCase()}`;
  const applicantEmail = `${prefix}_${timestamp}@unitecare.test`;
  const applicantPassword = 'ValidApplicantPass2026!';
  const orgLegalName = `Bengal Relief Initiative ${prefix.toUpperCase()} ${timestamp}`;
  const regNumber = `WB-SOC-${timestamp.toString().slice(-6)}`;

  // 1. Register applicant (account created immediately; optionally verify email if test token exposed)
  const regRes = await request.post(`${BACKEND_URL}/api/v1/onboarding/register`, {
    data: { full_name: applicantName, email: applicantEmail, password: applicantPassword },
    headers: { 'Content-Type': 'application/json' },
  });
  if (!regRes.ok()) throw new Error(`Register failed: ${await regRes.text()}`);
  const regJson = await regRes.json();

  if (regJson.debug_raw_token) {
    const verifyRes = await request.post(`${BACKEND_URL}/api/v1/onboarding/verify-email`, {
      data: { token: regJson.debug_raw_token },
      headers: { 'Content-Type': 'application/json' },
    });
    if (!verifyRes.ok()) throw new Error(`Verify email failed: ${await verifyRes.text()}`);
  }

  // 2. Login applicant
  const loginRes = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
    data: { email: applicantEmail, password: applicantPassword },
    headers: { 'Content-Type': 'application/json' },
  });
  if (!loginRes.ok()) throw new Error(`Login failed: ${await loginRes.text()}`);
  const loginJson = await loginRes.json();
  const applicantUserId = loginJson.session.user_id;
  const cookieData = extractCookieMap(loginRes.headersArray());
  const authHeaders: Record<string, string> = {
    'Content-Type': 'application/json',
    Cookie: cookieData.cookieHeader,
    Origin: 'http://localhost:3000',
  };
  if (cookieData.csrfToken) authHeaders['X-CSRF-Token'] = cookieData.csrfToken;

  // 3. Create draft application
  const draftRes = await request.post(`${BACKEND_URL}/api/v1/onboarding/applications`, {
    data: {
      legal_name: orgLegalName,
      display_name: orgLegalName,
      ngo_category: 'society',
      registration_number: regNumber,
      official_email: `office.${timestamp}@bri.org`,
      official_phone: '+91 98300 12345',
      address_line1: '100 Chittaranjan Avenue',
      city: 'Kolkata',
      district: 'Kolkata',
      state: 'West Bengal',
      postal_code: '700073',
      country: 'India',
      assistance_categories: ['disaster_relief', 'community_empowerment'],
      areas_of_operation: ['Kolkata', 'North 24 Parganas'],
      primary_representative_name: applicantName,
      primary_representative_designation: 'General Secretary',
      primary_representative_email: applicantEmail,
      primary_representative_phone: '+91 98300 12345',
    },
    headers: authHeaders,
  });
  if (!draftRes.ok()) throw new Error(`Draft create failed: ${await draftRes.text()}`);
  const draftJson = await draftRes.json();
  const applicationId = draftJson.id;

  // 4. Upload 4 compliance docs
  const docTypes = ['registration_certificate', 'pan_card', 'bylaws_trust_deed', 'address_proof'];
  for (const dt of docTypes) {
    const docPath = createSyntheticDocFile(`${dt}_${timestamp}.pdf`);
    const fs = await import('fs');
    const b64 = fs.readFileSync(docPath).toString('base64');
    const upRes = await request.post(
      `${BACKEND_URL}/api/v1/onboarding/applications/${applicationId}/documents`,
      {
        data: {
          document_type: dt,
          file_name: `${dt}.pdf`,
          file_content_base64: b64,
          mime_type: 'application/pdf',
        },
        headers: authHeaders,
      }
    );
    if (!upRes.ok()) throw new Error(`Doc upload failed: ${await upRes.text()}`);
  }

  // 5. Submit application
  const submitRes = await request.post(
    `${BACKEND_URL}/api/v1/onboarding/applications/${applicationId}/submit`,
    {
      data: { submission_notes: 'Automated test suite submission.' },
      headers: authHeaders,
    }
  );
  if (!submitRes.ok()) throw new Error(`Submit failed: ${await submitRes.text()}`);

  // 6. Admin login with MFA (scoped reset)
  resetTestAdminMfaState(ADMIN_EMAIL);
  const adminLoginRes = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
    data: { email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    headers: { 'Content-Type': 'application/json' },
  });
  if (!adminLoginRes.ok()) throw new Error(`Admin login failed: ${await adminLoginRes.text()}`);
  const adminLoginJson = await adminLoginRes.json();
  const challengeToken = adminLoginJson.challenge_token;
  const totpCode = generateTotp(getAdminTotpSecret());

  const mfaRes = await request.post(`${BACKEND_URL}/api/v1/auth/mfa/login/verify`, {
    data: { challenge_token: challengeToken, totp_code: totpCode },
    headers: { 'Content-Type': 'application/json' },
  });
  if (!mfaRes.ok()) throw new Error(`MFA verify failed: ${await mfaRes.text()}`);
  const adminCookies = extractCookieMap(mfaRes.headersArray());
  const adminHeaders: Record<string, string> = {
    'Content-Type': 'application/json',
    Cookie: adminCookies.cookieHeader,
    Origin: 'http://localhost:3001',
  };
  if (adminCookies.csrfToken) adminHeaders['X-CSRF-Token'] = adminCookies.csrfToken;

  // 7. Admin approves application
  const approveRes = await request.post(
    `${BACKEND_URL}/api/v1/onboarding/admin/applications/${applicationId}/approve`,
    {
      data: {
        decision_reason: 'Automated test provisioned and approved.',
        review_checklist: {
          step1_identity: true,
          step2_statutory: true,
          step3_address: true,
          step4_representative: true,
          step5_governance: true,
          step6_documents: true,
          statutory_declaration: true,
        },
      },
      headers: adminHeaders,
    }
  );
  if (!approveRes.ok()) {
    throw new Error(`Failed to approve test application: ${await approveRes.text()}`);
  }

  const orgId = queryDb(
    `SELECT organization_id FROM organization_applications WHERE id = '${applicationId}';`
  );
  const hqBranchId = queryDb(
    `SELECT id FROM organization_branches WHERE organization_id = '${orgId}' AND is_headquarters = true;`
  );

  return {
    applicantEmail,
    applicantPassword,
    applicantUserId,
    orgId,
    orgName: orgLegalName,
    applicationId,
    hqBranchId,
  };
}
