/**
 * Branded Startup Skeleton Screen
 *
 * Shown briefly while restoring an existing session. Matches the light surface
 * and dashboard card layout using the supplied UniteCare mark without inventing
 * fake user or organization data or delaying authentication transition.
 */

import React from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { colors, radii, spacing, typography } from '../theme/tokens';

// eslint-disable-next-line @typescript-eslint/no-require-imports
const BRAND_MARK = require('../../assets/brand-mark.png');

export interface BrandedStartupSkeletonProps {
  loadingLabel: string;
}

export function BrandedStartupSkeleton({ loadingLabel }: BrandedStartupSkeletonProps) {
  return (
    <SafeAreaView
      style={styles.safeArea}
      accessible
      accessibilityRole="progressbar"
      accessibilityLabel={loadingLabel}
    >
      <View style={styles.container}>
        {/* Compact Brand Header */}
        <View style={styles.brandRow}>
          <View style={styles.logoCard}>
            <Image
              source={BRAND_MARK}
              style={styles.logoImage}
              resizeMode="contain"
              accessibilityLabel="UniteCare"
            />
          </View>
          <View style={styles.brandTextWrap}>
            <Text style={styles.brandTitle}>UniteCare</Text>
            <Text style={styles.brandStatus}>{loadingLabel}</Text>
          </View>
        </View>

        {/* Dashboard-shaped skeleton placeholders (no fake names or counts) */}
        <View style={styles.cardSkeleton}>
          <View style={[styles.bar, styles.barWide]} />
          <View style={[styles.bar, styles.barMedium]} />
        </View>

        <View style={styles.metricsRow}>
          <View style={styles.metricSkeleton}>
            <View style={[styles.bar, styles.barShort]} />
            <View style={[styles.bar, styles.barLabel]} />
          </View>
          <View style={styles.metricSkeleton}>
            <View style={[styles.bar, styles.barShort]} />
            <View style={[styles.bar, styles.barLabel]} />
          </View>
        </View>

        <View style={styles.metricsRow}>
          <View style={styles.metricSkeleton}>
            <View style={[styles.bar, styles.barShort]} />
            <View style={[styles.bar, styles.barLabel]} />
          </View>
          <View style={styles.metricSkeleton}>
            <View style={[styles.bar, styles.barShort]} />
            <View style={[styles.bar, styles.barLabel]} />
          </View>
        </View>

        <View style={styles.listSkeleton}>
          <View style={[styles.bar, styles.barMedium]} />
          <View style={[styles.bar, styles.barFull]} />
          <View style={[styles.bar, styles.barWide]} />
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.background,
  },
  container: {
    flex: 1,
    padding: spacing.lg,
    gap: spacing.md,
  },
  brandRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    marginBottom: spacing.xs,
  },
  logoCard: {
    width: 48,
    height: 48,
    borderRadius: radii.md,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 6,
  },
  logoImage: {
    width: 34,
    height: 34,
  },
  brandTextWrap: {
    flex: 1,
    minWidth: 0,
  },
  brandTitle: {
    fontSize: typography.heading,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  brandStatus: {
    fontSize: typography.caption,
    color: colors.textMuted,
    marginTop: 2,
  },
  cardSkeleton: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  metricsRow: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  metricSkeleton: {
    flex: 1,
    minWidth: 0,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
    gap: spacing.sm,
  },
  listSkeleton: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.lg,
    gap: spacing.md,
  },
  bar: {
    height: 12,
    borderRadius: radii.sm,
    backgroundColor: colors.surfaceMuted,
  },
  barFull: {
    width: '100%',
  },
  barWide: {
    width: '78%',
  },
  barMedium: {
    width: '54%',
  },
  barShort: {
    width: '36%',
    height: 22,
  },
  barLabel: {
    width: '68%',
  },
});
