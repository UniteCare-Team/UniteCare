/**
 * Shared Urgency Scale Configuration for Mobile Forms.
 * Mirrors the Need Draft form urgency scale 1:1 with backend NeedUrgency enum values.
 */

import type { NeedUrgency } from '@unitecare/api-client';

export interface MobileUrgencyLevel {
  value: NeedUrgency;
  index: number;
  label: string;
  description: string;
  accentColor: string;
  softBg: string;
  textColor: string;
}

export const MOBILE_URGENCY_SCALE: readonly MobileUrgencyLevel[] = [
  {
    value: 'low',
    index: 0,
    label: 'Low',
    description: 'Routine community support; can be scheduled within standard operations.',
    accentColor: '#059669',
    softBg: '#ECFDF5',
    textColor: '#065F46',
  },
  {
    value: 'medium',
    index: 1,
    label: 'Moderate',
    description: 'Time-sensitive need requiring planned mobilization within days.',
    accentColor: '#D97706',
    softBg: '#FFFBEB',
    textColor: '#92400E',
  },
  {
    value: 'high',
    index: 2,
    label: 'High',
    description: 'Urgent field situation needing rapid deployment within 24–48 hours.',
    accentColor: '#EA580C',
    softBg: '#FFF7ED',
    textColor: '#9A3412',
  },
  {
    value: 'critical',
    index: 3,
    label: 'Critical',
    description: 'Immediate life-safety, medical, or acute crisis response required now.',
    accentColor: '#E11D48',
    softBg: '#FFF1F2',
    textColor: '#9F1239',
  },
] as const;

export function getMobileUrgencyLevel(value: NeedUrgency): MobileUrgencyLevel {
  return MOBILE_URGENCY_SCALE.find((item) => item.value === value) ?? MOBILE_URGENCY_SCALE[1];
}
