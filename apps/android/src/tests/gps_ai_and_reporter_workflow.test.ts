import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  DEFAULT_AI_ASSIST_ENABLED,
  loadAiAssistPreference,
  saveAiAssistPreference,
} from '../services/aiPreferences';
import {
  captureLocationWithProvider,
  formatCoordinatesForDisplay,
  validateAndNormalizeCoordinates,
  type LocationProviderAdapter,
} from '../services/locationCore';
import {
  buildIndependentNeedPayload,
  OfflineReportStore,
  validateDraftForSubmission,
} from '../services/offlineReports';
import { MemoryKeyValueStorage } from '../storage/keyValueStorage';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

test('AI assistance defaults to ON and preserves explicit user opt-out', async () => {
  assert.equal(DEFAULT_AI_ASSIST_ENABLED, true);
  const storage = new MemoryKeyValueStorage();

  // New user with no saved preference -> defaults ON
  assert.equal(await loadAiAssistPreference(storage, 'user-1'), true);

  // Explicit OFF is saved and respected on subsequent form opens
  await saveAiAssistPreference(storage, 'user-1', false);
  assert.equal(await loadAiAssistPreference(storage, 'user-1', true), false);

  // Separate user still defaults ON
  assert.equal(await loadAiAssistPreference(storage, 'user-2'), true);

  // Backend preference respected when no local override exists
  assert.equal(await loadAiAssistPreference(storage, 'user-3', false), false);

  // User turns AI back ON
  await saveAiAssistPreference(storage, 'user-1', true);
  assert.equal(await loadAiAssistPreference(storage, 'user-1'), true);
});

test('GPS capture acquires fresh high-accuracy coordinates with exact lat/lon ordering', async () => {
  const fixedNow = Date.parse('2026-12-08T15:00:00.000Z');
  const provider: LocationProviderAdapter = {
    hasServicesEnabledAsync: async () => true,
    getForegroundPermissionsAsync: async () => ({
      status: 'granted',
      canAskAgain: true,
      android: { accuracy: 'fine' },
    }),
    requestForegroundPermissionsAsync: async () => ({ status: 'granted', canAskAgain: true }),
    getCurrentPositionAsync: async () => ({
      coords: { latitude: 22.572646, longitude: 88.363895, accuracy: 12.4 },
      timestamp: fixedNow - 1500,
    }),
  };

  const result = await captureLocationWithProvider(provider, { nowMs: () => fixedNow });
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.status, 'fresh_fix');
    assert.equal(result.coords.latitude, 22.572646);
    assert.equal(result.coords.longitude, 88.363895);
    assert.equal(result.coords.accuracyMeters, 12.4);
    assert.equal(result.isApproximateOnly, false);
    assert.equal(result.isPoorAccuracy, false);
    assert.equal(
      formatCoordinatesForDisplay(result.coords),
      '22.572646, 88.363895 (±12m)'
    );
  }
});

