/**
 * Volunteer / NGO Field Worker — Field Reports Screen
 *
 * Implements the complete offline-capable field-report workflow:
 * - Local draft creation, editing, and deletion
 * - Private evidence attachments (camera / gallery / PDF) uploaded ONLY on explicit submission
 * - Beneficiary privacy & anonymization guardrail
 * - Explicit human confirmation modal before submitting to POST /api/v1/needs-officer/submissions
 * - Draft / Pending Sync / Submitted / Failed-Retry states with duplicate-safe retry
 * - Live backend status refresh (GET /api/v1/needs-officer/submissions/{id}) and
 *   interactive clarification response (POST .../actions/respond-clarification)
 */

import React, { useCallback, useEffect, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import type { NeedCategory, NeedUrgency } from '@unitecare/api-client';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import { useReports } from '../../context/ReportsContext';
import {
  AlertBanner,
  ChipSelector,
  ConfirmationModal,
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
  pickPhotoFromCamera,
  pickPhotoFromLibrary,
  pickSupportingDocument,
} from '../../services/attachments';
import {
  detectPotentialBeneficiaryPii,
  NEED_CATEGORY_OPTIONS,
  NEED_URGENCY_OPTIONS,
  validateDraftForSubmission,
  type LocalFieldReportRecord,
  type LocalReportAttachment,
  type LocalSyncState,
} from '../../services/offlineReports';
import { tDynamic } from '../../localization/i18n';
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
    saveDraft,
    deleteDraft,
    submitReport,
    refreshReport,
    refreshAllSubmitted,
    respondClarification,
    extractIntake,
  } = useReports();
  const { t } = useLocale();

  const [view, setView] = useState<ViewMode>({ kind: 'list' });
  const [filter, setFilter] = useState<FilterTab>('all');
  const [refreshing, setRefreshing] = useState(false);

  // Editor form state (Agreed 8-section volunteer submission form)
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState<NeedCategory>('food_and_nutrition');
  const [urgency, setUrgency] = useState<NeedUrgency>('medium');
  const [locality, setLocality] = useState('');
  const [pinCode, setPinCode] = useState('');
  const [wardOrGp, setWardOrGp] = useState('');
  const [landmark, setLandmark] = useState('');
  const [city, setCity] = useState('');
  const [district, setDistrict] = useState('');
  const [stateProvince, setStateProvince] = useState('');
  const [addressLine, setAddressLine] = useState('');
  const [branchId, setBranchId] = useState<string | null>(null);
  const [contactName, setContactName] = useState('');
  const [contactPhone, setContactPhone] = useState('');
  const [contactEmail, setContactEmail] = useState('');
  const [peopleCount, setPeopleCount] = useState('');
  const [familiesCount, setFamiliesCount] = useState('');
  const [beneficiaryFamilyInfo, setBeneficiaryFamilyInfo] = useState('');
  const [sourceOfInfo, setSourceOfInfo] = useState('');
  const [additionalFeedback, setAdditionalFeedback] = useState('');
  const [additionalNotes, setAdditionalNotes] = useState('');
  const [attachments, setAttachments] = useState<LocalReportAttachment[]>([]);

  // AI-assisted document/image/notes intake state
  const [intakeNotesInput, setIntakeNotesInput] = useState('');
  const [extractingIntake, setExtractingIntake] = useState(false);
  const [intakeUncertainFields, setIntakeUncertainFields] = useState<string[]>([]);
  const [intakeMissingFields, setIntakeMissingFields] = useState<string[]>([]);
  const [intakeWarnings, setIntakeWarnings] = useState<string[]>([]);
  const [intakeProvenance, setIntakeProvenance] = useState<Record<string, unknown> | null>(null);

  const [editorError, setEditorError] = useState<string | null>(null);
  const [editorSuccess, setEditorSuccess] = useState<string | null>(null);
  const [savingDraft, setSavingDraft] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const [pendingSubmitLocalId, setPendingSubmitLocalId] = useState<string | null>(null);
  const [uncertainResendModal, setUncertainResendModal] = useState<LocalFieldReportRecord | null>(
    null
  );

  // Detail clarification reply state
  const [clarificationText, setClarificationText] = useState('');
  const [sendingClarification, setSendingClarification] = useState(false);
  const [detailFeedback, setDetailFeedback] = useState<{
    tone: 'success' | 'danger';
    text: string;
  } | null>(null);

  const reports = getByTrack('volunteer_field_submission');
  const branches = user?.membership.accessibleBranches ?? [];
  const defaultBranch = user?.membership.homeBranch ?? branches[0] ?? null;

  const resetEditorForNew = useCallback(() => {
    setTitle('');
    setDescription('');
    setCategory('food_and_nutrition');
    setUrgency('medium');
    setLocality('');
    setPinCode('');
    setWardOrGp('');
    setLandmark('');
    setCity(defaultBranch?.city || user?.membership.organizationCity || '');
    setDistrict('');
    setStateProvince(defaultBranch?.state_province || user?.membership.organizationState || '');
    setAddressLine('');
    setBranchId(defaultBranch?.id ?? null);
    setContactName('');
    setContactPhone('');
    setContactEmail('');
    setPeopleCount('');
    setFamiliesCount('');
    setBeneficiaryFamilyInfo('');
    setSourceOfInfo('');
    setAdditionalFeedback('');
    setAdditionalNotes('');
    setAttachments([]);
    setIntakeNotesInput('');
    setIntakeUncertainFields([]);
    setIntakeMissingFields([]);
    setIntakeWarnings([]);
    setIntakeProvenance(null);
    setEditorError(null);
    setEditorSuccess(null);
    setView({ kind: 'editor' });
  }, [defaultBranch, user?.membership.organizationCity, user?.membership.organizationState]);

  const openEditorForDraft = (record: LocalFieldReportRecord) => {
    setTitle(record.title);
    setDescription(record.description);
    setCategory(record.category);
    setUrgency(record.urgency);
    setLocality(record.locality);
    setPinCode(record.pinCode ?? '');
    setWardOrGp(record.wardOrGp ?? '');
    setLandmark(record.landmark ?? '');
    setCity(record.city);
    setDistrict(record.district);
    setStateProvince(record.stateProvince);
    setAddressLine(record.addressLine ?? '');
    setBranchId(record.branchId ?? defaultBranch?.id ?? null);
    setContactName(record.beneficiaryContactName ?? '');
    setContactPhone(record.beneficiaryContactPhone ?? '');
    setContactEmail(record.beneficiaryContactEmail ?? '');
    setPeopleCount(
      record.affectedPeopleCount !== null && record.affectedPeopleCount !== undefined
        ? String(record.affectedPeopleCount)
        : ''
    );
    setFamiliesCount(
      record.affectedFamiliesCount !== null && record.affectedFamiliesCount !== undefined
        ? String(record.affectedFamiliesCount)
        : ''
    );
    setBeneficiaryFamilyInfo(record.beneficiaryFamilyInfo ?? '');
    setSourceOfInfo(record.sourceOfInformation ?? '');
    setAdditionalFeedback(record.additionalFeedback ?? '');
    setAdditionalNotes(record.additionalNotes ?? '');
    setAttachments(record.attachments ?? []);
    setIntakeProvenance(record.intakeProvenance ?? null);
    setIntakeUncertainFields([]);
    setIntakeMissingFields([]);
    setIntakeWarnings([]);
    setEditorError(record.lastError ?? null);
    setEditorSuccess(null);
    setView({ kind: 'editor', editingLocalId: record.localId });
  };

  useEffect(() => {
    if (openNewTrigger && openNewTrigger > 0) {
      resetEditorForNew();
    }
  }, [openNewTrigger, resetEditorForNew]);

  const onRefreshList = useCallback(async () => {
    setRefreshing(true);
    try {
      await refreshAllSubmitted('volunteer_field_submission');
    } finally {
      setRefreshing(false);
    }
  }, [refreshAllSubmitted]);

  const applyExtractedFields = (res: {
    suggested_fields: Record<string, unknown>;
    uncertain_fields: string[];
    missing_fields: string[];
    warnings: string[];
    intake_provenance: Record<string, unknown>;
  }) => {
    const sf = res.suggested_fields || {};
    if (typeof sf.title === 'string' && sf.title) setTitle(sf.title);
    if (typeof sf.description === 'string' && sf.description) setDescription(sf.description);
    if (typeof sf.locality === 'string' && sf.locality) setLocality(sf.locality);
    if (typeof sf.pin_code === 'string' && sf.pin_code) setPinCode(sf.pin_code);
    if (typeof sf.ward_or_gp === 'string' && sf.ward_or_gp) setWardOrGp(sf.ward_or_gp);
    if (typeof sf.landmark === 'string' && sf.landmark) setLandmark(sf.landmark);
    if (typeof sf.address_line === 'string' && sf.address_line) setAddressLine(sf.address_line);
    if (typeof sf.city === 'string' && sf.city) setCity(sf.city);
    if (typeof sf.district === 'string' && sf.district) setDistrict(sf.district);
    if (typeof sf.state_province === 'string' && sf.state_province)
      setStateProvince(sf.state_province);
    if (typeof sf.category === 'string' && sf.category) setCategory(sf.category as NeedCategory);
    if (typeof sf.urgency === 'string' && sf.urgency) setUrgency(sf.urgency as NeedUrgency);
    if (typeof sf.beneficiary_contact_name === 'string' && sf.beneficiary_contact_name)
      setContactName(sf.beneficiary_contact_name);
    if (typeof sf.beneficiary_contact_phone === 'string' && sf.beneficiary_contact_phone)
      setContactPhone(sf.beneficiary_contact_phone);
    if (typeof sf.beneficiary_contact_email === 'string' && sf.beneficiary_contact_email)
      setContactEmail(sf.beneficiary_contact_email);
    if (typeof sf.affected_families_count === 'number')
      setFamiliesCount(String(sf.affected_families_count));
    if (typeof sf.affected_people_count === 'number')
      setPeopleCount(String(sf.affected_people_count));
    if (typeof sf.beneficiary_family_info === 'string' && sf.beneficiary_family_info)
      setBeneficiaryFamilyInfo(sf.beneficiary_family_info);
    if (typeof sf.additional_feedback === 'string' && sf.additional_feedback)
      setAdditionalFeedback(sf.additional_feedback);

    setIntakeUncertainFields(res.uncertain_fields || []);
    setIntakeMissingFields(res.missing_fields || []);
    setIntakeWarnings(res.warnings || []);
    setIntakeProvenance(res.intake_provenance || null);
  };

  const handleExtractFromNotes = async () => {
    if (!intakeNotesInput.trim()) {
      setEditorError('Paste survey notes or field text before extracting.');
      return;
    }
    setEditorError(null);
    setEditorSuccess(null);
    setExtractingIntake(true);
    try {
      const res = await extractIntake({ raw_text: intakeNotesInput.trim() });
      applyExtractedFields(res);
      setEditorSuccess(
        'Fields populated from notes. Review highlighted uncertain/missing fields before submitting.'
      );
    } catch (err) {
      setEditorError(
        err instanceof Error ? err.message : 'Unable to extract fields from survey notes.'
      );
    } finally {
      setExtractingIntake(false);
    }
  };

  const handleExtractFromFile = async (kind: 'camera' | 'library' | 'document') => {
    setEditorError(null);
    setEditorSuccess(null);
    setExtractingIntake(true);
    try {
      const picked =
        kind === 'camera'
          ? await pickPhotoFromCamera()
          : kind === 'library'
            ? await pickPhotoFromLibrary()
            : await pickSupportingDocument();
      if (!picked) return;

      // Always preserve the original uploaded evidence attachment
      const localAttachment: LocalReportAttachment = {
        localId: `att-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
        uri: picked.uri,
        fileName: picked.fileName,
        mimeType: picked.mimeType,
        fileSizeBytes: picked.fileSizeBytes,
        attachmentKind: 'form_document',
        uploadStatus: 'pending',
      };
      setAttachments((prev) => [...prev, localAttachment]);

      const reader = new ExpoAttachmentFileReader();
      const base64 = await reader.readBase64(picked.uri);
      const res = await extractIntake({
        file_name: picked.fileName,
        mime_type: picked.mimeType,
        file_content_base64: base64,
        raw_text: intakeNotesInput.trim() || null,
      });
      applyExtractedFields(res);
      setEditorSuccess(
        `Evidence "${picked.fileName}" attached. Review extracted fields and confirm before submitting.`
      );
    } catch (err) {
      setEditorError(
        err instanceof Error ? err.message : 'Unable to extract fields from uploaded document.'
      );
    } finally {
      setExtractingIntake(false);
    }
  };

  const persistCurrentDraft = async (): Promise<LocalFieldReportRecord> => {
    const selectedBranch = branches.find((b) => b.id === branchId) ?? null;
    const parsedPeople = peopleCount.trim() ? parseInt(peopleCount.trim(), 10) : null;
    const parsedFamilies = familiesCount.trim() ? parseInt(familiesCount.trim(), 10) : null;

    const finalProvenance = intakeProvenance
      ? {
          ...intakeProvenance,
          volunteer_reviewed: true,
          final_submitted_values: {
            title: title.trim(),
            locality: locality.trim() || null,
            pin_code: pinCode.trim() || null,
            ward_or_gp: wardOrGp.trim() || null,
            landmark: landmark.trim() || null,
            urgency,
            category,
            affected_families_count: Number.isNaN(parsedFamilies) ? null : parsedFamilies,
            affected_people_count: Number.isNaN(parsedPeople) ? null : parsedPeople,
          },
        }
      : null;

    return saveDraft({
      localId: view.kind === 'editor' ? view.editingLocalId : undefined,
      track: 'volunteer_field_submission',
      title,
      description,
      category,
      urgency,
      locality,
      pinCode,
      wardOrGp,
      landmark,
      city,
      district,
      stateProvince,
      countryCode: 'IN',
      branchId: selectedBranch?.id ?? branchId ?? null,
      branchName: selectedBranch?.name ?? null,
      addressLine,
      affectedPeopleCount: Number.isNaN(parsedPeople) ? null : parsedPeople,
      affectedFamiliesCount: Number.isNaN(parsedFamilies) ? null : parsedFamilies,
      beneficiaryFamilyInfo,
      beneficiaryContactName: contactName,
      beneficiaryContactPhone: contactPhone,
      beneficiaryContactEmail: contactEmail,
      sourceOfInformation: sourceOfInfo,
      additionalNotes,
      additionalFeedback,
      intakeProvenance: finalProvenance,
      attachments,
    });
  };

  const handleSaveDraft = async () => {
    setEditorError(null);
    setEditorSuccess(null);
    setSavingDraft(true);
    try {
      const saved = await persistCurrentDraft();
      setView({ kind: 'editor', editingLocalId: saved.localId });
      setEditorSuccess(t('draftSaved'));
    } catch (err) {
      setEditorError(err instanceof Error ? err.message : 'Unable to save draft.');
    } finally {
      setSavingDraft(false);
    }
  };

  const handleReviewBeforeSubmit = async () => {
    setEditorError(null);
    setEditorSuccess(null);
    const saved = await persistCurrentDraft();
    setView({ kind: 'editor', editingLocalId: saved.localId });

    const issues = validateDraftForSubmission(saved);
    if (issues.length > 0) {
      setEditorError(issues.map((i) => i.message).join(' '));
      return;
    }

    setPendingSubmitLocalId(saved.localId);
    setConfirmOpen(true);
  };

  const executeConfirmedSubmit = async (
    localId: string,
    acknowledgePossibleDuplicate = false
  ) => {
    setSubmitting(true);
    setEditorError(null);
    try {
      const submitted = await submitReport(localId, {
        humanConfirmed: true,
        acknowledgePossibleDuplicate,
      });
      setConfirmOpen(false);
      setUncertainResendModal(null);
      setDetailFeedback({
        tone: 'success',
        text: t('submittedConfirmation', {
          ref: (submitted.backendRecordId || submitted.localId).slice(0, 8).toUpperCase(),
        }),
      });
      setView({ kind: 'detail', localId: submitted.localId });
    } catch (err) {
      setConfirmOpen(false);
      setUncertainResendModal(null);
      setEditorError(
        err instanceof Error ? err.message : 'Submission failed. Draft preserved on device.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleAttach = async (kind: 'camera' | 'library' | 'document') => {
    setEditorError(null);
    try {
      const picked =
        kind === 'camera'
          ? await pickPhotoFromCamera()
          : kind === 'library'
            ? await pickPhotoFromLibrary()
            : await pickSupportingDocument();
      if (!picked) return;
      const localAttachment: LocalReportAttachment = {
        localId: `att-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
        uri: picked.uri,
        fileName: picked.fileName,
        mimeType: picked.mimeType,
        fileSizeBytes: picked.fileSizeBytes,
        attachmentKind: picked.attachmentKind,
        uploadStatus: 'pending',
      };
      setAttachments((prev) => [...prev, localAttachment]);
    } catch (err) {
      setEditorError(err instanceof Error ? err.message : 'Unable to attach file.');
    }
  };

  const handleDeleteCurrentDraft = async () => {
    if (view.kind !== 'editor' || !view.editingLocalId) return;
    await deleteDraft(view.editingLocalId);
    setDeleteConfirmOpen(false);
    setView({ kind: 'list' });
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
          <View style={styles.badgeRow}>
            <StatusBadge label={badge.label} tone={badge.tone} />
            {backend ? (
              <StatusBadge
                label={tDynamic('submissionStatus_', backend.status)}
                tone={
                  backend.status === 'processed'
                    ? 'success'
                    : backend.status === 'clarification_required'
                      ? 'warning'
                      : backend.status === 'rejected'
                        ? 'danger'
                        : 'info'
                }
              />
            ) : null}
          </View>

          {detailFeedback ? (
            <AlertBanner tone={detailFeedback.tone} message={detailFeedback.text} />
          ) : null}

          <SectionCard title={t('reportDetailTitle')}>
            {record.backendRecordId ? (
              <Text style={styles.metaLine}>
                {t('referenceId')}: {record.backendRecordId.slice(0, 8).toUpperCase()}
              </Text>
            ) : null}
            {record.submittedAt ? (
              <Text style={styles.metaLine}>
                {t('submittedAt', { date: new Date(record.submittedAt).toLocaleString() })}
              </Text>
            ) : null}
            <Text style={styles.metaLine}>
              {record.locality ? `${record.locality}, ` : ''}
              {record.city}, {record.stateProvince}
            </Text>
            <Text style={styles.bodyCopy}>{record.description}</Text>
            <Text style={styles.subtleNote}>{t('officialStatusNote')}</Text>
          </SectionCard>

          {backend?.review_notes ? (
            <SectionCard title={t('reviewNotes')}>
              <Text style={styles.bodyCopy}>{backend.review_notes}</Text>
            </SectionCard>
          ) : null}

          {backend?.linked_need_title ? (
            <AlertBanner
              tone="info"
              message={t('linkedNeed', { title: backend.linked_need_title })}
            />
          ) : null}

          {backend?.status === 'clarification_required' ? (
            <SectionCard title={t('clarificationRequested')}>
              <Text style={styles.clarificationBox}>
                {backend.clarification_request_notes || t('clarificationRequested')}
              </Text>
              <FormField
                label={t('clarificationResponse')}
                value={clarificationText}
                onChangeText={setClarificationText}
                multiline
                numberOfLines={3}
                editable={!user?.isRestricted}
              />
              <MobileButton
                label={t('respondClarification')}
                loading={sendingClarification}
                disabled={Boolean(user?.isRestricted) || clarificationText.trim().length < 5}
                onPress={() => void handleClarificationSubmit()}
              />
            </SectionCard>
          ) : null}

          {backend?.attachments && backend.attachments.length > 0 ? (
            <SectionCard title={t('attachmentsTitle')}>
              {backend.attachments.map((att) => (
                <View key={att.id} style={styles.attRow}>
                  <View style={styles.attInfo}>
                    <Text style={styles.attName}>{att.file_name}</Text>
                    <Text style={styles.attMeta}>
                      {formatFileSize(att.file_size_bytes)} · {att.attachment_kind.replace(/_/g, ' ')}
                    </Text>
                  </View>
                  <StatusBadge label={t('attachmentUploaded')} tone="success" />
                </View>
              ))}
            </SectionCard>
          ) : null}

          {backend?.audit_history && backend.audit_history.length > 0 ? (
            <SectionCard title={t('history')}>
              {backend.audit_history.map((ev) => (
                <View key={ev.id} style={styles.auditRow}>
                  <Text style={styles.auditAction}>
                    {ev.action.replace(/\./g, ' · ')} ({ev.actor_name})
                  </Text>
                  {ev.reason ? <Text style={styles.auditReason}>{ev.reason}</Text> : null}
                  <Text style={styles.auditTime}>
                    {new Date(ev.created_at).toLocaleString()}
                  </Text>
                </View>
              ))}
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
  // EDITOR VIEW (CREATE / EDIT DRAFT)
  // ============================================================================
  if (view.kind === 'editor') {
    const piiWarning = detectPotentialBeneficiaryPii(`${title} ${description}`);
    const existingRecord = view.editingLocalId
      ? reports.find((r) => r.localId === view.editingLocalId)
      : undefined;
    const isParentAlreadyCreated = Boolean(existingRecord?.backendRecordId);

    return (
      <SafeAreaView style={styles.safeArea} edges={['top']}>
        <KeyboardAvoidingView
          style={styles.flex}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <ScrollView
            contentContainerStyle={styles.content}
            keyboardShouldPersistTaps="handled"
          >
            <Pressable
              accessibilityRole="button"
              onPress={() => setView({ kind: 'list' })}
              style={styles.backLink}
            >
              <Text style={styles.backLinkText}>← {t('back')}</Text>
            </Pressable>

            <Text style={styles.screenTitle}>
              {view.editingLocalId ? t('editorEdit') : t('editorNewVolunteer')}
            </Text>

            <AlertBanner tone="info" message={t('privacyVolunteer')} />

            {editorError ? <AlertBanner tone="danger" message={editorError} /> : null}
            {editorSuccess ? <AlertBanner tone="success" message={editorSuccess} /> : null}
            {piiWarning.detected ? (
              <AlertBanner
                tone="warning"
                title={t('piiWarningTitle')}
                message={piiWarning.reasons.join(' ')}
              />
            ) : null}

            {/* AI-Assisted Document, Image & Notes Intake */}
            {!isParentAlreadyCreated ? (
              <SectionCard
                title="AI-Assisted Survey Intake (Optional)"
                subtitle="Scan a form, upload a photo/PDF, or paste field notes. Extracted fields are always editable and require your confirmation."
              >
                <FormField
                  label="Paste Survey Notes / Field Text"
                  value={intakeNotesInput}
                  onChangeText={setIntakeNotesInput}
                  placeholder="Paste messy field notes or survey text here..."
                  multiline
                  numberOfLines={3}
                  editable={!extractingIntake}
                />
                <View style={styles.attachBtnRow}>
                  <Pressable
                    accessibilityRole="button"
                    disabled={extractingIntake}
                    onPress={() => void handleExtractFromNotes()}
                    style={styles.attachChip}
                  >
                    <Text style={styles.attachChipText}>
                      {extractingIntake ? 'Extracting...' : 'Extract from Notes'}
                    </Text>
                  </Pressable>
                  <Pressable
                    accessibilityRole="button"
                    disabled={extractingIntake}
                    onPress={() => void handleExtractFromFile('camera')}
                    style={styles.attachChip}
                  >
                    <Text style={styles.attachChipText}>Scan Form Photo</Text>
                  </Pressable>
                  <Pressable
                    accessibilityRole="button"
                    disabled={extractingIntake}
                    onPress={() => void handleExtractFromFile('document')}
                    style={styles.attachChip}
                  >
                    <Text style={styles.attachChipText}>Upload PDF / Doc</Text>
                  </Pressable>
                </View>
                {intakeWarnings.length > 0 ? (
                  <AlertBanner
                    tone="warning"
                    title="Review Extracted Information"
                    message={intakeWarnings.join(' ')}
                  />
                ) : null}
                {intakeUncertainFields.length > 0 || intakeMissingFields.length > 0 ? (
                  <AlertBanner
                    tone="info"
                    title="Confirmation Needed"
                    message={[
                      intakeUncertainFields.length > 0
                        ? `Please verify: ${intakeUncertainFields.map((f) => f.replace(/_/g, ' ')).join(', ')}.`
                        : '',
                      intakeMissingFields.length > 0
                        ? `Missing fields: ${intakeMissingFields.map((f) => f.replace(/_/g, ' ')).join(', ')}.`
                        : '',
                    ]
                      .filter(Boolean)
                      .join(' ')}
                  />
                ) : null}
              </SectionCard>
            ) : null}

            {/* Sections 1, 2, 4, 5: Title, Description, Urgency, Category */}
            <SectionCard title="1. Core Need Report">
              <FormField
                label="Title *"
                value={title}
                onChangeText={setTitle}
                helperText={
                  intakeUncertainFields.includes('title')
                    ? 'Extracted — please verify title accuracy'
                    : undefined
                }
                editable={!isParentAlreadyCreated}
                maxLength={200}
              />
              <FormField
                label="Description *"
                value={description}
                onChangeText={setDescription}
                helperText={t('fieldDescriptionHint')}
                multiline
                numberOfLines={4}
                editable={!isParentAlreadyCreated}
                maxLength={5000}
              />
              <ChipSelector
                label="Urgency *"
                selected={urgency}
                onSelect={setUrgency}
                disabled={isParentAlreadyCreated}
                options={NEED_URGENCY_OPTIONS}
              />
              <ChipSelector
                label="Category / Need Domain *"
                selected={category}
                onSelect={setCategory}
                disabled={isParentAlreadyCreated}
                options={NEED_CATEGORY_OPTIONS}
              />
              {branches.length > 0 ? (
                <ChipSelector
                  label={t('fieldBranch')}
                  selected={branchId ?? branches[0].id}
                  onSelect={(val) => setBranchId(val)}
                  disabled={isParentAlreadyCreated || branches.length === 1}
                  options={branches.map((b) => ({
                    value: b.id,
                    label: `${b.name} (${b.branch_code})`,
                  }))}
                />
              ) : null}
            </SectionCard>

            {/* Section 3: Location */}
            <SectionCard
              title="2. Location Details"
              subtitle="Provide PIN code, locality, ward/GP, and landmark for accurate matching."
            >
              <FormField
                label="Locality *"
                value={locality}
                onChangeText={setLocality}
                placeholder="e.g. Salt Lake Sector II / Bhowanipore"
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="PIN Code"
                value={pinCode}
                onChangeText={(v) => setPinCode(v.replace(/\D/g, '').slice(0, 6))}
                placeholder="6-digit PIN code"
                keyboardType="number-pad"
                editable={!isParentAlreadyCreated}
                maxLength={6}
              />
              <FormField
                label="Ward / Area / GP"
                value={wardOrGp}
                onChangeText={setWardOrGp}
                placeholder="Ward number or Gram Panchayat"
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="Landmark"
                value={landmark}
                onChangeText={setLandmark}
                placeholder="Nearby clinic, school, bazaar, or junction"
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="Address or Location Description"
                value={addressLine}
                onChangeText={setAddressLine}
                multiline
                numberOfLines={2}
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="City / Town *"
                value={city}
                onChangeText={setCity}
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="District"
                value={district}
                onChangeText={setDistrict}
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="State / Province *"
                value={stateProvince}
                onChangeText={setStateProvince}
                editable={!isParentAlreadyCreated}
              />
            </SectionCard>

            {/* Section 6: Contact Details (Private NGO-Only) */}
            <SectionCard
              title="3. Contact Details (Private — NGO Only)"
              subtitle="Protected field contact information. Never exposed publicly or sent to external AI."
            >
              <FormField
                label="Contact Person Name (Optional)"
                value={contactName}
                onChangeText={setContactName}
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="Contact Phone (Optional)"
                value={contactPhone}
                onChangeText={setContactPhone}
                keyboardType="phone-pad"
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="Contact Email (Optional)"
                value={contactEmail}
                onChangeText={setContactEmail}
                keyboardType="email-address"
                autoCapitalize="none"
                editable={!isParentAlreadyCreated}
              />
            </SectionCard>

            {/* Section 8: Beneficiary and Family Information */}
            <SectionCard
              title="4. Beneficiary & Family Information"
              subtitle="Enter verified counts only. Leave blank if uncertain."
            >
              <FormField
                label="Affected Families (Optional)"
                value={familiesCount}
                onChangeText={(v) => setFamiliesCount(v.replace(/\D/g, ''))}
                keyboardType="number-pad"
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="Affected People / Beneficiaries (Optional)"
                value={peopleCount}
                onChangeText={(v) => setPeopleCount(v.replace(/\D/g, ''))}
                keyboardType="number-pad"
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="Beneficiary & Family Details (Non-PII)"
                value={beneficiaryFamilyInfo}
                onChangeText={setBeneficiaryFamilyInfo}
                placeholder="e.g. Elderly diabetic patients, infants needing formula, daily-wage households"
                multiline
                numberOfLines={3}
                editable={!isParentAlreadyCreated}
              />
            </SectionCard>

            {/* Section 7: Additional Information / Feedback */}
            <SectionCard title="5. Additional Information / Feedback">
              <FormField
                label="Source of Information (Optional)"
                value={sourceOfInfo}
                onChangeText={setSourceOfInfo}
                placeholder="e.g. Field visit, community leader, clinic staff"
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label="Additional Information / Feedback (Optional)"
                value={additionalFeedback}
                onChangeText={setAdditionalFeedback}
                placeholder="Access constraints, delivery timing, or follow-up observations"
                multiline
                numberOfLines={3}
                editable={!isParentAlreadyCreated}
              />
              <FormField
                label={t('fieldNotes')}
                value={additionalNotes}
                onChangeText={setAdditionalNotes}
                multiline
                numberOfLines={2}
                editable={!isParentAlreadyCreated}
              />
            </SectionCard>

            <SectionCard title={t('attachmentsTitle')} subtitle={t('attachmentsHint')}>
              <View style={styles.attachBtnRow}>
                <Pressable
                  accessibilityRole="button"
                  onPress={() => void handleAttach('camera')}
                  style={styles.attachChip}
                >
                  <Text style={styles.attachChipText}>{t('attachCamera')}</Text>
                </Pressable>
                <Pressable
                  accessibilityRole="button"
                  onPress={() => void handleAttach('library')}
                  style={styles.attachChip}
                >
                  <Text style={styles.attachChipText}>{t('attachLibrary')}</Text>
                </Pressable>
                <Pressable
                  accessibilityRole="button"
                  onPress={() => void handleAttach('document')}
                  style={styles.attachChip}
                >
                  <Text style={styles.attachChipText}>{t('attachDocument')}</Text>
                </Pressable>
              </View>

              {attachments.map((att) => (
                <View key={att.localId} style={styles.attRow}>
                  <View style={styles.attInfo}>
                    <Text style={styles.attName}>{att.fileName}</Text>
                    <Text style={styles.attMeta}>
                      {formatFileSize(att.fileSizeBytes)} · {att.mimeType}
                    </Text>
                    {att.lastError ? (
                      <Text style={styles.attError}>{att.lastError}</Text>
                    ) : null}
                  </View>
                  <View style={styles.attRight}>
                    <StatusBadge
                      label={
                        att.uploadStatus === 'uploaded'
                          ? t('attachmentUploaded')
                          : att.uploadStatus === 'failed'
                            ? t('attachmentFailed')
                            : t('attachmentPending')
                      }
                      tone={
                        att.uploadStatus === 'uploaded'
                          ? 'success'
                          : att.uploadStatus === 'failed'
                            ? 'danger'
                            : 'neutral'
                      }
                    />
                    {att.uploadStatus !== 'uploaded' ? (
                      <Pressable
                        accessibilityRole="button"
                        onPress={() =>
                          setAttachments((prev) =>
                            prev.filter((item) => item.localId !== att.localId)
                          )
                        }
                      >
                        <Text style={styles.removeLink}>{t('remove')}</Text>
                      </Pressable>
                    ) : null}
                  </View>
                </View>
              ))}
            </SectionCard>

            <View style={styles.editorActions}>
              <MobileButton
                label={t('saveDraft')}
                variant="outline"
                loading={savingDraft}
                onPress={() => void handleSaveDraft()}
              />
              <MobileButton
                label={t('reviewAndSubmit')}
                disabled={!user?.canSubmitVolunteerFieldReport}
                loading={submitting}
                onPress={() => void handleReviewBeforeSubmit()}
              />
              {view.editingLocalId && !isParentAlreadyCreated ? (
                <MobileButton
                  label={t('deleteDraft')}
                  variant="danger"
                  onPress={() => setDeleteConfirmOpen(true)}
                />
              ) : null}
            </View>
          </ScrollView>
        </KeyboardAvoidingView>

        <ConfirmationModal
          visible={confirmOpen}
          title={t('confirmSubmitTitle')}
          body={t('confirmSubmitVolunteer', {
            title: title.trim(),
            org: user?.membership.organizationName || 'NGO',
            count: attachments.filter((a) => a.uploadStatus !== 'uploaded').length,
          })}
          checkboxLabel={t('confirmSubmitHuman')}
          confirmLabel={submitting ? t('submitting') : t('submitNow')}
          cancelLabel={t('cancel')}
          loading={submitting}
          onCancel={() => setConfirmOpen(false)}
          onConfirm={() => {
            if (pendingSubmitLocalId) {
              void executeConfirmedSubmit(pendingSubmitLocalId, false);
            }
          }}
        />

        <ConfirmationModal
          visible={deleteConfirmOpen}
          title={t('deleteDraft')}
          body={t('confirmDeleteDraft')}
          confirmLabel={t('deleteDraft')}
          cancelLabel={t('cancel')}
          danger
          onCancel={() => setDeleteConfirmOpen(false)}
          onConfirm={() => void handleDeleteCurrentDraft()}
        />
      </SafeAreaView>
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
          <MobileButton
            label={t('actionNewReport')}
            disabled={!user?.canSubmitVolunteerFieldReport}
            onPress={resetEditorForNew}
          />
        </View>

        <Text style={styles.noteText}>{t('reportsLocalNote')}</Text>

        <ChipSelector
          selected={filter}
          onSelect={setFilter}
          options={[
            { value: 'all', label: `All (${reports.length})` },
            {
              value: 'draft',
              label: `${t('summaryDrafts')} (${reports.filter((r) => r.syncState === 'draft').length})`,
            },
            {
              value: 'pending_or_failed',
              label: `${t('summaryFailed')} (${
                reports.filter(
                  (r) => r.syncState === 'failed_retry' || r.syncState === 'pending_sync'
                ).length
              })`,
            },
            {
              value: 'submitted',
              label: `${t('summarySubmitted')} (${reports.filter((r) => r.syncState === 'submitted').length})`,
            },
          ]}
        />

        {filteredReports.length === 0 ? (
          <EmptyStateCard
            title={t('reportsTitle')}
            description={t('noReports')}
            actionLabel={user?.canSubmitVolunteerFieldReport ? t('actionNewReport') : undefined}
            onAction={user?.canSubmitVolunteerFieldReport ? resetEditorForNew : undefined}
          />
        ) : (
          filteredReports.map((item) => {
            const badge = syncBadgeProps(item.syncState, t);
            return (
              <SectionCard
                key={item.localId}
                title={item.title || t('editorEdit')}
                subtitle={`${item.locality ? `${item.locality}, ` : ''}${item.city || '—'}`}
                rightElement={<StatusBadge label={badge.label} tone={badge.tone} />}
              >
                <Text style={styles.cardDesc} numberOfLines={2}>
                  {item.description || '—'}
                </Text>

                {item.lastError ? (
                  <AlertBanner tone="danger" message={item.lastError} />
                ) : null}

                {item.syncState === 'submitted' && item.latestBackendSubmission ? (
                  <View style={styles.badgeRow}>
                    <StatusBadge
                      label={tDynamic('submissionStatus_', item.latestBackendSubmission.status)}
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
                          onPress={() => openEditorForDraft(item)}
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
                      onPress={() => openEditorForDraft(item)}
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
  flex: {
    flex: 1,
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
    marginBottom: spacing.md,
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
  badgeRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
    marginBottom: spacing.md,
  },
  metaLine: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginBottom: 4,
  },
  bodyCopy: {
    fontSize: typography.body,
    color: colors.textPrimary,
    lineHeight: 21,
    marginTop: spacing.xs,
  },
  subtleNote: {
    fontSize: typography.micro,
    color: colors.textMuted,
    marginTop: spacing.md,
    lineHeight: 16,
  },
  clarificationBox: {
    backgroundColor: colors.warningSoft,
    color: colors.warningText,
    padding: spacing.md,
    borderRadius: radii.sm,
    fontSize: typography.body,
    marginBottom: spacing.md,
  },
  attachBtnRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  attachChip: {
    minHeight: 40,
    paddingHorizontal: spacing.md,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
    justifyContent: 'center',
  },
  attachChipText: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.primaryDarkText,
  },
  attRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    gap: spacing.sm,
  },
  attInfo: {
    flex: 1,
  },
  attName: {
    fontSize: typography.body,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  attMeta: {
    fontSize: typography.micro,
    color: colors.textMuted,
  },
  attError: {
    fontSize: typography.micro,
    color: colors.danger,
    marginTop: 2,
  },
  attRight: {
    alignItems: 'flex-end',
    gap: 4,
  },
  removeLink: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.danger,
    paddingVertical: 2,
  },
  editorActions: {
    gap: spacing.sm,
    marginBottom: spacing.xl,
  },
  cardDesc: {
    fontSize: typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
    marginBottom: spacing.sm,
  },
  cardFooter: {
    marginTop: spacing.xs,
  },
  rowBtns: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  half: {
    flex: 1,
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
