/**
 * Independent Social Worker / Field Reporter — Home Screen
 */

import React, { useCallback, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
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
import { colors, radii, spacing, typography } from '../../theme/tokens';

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
            onSwitch={(cap) => void switchCapability(cap)}
          />
        ) : null}

        <View style={styles.headerBlock}>
          <Text style={styles.greeting}>
            {t('homeGreeting', { name: user.fullName })}
          </Text>
          <Text style={styles.subLine}>{t('homeIndependentLine')}</Text>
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
            <Text style={styles.mutedText}>{t('noActionableItems')}</Text>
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
  },
  greeting: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  subLine: {
    fontSize: typography.body,
    color: colors.primaryDarkText,
    fontWeight: '600',
    marginTop: 2,
  },
  statsRow: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  statCard: {
    flex: 1,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
  },
  statValue: {
    fontSize: 22,
    fontWeight: '800',
    color: colors.textPrimary,
  },
  statLabel: {
    fontSize: typography.micro,
    color: colors.textSecondary,
    marginTop: 2,
  },
  actionStack: {
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  mutedText: {
    fontSize: typography.body,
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
