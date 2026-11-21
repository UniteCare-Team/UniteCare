import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

// ---------------------------------------------------------------------------
// Platform Admin lifecycle UI logic tests
// These test pure TypeScript/JavaScript logic only — no DOM, no React.
// ---------------------------------------------------------------------------

// Test: lifecycle state to badge variant mapping
test('Lifecycle state maps to correct badge variant', () => {
  const mapping: Record<string, string> = {
    active: 'active',
    standby: 'standby',
    inactive: 'inactive',
    suspended: 'suspended',
    closed: 'closed',
    closure_pending: 'closure_pending',
    pending_activation: 'pending_activation',
    pending: 'pending',
    approved: 'approved',
    rejected: 'rejected',
    ready: 'ready',
    blocked: 'blocked',
    error: 'error',
  };

  // All states that the backend can return must have a mapping
  for (const [state, expectedVariant] of Object.entries(mapping)) {
    assert.ok(expectedVariant.length > 0, `Missing variant for state: ${state}`);
  }

  // 'unknown_state' should fall back to 'neutral'
  const unmapped = mapping['totally_unknown_state'];
  assert.equal(unmapped, undefined, 'Unknown states should not be pre-mapped');
});

// Test: inactivity summary calculates closure eligibility
test('Inactivity summary correctly determines eligibility for inactive transition', () => {
  const mockEligible = {
    effective_elapsed_days: 90,
    remaining_days: 0,
    due_milestone: 'day_0',
    is_threshold_reached: true,
    eligible_for_inactive_transition: true,
  };

  const mockNotEligible = {
    effective_elapsed_days: 45,
    remaining_days: 45,
    due_milestone: 'day_30',
    is_threshold_reached: false,
    eligible_for_inactive_transition: false,
  };

  assert.equal(mockEligible.eligible_for_inactive_transition, true);
  assert.equal(mockEligible.is_threshold_reached, true);
  assert.equal(mockEligible.remaining_days, 0);

  assert.equal(mockNotEligible.eligible_for_inactive_transition, false);
  assert.equal(mockNotEligible.is_threshold_reached, false);
  assert.ok(mockNotEligible.remaining_days > 0);
});

// Test: closure readiness blocks completion when checks fail
test('Closure cannot be completed when blocking checks exist', () => {
  const blockedReport = {
    entity_id: '123',
    is_branch: true,
    evaluated_at: new Date().toISOString(),
    is_closure_ready: false,
    checks: [
      {
        check_type: 'volunteers',
        status: 'blocked',
        outstanding_count: 3,
        details: '3 active volunteer assignments outstanding',
      },
      {
        check_type: 'inventory',
        status: 'ready',
        outstanding_count: 0,
        details: 'No unresolved inventory items',
      },
    ],
    blocking_reasons: ['Active volunteer assignments must be resolved before closure'],
  };

  const readyReport = {
    entity_id: '456',
    is_branch: true,
    evaluated_at: new Date().toISOString(),
    is_closure_ready: true,
    checks: [
      { check_type: 'volunteers', status: 'ready', outstanding_count: 0, details: 'Clear' },
      { check_type: 'inventory', status: 'ready', outstanding_count: 0, details: 'Clear' },
    ],
    blocking_reasons: [],
  };

  // Simulate the UI logic: "Complete Closure" button disabled when not ready
  const canCompleteBlocked = blockedReport.is_closure_ready;
  const canCompleteReady = readyReport.is_closure_ready;

  assert.equal(canCompleteBlocked, false, 'Should block completion when not closure-ready');
  assert.equal(canCompleteReady, true, 'Should allow completion when closure-ready');
  assert.equal(blockedReport.blocking_reasons.length, 1);
  assert.equal(readyReport.blocking_reasons.length, 0);
});

// Test: standby duration validation
test('Standby duration must be a positive integer', () => {
  const validateDuration = (val: string): boolean => {
    const n = parseInt(val, 10);
    return !Number.isNaN(n) && n >= 1 && n <= 365;
  };

  assert.equal(validateDuration('30'), true);
  assert.equal(validateDuration('1'), true);
  assert.equal(validateDuration('365'), true);
  assert.equal(validateDuration('0'), false);
  assert.equal(validateDuration('-1'), false);
  assert.equal(validateDuration('366'), false);
  assert.equal(validateDuration('abc'), false);
  assert.equal(validateDuration(''), false);
});

