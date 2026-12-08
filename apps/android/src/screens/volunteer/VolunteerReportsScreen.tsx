/**
 * Volunteer / NGO Field Worker — Field Reports Screen
 *
 * Implements the complete offline-capable field-report workflow:
 * - Delegates create/edit directly to the shared `FieldReportForm` (`mode="volunteer"`)
 *   so NGO Volunteers and Independent Field Reporters share the exact same survey form.
 * - Draft / Pending Sync / Submitted / Failed-Retry list & filter tabs with duplicate-safe retry.
 * - Live backend status refresh (GET /api/v1/needs-officer/submissions/{id}) and
 *   interactive clarification response (POST .../actions/respond-clarification).
 */

import React, { useCallback, useEffect, useState } from 'react';
import {
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import { useReports } from '../../context/ReportsContext';
import { FieldReportForm } from '../../components/FieldReportForm';
import {
  AlertBanner,
  ConfirmationModal,
  EmptyStateCard,
  FormField,
  MobileButton,
  SectionCard,
  StatusBadge,
  type BadgeTone,
} from '../../components/MobileUI';
import { formatFileSize } from '../../services/attachments';
import type {
  LocalFieldReportRecord,
  LocalSyncState,
} from '../../services/offlineReports';
import { tDynamic } from '../../localization/i18n';
import { humanizeActivityEvent } from '../../services/activityFormatter';
import { colors, radii, spacing, typography } from '../../theme/tokens';

export interface VolunteerReportsScreenProps {
  openNewTrigger?: number;
}

type ViewMode =
  | { kind: 'list' }
  | { kind: 'editor'; editingLocalId?: string }
  | { kind: 'detail'; localId: string };

type FilterTab = 'all' | 'draft' | 'pending_or_failed' | 'submitted';

function syncBadgeProps(
  state: LocalSyncState,
  t: (k: 'stateDraft' | 'statePendingSync' | 'stateSubmitted' | 'stateFailed') => string
): { label: string; tone: BadgeTone } {
  switch (state) {
    case 'draft':
      return { label: t('stateDraft'), tone: 'neutral' };
    case 'pending_sync':
      return { label: t('statePendingSync'), tone: 'info' };
    case 'submitted':
      return { label: t('stateSubmitted'), tone: 'success' };
    case 'failed_retry':
      return { label: t('stateFailed'), tone: 'danger' };
  }
}

export function VolunteerReportsScreen({ openNewTrigger }: VolunteerReportsScreenProps) {
  const { user } = useAuth();
  const {
    getByTrack,
    submitReport,
    refreshReport,
    refreshAllSubmitted,
    respondClarification,
  } = useReports();
  const { t } = useLocale();

  const [view, setView] = useState<ViewMode>({ kind: 'list' });
  const [filter, setFilter] = useState<FilterTab>('all');
  const [refreshing, setRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [listError, setListError] = useState<string | null>(null);
  const [uncertainResendModal, setUncertainResendModal] =
    useState<LocalFieldReportRecord | null>(null);

  // Detail clarification reply state
  const [clarificationText, setClarificationText] = useState('');
  const [sendingClarification, setSendingClarification] = useState(false);
  const [detailFeedback, setDetailFeedback] = useState<{
    tone: 'success' | 'danger';
    text: string;
  } | null>(null);

  const reports = getByTrack('volunteer_field_submission');

  useEffect(() => {
    if (openNewTrigger && openNewTrigger > 0) {
      setView({ kind: 'editor' });
    }
  }, [openNewTrigger]);

  const onRefreshList = useCallback(async () => {
    setRefreshing(true);
    try {
      await refreshAllSubmitted('volunteer_field_submission');
    } finally {
      setRefreshing(false);
    }
  }, [refreshAllSubmitted]);

  const executeConfirmedSubmit = async (
    localId: string,
    acknowledgePossibleDuplicate = false
  ) => {
    setSubmitting(true);
    setListError(null);
    try {
      const submitted = await submitReport(localId, {
        humanConfirmed: true,
        acknowledgePossibleDuplicate,
      });
      setUncertainResendModal(null);
      setDetailFeedback({
        tone: 'success',
        text: t('submittedConfirmation', {
          ref: (submitted.backendRecordId || submitted.localId).slice(0, 8).toUpperCase(),
        }),
      });
      setView({ kind: 'detail', localId: submitted.localId });
    } catch (err) {
      setUncertainResendModal(null);
      setListError(
        err instanceof Error ? err.message : 'Submission failed. Draft preserved on device.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  // ============================================================================
  // DETAIL VIEW
  // ============================================================================
  if (view.kind === 'detail') {
    const record = reports.find((r) => r.localId === view.localId);
    if (!record) {
      setView({ kind: 'list' });
      return null;
    }
    const backend = record.latestBackendSubmission;
    const badge = syncBadgeProps(record.syncState, t);

    const handleRefreshSingle = async () => {
      setRefreshing(true);
      setDetailFeedback(null);
      try {
        await refreshReport(record.localId);
      } catch (err) {
        setDetailFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to refresh live status.',
        });
      } finally {
        setRefreshing(false);
      }
    };

    const handleClarificationSubmit = async () => {
      if (clarificationText.trim().length < 5) {
        setDetailFeedback({
          tone: 'danger',
          text: 'Clarification response must be at least 5 characters.',
        });
        return;
      }
      setSendingClarification(true);
      setDetailFeedback(null);
      try {
        await respondClarification(record.localId, {
          response_notes: clarificationText.trim(),
        });
        setClarificationText('');
        setDetailFeedback({ tone: 'success', text: t('clarificationSent') });
      } catch (err) {
        setDetailFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to send clarification.',
        });
      } finally {
        setSendingClarification(false);
      }
    };

    return (
      <SafeAreaView style={styles.safeArea} edges={['top']}>
        <ScrollView
          contentContainerStyle={styles.content}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => void handleRefreshSingle()}
            />
          }
        >
          <Pressable
            accessibilityRole="button"
            onPress={() => {
              setDetailFeedback(null);
              setView({ kind: 'list' });
            }}
            style={styles.backLink}
          >
            <Text style={styles.backLinkText}>← {t('back')}</Text>
          </Pressable>

          <Text style={styles.screenTitle}>{record.title}</Text>

          {detailFeedback ? (
            <AlertBanner tone={detailFeedback.tone} message={detailFeedback.text} />
          ) : null}

          <SectionCard
            title={t('reportDetailTitle')}
            rightElement={<StatusBadge label={badge.label} tone={badge.tone} />}
          >
            <View style={styles.metaRow}>
              <Text style={styles.metaLabel}>{t('referenceId')}</Text>
              <Text style={styles.metaVal}>
                {(record.backendRecordId || record.localId).slice(0, 8).toUpperCase()}
              </Text>
            </View>
            <View style={styles.metaRow}>
              <Text style={styles.metaLabel}>{t('backendStatus')}</Text>
              <StatusBadge
                label={tDynamic('submissionStatus', backend?.status ?? 'submitted')}
                tone={
                  backend?.status === 'clarification_required'
                    ? 'warning'
                    : backend?.status === 'rejected'
                      ? 'danger'
                      : backend?.status === 'processed'
                        ? 'success'
                        : 'info'
                }
              />
            </View>
            <View style={styles.metaRow}>
              <Text style={styles.metaLabel}>{t('fieldUrgency')}</Text>
              <Text style={styles.metaVal}>{record.urgency.toUpperCase()}</Text>
            </View>
            <View style={styles.metaRow}>
              <Text style={styles.metaLabel}>{t('fieldCity')}</Text>
              <Text style={styles.metaVal}>
                {[record.locality, record.city, record.stateProvince].filter(Boolean).join(', ')}
              </Text>
            </View>
            {record.geoLatitude !== null &&
            record.geoLatitude !== undefined &&
            record.geoLongitude !== null &&
            record.geoLongitude !== undefined ? (
              <View style={styles.metaRow}>
                <Text style={styles.metaLabel}>GPS</Text>
                <Text style={styles.metaVal}>
                  {record.geoLatitude.toFixed(6)}, {record.geoLongitude.toFixed(6)}
                </Text>
              </View>
            ) : null}
            <Text style={styles.bodyCopy}>{record.description}</Text>
          </SectionCard>

          {backend?.status === 'clarification_required' ? (
            <SectionCard title={t('clarificationRequested')}>
              {backend.clarification_request_notes ? (
                <AlertBanner tone="warning" message={backend.clarification_request_notes} />
              ) : null}
              <FormField
                label={t('clarificationResponse')}
                value={clarificationText}
                onChangeText={setClarificationText}
                multiline
                numberOfLines={3}
              />
              <MobileButton
                label={t('respondClarification')}
                loading={sendingClarification}
                disabled={clarificationText.trim().length < 5}
                onPress={() => void handleClarificationSubmit()}
              />
            </SectionCard>
          ) : null}

          {backend?.attachments && backend.attachments.length > 0 ? (
            <SectionCard title={t('attachmentsTitle')}>
              {backend.attachments.map((att) => (
                <View key={att.id} style={styles.attRow}>
                  <View style={styles.attInfo}>
                    <Text style={styles.attName} numberOfLines={1}>
                      {att.file_name}
                    </Text>
                    <Text style={styles.attMeta}>
                      {formatFileSize(att.file_size_bytes)} · {att.attachment_kind}
                    </Text>
                  </View>
                  <StatusBadge label={t('attachmentUploaded')} tone="success" />
                </View>
              ))}
            </SectionCard>
          ) : null}

          {backend?.audit_history && backend.audit_history.length > 0 ? (
            <SectionCard title={t('history')}>
              {backend.audit_history.map((ev) => {
                const readable = humanizeActivityEvent({
                  id: ev.id,
                  sourceCategory: 'reports',
                  rawAction: ev.action,
                  actorName: ev.actor_name,
                  reason: ev.reason,
                  toStatus: ev.to_status,
                  timestamp: ev.created_at,
                });
                return (
                  <View key={ev.id} style={styles.auditRow}>
                    <Text style={styles.auditAction}>
                      {readable.title}
                      {ev.actor_name ? ` · ${ev.actor_name}` : ''}
                    </Text>
                    {ev.reason ? <Text style={styles.auditReason}>{ev.reason}</Text> : null}
                    <Text style={styles.auditTime}>
                      {new Date(ev.created_at).toLocaleString(undefined, {
                        month: 'short',
                        day: 'numeric',
                        hour: 'numeric',
                        minute: '2-digit',
                      })}
                    </Text>
                  </View>
                );
              })}
            </SectionCard>
          ) : null}

          <MobileButton
            label={t('refresh')}
            variant="outline"
            loading={refreshing}
            onPress={() => void handleRefreshSingle()}
          />
        </ScrollView>
      </SafeAreaView>
    );
  }

  // ============================================================================
  // SHARED UNIFIED EDITOR VIEW (CREATE / EDIT DRAFT)
  // ============================================================================
  if (view.kind === 'editor') {
    const editingRecord = view.editingLocalId
      ? reports.find((r) => r.localId === view.editingLocalId) ?? null
      : null;

    return (
      <FieldReportForm
        mode="volunteer"
        editingDraft={editingRecord}
        onBack={() => setView({ kind: 'list' })}
        onDeletedDraft={() => setView({ kind: 'list' })}
        onSubmitted={(submitted) => {
          setDetailFeedback({
            tone: 'success',
            text: t('submittedConfirmation', {
              ref: (submitted.backendRecordId || submitted.localId).slice(0, 8).toUpperCase(),
            }),
          });
          setView({ kind: 'detail', localId: submitted.localId });
        }}
      />
    );
  }

  // ============================================================================
  // LIST VIEW
  // ============================================================================
  const filteredReports = reports.filter((r) => {
    if (filter === 'draft') return r.syncState === 'draft';
    if (filter === 'pending_or_failed') {
      return r.syncState === 'pending_sync' || r.syncState === 'failed_retry';
    }
    if (filter === 'submitted') return r.syncState === 'submitted';
    return true;
  });

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => void onRefreshList()} />
        }
      >
        <View style={styles.listHeader}>
          <Text style={styles.screenTitle}>{t('reportsTitle')}</Text>
          <Text style={styles.noteText}>{t('reportsLocalNote')}</Text>
          <MobileButton
            label={t('actionNewReport')}
            disabled={!user?.canSubmitVolunteerFieldReport}
            onPress={() => setView({ kind: 'editor' })}
          />
        </View>

        {listError ? <AlertBanner tone="danger" message={listError} /> : null}

        <View style={styles.filterRow}>
          {(
            [
              ['all', 'All'],
              ['draft', t('summaryDrafts')],
              ['pending_or_failed', t('summaryFailed')],
              ['submitted', t('summarySubmitted')],
            ] as Array<[FilterTab, string]>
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

        {filteredReports.length === 0 ? (
          <EmptyStateCard
            title={t('reportsTitle')}
            description={t('noReports')}
            actionLabel={user?.canSubmitVolunteerFieldReport ? t('actionNewReport') : undefined}
            onAction={
              user?.canSubmitVolunteerFieldReport ? () => setView({ kind: 'editor' }) : undefined
            }
          />
        ) : (
          filteredReports.map((item) => {
            const badge = syncBadgeProps(item.syncState, t);
            return (
              <SectionCard
                key={item.localId}
                title={item.title || t('editorEdit')}
                subtitle={`${item.locality ? `${item.locality}, ` : ''}${item.city || '—'}, ${item.stateProvince || ''}`}
                rightElement={<StatusBadge label={badge.label} tone={badge.tone} />}
              >
                <Text style={styles.desc} numberOfLines={3}>
                  {item.description || '—'}
                </Text>
                {item.lastError ? <AlertBanner tone="danger" message={item.lastError} /> : null}

                {item.latestBackendSubmission ? (
                  <View style={styles.backendStatusRow}>
                    <Text style={styles.metaLabel}>{t('backendStatus')}:</Text>
                    <StatusBadge
                      label={tDynamic('submissionStatus', item.latestBackendSubmission.status)}
                      tone={
                        item.latestBackendSubmission.status === 'clarification_required'
                          ? 'warning'
                          : item.latestBackendSubmission.status === 'processed'
                            ? 'success'
                            : 'info'
                      }
                    />
                  </View>
                ) : null}

                <View style={styles.cardFooter}>
                  {item.syncState === 'submitted' ? (
                    <MobileButton
                      label={t('reportDetailTitle')}
                      variant="outline"
                      onPress={() => setView({ kind: 'detail', localId: item.localId })}
                    />
                  ) : item.syncState === 'failed_retry' ? (
                    <View style={styles.rowBtns}>
                      <View style={styles.half}>
                        <MobileButton
                          label={t('editorEdit')}
                          variant="outline"
                          onPress={() => setView({ kind: 'editor', editingLocalId: item.localId })}
                        />
                      </View>
                      <View style={styles.half}>
                        <MobileButton
                          label={t('retry')}
                          loading={submitting}
                          disabled={!user?.canSubmitVolunteerFieldReport}
                          onPress={() => {
                            if (item.deliveryUncertain && !item.backendRecordId) {
                              setUncertainResendModal(item);
                            } else {
                              void executeConfirmedSubmit(item.localId, false);
                            }
                          }}
                        />
                      </View>
                    </View>
                  ) : (
                    <MobileButton
                      label={t('editorEdit')}
                      variant="outline"
                      onPress={() => setView({ kind: 'editor', editingLocalId: item.localId })}
                    />
                  )}
                </View>
              </SectionCard>
            );
          })
        )}

        <ConfirmationModal
          visible={Boolean(uncertainResendModal)}
          title={t('uncertainDeliveryTitle')}
          body={t('uncertainDeliveryBody')}
          confirmLabel={t('resendAnyway')}
          cancelLabel={t('cancel')}
          loading={submitting}
          danger
          onCancel={() => setUncertainResendModal(null)}
          onConfirm={() => {
            if (uncertainResendModal) {
              void executeConfirmedSubmit(uncertainResendModal.localId, true);
            }
          }}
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
  listHeader: {
    gap: spacing.sm,
    marginBottom: spacing.sm,
  },
  screenTitle: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  noteText: {
    fontSize: typography.caption,
    color: colors.textMuted,
  },
  backLink: {
    marginBottom: spacing.sm,
    alignSelf: 'flex-start',
  },
  backLinkText: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.primaryDarkText,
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
    fontSize: typography.micro,
    fontWeight: '700',
    color: colors.textSecondary,
  },
  filterTextActive: {
    color: colors.textInverse,
  },
  desc: {
    fontSize: typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
    marginBottom: spacing.sm,
  },
  bodyCopy: {
    fontSize: typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
    marginTop: spacing.sm,
  },
  metaRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.xs,
    paddingVertical: 4,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  metaLabel: {
    fontSize: typography.caption,
    color: colors.textMuted,
    fontWeight: '600',
    flexShrink: 1,
  },
  metaVal: {
    fontSize: typography.caption,
    color: colors.textPrimary,
    fontWeight: '700',
    flexShrink: 1,
    textAlign: 'right',
  },
  backendStatusRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.xs,
    marginBottom: spacing.sm,
  },
  cardFooter: {
    marginTop: spacing.xs,
  },
  rowBtns: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  half: {
    flex: 1,
    minWidth: 110,
  },
  attRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    gap: spacing.xs,
  },
  attInfo: {
    flex: 1,
    minWidth: 0,
    paddingRight: spacing.sm,
  },
  attName: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  attMeta: {
    fontSize: typography.micro,
    color: colors.textMuted,
  },
  auditRow: {
    paddingVertical: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  auditAction: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  auditReason: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  auditTime: {
    fontSize: typography.micro,
    color: colors.textMuted,
    marginTop: 2,
  },
});
