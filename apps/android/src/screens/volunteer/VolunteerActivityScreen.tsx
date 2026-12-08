/**
 * Volunteer / NGO Field Worker — Activity & Clarification Screen
 *
 * Displays genuine backend-sourced activity & feedback records:
 * 1. Pending clarification requests on the volunteer's FieldSubmissions with an interactive
 *    response form (POST /api/v1/needs-officer/submissions/{id}/actions/respond-clarification).
 * 2. Human-readable, date-grouped timeline (Today / Yesterday / Date) drawn from submitted
 *    FieldSubmission audit history, NGO dashboard recent activity, and membership requests.
 */

import React, { useCallback, useMemo, useState } from 'react';
import {
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import { useReports } from '../../context/ReportsContext';
import {
  AlertBanner,
  EmptyStateCard,
  FormField,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../../components/MobileUI';
import {
  formatAndGroupActivityEvents,
  type ActivityCategory,
  type ActivityTone,
  type RawActivityEventInput,
} from '../../services/activityFormatter';
import { colors, lineHeights, radii, spacing, typography } from '../../theme/tokens';

const TONE_PALETTE: Record<ActivityTone, { bg: string; fg: string }> = {
  success: { bg: colors.successSoft, fg: colors.successText },
  info: { bg: colors.infoSoft, fg: colors.infoText },
  warning: { bg: colors.warningSoft, fg: colors.warningText },
  danger: { bg: colors.dangerSoft, fg: colors.dangerText },
  neutral: { bg: colors.surfaceMuted, fg: colors.textSecondary },
};

export function VolunteerActivityScreen() {
  const { user, refreshProfile } = useAuth();
  const { getByTrack, refreshAllSubmitted, respondClarification } = useReports();
  const { t } = useLocale();

  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<ActivityCategory>('all');
  const [activeLocalId, setActiveLocalId] = useState<string | null>(null);
  const [responseText, setResponseText] = useState('');
  const [sending, setSending] = useState(false);
  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger'; text: string } | null>(
    null
  );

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

  const submittedReports = getByTrack('volunteer_field_submission').filter(
    (r) => r.syncState === 'submitted'
  );

  const clarifications = submittedReports.filter(
    (r) => r.latestBackendSubmission?.status === 'clarification_required'
  );

  const orgName = user?.membership.organizationName ?? null;

  const rawEvents = useMemo<RawActivityEventInput[]>(() => {
    const items: RawActivityEventInput[] = [];

    for (const r of submittedReports) {
      for (const ev of r.latestBackendSubmission?.audit_history ?? []) {
        items.push({
          id: `audit-${ev.id}`,
          sourceCategory: 'reports',
          rawAction: ev.action,
          title: r.title,
          actorName: ev.actor_name,
          reason: ev.reason,
          toStatus: ev.to_status,
          organizationName: orgName,
          timestamp: ev.created_at,
        });
      }
    }

    for (const act of user?.dashboard?.recent_activity ?? []) {
      const evType = (act.event_type || '').toLowerCase();
      items.push({
        id: `dash-${act.id}`,
        sourceCategory:
          evType.includes('member') ||
          evType.includes('invit') ||
          act.title?.toLowerCase().includes('member') ||
          act.description?.toLowerCase().includes('membership')
            ? 'membership'
            : evType.includes('submission') || evType.includes('need')
              ? 'reports'
              : 'other',
        rawAction: act.event_type,
        title: act.title,
        description: act.description,
        organizationName: orgName,
        timestamp: act.occurred_at,
      });
    }

    for (const req of user?.membership.membershipRequests ?? []) {
      const targetOrg = req.organization_display_name || req.organization_name || orgName;
      if (req.status === 'approved') {
        items.push({
          id: `mreq-${req.id}`,
          sourceCategory: 'membership',
          rawAction: 'organization.membership_request.approved',
          organizationName: targetOrg,
          reason: req.decision_reason,
          timestamp: req.updated_at || req.created_at,
        });
      } else if (req.status === 'rejected') {
        items.push({
          id: `mreq-${req.id}`,
          sourceCategory: 'membership',
          rawAction: 'organization.membership_request.rejected',
          organizationName: targetOrg,
          reason: req.decision_reason,
          timestamp: req.updated_at || req.created_at,
        });
      }
    }

    return items;
  }, [orgName, submittedReports, user?.dashboard?.recent_activity, user?.membership.membershipRequests]);

  const groupedEvents = useMemo(
    () => formatAndGroupActivityEvents(rawEvents, { filter }),
    [rawEvents, filter]
  );

  const hasMembershipEvents = useMemo(
    () => formatAndGroupActivityEvents(rawEvents, { filter: 'membership' }).length > 0,
    [rawEvents]
  );
  const hasReportEvents = useMemo(
    () => formatAndGroupActivityEvents(rawEvents, { filter: 'reports' }).length > 0,
    [rawEvents]
  );

  const handleSendClarification = async (localId: string) => {
    if (responseText.trim().length < 5) {
      setFeedback({
        tone: 'danger',
        text: 'Clarification response must be at least 5 characters.',
      });
      return;
    }
    setSending(true);
    setFeedback(null);
    try {
      await respondClarification(localId, {
        response_notes: responseText.trim(),
      });
      setResponseText('');
      setActiveLocalId(null);
      setFeedback({ tone: 'success', text: t('clarificationSent') });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        text: err instanceof Error ? err.message : 'Unable to send clarification.',
      });
    } finally {
      setSending(false);
    }
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => void onRefresh()} />
        }
      >
        <Text style={styles.screenTitle}>{t('activityTitle')}</Text>
        <Text style={styles.noteText}>{t('activityNote')}</Text>

        {feedback ? <AlertBanner tone={feedback.tone} message={feedback.text} /> : null}

        {clarifications.length > 0 ? (
          <View style={styles.sectionBlock}>
            {clarifications.map((report) => {
              const isOpen = activeLocalId === report.localId;
              return (
                <SectionCard
                  key={report.localId}
                  title={report.title}
                  rightElement={
                    <StatusBadge label={t('clarificationRequested')} tone="warning" />
                  }
                >
                  <Text style={styles.clarificationPrompt}>
                    {report.latestBackendSubmission?.clarification_request_notes ||
                      t('clarificationRequested')}
                  </Text>

                  {!isOpen ? (
                    <MobileButton
                      label={t('respondClarification')}
                      disabled={Boolean(user?.isRestricted)}
                      onPress={() => {
                        setActiveLocalId(report.localId);
                        setResponseText('');
                        setFeedback(null);
                      }}
                    />
                  ) : (
                    <View style={styles.replyForm}>
                      <FormField
                        label={t('clarificationResponse')}
                        value={responseText}
                        onChangeText={setResponseText}
                        multiline
                        numberOfLines={3}
                      />
                      <View style={styles.replyActions}>
                        <View style={styles.half}>
                          <MobileButton
                            label={t('cancel')}
                            variant="outline"
                            onPress={() => setActiveLocalId(null)}
                          />
                        </View>
                        <View style={styles.half}>
                          <MobileButton
                            label={t('respondClarification')}
                            loading={sending}
                            disabled={responseText.trim().length < 5}
                            onPress={() => void handleSendClarification(report.localId)}
                          />
                        </View>
                      </View>
                    </View>
                  )}
                </SectionCard>
              );
            })}
          </View>
        ) : null}

        {rawEvents.length > 0 && (hasMembershipEvents || hasReportEvents) ? (
          <View style={styles.filterRow} accessibilityRole="tablist">
            {(
              [
                ['all', 'All'],
                ['membership', 'Membership'],
                ['reports', 'Reports'],
              ] as Array<[ActivityCategory, string]>
            ).map(([key, label]) => {
              const active = filter === key;
              return (
                <Pressable
                  key={key}
                  accessibilityRole="tab"
                  accessibilityState={{ selected: active }}
                  onPress={() => setFilter(key)}
                  style={[styles.filterPill, active && styles.filterPillActive]}
                >
                  <Text style={[styles.filterText, active && styles.filterTextActive]}>
                    {label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        ) : null}

        {groupedEvents.length === 0 ? (
          <EmptyStateCard
            title={t('activityTitle')}
            description={
              rawEvents.length > 0
                ? 'No activity matches this filter.'
                : t('activityEmpty')
            }
            iconName="pulse-outline"
          />
        ) : (
          <View style={styles.groupsWrap}>
            {groupedEvents.map((group) => (
              <View key={group.key} style={styles.dateGroup}>
                <Text style={styles.dateHeader}>{group.label}</Text>
                <View style={styles.groupList}>
                  {group.items.map((ev, index) => {
                    const palette = TONE_PALETTE[ev.tone];
                    const isLast = index === group.items.length - 1;
                    return (
                      <View
                        key={ev.id}
                        style={[styles.eventRow, !isLast && styles.eventRowBorder]}
                      >
                        <View style={[styles.iconCircle, { backgroundColor: palette.bg }]}>
                          <Ionicons name={ev.iconName} size={18} color={palette.fg} />
                        </View>
                        <View style={styles.eventBody}>
                          <View style={styles.eventHeaderRow}>
                            <Text style={styles.eventTitle}>{ev.title}</Text>
                            {ev.timeLabel ? (
                              <Text style={styles.eventTime}>{ev.timeLabel}</Text>
                            ) : null}
                          </View>
                          {ev.subtitle ? (
                            <Text style={styles.eventMeta}>{ev.subtitle}</Text>
                          ) : null}
                          {ev.detail ? (
                            <Text style={styles.eventReason}>{ev.detail}</Text>
                          ) : null}
                        </View>
                      </View>
                    );
                  })}
                </View>
              </View>
            ))}
          </View>
        )}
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
    paddingBottom: spacing.xxl,
  },
  screenTitle: {
    fontSize: typography.title,
    lineHeight: lineHeights.title,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  noteText: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    color: colors.textMuted,
    marginTop: 2,
    marginBottom: spacing.md,
  },
  sectionBlock: {
    marginBottom: spacing.sm,
  },
  clarificationPrompt: {
    fontSize: typography.body,
    lineHeight: lineHeights.body,
    color: colors.warningText,
    backgroundColor: colors.warningSoft,
    padding: spacing.md,
    borderRadius: radii.sm,
    marginBottom: spacing.md,
  },
  replyForm: {
    marginTop: spacing.xs,
  },
  replyActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  half: {
    flex: 1,
    minWidth: 110,
  },
  filterRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
    marginBottom: spacing.md,
  },
  filterPill: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    minHeight: 34,
    justifyContent: 'center',
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  filterPillActive: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  filterText: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textSecondary,
  },
  filterTextActive: {
    color: colors.textInverse,
  },
  groupsWrap: {
    gap: spacing.md,
  },
  dateGroup: {
    gap: spacing.xs,
  },
  dateHeader: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    fontWeight: '700',
    color: colors.textSecondary,
    textTransform: 'uppercase',
    letterSpacing: 0.4,
    paddingHorizontal: 2,
  },
  groupList: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
  },
  eventRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.md,
    paddingVertical: spacing.md,
  },
  eventRowBorder: {
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  iconCircle: {
    width: 34,
    height: 34,
    borderRadius: radii.full,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 2,
  },
  eventBody: {
    flex: 1,
    minWidth: 0,
  },
  eventHeaderRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    gap: spacing.xs,
  },
  eventTitle: {
    fontSize: typography.body,
    lineHeight: lineHeights.body,
    fontWeight: '700',
    color: colors.textPrimary,
    flex: 1,
    minWidth: 140,
  },
  eventTime: {
    fontSize: typography.micro,
    lineHeight: lineHeights.micro,
    color: colors.textMuted,
    fontWeight: '600',
  },
  eventMeta: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  eventReason: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    color: colors.textPrimary,
    marginTop: 4,
  },
});