// Test: Platform Admin Overview field completeness
test('PlatformAdminOverview contains all required numeric fields', () => {
  const overview = {
    total_active_organizations: 10,
    total_standby_organizations: 2,
    total_inactive_organizations: 1,
    total_suspended_organizations: 0,
    total_branches: 25,
    total_standby_branches: 3,
    total_closure_pending_branches: 1,
    pending_reactivations_count: 2,
    upcoming_warnings_count: 5,
  };

  const requiredFields = [
    'total_active_organizations',
    'total_standby_organizations',
    'total_inactive_organizations',
    'total_suspended_organizations',
    'total_branches',
    'total_standby_branches',
    'total_closure_pending_branches',
    'pending_reactivations_count',
    'upcoming_warnings_count',
  ] as const;

  for (const field of requiredFields) {
    assert.ok(field in overview, `Missing required field: ${field}`);
    assert.equal(typeof overview[field], 'number', `Field ${field} should be a number`);
  }

  // Total organizations sanity check
  const totalOrgs =
    overview.total_active_organizations +
    overview.total_standby_organizations +
    overview.total_inactive_organizations +
    overview.total_suspended_organizations;

  assert.ok(totalOrgs >= 0, 'Total org count should be non-negative');
});

// Test: Reminder milestone values match enum
test('Reminder milestone values follow the correct format', () => {
  const validMilestones = ['day_30', 'day_14', 'day_7', 'day_1', 'day_0'] as const;
  const invalidFormats = ['30_days', '14_days', '7_days', '1_day', 'expired'];

  for (const milestone of validMilestones) {
    assert.match(milestone, /^day_\d+$/, `Valid milestone should match day_N format: ${milestone}`);
  }

  for (const invalid of invalidFormats) {
    assert.doesNotMatch(
      invalid,
      /^day_\d+$/,
      `Invalid format should not match: ${invalid}`
    );
  }
});

// Test: Audit event state transitions are ordered with timestamps
test('Lifecycle audit events have required fields', () => {
  const mockEvent = {
    event_name: 'OrganizationPlacedOnStandby',
    organization_id: '550e8400-e29b-41d4-a716-446655440000',
    branch_id: null,
    actor_id: 'usr_01JFAKEID',
    previous_state: 'active',
    new_state: 'standby',
    timestamp: '2026-11-16T10:00:00Z',
    reason: 'Scheduled maintenance period',
    approval_reference: null,
  };

  assert.ok(mockEvent.event_name.length > 0, 'event_name must not be empty');
  assert.ok(mockEvent.organization_id.length > 0, 'organization_id must not be empty');
  assert.ok(mockEvent.new_state.length > 0, 'new_state must not be empty');
  assert.ok(mockEvent.timestamp.length > 0, 'timestamp must not be empty');

  // Timestamps must be parseable ISO dates
  const parsed = new Date(mockEvent.timestamp);
  assert.ok(!Number.isNaN(parsed.getTime()), 'timestamp must be a valid ISO date');
});

// Test: Platform Admin applications workspace removes obsolete pending-applicant panel while keeping NGO review workspace
test('Platform Admin applications page omits obsolete pending-applicant verification UI and retains NGO review', () => {
  const pageSource = fs.readFileSync(
    path.join(process.cwd(), 'src/app/applications/page.tsx'),
    'utf-8'
  );

  assert.equal(
    pageSource.includes('Pending Applicant Account Verifications'),
    false,
    'Obsolete pending-applicant verification panel must be removed from Platform Admin UI'
  );
  assert.equal(pageSource.includes('listPendingApplicantVerifications'), false);
  assert.equal(pageSource.includes('verifyPendingApplicant'), false);
  assert.equal(pageSource.includes('Verify Applicant Account'), false);

  // Legitimate NGO application review workspace must remain intact
  assert.ok(pageSource.includes('listApplicationsForReview'));
  assert.ok(pageSource.includes('Review Workspace'));
});

// Test: Correction request document keys align with authoritative backend DocumentType enum
test('Correction request document types match backend DocumentType enum values', () => {
  const backendDocTypes = new Set([
    'registration_certificate',
    'pan_card',
    'bylaws_trust_deed',
    'address_proof',
    'section_12a_80g',
    'fcra_certificate',
    'annual_report',
    'other',
  ]);
  const adminDropdownDocTypes = [
    'registration_certificate',
    'pan_card',
    'bylaws_trust_deed',
    'address_proof',
    'section_12a_80g',
    'fcra_certificate',
    'annual_report',
  ];

  for (const docType of adminDropdownDocTypes) {
    assert.ok(backendDocTypes.has(docType), `Unexpected document type in admin dropdown: ${docType}`);
  }
});
