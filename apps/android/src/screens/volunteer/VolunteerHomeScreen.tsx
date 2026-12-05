/**
 * Volunteer / NGO Field Worker — Home Screen
 *
 * Displays backend-resolved NGO & home branch context, genuine counts from local drafts
 * and confirmed backend submissions, clarification-required alerts, and honest empty
 * states when no real assignments exist. Zero fabricated stats or assignments.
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
  EmptyStateCard,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../../components/MobileUI';
import { colors, radii, spacing, typography } from '../../theme/tokens';

export interface VolunteerHomeScreenProps {
  onOpenNewReport: () => void;
  onOpenReports: () => void;
  onOpenActivity: () => void;
  onOpenAssignments: () => void;
}

export function VolunteerHomeScreen({
  onOpenNewReport,
  onOpenReports,
  onOpenActivity,
  onOpenAssignments,
}: VolunteerHomeScreenProps) {
  const { user, activeCapability, switchCapability, refreshProfile } = useAuth();
  const { getByTrack, refreshAllSubmitted } = useReports();
  const { t } = useLocale();
  const [refreshing, setRefreshing] = useState(false);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await Promise.all([
        refreshProfile(),
        refreshAllSubmitted('volunteer_field_submission'),
      ]);
    } finally {
      setRefreshing(false);
    }
  }, [refreshAllSubmitted, refreshProfile]);

  if (!user) return null;

  const reports = getByTrack('volunteer_field_submission');
  const drafts = reports.filter((r) => r.syncState === 'draft');
  const pending = reports.filter((r) => r.syncState === 'pending_sync');
  const failed = reports.filter((r) => r.syncState === 'failed_retry');
  const submitted = reports.filter((r) => r.syncState === 'submitted');
  const clarifications = submitted.filter(
    (r) => r.latestBackendSubmission?.status === 'clarification_required'
  );

  const orgName = user.membership.organizationName ?? 'NGO';
  const branchLabel =
    user.membership.homeBranch?.name ??
    (user.membership.isOrgWideScope ? t('scopeOrgWide') : '—');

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
          <Text style={styles.orgLine}>
            {t('homeNgoLine', { org: orgName, branch: branchLabel })}
          </Text>
        </View>

        {user.isRestricted ? (
          <AlertBanner
            tone="warning"
            title={t('accountRestrictedTitle')}
            message={t('accountRestrictedBody')}
          />
        ) : null}

        <View style={styles.statsGrid}>
          <Pressable
            style={styles.statCard}
            onPress={onOpenReports}
            accessibilityRole="button"
          >
            <Text style={styles.statValue}>{drafts.length}</Text>
            <Text style={styles.statLabel}>{t('summaryDrafts')}</Text>
          </Pressable>
          <Pressable
            style={styles.statCard}
            onPress={onOpenReports}
            accessibilityRole="button"
          >
            <Text style={styles.statValue}>{pending.length + failed.length}</Text>
            <Text style={styles.statLabel}>
              {failed.length > 0 ? t('summaryFailed') : t('summaryPendingSync')}
            </Text>
          </Pressable>
          <Pressable
            style={styles.statCard}
            onPress={onOpenReports}
            accessibilityRole="button"
          >
            <Text style={styles.statValue}>{submitted.length}</Text>
            <Text style={styles.statLabel}>{t('summarySubmitted')}</Text>
          </Pressable>
          <Pressable
            style={styles.statCard}
            onPress={onOpenActivity}
            accessibilityRole="button"
          >
            <Text
              style={[
                styles.statValue,
                clarifications.length > 0 && { color: colors.warning },
              ]}
            >
              {clarifications.length}
            </Text>
            <Text style={styles.statLabel}>{t('summaryClarifications')}</Text>
          </Pressable>
        </View>

        <View style={styles.primaryAction}>
          <MobileButton
            label={t('actionNewReport')}
            onPress={onOpenNewReport}
            disabled={!user.canSubmitVolunteerFieldReport}
          />
        </View>

        <SectionCard title={t('actionableTitle')}>
          {clarifications.length === 0 && failed.length === 0 && drafts.length === 0 ? (
            <Text style={styles.mutedText}>{t('noActionableItems')}</Text>
          ) : (
            <View style={styles.actionList}>
              {clarifications.map((item) => (
                <Pressable
                  key={item.localId}
                  style={styles.actionRow}
                  onPress={onOpenActivity}
                  accessibilityRole="button"
                >
                  <View style={styles.actionRowInfo}>
                    <Text style={styles.actionRowTitle}>{item.title}</Text>
                    <Text style={styles.actionRowMeta} numberOfLines={2}>
                      {item.latestBackendSubmission?.clarification_request_notes ||
                        t('clarificationRequested')}
                    </Text>
                  </View>
                  <StatusBadge label={t('clarificationRequested')} tone="warning" />
                </Pressable>
              ))}
              {failed.map((item) => (
                <Pressable
                  key={item.localId}
                  style={styles.actionRow}
                  onPress={onOpenReports}
                  accessibilityRole="button"
                >
                  <View style={styles.actionRowInfo}>
                    <Text style={styles.actionRowTitle}>{item.title}</Text>
                    <Text style={styles.actionRowMeta} numberOfLines={2}>
                      {item.lastError || t('offlineNotice')}
                    </Text>
                  </View>
                  <StatusBadge label={t('stateFailed')} tone="danger" />
                </Pressable>
              ))}
              {drafts.slice(0, 3).map((item) => (
                <Pressable
                  key={item.localId}
                  style={styles.actionRow}
                  onPress={onOpenReports}
                  accessibilityRole="button"
                >
                  <View style={styles.actionRowInfo}>
                    <Text style={styles.actionRowTitle}>{item.title || t('editorEdit')}</Text>
                    <Text style={styles.actionRowMeta}>
                      {item.locality || item.city || '—'}
                    </Text>
                  </View>
                  <StatusBadge label={t('stateDraft')} tone="neutral" />
                </Pressable>
              ))}
            </View>
          )}
        </SectionCard>

        <EmptyStateCard
          title={t('assignmentsTitle')}
          description={t('assignmentsEmptyHome')}
          actionLabel={t('tabAssignments')}
          onAction={onOpenAssignments}
        />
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
    marginBottom: spacing.lg,
  },
  greeting: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  orgLine: {
    fontSize: typography.body,
    color: colors.primaryDarkText,
    fontWeight: '600',
    marginTop: 2,
  },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  statCard: {
    width: '48%',
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
  },
  statValue: {
    fontSize: 24,
    fontWeight: '800',
    color: colors.textPrimary,
  },
  statLabel: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  primaryAction: {
    marginBottom: spacing.lg,
  },
  mutedText: {
    fontSize: typography.body,
    color: colors.textMuted,
  },
  actionList: {
    gap: spacing.sm,
  },
  actionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  actionRowInfo: {
    flex: 1,
  },
  actionRowTitle: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  actionRowMeta: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
});
