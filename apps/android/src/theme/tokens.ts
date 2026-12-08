/**
 * UniteCare Mobile Design Tokens
 * High-contrast, daylight-readable native palette and spacing for Android field workers.
 */

export const colors = {
  // Surfaces
  background: '#F8FAFC',
  surface: '#FFFFFF',
  surfaceMuted: '#F1F5F9',
  surfaceDark: '#0F172A',
  surfaceDarkCard: '#1E293B',

  // Text
  textPrimary: '#0F172A',
  textSecondary: '#475569',
  textMuted: '#64748B',
  textInverse: '#FFFFFF',

  // Brand (UniteCare Teal)
  primary: '#0D9488',
  primaryPressed: '#0F766E',
  primarySoft: '#CCFBF1',
  primaryDarkText: '#115E59',

  // Semantic statuses
  success: '#059669',
  successSoft: '#D1FAE5',
  successText: '#065F46',

  warning: '#D97706',
  warningSoft: '#FEF3C7',
  warningText: '#92400E',

  danger: '#DC2626',
  dangerSoft: '#FEE2E2',
  dangerText: '#991B1B',

  info: '#2563EB',
  infoSoft: '#DBEAFE',
  infoText: '#1E40AF',

  // Borders
  border: '#E2E8F0',
  borderStrong: '#CBD5E1',
  borderDark: '#334155',
} as const;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
} as const;

export const radii = {
  sm: 8,
  md: 12,
  lg: 16,
  full: 9999,
} as const;

export const typography = {
  title: 22,
  heading: 18,
  subheading: 15,
  body: 14,
  caption: 12,
  micro: 11,
} as const;

export const lineHeights = {
  title: 28,
  heading: 24,
  subheading: 21,
  body: 20,
  caption: 17,
  micro: 15,
} as const;

export const breakpoints = {
  compactWidth: 380,
  wideWidth: 540,
} as const;

/** Minimum Android accessibility touch target height (48dp) */
export const MIN_TOUCH_TARGET = 48;
