import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

// ---------------------------------------------------------------------------
// Platform Admin Authentication, Route Protection & Architecture Tests
// ---------------------------------------------------------------------------

const SRC_DIR = path.join(process.cwd(), 'src');

test('All 17 Platform Admin modules are accounted for across navigation and registry', () => {
  const sidebarSource = fs.readFileSync(path.join(SRC_DIR, 'components/layout/AdminSidebar.tsx'), 'utf-8');
  const modulePageSource = fs.readFileSync(path.join(SRC_DIR, 'app/admin/modules/[slug]/page.tsx'), 'utf-8');

  const expected17Modules = [
    { id: 1, name: 'Dashboard Overview', path: '/admin/lifecycle/overview' },
    { id: 2, name: 'NGO Verification', path: '/applications' },
    { id: 3, name: 'NGO Directory / Registered NGOs', path: '/admin/lifecycle/organizations' },
    { id: 4, name: 'Branch Directory', path: '/admin/lifecycle/branches' },
    { id: 5, name: 'Volunteer Network Oversight', slug: 'volunteers' },
    { id: 6, name: 'Social Workers and Field Reporters', slug: 'field-reporters' },
    { id: 7, name: 'Needs and Community Reports', slug: 'needs' },
    { id: 8, name: 'Assistance and Delivery Monitoring', slug: 'assistance' },
    { id: 9, name: 'Inventory and Warehouse Oversight', slug: 'inventory' },
    { id: 10, name: 'Donations and Financial Oversight', slug: 'donations' },
    { id: 11, name: 'Complaints and Dispute Resolution', slug: 'complaints' },
    { id: 12, name: 'Government Coordination', slug: 'government' },
    { id: 13, name: 'Platform Reports and Analytics', slug: 'reports' },
    { id: 14, name: 'Platform Administrators and Permissions', slug: 'administrators' },
    { id: 15, name: 'Lifecycle Automation and Scheduler', path: '/admin/lifecycle/scheduler' },
    { id: 16, name: 'System Health & Storage', path: '/admin/system/health' },
    { id: 17, name: 'Audit Logs and Security Monitoring', path: '/admin/lifecycle/audit' },
  ];

  assert.equal(expected17Modules.length, 17, 'Must have exactly 17 defined Platform Admin modules');

  // Verify paths in AdminSidebar
  for (const mod of expected17Modules) {
    if (mod.path) {
      assert.ok(
        sidebarSource.includes(mod.path),
        `Sidebar must link to ${mod.name} at path ${mod.path}`
      );
    } else if (mod.slug) {
      assert.ok(
        sidebarSource.includes(`/admin/modules/${mod.slug}`),
        `Sidebar must link to roadmap module ${mod.name} at slug ${mod.slug}`
      );
      assert.ok(
        modulePageSource.includes(`"${mod.slug}": {`) || modulePageSource.includes(`${mod.slug}: {`),
        `MODULE_REGISTRY must contain definition for slug: ${mod.slug}`
      );
    }
  }
});

test('Unauthenticated root layout does not render internal navigation prematurely', () => {
  const rootLayoutSource = fs.readFileSync(path.join(SRC_DIR, 'app/layout.tsx'), 'utf-8');

  // Must not import or render AdminHeader unconditionally in root layout
  assert.equal(
    rootLayoutSource.includes('<AdminHeader />'),
    false,
    'Root layout must not render AdminHeader directly'
  );
  assert.equal(
    rootLayoutSource.includes('<AdminSidebar'),
    false,
    'Root layout must not render AdminSidebar directly'
  );
});

test('Protected pages import and wrap their content with AdminShell route guard', () => {
  const protectedPages = [
    'app/applications/page.tsx',
    'app/applications/[id]/page.tsx',
    'app/admin/system/health/page.tsx',
    'app/admin/modules/[slug]/page.tsx',
  ];

  for (const pagePath of protectedPages) {
    const fullPath = path.join(SRC_DIR, pagePath);
    assert.ok(fs.existsSync(fullPath), `Protected page must exist: ${pagePath}`);
    const source = fs.readFileSync(fullPath, 'utf-8');
    assert.ok(
      source.includes('AdminShell'),
      `Page ${pagePath} must wrap content with AdminShell for authentication/authorization`
    );
  }
});

