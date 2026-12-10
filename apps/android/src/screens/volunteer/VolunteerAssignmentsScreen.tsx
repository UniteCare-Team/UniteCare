/**
 * Volunteer / NGO Field Worker — Assignments Screen
 *
 * Connected directly to the backend Volunteer Assignments & Availability API:
 * - Lists NGO-dispatched assignments for the authenticated volunteer
 *   (GET /api/v1/me/volunteer-assignments).
 * - Organizes assignments into clear status buckets: Pending, Active, Completed, Declined/Cancelled.
 * - Supports viewing complete details, accepting, declining, updating progress,
 *   attaching completion evidence, and marking completed.
 * - Enforces backend-authoritative availability locking: accepting locks availability OFF;
 *   completing unlocks & restores availability ON when no other active assignments remain.
 * - Also preserves NGO Active Needs commitment updates when the user holds Needs Pool permissions.
 */

import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import {
  ForbiddenError,
  type ActiveNeedItem,
  type AssistanceDeliveryDTO,
  type AssignmentCompletionEvidenceItem,
  type AvailabilityStatusResponse,
  type CollaborationStatus,
  type DeliveryReportedOutcome,
  type DeliveryStatus,
  type VolunteerAssignmentStatus,
  type VolunteerTaskAssignmentDTO,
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
  type BadgeTone,
} from '../../components/MobileUI';
import {
  ExpoAttachmentFileReader,
  formatFileSize,
  pickPhotoFromLibrary,
  pickSupportingDocument,
} from '../../services/attachments';
import { colors, radii, spacing, typography } from '../../theme/tokens';

type AssignmentFilterTab = 'all' | 'pending' | 'active' | 'completed' | 'closed';

function assignmentStatusBadge(status: VolunteerAssignmentStatus): {
  label: string;
  tone: BadgeTone;
} {
  switch (status) {
    case 'pending_acceptance':
      return { label: 'Pending Acceptance', tone: 'info' };
    case 'accepted':
      return { label: 'Accepted', tone: 'primary' };
    case 'in_progress':
      return { label: 'In Progress', tone: 'warning' };
    case 'completed':
      return { label: 'Completed', tone: 'success' };
    case 'declined':
      return { label: 'Declined', tone: 'neutral' };
    case 'cancelled':
      return { label: 'Cancelled', tone: 'danger' };
  }
}

function urgencyTone(urgency: string): BadgeTone {
  if (urgency === 'critical') return 'danger';
  if (urgency === 'high') return 'warning';
  if (urgency === 'medium') return 'info';
  return 'success';
}

function deliveryStatusBadge(status: DeliveryStatus): {
  label: string;
  tone: BadgeTone;
} {
  switch (status) {
    case 'draft':
      return { label: 'Awaiting Dispatch', tone: 'neutral' };
    case 'dispatched':
      return { label: 'Dispatched (In Field)', tone: 'primary' };
    case 'delivered_awaiting_verification':
      return { label: 'Reported — Awaiting Review', tone: 'warning' };
    case 'partially_delivered':
      return { label: 'Partial Delivery Verified', tone: 'info' };
    case 'verified':
      return { label: 'Verified Delivered', tone: 'success' };
    case 'failed':
      return { label: 'Failed Delivery', tone: 'danger' };
    case 'disputed':
      return { label: 'Disputed', tone: 'danger' };
    case 'cancelled':
      return { label: 'Cancelled', tone: 'neutral' };
  }
}

