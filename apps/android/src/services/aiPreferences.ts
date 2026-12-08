/**
 * Centralized AI Assistance Preference Store
 *
 * Guarantees:
 * - Default state across UniteCare is ON (`DEFAULT_AI_ASSIST_ENABLED = true`).
 * - Explicit user choice (ON or OFF) is persisted per authenticated user and
 *   never silently reset back to ON when navigating or opening new forms.
 */

import type { KeyValueStorage } from '../storage/keyValueStorage';

export const DEFAULT_AI_ASSIST_ENABLED = true;

function aiPreferenceKey(userId: string): string {
  return `unitecare.android.ai_assist_enabled.v1.${userId}`;
}

export async function loadAiAssistPreference(
  storage: KeyValueStorage,
  userId: string | null | undefined,
  backendPreference?: boolean | null
): Promise<boolean> {
  if (userId) {
    try {
      const stored = await storage.getItem(aiPreferenceKey(userId));
      if (stored === 'true') return true;
      if (stored === 'false') return false;
    } catch {
      // Fall through to backend preference or default
    }
  }
  if (typeof backendPreference === 'boolean') {
    return backendPreference;
  }
  return DEFAULT_AI_ASSIST_ENABLED;
}

export async function saveAiAssistPreference(
  storage: KeyValueStorage,
  userId: string | null | undefined,
  enabled: boolean
): Promise<void> {
  if (!userId) return;
  try {
    await storage.setItem(aiPreferenceKey(userId), enabled ? 'true' : 'false');
  } catch {
    // Non-fatal persistence fallback
  }
}