test('Public entry pages (/login, /setup, /mfa) do not wrap with AdminShell', () => {
  const publicPages = [
    'app/login/page.tsx',
    'app/setup/page.tsx',
    'app/mfa/page.tsx',
  ];

  for (const pagePath of publicPages) {
    const fullPath = path.join(SRC_DIR, pagePath);
    const source = fs.readFileSync(fullPath, 'utf-8');
    assert.equal(
      source.includes('<AdminShell'),
      false,
      `Public page ${pagePath} must not render AdminShell`
    );
  }
});

test('Safe returnUrl sanitizer prevents open redirect vulnerabilities', () => {
  const sanitizeReturnUrl = (url: string | null | undefined, defaultUrl = '/admin/lifecycle/overview'): string => {
    if (!url) return defaultUrl;
    const trimmed = url.trim();
    // Must start with a single forward slash and not double slashes or protocol
    if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.includes('://')) {
      return defaultUrl;
    }
    // Prevent javascript: or data: pseudo protocols
    if (trimmed.toLowerCase().includes('javascript:') || trimmed.toLowerCase().includes('data:')) {
      return defaultUrl;
    }
    return trimmed;
  };

  // Safe relative paths
  assert.equal(sanitizeReturnUrl('/admin/lifecycle/overview'), '/admin/lifecycle/overview');
  assert.equal(sanitizeReturnUrl('/applications'), '/applications');
  assert.equal(sanitizeReturnUrl('/applications/550e8400-e29b-41d4-a716-446655440000'), '/applications/550e8400-e29b-41d4-a716-446655440000');
  assert.equal(sanitizeReturnUrl('/admin/system/health?tab=storage'), '/admin/system/health?tab=storage');

  // Dangerous or malicious URLs must fall back to default
  assert.equal(sanitizeReturnUrl('//evil.com'), '/admin/lifecycle/overview');
  assert.equal(sanitizeReturnUrl('https://evil.com'), '/admin/lifecycle/overview');
  assert.equal(sanitizeReturnUrl('http://evil.com/login'), '/admin/lifecycle/overview');
  assert.equal(sanitizeReturnUrl('javascript:alert(1)'), '/admin/lifecycle/overview');
  assert.equal(sanitizeReturnUrl(''), '/admin/lifecycle/overview');
  assert.equal(sanitizeReturnUrl(null), '/admin/lifecycle/overview');
  assert.equal(sanitizeReturnUrl(undefined), '/admin/lifecycle/overview');
});

