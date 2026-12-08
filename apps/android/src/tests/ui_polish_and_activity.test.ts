import assert from 'node:assert/strict';
import test from 'node:test';
import {
  formatAndGroupActivityEvents,
  formatLocalTimeWithoutSeconds,
  humanizeActivityEvent,
} from '../services/activityFormatter';
import { composePhoneWithCountryCode, isValidE164Phone } from '../services/auth';
import { MOBILE_ONBOARDING_PROFILES } from '../services/onboardingProfiles';
import { t, setLocale } from '../localization/i18n';

test('Activity Formatter: translates technical event keys to human-readable descriptions without raw dotted keys', () => {
  const approved = humanizeActivityEvent({
    id: 'ev-1',
    sourceCategory: 'membership',
    title: 'Membership update',
    description: "Recorded event 'organization.membership_request.approved'",
    organizationName: 'Coastal Relief',
    timestamp: '2026-12-08T13:26:45Z',
  });
  assert.equal(approved.title, 'Membership Request Approved');
  assert.equal(approved.tone, 'success');
  assert.equal(approved.category, 'membership');
  assert.ok(!approved.title.includes('organization.'));
  assert.ok(!(approved.subtitle || '').includes('Recorded event'));

  const submitted = humanizeActivityEvent({
    id: 'ev-2',
    sourceCategory: 'reports',
    rawAction: 'submission.submitted',
    title: 'Clean Water Request',
    actorName: 'Subhrangsu',
    timestamp: '2026-12-08T10:00:00Z',
  });
  assert.equal(submitted.title, 'Field Report Submitted');
  assert.equal(submitted.tone, 'info');
  assert.equal(submitted.category, 'reports');
});

test('Activity Formatter: groups events by Today / Yesterday / Date, omits seconds, and filters accurately', () => {
  const now = new Date(2026, 11, 8, 20, 0, 0); // Dec 8, 2026 local
  const todayIso = new Date(2026, 11, 8, 18, 56, 33).toISOString();
  const yesterdayIso = new Date(2026, 11, 7, 9, 15, 42).toISOString();
  const olderIso = new Date(2026, 11, 2, 14, 5, 19).toISOString();

  const timeStr = formatLocalTimeWithoutSeconds(new Date(todayIso), 'en-US');
  assert.match(timeStr, /6:56/);
  assert.ok(!/6:56:\d{2}/.test(timeStr), 'Time display must not include seconds');

  const events = [
    {
      id: '1',
      sourceCategory: 'membership' as const,
      rawAction: 'organization.membership_request.approved',
      organizationName: 'Coastal Relief',
      timestamp: todayIso,
    },
    {
      id: '2',
      sourceCategory: 'reports' as const,
      rawAction: 'submission.submitted',
      title: 'Medical Camp Supplies',
      timestamp: yesterdayIso,
    },
    {
      id: '3',
      sourceCategory: 'reports' as const,
      rawAction: 'need.verified',
      title: 'Shelter Tarpaulins',
      timestamp: olderIso,
    },
  ];

  const allGroups = formatAndGroupActivityEvents(events, { filter: 'all', now, locale: 'en-US' });
  assert.equal(allGroups.length, 3);
  assert.equal(allGroups[0].label, 'Today');
  assert.equal(allGroups[1].label, 'Yesterday');
  assert.match(allGroups[2].label, /Dec\s+2/);

  const membershipGroups = formatAndGroupActivityEvents(events, {
    filter: 'membership',
    now,
    locale: 'en-US',
  });
  assert.equal(membershipGroups.length, 1);
  assert.equal(membershipGroups[0].items[0].title, 'Membership Request Approved');

  const reportGroups = formatAndGroupActivityEvents(events, {
    filter: 'reports',
    now,
    locale: 'en-US',
  });
  assert.equal(reportGroups.length, 2);
});

test('Login & Phone Entry: supports India (+91) default, international numbers, Welcome to UniteCare, and consistent casing', () => {
  setLocale('en');
  assert.equal(t('loginTitle'), 'Welcome to UniteCare');
  assert.equal(t('actionNewReport'), 'New Field Report');

  // Default India (+91) composition
  const inPhone = composePhoneWithCountryCode('+91', '98765 43210');
  assert.equal(inPhone, '+919876543210');
  assert.equal(isValidE164Phone(inPhone), true);

  // Leading 0 stripped cleanly
  assert.equal(composePhoneWithCountryCode('+91', '09876543210'), '+919876543210');

  // Explicit international override preserved regardless of country selector
  const usPhone = composePhoneWithCountryCode('+91', '+1 (555) 019-2831');
  assert.equal(usPhone, '+15550192831');
  assert.equal(isValidE164Phone(usPhone), true);

  // Other international code mode
  const sgPhone = composePhoneWithCountryCode('other', '+65 9123 4567');
  assert.equal(sgPhone, '+6591234567');
  assert.equal(isValidE164Phone(sgPhone), true);

  // Profiles have concise copy & valid icon names
  assert.equal(MOBILE_ONBOARDING_PROFILES.length, 5);
  for (const p of MOBILE_ONBOARDING_PROFILES) {
    assert.ok(p.iconName.endsWith('-outline'));
    assert.ok(p.subtitle.length > 10 && p.subtitle.length < 90);
  }
});