test('GPS distinguishes services disabled, denied, permanently denied, approximate, timeout, stale, and invalid', async () => {
  const fixedNow = Date.parse('2026-12-08T15:00:00.000Z');

  // 1. Location services disabled
  const disabledRes = await captureLocationWithProvider({
    hasServicesEnabledAsync: async () => false,
    getForegroundPermissionsAsync: async () => ({ status: 'granted' }),
    requestForegroundPermissionsAsync: async () => ({ status: 'granted' }),
    getCurrentPositionAsync: async () => ({ coords: { latitude: 22.5, longitude: 88.3 } }),
  });
  assert.equal(disabledRes.ok, false);
  if (!disabledRes.ok) {
    assert.equal(disabledRes.status, 'services_disabled');
    assert.equal(disabledRes.canOpenSettings, true);
    assert.doesNotMatch(disabledRes.message, /not capable|incapable/i);
  }

  // 2. Permission denied (retryable)
  const deniedRes = await captureLocationWithProvider({
    hasServicesEnabledAsync: async () => true,
    getForegroundPermissionsAsync: async () => ({ status: 'undetermined', canAskAgain: true }),
    requestForegroundPermissionsAsync: async () => ({ status: 'denied', canAskAgain: true }),
    getCurrentPositionAsync: async () => ({ coords: { latitude: 22.5, longitude: 88.3 } }),
  });
  assert.equal(deniedRes.ok, false);
  if (!deniedRes.ok) {
    assert.equal(deniedRes.status, 'permission_denied');
    assert.equal(deniedRes.canOpenSettings, false);
  }

  // 3. Permission permanently denied -> offers settings action without claiming incapable
  const permDeniedRes = await captureLocationWithProvider({
    hasServicesEnabledAsync: async () => true,
    getForegroundPermissionsAsync: async () => ({ status: 'denied', canAskAgain: false }),
    requestForegroundPermissionsAsync: async () => ({ status: 'denied', canAskAgain: false }),
    getCurrentPositionAsync: async () => ({ coords: { latitude: 22.5, longitude: 88.3 } }),
  });
  assert.equal(permDeniedRes.ok, false);
  if (!permDeniedRes.ok) {
    assert.equal(permDeniedRes.status, 'permission_permanently_denied');
    assert.equal(permDeniedRes.canOpenSettings, true);
  }

  // 4. Approximate permission -> succeeds with approximate warning (not incapable!)
  const approxRes = await captureLocationWithProvider(
    {
      hasServicesEnabledAsync: async () => true,
      getForegroundPermissionsAsync: async () => ({
        status: 'granted',
        android: { accuracy: 'coarse' },
      }),
      requestForegroundPermissionsAsync: async () => ({ status: 'granted' }),
      getCurrentPositionAsync: async () => ({
        coords: { latitude: 22.57, longitude: 88.36, accuracy: 220 },
        timestamp: fixedNow - 1000,
      }),
    },
    { nowMs: () => fixedNow }
  );
  assert.equal(approxRes.ok, true);
  if (approxRes.ok) {
    assert.equal(approxRes.isApproximateOnly, true);
    assert.equal(approxRes.isPoorAccuracy, true);
    assert.match(approxRes.warningMessage ?? '', /Approximate location/i);
  }

  // 5. Stale cached location rejected as fresh fix
  const staleRes = await captureLocationWithProvider(
    {
      hasServicesEnabledAsync: async () => true,
      getForegroundPermissionsAsync: async () => ({ status: 'granted' }),
      requestForegroundPermissionsAsync: async () => ({ status: 'granted' }),
      getCurrentPositionAsync: async () => ({
        coords: { latitude: 22.57, longitude: 88.36, accuracy: 15 },
        timestamp: fixedNow - 10 * 60_000,
      }),
    },
    { nowMs: () => fixedNow, maxAgeMs: 120_000 }
  );
  assert.equal(staleRes.ok, false);
  if (!staleRes.ok) {
    assert.equal(staleRes.status, 'stale_location');
  }

  // 6. Timeout surfaces cleanly without fabricating coordinates
  const timeoutRes = await captureLocationWithProvider(
    {
      hasServicesEnabledAsync: async () => true,
      getForegroundPermissionsAsync: async () => ({ status: 'granted' }),
      requestForegroundPermissionsAsync: async () => ({ status: 'granted' }),
      getCurrentPositionAsync: () => new Promise(() => {}),
      getLastKnownPositionAsync: async () => ({
        coords: { latitude: 22.57, longitude: 88.36, accuracy: 25 },
        timestamp: fixedNow - 300_000,
      }),
    },
    { timeoutMs: 30, nowMs: () => fixedNow }
  );
  assert.equal(timeoutRes.ok, false);
  if (!timeoutRes.ok) {
    assert.equal(timeoutRes.status, 'timeout');
    assert.ok(timeoutRes.staleLastKnownCoords);
  }

  // 7. Invalid (0, 0) & out-of-range coordinates rejected
  assert.equal(
    validateAndNormalizeCoordinates({ coords: { latitude: 0, longitude: 0 } }).valid,
    false
  );
  assert.equal(
    validateAndNormalizeCoordinates({ coords: { latitude: 95, longitude: 88 } }).valid,
    false
  );
  assert.equal(
    validateAndNormalizeCoordinates({ coords: { latitude: Number.NaN, longitude: 88 } }).valid,
    false
  );
});

