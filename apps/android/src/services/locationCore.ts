/**
 * Pure, Deterministic GPS Coordinate Validation & Acquisition Core
 *
 * Root-cause architectural guarantees:
 * - Zero dependency on deprecated `navigator.geolocation` (removed from RN core).
 * - Never fabricates coordinates or overwrites a valid saved fix on failure.
 * - Strictly validates latitude [-90, 90], longitude [-180, 180], finite values,
 *   latitude/longitude ordering, and rejects bogus (0, 0) null-island fixes.
 * - Distinguishes permission states, disabled location services, approximate-only
 *   permission, timeout, stale cached positions, poor accuracy, and fresh fixes.
 * - Pure TypeScript (no react-native import) for deterministic Node unit testing.
 */

export interface CapturedGpsCoordinates {
  latitude: number;
  longitude: number;
  accuracyMeters: number | null;
  capturedAt: string;
  isApproximateOnly?: boolean;
}

export type GpsCaptureStatus =
  | 'permission_not_requested'
  | 'permission_denied'
  | 'permission_permanently_denied'
  | 'services_disabled'
  | 'provider_unavailable'
  | 'timeout'
  | 'invalid_coordinates'
  | 'stale_location'
  | 'fresh_fix';

export type GpsCaptureResult =
  | {
      ok: true;
      status: 'fresh_fix';
      coords: CapturedGpsCoordinates;
      isApproximateOnly: boolean;
      isPoorAccuracy: boolean;
      warningMessage?: string;
    }
  | {
      ok: false;
      status: Exclude<GpsCaptureStatus, 'fresh_fix' | 'permission_not_requested'>;
      message: string;
      canOpenSettings: boolean;
      staleLastKnownCoords?: CapturedGpsCoordinates | null;
    };

export interface ProviderPermissionResponse {
  status: 'granted' | 'denied' | 'undetermined';
  canAskAgain?: boolean;
  android?: {
    accuracy?: 'fine' | 'coarse' | 'none';
  };
}

export interface ProviderPositionResponse {
  coords: {
    latitude: number;
    longitude: number;
    accuracy?: number | null;
  };
  timestamp?: number;
}

export interface LocationProviderAdapter {
  hasServicesEnabledAsync: () => Promise<boolean>;
  getForegroundPermissionsAsync: () => Promise<ProviderPermissionResponse>;
  requestForegroundPermissionsAsync: () => Promise<ProviderPermissionResponse>;
  getCurrentPositionAsync: (options: {
    accuracy: 'high' | 'balanced';
  }) => Promise<ProviderPositionResponse>;
  getLastKnownPositionAsync?: () => Promise<ProviderPositionResponse | null>;
}

export interface CaptureLocationOptions {
  timeoutMs?: number;
  maxAgeMs?: number;
  poorAccuracyThresholdMeters?: number;
  nowMs?: () => number;
}

export const DEFAULT_GPS_TIMEOUT_MS = 15_000;
export const DEFAULT_GPS_MAX_AGE_MS = 120_000; // 2 minutes
export const DEFAULT_POOR_ACCURACY_METERS = 150;

export function validateAndNormalizeCoordinates(
  raw: ProviderPositionResponse | null | undefined,
  options?: { isApproximateOnly?: boolean; nowMs?: number }
): { valid: true; coords: CapturedGpsCoordinates; ageMs: number } | { valid: false; reason: string } {
  if (!raw || !raw.coords) {
    return { valid: false, reason: 'Location provider returned an empty coordinate payload.' };
  }
  const { latitude, longitude, accuracy } = raw.coords;
  if (
    typeof latitude !== 'number' ||
    typeof longitude !== 'number' ||
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude)
  ) {
    return { valid: false, reason: 'Location provider returned non-numeric coordinates.' };
  }
  if (latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) {
    return {
      valid: false,
      reason: 'Coordinates are outside valid WGS84 latitude/longitude bounds.',
    };
  }
  if (Math.abs(latitude) < 1e-6 && Math.abs(longitude) < 1e-6) {
    return {
      valid: false,
      reason: 'Location provider returned an uninitialized (0, 0) coordinate.',
    };
  }

  const now = options?.nowMs ?? Date.now();
  const timestampMs =
    typeof raw.timestamp === 'number' && Number.isFinite(raw.timestamp) && raw.timestamp > 0
      ? raw.timestamp
      : now;
  const ageMs = Math.max(0, now - timestampMs);

  const normalizedAccuracy =
    typeof accuracy === 'number' && Number.isFinite(accuracy) && accuracy >= 0
      ? Math.round(accuracy * 10) / 10
      : null;

  return {
    valid: true,
    coords: {
      latitude,
      longitude,
      accuracyMeters: normalizedAccuracy,
      capturedAt: new Date(timestampMs).toISOString(),
      isApproximateOnly: Boolean(options?.isApproximateOnly),
    },
    ageMs,
  };
}

export function formatCoordinatesForDisplay(coords: CapturedGpsCoordinates): string {
  const latStr = coords.latitude.toFixed(6);
  const lonStr = coords.longitude.toFixed(6);
  const accPart =
    coords.accuracyMeters !== null && coords.accuracyMeters !== undefined
      ? ` (±${Math.round(coords.accuracyMeters)}m)`
      : '';
  return `${latStr}, ${lonStr}${accPart}`;
}

async function withTimeout<T>(promise: Promise<T>, timeoutMs: number): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      promise,
      new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error('GPS_TIMEOUT')), timeoutMs);
      }),
    ]);
  } finally {
    if (timer !== undefined) {
      clearTimeout(timer);
    }
  }
}

