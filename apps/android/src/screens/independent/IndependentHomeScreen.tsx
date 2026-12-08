/**
 * Independent Social Worker / Field Reporter — Home Screen
 */

import React, { useCallback, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import { useReports } from '../../context/ReportsContext';
import {
  AlertBanner,
  CapabilitySwitcherBar,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../../components/MobileUI';
import { colors, lineHeights, radii, spacing, typography } from '../../theme/tokens';

export interface IndependentHomeScreenProps {
  onOpenReportNeed: () => void;
  onOpenMyReports: () => void;
  onOpenOpportunities: () => void;
}

export function IndependentHomeScreen({
  onOpenReportNeed,
  onOpenMyReports,
  onOpenOpportunities,
}: IndependentHomeScreenProps) {
  const { user, activeCapability, switchCapability, refreshProfile } = useAuth();
  const { getByTrack, refreshAllSubmitted } = useReports();
  const { t } = useLocale();
  const [refreshing, setRefreshing] = useState(false);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await Promise.all([
        refreshProfile(),
        refreshAllSubmitted('independent_need_report'),
      ]);
    } finally {
      setRefreshing(false);
    }
  }, [refreshAllSubmitted, refreshProfile]);

  if (!user) return null;

  const reports = getByTrack('independent_need_report');
  const drafts = reports.filter((r) => r.syncState === 'draft');
  const pendingOrFailed = reports.filter(
    (r) => r.syncState === 'pending_sync' || r.syncState === 'failed_retry'
  );
  const submitted = reports.filter((r) => r.syncState === 'submitted');

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => void onRefresh()} />
        }
      >
        {user.canSwitchCapabilities && activeCapability ? (
          <CapabilitySwitcherBar
            active={activeCapability}
            available={user.availableCapabilities}
            volunteerLabel={t('capabilityVolunteer')}
            independentLabel={t('capabilityIndependent')}
            donorLabel={t('capabilityDonor')}
            onSwitch={(cap) => void switchCapability(cap)}
          />
        ) : null}

        <View style={styles.headerBlock}>
          <Text style={styles.greeting}>
            {t('homeGreeting', { name: user.fullName })}
          </Text>
          <View style={styles.subPill}>
            <Ionicons name="compass-outline" size={12} color={colors.primaryDarkText} />
            <Text style={styles.subLine}>{t('homeIndependentLine')}</Text>
          </View>
        </View>

        {user.isRestricted ? (
          <AlertBanner
            tone="warning"
            title={t('accountRestrictedTitle')}
            message={t('accountRestrictedBody')}
          />
        ) : null}

        <AlertBanner tone="info" message={t('privacyIndependent')} />

        <View style={styles.statsRow}>
          <Pressable
            style={styles.statCard}
            onPress={onOpenMyReports}
            accessibilityRole="button"
          >
            <Text style={styles.statValue}>{drafts.length}</Text>
            <Text style={styles.statLabel}>{t('summaryDrafts')}</Text>
          </Pressable>
          <Pressable
            style={styles.statCard}
            onPress={onOpenMyReports}
            accessibilityRole="button"
          >
            <Text style={styles.statValue}>{pendingOrFailed.length}</Text>
            <Text style={styles.statLabel}>{t('summaryFailed')}</Text>
          </Pressable>
          <Pressable
            style={styles.statCard}
            onPress={onOpenMyReports}
            accessibilityRole="button"
          >
            <Text style={styles.statValue}>{submitted.length}</Text>
            <Text style={styles.statLabel}>{t('summarySubmitted')}</Text>
          </Pressable>
        </View>

        <View style={styles.actionStack}>
          <MobileButton
            label={t('actionReportNeed')}
            disabled={!user.canSubmitIndependentNeed}
            onPress={onOpenReportNeed}
          />
          <MobileButton
            label={t('tabOpportunities')}
            variant="outline"
            onPress={onOpenOpportunities}
          />
        </View>

        <SectionCard title={t('actionableTitle')}>
          {drafts.length === 0 && pendingOrFailed.length === 0 ? (
            <View style={styles.inlineEmpty}>
              <Ionicons name="checkmark-circle-outline" size={20} color={colors.success} />
              <Text style={styles.mutedText}>{t('noActionableItems')}</Text>
            </View>
          ) : (
            <View style={styles.list}>
              {pendingOrFailed.map((item) => (
                <Pressable
                  key={item.localId}
                  style={styles.itemRow}
                  onPress={onOpenMyReports}
                  accessibilityRole="button"
                >
                  <View style={styles.itemInfo}>
                    <Text style={styles.itemTitle}>{item.title}</Text>
                    <Text style={styles.itemMeta} numberOfLines={2}>
                      {item.lastError || t('offlineNotice')}
                    </Text>
                  </View>
                  <StatusBadge label={t('stateFailed')} tone="danger" />
                </Pressable>
              ))}
              {drafts.slice(0, 3).map((item) => (
                <Pressable
                  key={item.localId}
                  style={styles.itemRow}
                  onPress={onOpenMyReports}
                  accessibilityRole="button"
                >
                  <View style={styles.itemInfo}>
                    <Text style={styles.itemTitle}>{item.title || t('editorEdit')}</Text>
                    <Text style={styles.itemMeta}>{item.locality || item.city || '—'}</Text>
                  </View>
                  <StatusBadge label={t('stateDraft')} tone="neutral" />
                </Pressable>
              ))}
            </View>
          )}
        </SectionCard>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.background,
  },
  content: {
    padding: spacing.lg,
  },
  headerBlock: {
    marginBottom: spacing.md,
    gap: spacing.xs,
  },
  greeting: {
    fontSize: typography.title,
    lineHeight: lineHeights.title,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  subPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    alignSelf: 'flex-start',
    backgroundColor: colors.surfaceMuted,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radii.full,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
    maxWidth: '100%',
  },
  subLine: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    color: colors.primaryDarkText,
    fontWeight: '600',
    flexShrink: 1,
  },
  statsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  statCard: {
    flex: 1,
    minWidth: 96,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
  },
  statValue: {
    fontSize: 22,
    lineHeight: 26,
    fontWeight: '800',
    color: colors.textPrimary,
  },
  statLabel: {
    fontSize: typography.micro,
    lineHeight: lineHeights.micro,
    color: colors.textSecondary,
    fontWeight: '600',
    marginTop: 2,
  },
  actionStack: {
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  inlineEmpty: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingVertical: spacing.xs,
  },
  mutedText: {
    flex: 1,
    minWidth: 0,
    fontSize: typography.body,
    lineHeight: lineHeights.body,
    color: colors.textMuted,
  },
  list: {
    gap: spacing.sm,
  },
  itemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  itemInfo: {
    flex: 1,
    minWidth: 0,
  },
  itemTitle: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  itemMeta: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
});