test('Independent reporter distribution validation and unified survey payload builder', async () => {
  const storage = new MemoryKeyValueStorage();
  const store = new OfflineReportStore(storage);

  // Specific NGO without selected org fails validation
  const badIssues = validateDraftForSubmission({
    track: 'independent_need_report',
    title: 'Clean water required at relief school',
    description: 'About 20 families require drinking water containers immediately.',
    city: 'Kolkata',
    stateProvince: 'West Bengal',
    countryCode: 'IN',
    attachments: [],
    distributionMode: 'specific_ngo',
    targetOrganizationId: null,
  });
  assert.ok(badIssues.some((i) => i.field === 'targetOrganizationId'));

  // Unified draft with GPS, additional categories, affected counts, and target NGO builds full payload
  const draft = await store.saveDraft('rep-1', {
    track: 'independent_need_report',
    title: 'Clean water required at relief school',
    description: 'About 20 families require drinking water containers immediately.',
    category: 'food_and_nutrition',
    additionalCategories: ['disaster_relief'],
    urgency: 'high',
    locality: 'Ward 9',
    pinCode: '700019',
    city: 'Kolkata',
    district: 'Kolkata',
    stateProvince: 'West Bengal',
    affectedPeopleCount: 80,
    affectedFamiliesCount: 20,
    distributionMode: 'specific_ngo',
    targetOrganizationId: 'org-uuid-123',
    targetOrganizationName: 'Coastal Relief Trust',
    geoLatitude: 22.572646,
    geoLongitude: 88.363895,
    geoAccuracyMeters: 15,
    geoCapturedAt: '2026-12-08T15:00:00.000Z',
    observedAt: '2026-12-08T14:55:00.000Z',
    intakeProvenance: { used_ai: true },
  });

  assert.equal(validateDraftForSubmission(draft).length, 0);
  const payload = buildIndependentNeedPayload(draft);
  assert.equal(payload.distribution_mode, 'specific_ngo');
  assert.equal(payload.target_organization_id, 'org-uuid-123');
  assert.deepEqual(payload.additional_categories, ['disaster_relief']);
  assert.equal(payload.geo_latitude, 22.572646);
  assert.equal(payload.geo_longitude, 88.363895);
  assert.equal(payload.affected_people_count, 80);
  assert.equal(payload.affected_families_count, 20);
});

test('VolunteerReportsScreen and ReportNeedScreen share the exact same FieldReportForm component', () => {
  const volunteerScreen = fs.readFileSync(
    path.resolve(__dirname, '../screens/volunteer/VolunteerReportsScreen.tsx'),
    'utf8'
  );
  const independentScreen = fs.readFileSync(
    path.resolve(__dirname, '../screens/independent/ReportNeedScreen.tsx'),
    'utf8'
  );
  assert.match(volunteerScreen, /import\s+\{\s*FieldReportForm\s*\}\s+from\s+['"]\.\.\/\.\.\/components\/FieldReportForm['"]/);
  assert.match(volunteerScreen, /<FieldReportForm[\s\S]*mode="volunteer"/);
  assert.match(independentScreen, /import\s+\{\s*FieldReportForm\s*\}\s+from\s+['"]\.\.\/\.\.\/components\/FieldReportForm['"]/);
  assert.match(independentScreen, /<FieldReportForm[\s\S]*mode="independent"/);
});
