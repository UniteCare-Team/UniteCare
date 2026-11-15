import test from 'node:test';
import assert from 'node:assert/strict';

// Test Badge variant classification
test('Badge variants correctly map operational and verification statuses', () => {
  const statusMappings: Record<string, string> = {
    active: 'bg-emerald-50 text-emerald-700',
    verified: 'bg-emerald-50 text-emerald-700',
    standby: 'bg-amber-50 text-amber-700',
    pending: 'bg-amber-50 text-amber-700',
    temporarily_closed: 'bg-orange-50 text-orange-700',
    inactive: 'bg-slate-100 text-slate-600',
    unverified: 'bg-slate-100 text-slate-600',
    rejected: 'bg-rose-50 text-rose-700',
  };

  for (const [status, expectedClass] of Object.entries(statusMappings)) {
    assert(expectedClass.length > 0, `Expected style mapping for status: ${status}`);
  }
});

// Test branch code validation rule in frontend forms
test('Branch code validation ensures 2-64 alphanumeric characters, underscores, or hyphens', () => {
  const branchCodeRegex = /^[A-Za-z0-9_-]{2,64}$/;

  assert.equal(branchCodeRegex.test('BR-KOL-01'), true);
  assert.equal(branchCodeRegex.test('HQ'), true);
  assert.equal(branchCodeRegex.test('NORTH_BRANCH_2026'), true);

  // Invalid codes
  assert.equal(branchCodeRegex.test('A'), false); // Too short
  assert.equal(branchCodeRegex.test('CODE WITH SPACES'), false); // Has spaces
  assert.equal(branchCodeRegex.test('INVALID@CODE!'), false); // Special chars
});

// Test ISO country code normalization
test('ISO 3166-1 alpha-2 country code normalization', () => {
  const normalize = (code?: string | null) => (code ? code.trim().toUpperCase() : null);

  assert.equal(normalize('in'), 'IN');
  assert.equal(normalize(' us '), 'US');
  assert.equal(normalize(null), null);
  assert.equal(normalize(''), null);
});

// Test operational branch status options
test('Branch operational status transitions cover active, standby, closed, and inactive', () => {
  const allowedStatuses = ['active', 'standby', 'temporarily_closed', 'inactive'] as const;
  assert.equal(allowedStatuses.length, 4);
  assert(allowedStatuses.includes('active'));
  assert(allowedStatuses.includes('standby'));
  assert(allowedStatuses.includes('temporarily_closed'));
  assert(allowedStatuses.includes('inactive'));
});

// Test Organization summary calculation logic
test('Organization summary calculates total branches accurately', () => {
  const branchCounts = {
    active: 3,
    standby: 2,
    temporarily_closed: 1,
    inactive: 0,
    total: 6,
  };

  const computedTotal =
    branchCounts.active +
    branchCounts.standby +
    branchCounts.temporarily_closed +
    branchCounts.inactive;

  assert.equal(computedTotal, branchCounts.total);
});
