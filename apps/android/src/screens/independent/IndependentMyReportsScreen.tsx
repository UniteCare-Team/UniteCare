/**
 * Independent Social Worker / Field Reporter — My Reports Screen
 *
 * Shows local drafts, pending syncs, failed/retry items, and confirmed submitted
 * community need reports. Preserves all content on failure and prevents duplicate
 * submissions on retry.
 */

import React, { useCallback, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import { useReports } from '../../context/ReportsContext';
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
import type { LocalFieldReportRecord, LocalSyncState } from '../../services/offlineReports';
import { colors, spacing, typography } from '../../theme/tokens';

export interface IndependentMyReportsScreenProps {
  onEditDraft: (draft: LocalFieldReportRecord) => void;
  onCreateNew: () => void;
}

function badgeFor(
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

export function IndependentMyReportsScreen({
  onEditDraft,
  onCreateNew,
}: IndependentMyReportsScreenProps) {
  const { user } = useAuth();
  const { getByTrack, submitReport, deleteDraft, refreshAllSubmitted, respondNeedInquiry } =
    useReports();
  const { t } = useLocale();

  const [refreshing, setRefreshing] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [uncertainItem, setUncertainItem] = useState<LocalFieldReportRecord | null>(null);
  const [deleteItem, setDeleteItem] = useState<LocalFieldReportRecord | null>(null);
  const [inquiryReplyId, setInquiryReplyId] = useState<string | null>(null);
  const [inquiryReplyText, setInquiryReplyText] = useState('');
  const [inquiryReplyErr, setInquiryReplyErr] = useState<string | null>(null);

  const reports = getByTrack('independent_need_report');

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await refreshAllSubmitted('independent_need_report');
    } finally {
      setRefreshing(false);
    }
  }, [refreshAllSubmitted]);

  const handleRetry = async (item: LocalFieldReportRecord, acknowledge = false) => {
    if (item.deliveryUncertain && !item.backendRecordId && !acknowledge) {
      setUncertainItem(item);
      return;
    }
    setBusyId(item.localId);
    try {
      await submitReport(item.localId, {
        humanConfirmed: true,
        acknowledgePossibleDuplicate: acknowledge,
      });
      setUncertainItem(null);
    } catch {
      setUncertainItem(null);
    } finally {
      setBusyId(null);
    }
  };

  const handleReplyInquiry = async (item: LocalFieldReportRecord) => {
    const trimmed = inquiryReplyText.trim();
    if (trimmed.length < 5) {
      setInquiryReplyErr('Please enter at least 5 characters responding to the NGO inquiry.');
      return;
    }
    setInquiryReplyErr(null);
    setBusyId(item.localId);
    try {
      await respondNeedInquiry(item.localId, { response_message: trimmed });
      setInquiryReplyId(null);
      setInquiryReplyText('');
    } catch (err) {
      setInquiryReplyErr(
        err instanceof Error ? err.message : 'Unable to send inquiry response right now.'
      );
    } finally {
      setBusyId(null);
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
        <Text style={styles.screenTitle}>{t('myReportsTitle')}</Text>
        <Text style={styles.noteText}>{t('reportsLocalNote')}</Text>

        {reports.length === 0 ? (
          <EmptyStateCard
            title={t('myReportsTitle')}
            description={t('noReports')}
            actionLabel={user?.canSubmitIndependentNeed ? t('actionReportNeed') : undefined}
            onAction={user?.canSubmitIndependentNeed ? onCreateNew : undefined}
          />
        ) : (
          reports.map((item) => {
            const badge = badgeFor(item.syncState, t);
            const handleReplyInquiry = async (item: LocalFieldReportRecord) => {
    const trimmed = inquiryReplyText.trim();
    if (trimmed.length < 5) {
      setInquiryReplyErr('Please enter at least 5 characters responding to the NGO inquiry.');
      return;
    }
    setInquiryReplyErr(null);
    setBusyId(item.localId);
    try {
      await respondNeedInquiry(item.localId, { response_message: trimmed });
      setInquiryReplyId(null);
      setInquiryReplyText('');
    } catch (err) {
      setInquiryReplyErr(
        err instanceof Error ? err.message : 'Unable to send inquiry response right now.'
      );
    } finally {
      setBusyId(null);
    }
  };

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

                {item.backendRecordId ? (
                  <View style={styles.statusMetaBlock}>
                    <Text style={styles.meta}>
                      {t('referenceId')}: {item.backendRecordId.slice(0, 8).toUpperCase()} ·{' '}
                      {item.distributionMode === 'specific_ngo'
                        ? `Target NGO: ${item.targetOrganizationName || 'Selected NGO'}`
                        : 'All Eligible NGOs'}
                    </Text>
                    {item.latestBackendNeed ? (
                      <View style={styles.badgeRow}>
                        <StatusBadge
                          label={
                            item.latestBackendNeed.verification_status === 'verified'
                              ? 'Verified'
                              : item.latestBackendNeed.verification_status === 'rejected'
                                ? 'Rejected'
                                : item.latestBackendNeed.verification_status === 'inquiry_requested'
                                  ? 'Inquiry Requested'
                                  : item.latestBackendNeed.verification_status ===
                                      'under_verification'
                                    ? 'Under Review'
                                    : 'Pending Verification'
                          }
                          tone={
                            item.latestBackendNeed.verification_status === 'verified'
                              ? 'success'
                              : item.latestBackendNeed.verification_status === 'rejected'
                                ? 'danger'
                                : 'warning'
                          }
                        />
                        {item.latestBackendNeed.occupancy_label ? (
                          <StatusBadge
                            label={item.latestBackendNeed.occupancy_label}
                            tone="info"
                          />
                        ) : null}
                      </View>
                    ) : null}
                    {item.latestBackendNeed?.inquiry_message ? (
                      <AlertBanner
                        tone="warning"
                        message={`NGO Inquiry${
                          item.latestBackendNeed.inquiry_requested_by_organization_name
                            ? ` (${item.latestBackendNeed.inquiry_requested_by_organization_name})`
                            : ''
                        }: ${item.latestBackendNeed.inquiry_message}`}
                      />
                    ) : null}
                    {item.latestBackendNeed?.inquiry_response ? (
                      <AlertBanner
                        tone="success"
                        message={`Your response: ${item.latestBackendNeed.inquiry_response}`}
                      />
                    ) : null}
                    {item.latestBackendNeed?.verification_status === 'inquiry_requested' ? (
                      inquiryReplyId === item.localId ? (
                        <View style={styles.inquiryReplyBox}>
                          {inquiryReplyErr ? (
                            <AlertBanner tone="danger" message={inquiryReplyErr} />
                          ) : null}
                          <FormField
                            label="Respond to NGO Inquiry"
                            value={inquiryReplyText}
                            onChangeText={setInquiryReplyText}
                            placeholder="Share location clarifications, victim details, or verification info..."
                            multiline
                          />
                          <View style={styles.rowBtns}>
                            <View style={styles.half}>
                              <MobileButton
                                label={t('cancel')}
                                variant="outline"
                                onPress={() => {
                                  setInquiryReplyId(null);
                                  setInquiryReplyErr(null);
                                }}
                              />
                            </View>
                            <View style={styles.half}>
                              <MobileButton
                                label="Send Response"
                                loading={busyId === item.localId}
                                onPress={() => void handleReplyInquiry(item)}
                              />
                            </View>
                          </View>
                        </View>
                      ) : (
                        <MobileButton
                          label="Reply to Inquiry"
                          variant="secondary"
                          onPress={() => {
                            setInquiryReplyId(item.localId);
                            setInquiryReplyText(item.latestBackendNeed?.inquiry_response || '');
                            setInquiryReplyErr(null);
                          }}
                        />
                      )
                    ) : null}
                    {item.latestBackendNeed?.rejection_reason ? (
                      <AlertBanner
                        tone="warning"
                        message={`Rejection reason: ${item.latestBackendNeed.rejection_reason}`}
                      />
                    ) : null}
                  </View>
                ) : null}

                {item.lastError ? <AlertBanner tone="danger" message={item.lastError} /> : null}

                {item.liveRefreshUnavailableReason ? (
                  <Text style={styles.subtleNote}>
                    {t('liveStatusUnavailable', { reason: item.liveRefreshUnavailableReason })}
                  </Text>
                ) : null}

                {item.syncState !== 'submitted' ? (
                  <View style={styles.rowBtns}>
                    <View style={styles.half}>
                      <MobileButton
                        label={t('editorEdit')}
                        variant="outline"
                        onPress={() => onEditDraft(item)}
                      />
                    </View>
                    {item.syncState === 'failed_retry' ? (
                      <View style={styles.half}>
                        <MobileButton
                          label={t('retry')}
                          loading={busyId === item.localId}
                          disabled={!user?.canSubmitIndependentNeed}
                          onPress={() => void handleRetry(item, false)}
                        />
                      </View>
                    ) : (
                      <View style={styles.half}>
                        <MobileButton
                          label={t('deleteDraft')}
                          variant="danger"
                          onPress={() => setDeleteItem(item)}
                        />
                      </View>
                    )}
                  </View>
                ) : (
                  <Text style={styles.subtleNote}>{t('officialStatusNote')}</Text>
                )}
              </SectionCard>
            );
          })
        )}

        <ConfirmationModal
          visible={Boolean(uncertainItem)}
          title={t('uncertainDeliveryTitle')}
          body={t('uncertainDeliveryBody')}
          confirmLabel={t('resendAnyway')}
          cancelLabel={t('cancel')}
          danger
          loading={Boolean(busyId)}
          onCancel={() => setUncertainItem(null)}
          onConfirm={() => {
            if (uncertainItem) void handleRetry(uncertainItem, true);
          }}
        />

        <ConfirmationModal
          visible={Boolean(deleteItem)}
          title={t('deleteDraft')}
          body={t('confirmDeleteDraft')}
          confirmLabel={t('deleteDraft')}
          cancelLabel={t('cancel')}
          danger
          onCancel={() => setDeleteItem(null)}
          onConfirm={() => {
            if (deleteItem) {
              void deleteDraft(deleteItem.localId).then(() => setDeleteItem(null));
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
  desc: {
    fontSize: typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
    marginBottom: spacing.sm,
  },
  meta: {
    fontSize: typography.caption,
    fontWeight: '600',
    color: colors.primaryDarkText,
    marginBottom: spacing.xs,
  },
  statusMetaBlock: {
    gap: spacing.xs,
    marginBottom: spacing.xs,
  },
  inquiryReplyBox: {
    marginTop: spacing.xs,
    padding: spacing.sm,
    borderRadius: 8,
    backgroundColor: colors.surface,
    gap: spacing.xs,
  },
  badgeRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
  },
  subtleNote: {
    fontSize: typography.micro,
    color: colors.textMuted,
    marginTop: spacing.xs,
    lineHeight: 16,
  },
  rowBtns: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
  half: {
    flex: 1,
    minWidth: 110,
  },
});