export function VolunteerAssignmentsScreen() {
  const { user, authService, refreshProfile, handleApiError } = useAuth();
  const { t } = useLocale();

  const [assignments, setAssignments] = useState<VolunteerTaskAssignmentDTO[]>([]);
  const [availability, setAvailability] = useState<AvailabilityStatusResponse | null>(null);
  const [filterTab, setFilterTab] = useState<AssignmentFilterTab>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Decline / Progress / Complete local form state
  const [showDeclineBox, setShowDeclineBox] = useState(false);
  const [declineReason, setDeclineReason] = useState('');
  const [showProgressBox, setShowProgressBox] = useState(false);
  const [progressPercentInput, setProgressPercentInput] = useState('');
  const [progressNotesInput, setProgressNotesInput] = useState('');
  const [showCompleteBox, setShowCompleteBox] = useState(false);
  const [completionNotesInput, setCompletionNotesInput] = useState('');
  const [completionEvidence, setCompletionEvidence] = useState<
    AssignmentCompletionEvidenceItem[]
  >([]);

  // Optional NGO Active Needs commitments (for dual-role staff with Needs Pool access)
  const [ngoCommitments, setNgoCommitments] = useState<ActiveNeedItem[]>([]);
  const [editingCommitment, setEditingCommitment] = useState<ActiveNeedItem | null>(null);
  const [nextCollabStatus, setNextCollabStatus] = useState<CollaborationStatus | ''>('');
  const [collabProgressInput, setCollabProgressInput] = useState('');
  const [collabNotesInput, setCollabNotesInput] = useState('');

  // Assigned assistance deliveries (Stage F volunteer reporting & evidence)
  const [myDeliveries, setMyDeliveries] = useState<AssistanceDeliveryDTO[]>([]);
  const [reportingDelivery, setReportingDelivery] = useState<AssistanceDeliveryDTO | null>(null);
  const [deliveryOutcome, setDeliveryOutcome] = useState<DeliveryReportedOutcome>('full');
  const [deliveryQtyInput, setDeliveryQtyInput] = useState('');
  const [deliveryReportNotes, setDeliveryReportNotes] = useState('');

  const loadAll = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError(null);
    try {
      const [res, deliveriesRes] = await Promise.all([
        authService.listMyVolunteerAssignments(),
        authService.listMyDeliveries().catch(() => ({
          items: [],
          total: 0,
          counts_by_status: {},
        })),
      ]);
      setAssignments(res.items ?? []);
      setAvailability(res.availability);
      setMyDeliveries(deliveriesRes.items ?? []);

      if (user.canViewNeedsPool) {
        try {
          const activeNeedsRes = await authService.api.needs.listActive({ limit: 20 });
          setNgoCommitments(activeNeedsRes.items ?? []);
        } catch (err) {
          if (!(err instanceof ForbiddenError) && !handleApiError(err)) {
            // Non-blocking for primary volunteer assignments view
          }
        }
      }
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to load assignments.');
      }
    } finally {
      setLoading(false);
    }
  }, [authService, handleApiError, user]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const resetDetailForms = () => {
    setShowDeclineBox(false);
    setDeclineReason('');
    setShowProgressBox(false);
    setProgressPercentInput('');
    setProgressNotesInput('');
    setShowCompleteBox(false);
    setCompletionNotesInput('');
    setCompletionEvidence([]);
  };

  const handleAccept = async (assignmentId: string) => {
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const res = await authService.acceptMyAssignment(assignmentId);
      setAvailability(res.availability);
      setSuccessMsg(
        'Assignment accepted. Your availability has been automatically turned OFF and locked while you complete this assignment.'
      );
      await Promise.all([loadAll(), refreshProfile()]);
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to accept assignment.');
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleDecline = async (assignmentId: string) => {
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const res = await authService.declineMyAssignment(
        assignmentId,
        declineReason.trim() || null
      );
      setAvailability(res.availability);
      setShowDeclineBox(false);
      setDeclineReason('');
      setSuccessMsg('Assignment declined.');
      await Promise.all([loadAll(), refreshProfile()]);
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to decline assignment.');
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleStartAssignment = async (assignmentId: string) => {
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const res = await authService.updateMyAssignmentProgress(assignmentId, {
        status: 'in_progress',
        progress_percent: 10,
        progress_notes: 'Started field assignment execution.',
      });
      setAvailability(res.availability);
      setSuccessMsg('Assignment started and marked In Progress.');
      await loadAll();
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to start assignment.');
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleUpdateProgress = async (assignmentId: string) => {
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const pct = progressPercentInput.trim() ? Number(progressPercentInput.trim()) : null;
      const res = await authService.updateMyAssignmentProgress(assignmentId, {
        status: 'in_progress',
        progress_percent:
          pct !== null && !Number.isNaN(pct)
            ? Math.max(0, Math.min(100, Math.round(pct)))
            : null,
        progress_notes: progressNotesInput.trim() || null,
      });
      setAvailability(res.availability);
      setShowProgressBox(false);
      setSuccessMsg('Assignment progress updated.');
      await loadAll();
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to update progress.');
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleAttachCompletionEvidence = async (source: 'library' | 'document') => {
    setError(null);
    try {
      const picked =
        source === 'library' ? await pickPhotoFromLibrary() : await pickSupportingDocument();
      if (!picked) return;
      setCompletionEvidence((prev) => [
        ...prev,
        {
          file_name: picked.fileName,
          mime_type: picked.mimeType,
          file_size_bytes: picked.fileSizeBytes,
          caption: 'Assignment completion evidence',
          uploaded_at: new Date().toISOString(),
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to attach evidence file.');
    }
  };

  const handleSubmitDeliveryReport = async (delivery: AssistanceDeliveryDTO) => {
    const qty = Number(deliveryQtyInput);
    if (Number.isNaN(qty) || qty < 0) {
      setError('Enter a valid delivered quantity.');
      return;
    }
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await authService.reportMyDelivery(delivery.id, {
        outcome: deliveryOutcome,
        reported_delivered_quantity: qty,
        report_notes: deliveryReportNotes.trim() || null,
        expected_version: delivery.version,
      });
      setReportingDelivery(null);
      setDeliveryReportNotes('');
      setSuccessMsg(
        updated.status === 'failed'
          ? `Recorded failed delivery report for ${updated.delivery_code}. NGO coordinators have been notified.`
          : `Delivery report submitted for ${updated.delivery_code}. Status is Awaiting Officer Verification before counting toward verified impact.`
      );
      await loadAll();
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to submit delivery report.');
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleUploadDeliveryEvidence = async (
    deliveryId: string,
    source: 'library' | 'document'
  ) => {
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const picked =
        source === 'library' ? await pickPhotoFromLibrary() : await pickSupportingDocument();
      if (!picked) return;
      const contentBase64 = await new ExpoAttachmentFileReader().readBase64(picked.uri);
      await authService.uploadMyDeliveryEvidence(deliveryId, {
        evidence_kind: source === 'library' ? 'photograph' : 'confirmation_document',
        file_name: picked.fileName,
        mime_type: picked.mimeType,
        content_base64: contentBase64,
        caption: 'Volunteer field delivery evidence',
      });
      setSuccessMsg(
        `Uploaded private delivery evidence (${picked.fileName}). An NGO officer must review and verify your delivery.`
      );
      await loadAll();
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to upload delivery evidence.');
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleComplete = async (assignmentId: string) => {
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const res = await authService.completeMyAssignment(assignmentId, {
        completion_notes: completionNotesInput.trim() || null,
        completion_evidence: completionEvidence,
      });
      setAvailability(res.availability);
      setShowCompleteBox(false);
      setCompletionNotesInput('');
      setCompletionEvidence([]);
      setSuccessMsg(
        res.availability.is_locked
          ? `Task completion reported to your NGO coordinator. Availability remains locked because you still have ${res.availability.active_assignments_count} other active assignment(s). Assistance delivery verification is finalized by NGO officers.`
          : res.availability.is_available
            ? 'Task completion reported to your NGO coordinator and availability unlocked. Assistance delivery verification is finalized by NGO officers.'
            : 'Task completion reported to your NGO coordinator and availability unlocked.'
      );
      await Promise.all([loadAll(), refreshProfile()]);
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to complete assignment.');
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleSaveNgoCommitment = async () => {
    if (!editingCommitment) return;
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const parsedPercent = collabProgressInput.trim()
        ? Number(collabProgressInput.trim())
        : null;
      await authService.api.needs.updateCollaboration(
        editingCommitment.need.id,
        editingCommitment.collaboration.id,
        {
          status: (nextCollabStatus || null) as CollaborationStatus | null,
          progress_percent:
            parsedPercent !== null && !Number.isNaN(parsedPercent)
              ? Math.max(0, Math.min(100, Math.round(parsedPercent)))
              : null,
          progress_notes: collabNotesInput.trim() || null,
        }
      );
      setSuccessMsg(t('progressSaved'));
      setEditingCommitment(null);
      await loadAll();
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to update commitment.');
      }
    } finally {
      setActionBusy(false);
    }
  };

  const selectedAssignment = selectedId
    ? assignments.find((a) => a.id === selectedId) ?? null
    : null;

  // ============================================================================
  // DETAIL VIEW
  // ============================================================================
  if (selectedAssignment) {
    const badge = assignmentStatusBadge(selectedAssignment.status);
    const isPending = selectedAssignment.status === 'pending_acceptance';
    const isActive =
      selectedAssignment.status === 'accepted' ||
      selectedAssignment.status === 'in_progress';

    return (
      <SafeAreaView style={styles.safeArea} edges={['top']}>
        <ScrollView
          contentContainerStyle={styles.content}
          refreshControl={
            <RefreshControl refreshing={loading} onRefresh={() => void loadAll()} />
          }
        >
          <Pressable
            accessibilityRole="button"
            onPress={() => {
              resetDetailForms();
              setSelectedId(null);
            }}
            style={styles.backLink}
          >
            <Text style={styles.backLinkText}>← Back to Assignments</Text>
          </Pressable>

          <Text style={styles.screenTitle}>{selectedAssignment.title}</Text>

          <View style={styles.metaRow}>
            <StatusBadge label={badge.label} tone={badge.tone} />
            <StatusBadge
              label={`${selectedAssignment.urgency.toUpperCase()} URGENCY`}
              tone={urgencyTone(selectedAssignment.urgency)}
            />
          </View>

          {error ? <AlertBanner tone="danger" message={error} /> : null}
          {successMsg ? <AlertBanner tone="success" message={successMsg} /> : null}

          {availability?.is_locked ? (
            <AlertBanner
              tone="warning"
              title="Availability Locked"
              message={
                availability.lock_reason ||
                'Availability is temporarily locked while you complete an accepted assignment.'
              }
            />
          ) : null}

          <SectionCard
            title="Assignment Details"
            subtitle={[selectedAssignment.organization_name, selectedAssignment.branch_name]
              .filter(Boolean)
              .join(' · ')}
          >
            <Text style={styles.bodyText}>{selectedAssignment.description}</Text>

            {selectedAssignment.instructions ? (
              <View style={styles.instructionsBox}>
                <Text style={styles.subLabel}>Instructions</Text>
                <Text style={styles.bodyText}>{selectedAssignment.instructions}</Text>
              </View>
            ) : null}

            <DetailLine
              label="Location"
              value={
                [
                  selectedAssignment.location_text,
                  selectedAssignment.city,
                  selectedAssignment.state_province,
                ]
                  .filter(Boolean)
                  .join(', ') || '—'
              }
            />
            {selectedAssignment.scheduled_date ? (
              <DetailLine
                label="Scheduled"
                value={new Date(selectedAssignment.scheduled_date).toLocaleString()}
              />
            ) : null}
            {selectedAssignment.due_at ? (
              <DetailLine
                label="Deadline"
                value={new Date(selectedAssignment.due_at).toLocaleString()}
              />
            ) : null}
            {selectedAssignment.required_skills.length > 0 ? (
              <DetailLine
                label="Required Skills"
                value={selectedAssignment.required_skills.join(', ')}
              />
            ) : null}
            {selectedAssignment.coordinator_name ||
            selectedAssignment.coordinator_phone ||
            selectedAssignment.coordinator_email ? (
              <DetailLine
                label="Coordinator"
                value={[
                  selectedAssignment.coordinator_name,
                  selectedAssignment.coordinator_phone,
                  selectedAssignment.coordinator_email,
                ]
                  .filter(Boolean)
                  .join(' · ')}
              />
            ) : null}
            <DetailLine
              label="Progress"
              value={`${selectedAssignment.progress_percent}%`}
            />
            {selectedAssignment.progress_notes ? (
              <Text style={styles.notesText}>{selectedAssignment.progress_notes}</Text>
            ) : null}
            {selectedAssignment.completion_notes ? (
              <View style={styles.instructionsBox}>
                <Text style={styles.subLabel}>Task Completion Summary</Text>
                <Text style={styles.bodyText}>{selectedAssignment.completion_notes}</Text>
              </View>
            ) : null}
            {selectedAssignment.decline_reason ? (
              <View style={styles.instructionsBox}>
                <Text style={styles.subLabel}>Decline Reason</Text>
                <Text style={styles.bodyText}>{selectedAssignment.decline_reason}</Text>
              </View>
            ) : null}
            {selectedAssignment.cancellation_reason ? (
              <View style={styles.instructionsBox}>
                <Text style={styles.subLabel}>Cancellation Notice</Text>
                <Text style={styles.bodyText}>{selectedAssignment.cancellation_reason}</Text>
              </View>
            ) : null}
            {selectedAssignment.reassignment_reason ? (
              <View style={styles.instructionsBox}>
                <Text style={styles.subLabel}>Reassignment Context</Text>
                <Text style={styles.bodyText}>{selectedAssignment.reassignment_reason}</Text>
              </View>
            ) : null}
          </SectionCard>

          {/* Pending Acceptance Actions */}
          {isPending && !user?.isRestricted ? (
            <SectionCard title="Respond to Assignment">
              <View style={styles.actionStack}>
                <MobileButton
                  label="Accept Assignment"
                  loading={actionBusy}
                  onPress={() => void handleAccept(selectedAssignment.id)}
                />
                {!showDeclineBox ? (
                  <MobileButton
                    label="Decline Assignment"
                    variant="outline"
                    onPress={() => setShowDeclineBox(true)}
                  />
                ) : (
                  <View style={styles.editBox}>
                    <FormField
                      label="Reason for declining (optional)"
                      value={declineReason}
                      onChangeText={setDeclineReason}
                      placeholder="e.g. Unavailable during requested time window"
                      multiline
                      numberOfLines={2}
                    />
                    <View style={styles.editActions}>
                      <View style={styles.half}>
                        <MobileButton
                          label={t('cancel')}
                          variant="outline"
                          onPress={() => setShowDeclineBox(false)}
                        />
                      </View>
                      <View style={styles.half}>
                        <MobileButton
                          label="Confirm Decline"
                          variant="danger"
                          loading={actionBusy}
                          onPress={() => void handleDecline(selectedAssignment.id)}
                        />
                      </View>
                    </View>
                  </View>
                )}
              </View>
            </SectionCard>
          ) : null}

          {/* Active Assignment Actions: Start, Update Progress & Complete */}
          {isActive && !user?.isRestricted ? (
            <SectionCard title="Update or Complete Assignment">
              <View style={styles.actionStack}>
                {selectedAssignment.status === 'accepted' && !showProgressBox && !showCompleteBox ? (
                  <MobileButton
                    label="Start Assignment"
                    loading={actionBusy}
                    onPress={() => void handleStartAssignment(selectedAssignment.id)}
                  />
                ) : null}
                {!showProgressBox ? (
                  <MobileButton
                    label="Update Progress"
                    variant="outline"
                    onPress={() => {
                      setShowCompleteBox(false);
                      setProgressPercentInput(String(selectedAssignment.progress_percent || 0));
                      setProgressNotesInput(selectedAssignment.progress_notes || '');
                      setShowProgressBox(true);
                    }}
                  />
                ) : (
                  <View style={styles.editBox}>
                    <FormField
                      label="Progress Percentage (0 - 100)"
                      value={progressPercentInput}
                      onChangeText={(v) =>
                        setProgressPercentInput(v.replace(/\D/g, '').slice(0, 3))
                      }
                      keyboardType="number-pad"
                    />
                    <FormField
                      label="Progress Notes"
                      value={progressNotesInput}
                      onChangeText={setProgressNotesInput}
                      multiline
                      numberOfLines={3}
                    />
                    <View style={styles.editActions}>
                      <View style={styles.half}>
                        <MobileButton
                          label={t('cancel')}
                          variant="outline"
                          onPress={() => setShowProgressBox(false)}
                        />
                      </View>
                      <View style={styles.half}>
                        <MobileButton
                          label="Save Progress"
                          loading={actionBusy}
                          onPress={() => void handleUpdateProgress(selectedAssignment.id)}
                        />
                      </View>
                    </View>
                  </View>
                )}

                {!showCompleteBox ? (
                  <MobileButton
                    label="Mark Assignment Completed"
                    onPress={() => {
                      setShowProgressBox(false);
                      setShowCompleteBox(true);
                    }}
                  />
                ) : (
                  <View style={styles.editBox}>
                    <FormField
                      label="Completion Summary / Outcome"
                      value={completionNotesInput}
                      onChangeText={setCompletionNotesInput}
                      placeholder="Summarize delivered assistance, turnout, or handover details..."
                      multiline
                      numberOfLines={3}
                    />
                    <View style={styles.evidenceBtnRow}>
                      <Pressable
                        accessibilityRole="button"
                        onPress={() => void handleAttachCompletionEvidence('library')}
                        style={styles.evidenceChip}
                      >
                        <Text style={styles.evidenceChipText}>Attach Photo Proof</Text>
                      </Pressable>
                      <Pressable
                        accessibilityRole="button"
                        onPress={() => void handleAttachCompletionEvidence('document')}
                        style={styles.evidenceChip}
                      >
                        <Text style={styles.evidenceChipText}>Attach Document</Text>
                      </Pressable>
                    </View>
                    {completionEvidence.map((ev, idx) => (
                      <View key={`${ev.file_name}-${idx}`} style={styles.evidenceRow}>
                        <Text style={styles.evidenceName}>
                          {ev.file_name} ({formatFileSize(ev.file_size_bytes)})
                        </Text>
                        <Pressable
                          onPress={() =>
                            setCompletionEvidence((prev) => prev.filter((_, i) => i !== idx))
                          }
                        >
                          <Text style={styles.removeLink}>{t('remove')}</Text>
                        </Pressable>
                      </View>
                    ))}
                    <View style={styles.editActions}>
                      <View style={styles.half}>
                        <MobileButton
                          label={t('cancel')}
                          variant="outline"
                          onPress={() => setShowCompleteBox(false)}
                        />
                      </View>
                      <View style={styles.half}>
                        <MobileButton
                          label="Confirm Complete"
                          loading={actionBusy}
                          onPress={() => void handleComplete(selectedAssignment.id)}
                        />
                      </View>
                    </View>
                  </View>
                )}
              </View>
            </SectionCard>
          ) : null}
        </ScrollView>
      </SafeAreaView>
    );
  }

  // ============================================================================
  // LIST VIEW
  // ============================================================================
  const filteredAssignments = assignments.filter((a) => {
    if (filterTab === 'pending') return a.status === 'pending_acceptance';
    if (filterTab === 'active') return a.status === 'accepted' || a.status === 'in_progress';
    if (filterTab === 'completed') return a.status === 'completed';
    if (filterTab === 'closed') return a.status === 'declined' || a.status === 'cancelled';
    return true;
  });

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={loading} onRefresh={() => void loadAll()} />
        }
      >
        <Text style={styles.screenTitle}>{t('assignmentsTitle')}</Text>

        {error ? <AlertBanner tone="danger" message={error} /> : null}
        {successMsg ? <AlertBanner tone="success" message={successMsg} /> : null}

        {availability ? (
          <AlertBanner
            tone={availability.is_locked ? 'warning' : availability.is_available ? 'success' : 'info'}
            title={
              availability.is_locked
                ? 'Availability Locked (Active Assignment)'
                : availability.is_available
                  ? 'Availability: Available'
                  : 'Availability: Unavailable'
            }
            message={
              availability.is_locked
                ? availability.lock_reason ||
                  'Availability is temporarily locked while you complete an accepted assignment.'
                : availability.is_available
                  ? 'You are ready to receive new NGO assignments.'
                  : 'Toggle availability ON from Home or Profile when ready for new assignments.'
            }
          />
        ) : null}

        <ChipSelector
          selected={filterTab}
          onSelect={setFilterTab}
          options={[
            { value: 'all', label: `All (${assignments.length})` },
            {
              value: 'pending',
              label: `Pending (${assignments.filter((a) => a.status === 'pending_acceptance').length})`,
            },
            {
              value: 'active',
              label: `Active (${assignments.filter((a) => a.status === 'accepted' || a.status === 'in_progress').length})`,
            },
            {
              value: 'completed',
              label: `Completed (${assignments.filter((a) => a.status === 'completed').length})`,
            },
            {
              value: 'closed',
              label: `Closed (${assignments.filter((a) => a.status === 'declined' || a.status === 'cancelled').length})`,
            },
          ]}
        />

        {filteredAssignments.length === 0 && !loading ? (
          <EmptyStateCard
            title="No Assignments in This View"
            description="Assignments dispatched to you by your NGO coordinators will appear here. Pull down to refresh."
          />
        ) : (
          filteredAssignments.map((item) => {
            const badge = assignmentStatusBadge(item.status);
            return (
              <SectionCard
                key={item.id}
                title={item.title}
                subtitle={[item.organization_name, item.branch_name, item.location_text || item.city]
                  .filter(Boolean)
                  .join(' · ')}
                rightElement={
                  <StatusBadge
                    label={item.urgency.toUpperCase()}
                    tone={urgencyTone(item.urgency)}
                  />
                }
              >
                <Text style={styles.bodyText} numberOfLines={3}>
                  {item.description}
                </Text>
                <View style={styles.metaRow}>
                  <StatusBadge label={badge.label} tone={badge.tone} />
                  {item.required_skills.slice(0, 3).map((sk) => (
                    <StatusBadge key={sk} label={sk} tone="neutral" />
                  ))}
                </View>
                {item.due_at ? (
                  <Text style={styles.deadlineText}>
                    Due: {new Date(item.due_at).toLocaleDateString()}
                  </Text>
                ) : null}
                <View style={styles.editTrigger}>
                  <MobileButton
                    label={
                      item.status === 'pending_acceptance'
                        ? 'Review & Respond'
                        : 'Open Assignment'
                    }
                    variant={item.status === 'pending_acceptance' ? 'primary' : 'outline'}
                    onPress={() => {
                      resetDetailForms();
                      setSelectedId(item.id);
                    }}
                  />
                </View>
              </SectionCard>
            );
          })
        )}

        {/* Assigned Assistance Deliveries Section (Stage F Volunteer Reporting) */}
        {myDeliveries.length > 0 ? (
          <View style={styles.ngoSection}>
            <Text style={styles.sectionHeading}>Assigned Assistance Deliveries</Text>
            {myDeliveries.map((dlv) => {
              const dlvBadge = deliveryStatusBadge(dlv.status);
              const isReportingThis = reportingDelivery?.id === dlv.id;
              return (
                <SectionCard
                  key={dlv.id}
                  title={`${dlv.delivery_code} · ${dlv.resource_name}`}
                  subtitle={`${dlv.need_title || dlv.need_id} · Expected: ${dlv.expected_quantity} ${dlv.unit}`}
                  rightElement={<StatusBadge label={dlvBadge.label} tone={dlvBadge.tone} />}
                >
                  <Text style={styles.bodyText}>
                    Dispatched: {dlv.dispatched_quantity} {dlv.unit}
                    {dlv.reported_delivered_quantity != null
                      ? ` · Reported: ${dlv.reported_delivered_quantity} ${dlv.unit}`
                      : ''}
                    {dlv.verified_delivered_quantity > 0
                      ? ` · Verified: ${dlv.verified_delivered_quantity} ${dlv.unit}`
                      : ''}
                  </Text>
                  {dlv.additional_evidence_requested && dlv.evidence_request_note ? (
                    <AlertBanner
                      tone="warning"
                      message={`Officer requested additional evidence: ${dlv.evidence_request_note}`}
                    />
                  ) : null}
                  {dlv.status === 'delivered_awaiting_verification' ? (
                    <Text style={styles.deadlineText}>
                      Awaiting independent NGO officer verification before counting toward impact.
                    </Text>
                  ) : null}
                  {dlv.can_upload_evidence && !user?.isRestricted ? (
                    <View style={styles.evidenceBtnRow}>
                      <Pressable
                        accessibilityRole="button"
                        onPress={() => void handleUploadDeliveryEvidence(dlv.id, 'library')}
                        style={styles.evidenceChip}
                      >
                        <Text style={styles.evidenceChipText}>Attach Photo Evidence</Text>
                      </Pressable>
                      <Pressable
                        accessibilityRole="button"
                        onPress={() => void handleUploadDeliveryEvidence(dlv.id, 'document')}
                        style={styles.evidenceChip}
                      >
                        <Text style={styles.evidenceChipText}>Attach Receipt PDF</Text>
                      </Pressable>
                    </View>
                  ) : null}
                  {dlv.can_report && !isReportingThis && !user?.isRestricted ? (
                    <MobileButton
                      label="Report Delivery Outcome"
                      onPress={() => {
                        setReportingDelivery(dlv);
                        setDeliveryOutcome('full');
                        setDeliveryQtyInput(String(dlv.dispatched_quantity));
                        setDeliveryReportNotes('');
                      }}
                    />
                  ) : null}
                  {isReportingThis ? (
                    <View style={styles.editBox}>
                      <ChipSelector
                        label="Delivery Outcome"
                        selected={deliveryOutcome}
                        onSelect={(val) => {
                          setDeliveryOutcome(val);
                          if (val === 'failed') setDeliveryQtyInput('0');
                        }}
                        options={[
                          { value: 'full', label: 'Full Delivery' },
                          { value: 'partial', label: 'Partial Delivery' },
                          { value: 'failed', label: 'Failed Delivery' },
                        ]}
                      />
                      <FormField
                        label={`Delivered Quantity (${dlv.unit})`}
                        value={deliveryQtyInput}
                        onChangeText={setDeliveryQtyInput}
                        keyboardType="numeric"
                      />
                      <FormField
                        label="Delivery Outcome Notes (no beneficiary PII)"
                        value={deliveryReportNotes}
                        onChangeText={setDeliveryReportNotes}
                        multiline
                        numberOfLines={2}
                      />
                      <View style={styles.editActions}>
                        <View style={styles.half}>
                          <MobileButton
                            label={t('cancel')}
                            variant="outline"
                            onPress={() => setReportingDelivery(null)}
                          />
                        </View>
                        <View style={styles.half}>
                          <MobileButton
                            label="Submit Report"
                            loading={actionBusy}
                            onPress={() => void handleSubmitDeliveryReport(dlv)}
                          />
                        </View>
                      </View>
                    </View>
                  ) : null}
                </SectionCard>
              );
            })}
          </View>
        ) : null}

        {/* Secondary NGO Active Commitments Section for Dual-Role Officers/Staff */}
        {ngoCommitments.length > 0 ? (
          <View style={styles.ngoSection}>
            <Text style={styles.sectionHeading}>{t('ngoActiveNeedsTitle')}</Text>
            {ngoCommitments.map((entry) => {
              const isEditing =
                editingCommitment?.collaboration.id === entry.collaboration.id;
              return (
                <SectionCard
                  key={entry.collaboration.id}
                  title={entry.need.title}
                  subtitle={`${entry.need.locality ? `${entry.need.locality}, ` : ''}${entry.need.city}, ${entry.need.state_province}`}
                  rightElement={
                    <StatusBadge
                      label={entry.need.urgency.toUpperCase()}
                      tone={urgencyTone(entry.need.urgency)}
                    />
                  }
                >
                  <Text style={styles.bodyText}>{entry.need.description}</Text>
                  <View style={styles.metaRow}>
                    <StatusBadge
                      label={t('contributionStatus', { status: entry.collaboration.status })}
                      tone="primary"
                    />
                  </View>
                  {entry.can_update_collaboration && !isEditing && !user?.isRestricted ? (
                    <MobileButton
                      label={t('updateProgress')}
                      variant="outline"
                      onPress={() => {
                        setEditingCommitment(entry);
                        setNextCollabStatus(entry.allowed_next_statuses[0] ?? '');
                        setCollabProgressInput(
                          entry.collaboration.progress_percent != null
                            ? String(entry.collaboration.progress_percent)
                            : ''
                        );
                        setCollabNotesInput(entry.collaboration.progress_notes ?? '');
                      }}
                    />
                  ) : null}
                  {isEditing ? (
                    <View style={styles.editBox}>
                      {entry.allowed_next_statuses.length > 0 ? (
                        <ChipSelector
                          label={t('nextStatus')}
                          selected={
                            (nextCollabStatus ||
                              entry.allowed_next_statuses[0]) as CollaborationStatus
                          }
                          onSelect={(val) => setNextCollabStatus(val)}
                          options={entry.allowed_next_statuses.map((st) => ({
                            value: st,
                            label: st.replace(/_/g, ' '),
                          }))}
                        />
                      ) : null}
                      <FormField
                        label={t('progressPercent', { percent: collabProgressInput || '0' })}
                        value={collabProgressInput}
                        onChangeText={(v) =>
                          setCollabProgressInput(v.replace(/\D/g, '').slice(0, 3))
                        }
                        keyboardType="number-pad"
                        placeholder="0 - 100"
                      />
                      <FormField
                        label={t('progressNotes')}
                        value={collabNotesInput}
                        onChangeText={setCollabNotesInput}
                        multiline
                        numberOfLines={3}
                      />
                      <View style={styles.editActions}>
                        <View style={styles.half}>
                          <MobileButton
                            label={t('cancel')}
                            variant="outline"
                            onPress={() => setEditingCommitment(null)}
                          />
                        </View>
                        <View style={styles.half}>
                          <MobileButton
                            label={t('save')}
                            loading={actionBusy}
                            onPress={() => void handleSaveNgoCommitment()}
                          />
                        </View>
                      </View>
                    </View>
                  ) : null}
                </SectionCard>
              );
            })}
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

function DetailLine({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.detailLine}>
      <Text style={styles.detailLabel}>{label}</Text>
      <Text style={styles.detailValue}>{value}</Text>
    </View>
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
  backLink: {
    minHeight: 40,
    justifyContent: 'center',
    alignSelf: 'flex-start',
    marginBottom: spacing.xs,
  },
  backLinkText: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.primaryDarkText,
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
  subLabel: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: 4,
  },
  instructionsBox: {
    backgroundColor: colors.surfaceMuted,
    padding: spacing.sm,
    borderRadius: radii.sm,
    marginBottom: spacing.sm,
  },
  detailLine: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    gap: spacing.sm,
    paddingVertical: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  detailLabel: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    fontWeight: '600',
    minWidth: 88,
    flexShrink: 1,
  },
  detailValue: {
    fontSize: typography.body,
    color: colors.textPrimary,
    fontWeight: '600',
    textAlign: 'right',
    flex: 1,
    minWidth: 140,
    flexShrink: 1,
  },
  metaRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
    marginBottom: spacing.sm,
  },
  deadlineText: {
    fontSize: typography.caption,
    color: colors.textMuted,
    marginBottom: spacing.sm,
  },
  notesText: {
    fontSize: typography.caption,
    color: colors.textPrimary,
    backgroundColor: colors.surfaceMuted,
    padding: spacing.sm,
    borderRadius: radii.sm,
    marginTop: spacing.xs,
  },
  actionStack: {
    gap: spacing.sm,
  },
  editTrigger: {
    marginTop: spacing.xs,
  },
  editBox: {
    marginTop: spacing.sm,
    paddingTop: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  editActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  half: {
    flex: 1,
    minWidth: 110,
  },
  evidenceBtnRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginBottom: spacing.sm,
  },
  evidenceChip: {
    minHeight: 38,
    paddingHorizontal: spacing.md,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
    justifyContent: 'center',
  },
  evidenceChipText: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.primaryDarkText,
  },
  evidenceRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  evidenceName: {
    fontSize: typography.caption,
    color: colors.textPrimary,
    flex: 1,
  },
  removeLink: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.danger,
  },
  ngoSection: {
    marginTop: spacing.lg,
  },
});
