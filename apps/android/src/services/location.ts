/**
 * On-Demand Foreground GPS Capture Service (Expo Location)
 *
 * Uses official `expo-location` foreground APIs (never deprecated `navigator.geolocation`
 * and never background location tracking).
 */

import * as ExpoLocation from 'expo-location';
import { Linking } from 'react-native';
import {
  captureLocationWithProvider,
  formatCoordinatesForDisplay,
  validateAndNormalizeCoordinates,
  type CapturedGpsCoordinates,
  type CaptureLocationOptions,
  type GpsCaptureResult,
  type GpsCaptureStatus,
  type LocationProviderAdapter,
  type ProviderPermissionResponse,
} from './locationCore';

export {
  captureLocationWithProvider,
  formatCoordinatesForDisplay,
  validateAndNormalizeCoordinates,
  type CapturedGpsCoordinates,
  type CaptureLocationOptions,
  type GpsCaptureResult,
  type GpsCaptureStatus,
  type LocationProviderAdapter,
};

function mapExpoPermission(
  raw: ExpoLocation.LocationPermissionResponse
): ProviderPermissionResponse {
  const status =
    raw.status === ExpoLocation.PermissionStatus.GRANTED
      ? 'granted'
      : raw.status === ExpoLocation.PermissionStatus.DENIED
        ? 'denied'
        : 'undetermined';
  const androidAccuracy =
    raw.android?.accuracy === 'fine' ||
    raw.android?.accuracy === 'coarse' ||
    raw.android?.accuracy === 'none'
      ? raw.android.accuracy
      : undefined;
  return {
    status,
    canAskAgain: raw.canAskAgain,
    android: androidAccuracy ? { accuracy: androidAccuracy } : undefined,
  };
}

const expoLocationProvider: LocationProviderAdapter = {
  hasServicesEnabledAsync: () => ExpoLocation.hasServicesEnabledAsync(),
  getForegroundPermissionsAsync: async () =>
    mapExpoPermission(await ExpoLocation.getForegroundPermissionsAsync()),
  requestForegroundPermissionsAsync: async () =>
    mapExpoPermission(await ExpoLocation.requestForegroundPermissionsAsync()),
  getCurrentPositionAsync: async ({ accuracy }) => {
    const pos = await ExpoLocation.getCurrentPositionAsync({
      accuracy:
        accuracy === 'high'
          ? ExpoLocation.Accuracy.High
          : ExpoLocation.Accuracy.Balanced,
    });
    return {
      coords: {
        latitude: pos.coords.latitude,
        longitude: pos.coords.longitude,
        accuracy: pos.coords.accuracy ?? null,
      },
      timestamp: pos.timestamp,
    };
  },
  getLastKnownPositionAsync: async () => {
    const pos = await ExpoLocation.getLastKnownPositionAsync();
    if (!pos) return null;
    return {
      coords: {
        latitude: pos.coords.latitude,
        longitude: pos.coords.longitude,
        accuracy: pos.coords.accuracy ?? null,
      },
      timestamp: pos.timestamp,
    };
  },
};

export async function captureCurrentGpsLocation(
  options?: CaptureLocationOptions
): Promise<GpsCaptureResult> {
  return captureLocationWithProvider(expoLocationProvider, options);
}

/**
 * Open Android/iOS app settings strictly on explicit user action (never auto-invoked).
 */
export async function openDeviceLocationSettings(): Promise<boolean> {
  try {
    await Linking.openSettings();
    return true;
  } catch {
    return false;
  }
}
