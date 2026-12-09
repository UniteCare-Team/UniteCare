/**
 * Centralized NGO Portal AI Assistance Preference Store (Phase 2)
 *
 * Guarantees:
 * - Backend `worker_profiles.ai_assist_enabled` (via `/api/v1/me/profile`) is
 *   authoritative when reachable.
 * - Default state is ON (`DEFAULT_PORTAL_AI_ASSIST_ENABLED = true`) when no
 *   explicit preference exists yet.
 * - `localStorage` is used strictly as a local cache / offline fallback.
 * - Save failures are surfaced honestly (`synced: false`) and never falsely
 *   reported as persisted on the server.
 */

import type { UserProfileDTO, WorkerProfileUpdateInput } from '@unitecare/api-client';

export const DEFAULT_PORTAL_AI_ASSIST_ENABLED = true;

const STORAGE_KEY = 'unitecare.ngo_portal.ai_assist_enabled.v1';

export interface PortalAiPreferenceApi {
  members: {
    getMyProfile: () => Promise<UserProfileDTO>;
    updateMyProfile: (payload: WorkerProfileUpdateInput) => Promise<UserProfileDTO>;
  };
}

export interface PortalAiPreferenceSyncResult {
  enabled: boolean;
  synced: boolean;
  error: string | null;
}

export function readPortalAiPreference(): boolean {
  if (typeof window === 'undefined' || !window.localStorage) {
    return DEFAULT_PORTAL_AI_ASSIST_ENABLED;
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw === 'false') return false;
    if (raw === 'true') return true;
  } catch {
    // Ignore restricted storage environments
  }
  return DEFAULT_PORTAL_AI_ASSIST_ENABLED;
}

export function writePortalAiPreference(enabled: boolean): void {
  if (typeof window === 'undefined' || !window.localStorage) {
    return;
  }
  try {
    window.localStorage.setItem(STORAGE_KEY, enabled ? 'true' : 'false');
  } catch {
    // Non-fatal persistence fallback
  }
}

export async function syncPortalAiPreferenceFromBackend(
  api: PortalAiPreferenceApi
): Promise<PortalAiPreferenceSyncResult> {
  try {
    const profile = await api.members.getMyProfile();
    const authoritative =
      typeof profile.ai_assist_enabled === 'boolean'
        ? profile.ai_assist_enabled
        : DEFAULT_PORTAL_AI_ASSIST_ENABLED;
    writePortalAiPreference(authoritative);
    return { enabled: authoritative, synced: true, error: null };
  } catch {
    return {
      enabled: readPortalAiPreference(),
      synced: false,
      error: 'Could not sync AI preference from server; showing cached setting.',
    };
  }
}

export async function savePortalAiPreferenceToBackend(
  api: PortalAiPreferenceApi,
  enabled: boolean,
  previousValue: boolean
): Promise<PortalAiPreferenceSyncResult> {
  try {
    const updated = await api.members.updateMyProfile({ ai_assist_enabled: enabled });
    const confirmed =
      typeof updated.ai_assist_enabled === 'boolean' ? updated.ai_assist_enabled : enabled;
    writePortalAiPreference(confirmed);
    return { enabled: confirmed, synced: true, error: null };
  } catch {
    return {
      enabled: previousValue,
      synced: false,
      error:
        'Could not save AI preference to the server. Your previous server preference remains active.',
    };
  }
}