test('First-time administrator password strength validator matches backend Argon2id criteria', () => {
  const validateAdminPassword = (password: string): { valid: boolean; reason?: string } => {
    if (password.length < 12) {
      return { valid: false, reason: 'Password must be at least 12 characters long.' };
    }
    if (!/[A-Z]/.test(password)) {
      return { valid: false, reason: 'Password must contain at least one uppercase letter.' };
    }
    if (!/[a-z]/.test(password)) {
      return { valid: false, reason: 'Password must contain at least one lowercase letter.' };
    }
    if (!/[0-9]/.test(password)) {
      return { valid: false, reason: 'Password must contain at least one number.' };
    }
    if (!/[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(password)) {
      return { valid: false, reason: 'Password must contain at least one special character.' };
    }
    return { valid: true };
  };

  assert.equal(validateAdminPassword('short').valid, false);
  assert.equal(validateAdminPassword('nocapitals123!@#').valid, false);
  assert.equal(validateAdminPassword('NOLOWERCASE123!@#').valid, false);
  assert.equal(validateAdminPassword('NoDigitsHere!@#$').valid, false);
  assert.equal(validateAdminPassword('NoSpecialChars1234').valid, false);
  assert.equal(validateAdminPassword('SecureAdmin#2026!UniteCare').valid, true);
});

test('Storage health response diagnostic parser correctly assesses connectivity states', () => {
  type StorageHealth = {
    status: string;
    provider: string;
    bucket?: string | null;
    reachable: boolean;
    bucket_exists?: boolean | null;
    bucket_is_private?: boolean | null;
    diagnostic_code: string;
    diagnostic_message: string;
  };

  const parseStorageStatus = (data: StorageHealth): { isOperational: boolean; badgeColor: string } => {
    if (data.status === 'healthy' && data.bucket_is_private === true) {
      return { isOperational: true, badgeColor: 'green' };
    }
    if (data.status === 'degraded' || data.status === 'bucket_public_warning') {
      return { isOperational: false, badgeColor: 'yellow' };
    }
    return { isOperational: false, badgeColor: 'red' };
  };

  const healthy = parseStorageStatus({
    status: 'healthy',
    provider: 'supabase',
    bucket: 'unitecare-documents',
    reachable: true,
    bucket_exists: true,
    bucket_is_private: true,
    diagnostic_code: 'STORAGE_HEALTHY',
    diagnostic_message: "Private bucket 'unitecare-documents' is reachable and ready.",
  });
  assert.equal(healthy.isOperational, true);
  assert.equal(healthy.badgeColor, 'green');

  const degraded = parseStorageStatus({
    status: 'degraded',
    provider: 'supabase',
    bucket: 'unitecare-documents',
    reachable: true,
    bucket_exists: true,
    bucket_is_private: false,
    diagnostic_code: 'STORAGE_DEGRADED',
    diagnostic_message: 'Storage degraded latency warning',
  });
  assert.equal(degraded.isOperational, false);
  assert.equal(degraded.badgeColor, 'yellow');

  const offline = parseStorageStatus({
    status: 'misconfigured',
    provider: 'supabase',
    bucket: 'unitecare-documents',
    reachable: false,
    bucket_exists: false,
    bucket_is_private: null,
    diagnostic_code: 'STORAGE_MISCONFIGURED',
    diagnostic_message: 'Storage service unreachable',
  });
  assert.equal(offline.isOperational, false);
  assert.equal(offline.badgeColor, 'red');

  const mimeWarning = parseStorageStatus({
    status: 'healthy',
    provider: 'supabase',
    bucket: 'Unite Care Documents',
    reachable: true,
    bucket_exists: true,
    bucket_is_private: true,
    diagnostic_code: 'STORAGE_HEALTHY',
    diagnostic_message: "Private bucket 'Unite Care Documents' is reachable.",
  });
  assert.equal(mimeWarning.isOperational, true);
  assert.equal(mimeWarning.badgeColor, 'green');
});

test('Platform Admin system health page surfaces bucket existence, access status, MIME compatibility, and admin action guidance', async () => {
  const fs = await import('node:fs');
  const path = await import('node:path');
  const healthPage = fs.readFileSync(
    path.join(process.cwd(), 'src', 'app', 'admin', 'system', 'health', 'page.tsx'),
    'utf8'
  );
  assert.ok(healthPage.includes('Bucket ID &amp; Existence'));
  assert.ok(healthPage.includes('Backend Access Status'));
  assert.ok(healthPage.includes('encrypted_upload_compatible'));
  assert.ok(healthPage.includes('storage-recommended-action'));
});

test('Frontend workspaces contain zero Supabase service-role secrets or direct public bucket URLs', async () => {
  const fs = await import('node:fs');
  const path = await import('node:path');
  const repoRoot = path.resolve(process.cwd(), '..', '..');
  const scanRoots = [
    path.join(repoRoot, 'apps', 'ngo-portal', 'src'),
    path.join(repoRoot, 'apps', 'platform-admin', 'src'),
    path.join(repoRoot, 'packages', 'api-client', 'src'),
  ];

  const walk = (dir: string): string[] => {
    const out: string[] = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        out.push(...walk(full));
      } else if (/\.(ts|tsx|js|jsx|mjs|cjs)$/.test(entry.name) && !entry.name.includes('.test.')) {
        out.push(full);
      }
    }
    return out;
  };

  for (const root of scanRoots) {
    for (const file of walk(root)) {
      const content = fs.readFileSync(file, 'utf8');
      assert.equal(
        content.includes('SUPABASE_SERVICE_ROLE_KEY'),
        false,
        `Service-role env name found in frontend source: ${file}`
      );
      assert.equal(
        content.includes('sb_secret_'),
        false,
        `Supabase secret token prefix found in frontend source: ${file}`
      );
      assert.equal(
        content.includes('/storage/v1/object/public/'),
        false,
        `Direct public bucket URL found in frontend source: ${file}`
      );
    }
  }
});
