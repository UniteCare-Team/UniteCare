/**
 * Volunteer / NGO Field Worker — Activity & Clarification Screen
 *
 * Displays genuine backend-sourced activity & feedback records:
 * 1. Pending clarification requests on the volunteer's FieldSubmissions with an interactive
 *    response form (POST /api/v1/needs-officer/submissions/{id}/actions/respond-clarification).
 * 2. Audit timeline from submitted FieldSubmissions (GET /api/v1/needs-officer/submissions/{id}).
 * 3. NGO dashboard activity & membership request updates when available from backend.
 */

import React, { useCallback, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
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
import { tDynamic } from '../../localization/i18n';
import { colors, radii, spacing, typography } from '../../theme/tokens';

export function VolunteerActivityScreen() {
  const { user, refreshProfile } = useAuth();
  const { getByTrack, refreshAllSubmitted, respondClarification } = useReports();
  const { t } = useLocale();

  const [refreshing, setRefreshing] = useState(false);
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

  // Aggregate genuine backend audit events across submitted reports
  const auditEvents = submittedReports
    .flatMap((r) =>
      (r.latestBackendSubmission?.audit_history ?? []).map((ev) => ({
        id: ev.id,
        reportTitle: r.title,
        action: ev.action,
        actorName: ev.actor_name,
        reason: ev.reason,
        toStatus: ev.to_status,
        createdAt: ev.created_at,
      }))
    )
    .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());

  const dashboardActivity = user?.dashboard?.recent_activity ?? [];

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
                  subtitle={t('clarificationRequested')}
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

        {auditEvents.length === 0 && dashboardActivity.length === 0 ? (
          <EmptyStateCard
            title={t('activityTitle')}
            description={t('activityEmpty')}
          />
        ) : (
          <SectionCard title={t('history')}>
            {auditEvents.map((ev) => (
              <View key={ev.id} style={styles.eventRow}>
                <View style={styles.eventTop}>
                  <Text style={styles.eventTitle}>{ev.reportTitle}</Text>
                  {ev.toStatus ? (
                    <StatusBadge
                      label={tDynamic('submissionStatus_', ev.toStatus)}
                      tone={
                        ev.toStatus === 'processed'
                          ? 'success'
                          : ev.toStatus === 'clarification_required'
                            ? 'warning'
                            : ev.toStatus === 'rejected'
                              ? 'danger'
                              : 'info'
                      }
                    />
                  ) : null}
                </View>
                <Text style={styles.eventMeta}>
                  {ev.action.replace(/\./g, ' · ')} — {ev.actorName}
                </Text>
                {ev.reason ? <Text style={styles.eventReason}>{ev.reason}</Text> : null}
                <Text style={styles.eventDate}>
                  {new Date(ev.createdAt).toLocaleString()}
                </Text>
              </View>
            ))}

            {dashboardActivity.map((act) => (
              <View key={act.id} style={styles.eventRow}>
                <Text style={styles.eventTitle}>{act.title}</Text>
                <Text style={styles.eventMeta}>{act.description}</Text>
                <Text style={styles.eventDate}>
                  {new Date(act.occurred_at).toLocaleString()}
                </Text>
              </View>
            ))}
          </SectionCard>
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
  },
  screenTitle: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  noteText: {
    fontSize: typography.caption,
    color: colors.textMuted,
    marginTop: 2,
    marginBottom: spacing.md,
  },
  sectionBlock: {
    marginBottom: spacing.sm,
  },
  clarificationPrompt: {
    fontSize: typography.body,
    color: colors.warningText,
    backgroundColor: colors.warningSoft,
    padding: spacing.md,
    borderRadius: radii.sm,
    marginBottom: spacing.md,
    lineHeight: 20,
  },
  replyForm: {
    marginTop: spacing.xs,
  },
  replyActions: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  half: {
    flex: 1,
  },
  eventRow: {
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  eventTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  eventTitle: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
    flex: 1,
  },
  eventMeta: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  eventReason: {
    fontSize: typography.caption,
    color: colors.textPrimary,
    marginTop: 4,
  },
  eventDate: {
    fontSize: typography.micro,
    color: colors.textMuted,
    marginTop: 4,
  },
});
