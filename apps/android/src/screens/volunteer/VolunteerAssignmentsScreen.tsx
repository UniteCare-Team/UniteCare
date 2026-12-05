/**
 * Volunteer / NGO Field Worker — Assignments Screen
 *
 * Strictly backed by existing backend APIs:
 * - For users with backend-authorized NGO Needs read access (e.g. dual-role Needs Officer /
 *   Branch Admin + Volunteer), lists genuine active NGO commitments from GET /api/v1/needs/active
 *   and allows permitted collaboration progress updates via PATCH /api/v1/needs/{id}/collaborations/{cid}.
 * - For standard volunteers where dedicated volunteer assignment/shift APIs do not yet exist
 *   on the backend, renders an honest empty state — never fabricates assignments or metrics.
 */

import React, { useCallback, useEffect, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import {
  ForbiddenError,
  type ActiveNeedItem,
  type CollaborationStatus,
} from '@unitecare/api-client';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import {
  AlertBanner,
  ChipSelector,
  EmptyStateCard,
  FormField,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../../components/MobileUI';
import { colors, radii, spacing, typography } from '../../theme/tokens';

export function VolunteerAssignmentsScreen() {
  const { user, authService, handleApiError } = useAuth();
  const { t } = useLocale();

  const [items, setItems] = useState<ActiveNeedItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [editingItem, setEditingItem] = useState<ActiveNeedItem | null>(null);
  const [nextStatus, setNextStatus] = useState<CollaborationStatus | ''>('');
  const [progressInput, setProgressInput] = useState('');
  const [notesInput, setNotesInput] = useState('');
  const [saving, setSaving] = useState(false);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadAssignments = useCallback(async () => {
    if (!user) return;
    if (!user.canViewNeedsPool) {
      setUnavailable(true);
      setItems([]);
      return;
    }

    setLoading(true);
    setError(null);
    setUnavailable(false);
    try {
      const res = await authService.api.needs.listActive({ limit: 30 });
      setItems(res.items ?? []);
    } catch (err) {
      if (handleApiError(err)) return;
      if (err instanceof ForbiddenError) {
        setUnavailable(true);
        setItems([]);
      } else {
        setError(err instanceof Error ? err.message : 'Unable to load active commitments.');
      }
    } finally {
      setLoading(false);
    }
  }, [authService.api.needs, handleApiError, user]);

  useEffect(() => {
    void loadAssignments();
  }, [loadAssignments]);

  const handleSaveProgress = async () => {
    if (!editingItem) return;
    setSaving(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const parsedPercent = progressInput.trim() ? Number(progressInput.trim()) : null;
      await authService.api.needs.updateCollaboration(
        editingItem.need.id,
        editingItem.collaboration.id,
        {
          status: (nextStatus || null) as CollaborationStatus | null,
          progress_percent:
            parsedPercent !== null && !Number.isNaN(parsedPercent)
              ? Math.max(0, Math.min(100, Math.round(parsedPercent)))
              : null,
          progress_notes: notesInput.trim() || null,
        }
      );
      setSuccessMsg(t('progressSaved'));
      setEditingItem(null);
      await loadAssignments();
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to update progress.');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={loading} onRefresh={() => void loadAssignments()} />
        }
      >
        <Text style={styles.screenTitle}>{t('assignmentsTitle')}</Text>

        {error ? <AlertBanner tone="danger" message={error} /> : null}
        {successMsg ? <AlertBanner tone="success" message={successMsg} /> : null}

        {unavailable ? (
          <EmptyStateCard
            title={t('assignmentsUnavailableTitle')}
            description={t('assignmentsUnavailableBody')}
          />
        ) : items.length === 0 && !loading ? (
          <EmptyStateCard
            title={t('assignmentsTitle')}
            description={t('assignmentsEmptyHome')}
          />
        ) : (
          <View>
            <Text style={styles.sectionHeading}>{t('ngoActiveNeedsTitle')}</Text>
            {items.map((entry) => {
              const isEditing = editingItem?.collaboration.id === entry.collaboration.id;
              return (
                <SectionCard
                  key={entry.collaboration.id}
                  title={entry.need.title}
                  subtitle={`${entry.need.locality ? `${entry.need.locality}, ` : ''}${entry.need.city}, ${entry.need.state_province}`}
                  rightElement={
                    <StatusBadge
                      label={entry.need.urgency.toUpperCase()}
                      tone={
                        entry.need.urgency === 'critical'
                          ? 'danger'
                          : entry.need.urgency === 'high'
                            ? 'warning'
                            : 'info'
                      }
                    />
                  }
                >
                  <Text style={styles.bodyText}>{entry.need.description}</Text>
                  <View style={styles.metaRow}>
                    <StatusBadge
                      label={t('contributionStatus', { status: entry.collaboration.status })}
                      tone="primary"
                    />
                    {entry.collaboration.progress_percent !== null &&
                    entry.collaboration.progress_percent !== undefined ? (
                      <StatusBadge
                        label={t('progressPercent', {
                          percent: entry.collaboration.progress_percent,
                        })}
                        tone="success"
                      />
                    ) : null}
                  </View>

                  {entry.collaboration.progress_notes ? (
                    <Text style={styles.notesText}>{entry.collaboration.progress_notes}</Text>
                  ) : null}

                  {entry.can_update_collaboration && !isEditing && !user?.isRestricted ? (
                    <View style={styles.editTrigger}>
                      <MobileButton
                        label={t('updateProgress')}
                        variant="outline"
                        onPress={() => {
                          setEditingItem(entry);
                          setNextStatus(entry.allowed_next_statuses[0] ?? '');
                          setProgressInput(
                            entry.collaboration.progress_percent !== null &&
                              entry.collaboration.progress_percent !== undefined
                              ? String(entry.collaboration.progress_percent)
                              : ''
                          );
                          setNotesInput(entry.collaboration.progress_notes ?? '');
                        }}
                      />
                    </View>
                  ) : null}

                  {isEditing ? (
                    <View style={styles.editBox}>
                      {entry.allowed_next_statuses.length > 0 ? (
                        <ChipSelector
                          label={t('nextStatus')}
                          selected={(nextStatus || entry.allowed_next_statuses[0]) as CollaborationStatus}
                          onSelect={(val) => setNextStatus(val)}
                          options={entry.allowed_next_statuses.map((st) => ({
                            value: st,
                            label: st.replace(/_/g, ' '),
                          }))}
                        />
                      ) : null}
                      <FormField
                        label={t('progressPercent', { percent: progressInput || '0' })}
                        value={progressInput}
                        onChangeText={(v) => setProgressInput(v.replace(/\D/g, '').slice(0, 3))}
                        keyboardType="number-pad"
                        placeholder="0 - 100"
                      />
                      <FormField
                        label={t('progressNotes')}
                        value={notesInput}
                        onChangeText={setNotesInput}
                        multiline
                        numberOfLines={3}
                      />
                      <View style={styles.editActions}>
                        <View style={styles.half}>
                          <MobileButton
                            label={t('cancel')}
                            variant="outline"
                            onPress={() => setEditingItem(null)}
                          />
                        </View>
                        <View style={styles.half}>
                          <MobileButton
                            label={t('save')}
                            loading={saving}
                            onPress={() => void handleSaveProgress()}
                          />
                        </View>
                      </View>
                    </View>
                  ) : null}
                </SectionCard>
              );
            })}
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
  },
  screenTitle: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.md,
  },
  sectionHeading: {
    fontSize: typography.subheading,
    fontWeight: '700',
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  bodyText: {
    fontSize: typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
    marginBottom: spacing.sm,
  },
  metaRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
    marginBottom: spacing.sm,
  },
  notesText: {
    fontSize: typography.caption,
    color: colors.textPrimary,
    backgroundColor: colors.surfaceMuted,
    padding: spacing.sm,
    borderRadius: radii.sm,
    marginBottom: spacing.sm,
  },
  editTrigger: {
    marginTop: spacing.xs,
  },
  editBox: {
    marginTop: spacing.md,
    paddingTop: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  editActions: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  half: {
    flex: 1,
  },
});
