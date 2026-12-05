/**
 * Environment configuration resolver for UniteCare Expo Android App.
 *
 * Production builds default to the live HTTPS backend (https://unitecare-backend.onrender.com)
 * and refuse emulator-only loopback URLs (10.0.2.2, localhost, 127.0.0.1).
 */

export const PRODUCTION_API_BASE_URL = 'https://unitecare-backend.onrender.com';

const LOOPBACK_HOSTS = new Set(['localhost', '127.0.0.1', '::1', '10.0.2.2']);

export function isLoopbackOrEmulatorUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl);
    return LOOPBACK_HOSTS.has(parsed.hostname.toLowerCase());
  } catch {
    return false;
  }
}

export function resolveApiBaseUrl(override?: string): string {
  const isDevRuntime =
    typeof (globalThis as { __DEV__?: boolean }).__DEV__ === 'boolean'
      ? Boolean((globalThis as { __DEV__?: boolean }).__DEV__)
      : false;

  const normalize = (candidate: string): string => candidate.trim().replace(/\/+$/, '');

  const pickIfAllowed = (candidate?: string | null): string | null => {
    if (!candidate || !candidate.trim()) return null;
    const cleaned = normalize(candidate);
    if (!isDevRuntime && isLoopbackOrEmulatorUrl(cleaned)) {
      return null;
    }
    return cleaned;
  };

  const fromOverride = pickIfAllowed(override);
  if (fromOverride) return fromOverride;

  if (typeof process !== 'undefined' && process.env?.EXPO_PUBLIC_API_URL) {
    const fromEnv = pickIfAllowed(process.env.EXPO_PUBLIC_API_URL);
    if (fromEnv) return fromEnv;
  }

  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const Constants = require('expo-constants')?.default;
    const extraUrl = Constants?.expoConfig?.extra?.apiBaseUrl;
    if (typeof extraUrl === 'string') {
      const fromExtra = pickIfAllowed(extraUrl);
      if (fromExtra) return fromExtra;
    }
  } catch {
    // Running outside Expo runtime (e.g. Node unit tests)
  }

  return PRODUCTION_API_BASE_URL;
}
