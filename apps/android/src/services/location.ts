/**
 * On-Demand Foreground GPS Capture Service
 *
 * Privacy & reliability guarantees:
 * - Strictly opt-in on user tap (never runs background location tracking).
 * - Requests foreground permission cleanly on Android via PermissionsAndroid.
 * - Uses standard runtime geolocation with timeout so zero extra native modules
 *   are needed and Expo autolinking / React 19 compatibility stays intact.
 * - Gracefully falls back to manual location entry when denied or unavailable.
 */

import { PermissionsAndroid, Platform } from 'react-native';

export interface CapturedGpsCoordinates {
  latitude: number;
  longitude: number;
  accuracyMeters: number | null;
  capturedAt: string;
}

export type GpsCaptureResult =
  | { ok: true; coords: CapturedGpsCoordinates }
  | { ok: false; reason: 'permission_denied' | 'unavailable' | 'timeout'; message: string };

interface RuntimeGeolocation {
  getCurrentPosition: (
    success: (pos: {
      coords: { latitude: number; longitude: number; accuracy?: number | null };
      timestamp?: number;
    }) => void,
    error: (err: { code?: number; message?: string }) => void,
    options?: { enableHighAccuracy?: boolean; timeout?: number; maximumAge?: number }
  ) => void;
}

export async function captureCurrentGpsLocation(): Promise<GpsCaptureResult> {
  if (Platform.OS === 'android') {
    try {
      const granted = await PermissionsAndroid.request(
        PermissionsAndroid.PERMISSIONS.ACCESS_FINE_LOCATION,
        {
          title: 'Field Report Location Permission',
          message:
            'UniteCare uses your current GPS location once when you tap Capture GPS so Needs Officers can locate the reported need accurately. You can always enter the address manually.',
          buttonPositive: 'Allow Once',
          buttonNegative: 'Enter Manually',
        }
      );
      if (granted !== PermissionsAndroid.RESULTS.GRANTED) {
        return {
          ok: false,
          reason: 'permission_denied',
          message:
            'Location permission was not granted. You can still submit this report with manual address details.',
        };
      }
    } catch {
      return {
        ok: false,
        reason: 'unavailable',
        message: 'Could not request location permission. Please enter location manually.',
      };
    }
  }

  const nav = (globalThis as { navigator?: { geolocation?: RuntimeGeolocation } }).navigator;
  const geo = nav?.geolocation;
  if (!geo || typeof geo.getCurrentPosition !== 'function') {
    return {
      ok: false,
      reason: 'unavailable',
      message:
        'GPS sensor is unavailable on this device. Please enter address and locality manually.',
    };
  }

  return new Promise<GpsCaptureResult>((resolve) => {
    geo.getCurrentPosition(
      (position) => {
        const { latitude, longitude, accuracy } = position.coords;
        if (
          typeof latitude !== 'number' ||
          typeof longitude !== 'number' ||
          Number.isNaN(latitude) ||
          Number.isNaN(longitude)
        ) {
          resolve({
            ok: false,
            reason: 'unavailable',
            message: 'Received invalid GPS coordinates. Please enter address manually.',
          });
          return;
        }
        resolve({
          ok: true,
          coords: {
            latitude: Number(latitude.toFixed(6)),
            longitude: Number(longitude.toFixed(6)),
            accuracyMeters:
              typeof accuracy === 'number' && !Number.isNaN(accuracy) && accuracy >= 0
                ? Math.round(accuracy)
                : null,
            capturedAt: new Date(position.timestamp || Date.now()).toISOString(),
          },
        });
      },
      (err) => {
        const isTimeout = err?.code === 3;
        resolve({
          ok: false,
          reason: isTimeout ? 'timeout' : 'unavailable',
          message: isTimeout
            ? 'GPS lock timed out. You can retry or submit using manual address details.'
            : 'Unable to determine GPS coordinates right now. Manual address entry works normally.',
        });
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
  });
}