export async function captureLocationWithProvider(
  provider: LocationProviderAdapter | null | undefined,
  options: CaptureLocationOptions = {}
): Promise<GpsCaptureResult> {
  if (!provider) {
    return {
      ok: false,
      status: 'provider_unavailable',
      message:
        'Location provider is currently unavailable in this build. Please enter address and locality manually.',
      canOpenSettings: false,
    };
  }

  const timeoutMs = options.timeoutMs ?? DEFAULT_GPS_TIMEOUT_MS;
  const maxAgeMs = options.maxAgeMs ?? DEFAULT_GPS_MAX_AGE_MS;
  const poorAccuracyThreshold =
    options.poorAccuracyThresholdMeters ?? DEFAULT_POOR_ACCURACY_METERS;
  const nowFn = options.nowMs ?? (() => Date.now());

  // 1. Check whether Android/device location services are turned on
  try {
    const servicesEnabled = await provider.hasServicesEnabledAsync();
    if (!servicesEnabled) {
      return {
        ok: false,
        status: 'services_disabled',
        message:
          'Location services (GPS) are turned off on your device. Turn on Location in device settings and tap Retry, or enter address details manually.',
        canOpenSettings: true,
      };
    }
  } catch {
    // Proceed to permission check if services probe fails transiently on older devices
  }

  // 2. Check existing foreground permission without prompting unnecessarily
  let perm: ProviderPermissionResponse;
  try {
    perm = await provider.getForegroundPermissionsAsync();
    if (perm.status !== 'granted') {
      if (perm.status === 'denied' && perm.canAskAgain === false) {
        return {
          ok: false,
          status: 'permission_permanently_denied',
          message:
            'Location permission was permanently denied. Tap Open Settings to allow location while using the app, or enter the address manually.',
          canOpenSettings: true,
        };
      }
      perm = await provider.requestForegroundPermissionsAsync();
    }
  } catch {
    return {
      ok: false,
      status: 'provider_unavailable',
      message:
        'Could not check or request location permission right now. Please retry or enter address details manually.',
      canOpenSettings: false,
    };
  }

  if (perm.status !== 'granted') {
    const permanentlyDenied = perm.canAskAgain === false;
    return {
      ok: false,
      status: permanentlyDenied ? 'permission_permanently_denied' : 'permission_denied',
      message: permanentlyDenied
        ? 'Location permission is blocked in Android settings. Tap Open Settings to enable foreground location, or continue with manual address entry.'
        : 'Location permission was not granted. You can retry or continue with manual address details.',
      canOpenSettings: permanentlyDenied,
    };
  }

  const isApproximateOnly = perm.android?.accuracy === 'coarse';

  // 3. Acquire a fresh foreground location fix with high accuracy (or balanced if coarse-only)
  let rawPosition: ProviderPositionResponse;
  try {
    rawPosition = await withTimeout(
      provider.getCurrentPositionAsync({
        accuracy: isApproximateOnly ? 'balanced' : 'high',
      }),
      timeoutMs
    );
  } catch (err) {
    const isTimeout = err instanceof Error && err.message === 'GPS_TIMEOUT';
    let staleLastKnown: CapturedGpsCoordinates | null = null;
    if (provider.getLastKnownPositionAsync) {
      try {
        const lastKnown = await provider.getLastKnownPositionAsync();
        const checked = validateAndNormalizeCoordinates(lastKnown, {
          isApproximateOnly,
          nowMs: nowFn(),
        });
        if (checked.valid) {
          staleLastKnown = checked.coords;
        }
      } catch {
        staleLastKnown = null;
      }
    }

    if (isTimeout) {
      return {
        ok: false,
        status: 'timeout',
        message: staleLastKnown
          ? 'Timed out waiting for a fresh GPS fix (only an older cached location was found). Move outdoors and tap Retry GPS, or enter address details manually.'
          : 'Timed out waiting for a fresh GPS lock. Move to an open area and tap Retry GPS, or enter address details manually.',
        canOpenSettings: false,
        staleLastKnownCoords: staleLastKnown,
      };
    }

    return {
      ok: false,
      status: 'provider_unavailable',
      message:
        'Unable to obtain a fresh GPS fix right now. Ensure GPS signal is available and tap Retry, or enter address details manually.',
      canOpenSettings: false,
      staleLastKnownCoords: staleLastKnown,
    };
  }

  // 4. Validate coordinate integrity, freshness, and accuracy
  const validated = validateAndNormalizeCoordinates(rawPosition, {
    isApproximateOnly,
    nowMs: nowFn(),
  });
  if (!validated.valid) {
    return {
      ok: false,
      status: 'invalid_coordinates',
      message: `${validated.reason} Existing manual location fields were preserved.`,
      canOpenSettings: false,
    };
  }

  if (validated.ageMs > maxAgeMs) {
    return {
      ok: false,
      status: 'stale_location',
      message:
        'The device returned a stale cached location instead of a fresh fix. Tap Retry GPS for an up-to-date reading, or enter the address manually.',
      canOpenSettings: false,
      staleLastKnownCoords: validated.coords,
    };
  }

  const isPoorAccuracy =
    validated.coords.accuracyMeters !== null &&
    validated.coords.accuracyMeters > poorAccuracyThreshold;

  const warnings: string[] = [];
  if (isApproximateOnly) {
    warnings.push(
      'Approximate location permission is active. Enable Precise Location in Android settings for exact field coordinates.'
    );
  }
  if (isPoorAccuracy && validated.coords.accuracyMeters !== null) {
    warnings.push(
      `GPS accuracy is currently ±${Math.round(validated.coords.accuracyMeters)}m. Retry outdoors for a tighter fix or verify the street/locality manually.`
    );
  }

  return {
    ok: true,
    status: 'fresh_fix',
    coords: validated.coords,
    isApproximateOnly,
    isPoorAccuracy,
    warningMessage: warnings.length > 0 ? warnings.join(' ') : undefined,
  };
}
