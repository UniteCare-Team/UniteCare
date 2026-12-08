/**
 * Centralized NGO Portal AI Assistance Preference Store
 *
 * Guarantees:
 * - Default state is ON (`DEFAULT_PORTAL_AI_ASSIST_ENABLED = true`) for new users/sessions.
 * - Explicit user choice (ON or OFF) is persisted in localStorage and never silently reset.
 */

export const DEFAULT_PORTAL_AI_ASSIST_ENABLED = true;

const STORAGE_KEY = 'unitecare.ngo_portal.ai_assist_enabled.v1';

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
