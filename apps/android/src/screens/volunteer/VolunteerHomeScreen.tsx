/**
 * Volunteer / NGO Field Worker — Home Screen
 *
 * Highlights the two core volunteer activities prominently:
 * 1. Assignments — NGO-dispatched work received by the volunteer.
 * 2. Field Reports — submit field observations through the unified Needs Officer pipeline.
 *
 * Also surfaces:
 * - Live backend-synchronized Volunteer Availability toggle (automatically locked OFF
 *   while an accepted assignment is active).
 * - Compact Offline & Sync Status banner so pending/failed uploads are never hidden.
 */

import React, { useCallback, useEffect, useState } from 'react';
import {
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import type {
  AvailabilityStatusResponse,
  VolunteerTaskAssignmentDTO,
} from '@unitecare/api-client';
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
  const {
    user,
    activeCapability,
    switchCapability,
    authService,
    refreshProfile,
    handleApiError,
  } = useAuth();
  const { getByTrack, refreshAllSubmitted } = useReports();
  const { t } = useLocale();

  const [refreshing, setRefreshing] = useState(false);
  const [assignments, setAssignments] = useState<VolunteerTaskAssignmentDTO[]>([]);
  const [availabilityState, setAvailabilityState] =
    useState<AvailabilityStatusResponse | null>(null);
  const [availabilityBusy, setAvailabilityBusy] = useState(false);
  const [availabilityError, setAvailabilityError] = useState<string | null>(null);

  const loadHomeAssignments = useCallback(async () => {
    if (!user) return;
    try {
      const res = await authService.listMyVolunteerAssignments();
      setAssignments(res.items ?? []);
      setAvailabilityState(res.availability);
    } catch (err) {
      handleApiError(err);
    }
  }, [authService, handleApiError, user]);

  useEffect(() => {
    void loadHomeAssignments();
  }, [loadHomeAssignments]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await Promise.all([
        refreshProfile(),
        refreshAllSubmitted('volunteer_field_submission'),
        loadHomeAssignments(),
      ]);
    } finally {
      setRefreshing(false);
    }
  }, [loadHomeAssignments, refreshAllSubmitted, refreshProfile]);

  if (!user) return null;

  const reports = getByTrack('volunteer_field_submission');
  const drafts = reports.filter((r) => r.syncState === 'draft');
  const pending = reports.filter((r) => r.syncState === 'pending_sync');
  const failed = reports.filter((r) => r.syncState === 'failed_retry');
  const submitted = reports.filter((r) => r.syncState === 'submitted');
  const clarifications = submitted.filter(
    (r) => r.latestBackendSubmission?.status === 'clarification_required'
  );

  const pendingAssignments = assignments.filter(
    (a) => a.status === 'pending_acceptance'
  );
  const activeAssignments = assignments.filter(
    (a) => a.status === 'accepted' || a.status === 'in_progress'
  );

  const isAvailable =
    availabilityState?.is_available ?? user.profile.isAvailable ?? true;
  const isLocked =
    availabilityState?.is_locked ?? user.profile.availabilityLocked ?? false;
  const lockReason =
    availabilityState?.lock_reason ??
    user.profile.availabilityLockReason ??
    'Availability is temporarily locked while you complete an accepted assignment.';

  const handleToggleAvailability = async (next: boolean) => {
    if (availabilityBusy || isLocked || user.isRestricted) return;
    setAvailabilityBusy(true);
    setAvailabilityError(null);
    try {
      const updated = await authService.updateMyAvailability({
        is_available: next,
        unavailable_reason: next ? null : 'Manually marked unavailable',
      });
      setAvailabilityState(updated);
      await refreshProfile();
    } catch (err) {
      if (!handleApiError(err)) {
        setAvailabilityError(
          err instanceof Error ? err.message : 'Unable to update availability.'
        );
      }
    } finally {
      setAvailabilityBusy(false);
    }
  };

  const orgName = user.membership.organizationName ?? 'NGO';
  const branchLabel =
    user.membership.homeBranch?.name ??
    (user.membership.isOrgWideScope ? t('scopeOrgWide') : '—');

  const unsyncedCount = pending.length + failed.length;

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

        {/* Compact Single-Band Header */}
        <View style={styles.headerBlock}>
          <Text style={styles.greeting}>
            {t('homeGreeting', { name: user.fullName })}
          </Text>
          <View style={styles.orgBadgeRow}>
            <View style={styles.orgPill}>
              <Ionicons name="business-outline" size={12} color={colors.primaryDarkText} />
              <Text style={styles.orgLine}>
                {t('homeNgoLine', { org: orgName, branch: branchLabel })}
              </Text>
            </View>
          </View>
        </View>

        {user.isRestricted ? (
          <AlertBanner
            tone="warning"
            title={t('accountRestrictedTitle')}
            message={t('accountRestrictedBody')}
          />
        ) : null}

        {/* Compact Offline / Sync Status Banner (never hides pending or failed uploads) */}
        {unsyncedCount > 0 ? (
          <Pressable
            accessibilityRole="button"
            onPress={onOpenReports}
            style={[
              styles.syncBanner,
              failed.length > 0 ? styles.syncBannerDanger : styles.syncBannerInfo,
            ]}
          >
            <View style={styles.syncBannerTextWrap}>
              <Text
                style={[
                  styles.syncBannerTitle,
                  failed.length > 0
                    ? { color: colors.dangerText }
                    : { color: colors.infoText },
                ]}
              >
                {failed.length > 0
                  ? `${failed.length} report upload(s) need retry`
                  : `${pending.length} report(s) pending sync`}
              </Text>
              <Text style={styles.syncBannerSub}>
                Saved safely on device. Tap to review or retry upload.
              </Text>
            </View>
            <StatusBadge
              label={failed.length > 0 ? 'Retry' : 'Sync'}
              tone={failed.length > 0 ? 'danger' : 'info'}
            />
          </Pressable>
        ) : null}

        {/* Live Volunteer Availability Toggle Card */}
        <SectionCard
          title="Volunteer Availability"
          rightElement={
            <StatusBadge
              label={
                isLocked
                  ? 'LOCKED'
                  : isAvailable
                    ? 'AVAILABLE'
                    : 'UNAVAILABLE'
              }
              tone={isLocked ? 'warning' : isAvailable ? 'success' : 'neutral'}
            />
          }
        >
          {availabilityError ? (
            <AlertBanner tone="danger" message={availabilityError} />
          ) : null}
          <View style={styles.availabilityRow}>
            <View style={styles.availabilityCopy}>
              <Text style={styles.availabilityHeading}>
                {isLocked
                  ? 'Locked on active assignment'
                  : isAvailable
                    ? 'Ready for NGO assignments'
                    : 'Unavailable for dispatch'}
              </Text>
              {isLocked ? (
                <Text style={styles.availabilitySub}>{lockReason}</Text>
              ) : null}
            </View>
            <Switch
              accessibilityLabel="Volunteer availability"
              value={isAvailable}
              disabled={availabilityBusy || isLocked || user.isRestricted}
              onValueChange={(val) => void handleToggleAvailability(val)}
              trackColor={{ false: colors.borderStrong, true: colors.primary }}
            />
          </View>
        </SectionCard>

        {/* Neutral Consistent 2x2 Metric Cards */}
        <View style={styles.statsRows}>
          <View style={styles.statsRow}>
            <Pressable
              style={styles.statCard}
              onPress={onOpenAssignments}
              accessibilityRole="button"
            >
              <Text style={styles.statValue}>
                {pendingAssignments.length + activeAssignments.length}
              </Text>
              <Text style={styles.statLabel}>Assignments</Text>
              <Text style={styles.statHint}>
                {activeAssignments.length > 0
                  ? `${activeAssignments.length} active · ${pendingAssignments.length} new`
                  : pendingAssignments.length > 0
                    ? `${pendingAssignments.length} awaiting acceptance`
                    : 'NGO dispatch'}
              </Text>
            </Pressable>

            <Pressable
              style={styles.statCard}
              onPress={onOpenReports}
              accessibilityRole="button"
            >
              <Text style={styles.statValue}>{submitted.length}</Text>
              <Text style={styles.statLabel}>{t('summarySubmitted')}</Text>
              <Text style={styles.statHint}>Field reports</Text>
            </Pressable>
          </View>

          <View style={styles.statsRow}>
            <Pressable
              style={styles.statCard}
              onPress={onOpenReports}
              accessibilityRole="button"
            >
              <Text style={styles.statValue}>{drafts.length}</Text>
              <Text style={styles.statLabel}>{t('summaryDrafts')}</Text>
              <Text style={styles.statHint}>Saved on device</Text>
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
              <Text style={styles.statHint}>Officer follow-ups</Text>
            </Pressable>
          </View>
        </View>

        {/* Two Main Activity Actions */}
        <View style={styles.primaryActionsRow}>
          <View style={styles.halfBtn}>
            <MobileButton
              label={t('tabAssignments')}
              variant="outline"
              onPress={onOpenAssignments}
            />
          </View>
          <View style={styles.halfBtn}>
            <MobileButton
              label={t('actionNewReport')}
              onPress={onOpenNewReport}
              disabled={!user.canSubmitVolunteerFieldReport}
            />
          </View>
        </View>

        {/* Active / New Assignments Preview Card */}
        <SectionCard
          title="Your NGO Assignments"
          rightElement={
            <Pressable onPress={onOpenAssignments} accessibilityRole="button">
              <Text style={styles.viewAllLink}>View All</Text>
            </Pressable>
          }
        >
          {pendingAssignments.length === 0 && activeAssignments.length === 0 ? (
            <View style={styles.inlineEmpty}>
              <Ionicons name="clipboard-outline" size={20} color={colors.textMuted} />
              <Text style={styles.inlineEmptyText}>No assignments right now.</Text>
            </View>
          ) : (
            <View style={styles.actionList}>
              {[...activeAssignments, ...pendingAssignments].slice(0, 3).map((item) => (
                <Pressable
                  key={item.id}
                  style={styles.actionRow}
                  onPress={onOpenAssignments}
                  accessibilityRole="button"
                >
                  <View style={styles.actionRowInfo}>
                    <Text style={styles.actionRowTitle}>{item.title}</Text>
                    <Text style={styles.actionRowMeta} numberOfLines={2}>
                      {item.organization_name || orgName}
                      {item.location_text || item.city
                        ? ` · ${item.location_text || item.city}`
                        : ''}
                    </Text>
                  </View>
                  <StatusBadge
                    label={
                      item.status === 'pending_acceptance'
                        ? 'Pending'
                        : item.status === 'in_progress'
                          ? 'In Progress'
                          : 'Accepted'
                    }
                    tone={item.status === 'pending_acceptance' ? 'info' : 'warning'}
                  />
                </Pressable>
              ))}
            </View>
          )}
        </SectionCard>

        {/* Actionable Field Report Items */}
        <SectionCard title={t('actionableTitle')}>
          {clarifications.length === 0 && failed.length === 0 && drafts.length === 0 ? (
            <View style={styles.inlineEmpty}>
              <Ionicons name="checkmark-circle-outline" size={20} color={colors.success} />
              <Text style={styles.inlineEmptyText}>{t('noActionableItems')}</Text>
            </View>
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
  orgBadgeRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
  },
  orgPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: colors.surfaceMuted,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radii.full,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
    maxWidth: '100%',
  },
  orgLine: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    color: colors.primaryDarkText,
    fontWeight: '600',
    flexShrink: 1,
  },
  syncBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    padding: spacing.md,
    borderRadius: radii.md,
    borderWidth: 1,
    marginBottom: spacing.md,
  },
  syncBannerDanger: {
    backgroundColor: colors.dangerSoft,
    borderColor: colors.danger,
  },
  syncBannerInfo: {
    backgroundColor: colors.infoSoft,
    borderColor: colors.info,
  },
  syncBannerTextWrap: {
    flex: 1,
    minWidth: 0,
  },
  syncBannerTitle: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    fontWeight: '700',
  },
  syncBannerSub: {
    fontSize: typography.micro,
    lineHeight: lineHeights.micro,
    color: colors.textSecondary,
    marginTop: 2,
  },
  availabilityRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  availabilityCopy: {
    flex: 1,
    minWidth: 0,
  },
  availabilityHeading: {
    fontSize: typography.body,
    lineHeight: lineHeights.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  availabilitySub: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  statsRows: {
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  statsRow: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  statCard: {
    flex: 1,
    minWidth: 0,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
  },
  statValue: {
    fontSize: 24,
    lineHeight: 28,
    fontWeight: '800',
    color: colors.textPrimary,
  },
  statLabel: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    fontWeight: '700',
    color: colors.textPrimary,
    marginTop: 2,
  },
  statHint: {
    fontSize: typography.micro,
    lineHeight: lineHeights.micro,
    color: colors.textSecondary,
    marginTop: 2,
  },
  primaryActionsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  halfBtn: {
    flex: 1,
    minWidth: 135,
  },
  viewAllLink: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.primaryDarkText,
  },
  inlineEmpty: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingVertical: spacing.xs,
  },
  inlineEmptyText: {
    flex: 1,
    minWidth: 0,
    fontSize: typography.body,
    lineHeight: lineHeights.body,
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
    minWidth: 0,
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
