/**
 * Independent Social Worker / Field Reporter — Report a Need Screen
 *
 * Submits privacy-safe community needs strictly to POST /api/v1/needs after explicit
 * human confirmation, preserving local drafts offline and honoring source disclosure
 * & beneficiary anonymization rules.
 */

import React, { useEffect, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import type {
  NeedCategory,
  NeedResourceRequirement,
  NeedUrgency,
} from '@unitecare/api-client';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import { useReports } from '../../context/ReportsContext';
import {
  AlertBanner,
  ChipSelector,
  ConfirmationModal,
  FormField,
  MobileButton,
  SectionCard,
} from '../../components/MobileUI';
import { UrgencySlider } from '../../components/UrgencySlider';
import {
  detectPotentialBeneficiaryPii,
  mergeAiExtractedFields,
  NEED_CATEGORY_OPTIONS,
  validateDraftForSubmission,
  type LocalFieldReportRecord,
} from '../../services/offlineReports';
import { colors, radii, spacing, typography } from '../../theme/tokens';

export interface ReportNeedScreenProps {
  editingDraft?: LocalFieldReportRecord | null;
  onClearEditingDraft?: () => void;
  onSubmitted?: (record: LocalFieldReportRecord) => void;
}

export function ReportNeedScreen({
  editingDraft,
  onClearEditingDraft,
  onSubmitted,
}: ReportNeedScreenProps) {
  const { user } = useAuth();
  const { saveDraft, submitReport, extractIntake } = useReports();
  const { t } = useLocale();

  const [aiAssistEnabled, setAiAssistEnabled] = useState(false);
  const [aiNotes, setAiNotes] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiPrefilled, setAiPrefilled] = useState<string[]>([]);

  const [editingLocalId, setEditingLocalId] = useState<string | undefined>(undefined);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState<NeedCategory>('food_and_nutrition');
  const [urgency, setUrgency] = useState<NeedUrgency>('medium');
  const [locality, setLocality] = useState('');
  const [city, setCity] = useState('');
  const [district, setDistrict] = useState('');
  const [stateProvince, setStateProvince] = useState('');
  const [timeframeLabel, setTimeframeLabel] = useState('');
  const [discloseSource, setDiscloseSource] = useState(false);

  const [resources, setResources] = useState<NeedResourceRequirement[]>([]);
  const [resName, setResName] = useState('');
  const [resQty, setResQty] = useState('');
  const [resUnit, setResUnit] = useState('');

  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [pendingLocalId, setPendingLocalId] = useState<string | null>(null);

  useEffect(() => {
    if (editingDraft) {
      setEditingLocalId(editingDraft.localId);
      setTitle(editingDraft.title);
      setDescription(editingDraft.description);
      setCategory(editingDraft.category);
      setUrgency(editingDraft.urgency);
      setLocality(editingDraft.locality);
      setCity(editingDraft.city);
      setDistrict(editingDraft.district);
      setStateProvince(editingDraft.stateProvince);
      setTimeframeLabel(editingDraft.timeframeLabel ?? '');
      setDiscloseSource(Boolean(editingDraft.discloseSource));
      setResources(editingDraft.requiredResources ?? []);
      setError(editingDraft.lastError ?? null);
      setSuccess(null);
    }
  }, [editingDraft]);

  const resetForm = () => {
    setEditingLocalId(undefined);
    setTitle('');
    setDescription('');
    setCategory('food_and_nutrition');
    setUrgency('medium');
    setLocality('');
    setCity('');
    setDistrict('');
    setStateProvince('');
    setTimeframeLabel('');
    setDiscloseSource(false);
    setResources([]);
    setResName('');
    setResQty('');
    setResUnit('');
    onClearEditingDraft?.();
  };

  const handleAddResource = () => {
    const qtyNum = Number(resQty.trim());
    if (!resName.trim() || !resUnit.trim() || Number.isNaN(qtyNum) || qtyNum <= 0) {
      setError('Enter resource item name, positive quantity, and unit.');
      return;
    }
    setError(null);
    setResources((prev) => [
      ...prev,
      { name: resName.trim(), quantity: qtyNum, unit: resUnit.trim() },
    ]);
    setResName('');
    setResQty('');
    setResUnit('');
  };

  const persistCurrent = async (): Promise<LocalFieldReportRecord> => {
    return saveDraft({
      localId: editingLocalId,
      track: 'independent_need_report',
      title,
      description,
      category,
      urgency,
      locality,
      city,
      district,
      stateProvince,
      countryCode: 'IN',
      requiredResources: resources,
      discloseSource,
      timeframeLabel,
    });
  };

  const handleSaveDraft = async () => {
    setError(null);
    setSuccess(null);
    setSaving(true);
    try {
      const saved = await persistCurrent();
      setEditingLocalId(saved.localId);
      setSuccess(t('draftSaved'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save draft.');
    } finally {
      setSaving(false);
    }
  };

  const handleReviewSubmit = async () => {
    setError(null);
    setSuccess(null);
    const saved = await persistCurrent();
    setEditingLocalId(saved.localId);

    const issues = validateDraftForSubmission(saved);
    if (issues.length > 0) {
      setError(issues.map((i) => i.message).join(' '));
      return;
    }

    setPendingLocalId(saved.localId);
    setConfirmOpen(true);
  };

  const handleConfirmedSubmit = async () => {
    if (!pendingLocalId) return;
    setSubmitting(true);
    setError(null);
    try {
      const submitted = await submitReport(pendingLocalId, { humanConfirmed: true });
      setConfirmOpen(false);
      setSuccess(
        t('submittedConfirmation', {
          ref: (submitted.backendRecordId || submitted.localId).slice(0, 8).toUpperCase(),
        })
      );
      resetForm();
      onSubmitted?.(submitted);
    } catch (err) {
      setConfirmOpen(false);
      setError(
        err instanceof Error ? err.message : 'Submission failed. Draft preserved on device.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleExtractIndependentNotes = async () => {
    if (!aiNotes.trim()) {
      setError('Paste field notes or survey text to extract suggestions.');
      return;
    }
    setError(null);
    setSuccess(null);
    setAiLoading(true);
    try {
      const res = await extractIntake({ raw_text: aiNotes.trim() });
      const merged = mergeAiExtractedFields(
        {
          title,
          description,
          locality,
          pinCode: '',
          wardOrGp: '',
          landmark: '',
          addressLine: '',
          city,
          district,
          stateProvince,
          contactName: '',
          contactPhone: '',
          contactEmail: '',
          peopleCount: '',
          familiesCount: '',
          beneficiaryFamilyInfo: '',
          additionalFeedback: '',
          category,
          urgency,
        },
        res.suggested_fields || {},
        false
      );
      setTitle(merged.nextState.title);
      setDescription(merged.nextState.description);
      setCategory(merged.nextState.category);
      setUrgency(merged.nextState.urgency);
      setLocality(merged.nextState.locality);
      setCity(merged.nextState.city);
      setDistrict(merged.nextState.district);
      setStateProvince(merged.nextState.stateProvince);
      setAiPrefilled(merged.prefilledFields);
      setSuccess(
        'AI suggestions applied to empty fields. Review and edit every value before submitting.'
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'AI extraction unavailable right now; please enter fields manually.'
      );
    } finally {
      setAiLoading(false);
    }
  };

  const piiWarning = detectPotentialBeneficiaryPii(`${title} ${description}`);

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
          <Text style={styles.screenTitle}>
            {editingLocalId ? t('editorEdit') : t('editorNewIndependent')}
          </Text>

          <AlertBanner tone="info" message={t('privacyIndependent')} />
          {error ? <AlertBanner tone="danger" message={error} /> : null}
          {success ? <AlertBanner tone="success" message={success} /> : null}
          {piiWarning.detected ? (
            <AlertBanner
              tone="warning"
              title={t('piiWarningTitle')}
              message={piiWarning.reasons.join(' ')}
            />
          ) : null}

          <SectionCard
            title="AI-Assisted Form Filling"
            subtitle="Extract editable suggestions from survey notes without overwriting fields you already typed."
            rightElement={
              <Switch
                accessibilityLabel="Enable AI-Assisted Form Filling"
                value={aiAssistEnabled}
                onValueChange={setAiAssistEnabled}
                trackColor={{ false: colors.borderStrong, true: colors.primary }}
              />
            }
          >
            {aiAssistEnabled ? (
              <View>
                <FormField
                  label="Paste Survey Notes / Observation Text"
                  value={aiNotes}
                  onChangeText={setAiNotes}
                  placeholder="Paste field notes here..."
                  multiline
                  numberOfLines={3}
                  editable={!aiLoading}
                />
                <MobileButton
                  label={aiLoading ? 'Extracting...' : 'Extract Editable Suggestions'}
                  variant="outline"
                  loading={aiLoading}
                  disabled={!aiNotes.trim()}
                  onPress={() => void handleExtractIndependentNotes()}
                />
              </View>
            ) : null}
          </SectionCard>

          <SectionCard>
            <FormField
              label={t('fieldTitle')}
              value={title}
              onChangeText={setTitle}
              helperText={
                aiPrefilled.includes('title') ? 'AI Suggested — please verify' : undefined
              }
              maxLength={200}
            />
            <ChipSelector
              label={t('fieldCategory')}
              selected={category}
              onSelect={setCategory}
              options={NEED_CATEGORY_OPTIONS}
            />
            <UrgencySlider
              label={t('fieldUrgency')}
              value={urgency}
              onChange={setUrgency}
              aiSuggested={aiPrefilled.includes('urgency')}
            />
            <FormField
              label={t('fieldDescription')}
              value={description}
              onChangeText={setDescription}
              helperText={t('fieldDescriptionHint')}
              multiline
              numberOfLines={4}
              maxLength={4000}
            />
            <FormField
              label={t('fieldLocality')}
              value={locality}
              onChangeText={setLocality}
            />
            <FormField
              label={t('fieldCity')}
              value={city}
              onChangeText={setCity}
            />
            <FormField
              label={t('fieldDistrict')}
              value={district}
              onChangeText={setDistrict}
            />
            <FormField
              label={t('fieldState')}
              value={stateProvince}
              onChangeText={setStateProvince}
            />
            <FormField
              label={t('fieldTimeframe')}
              value={timeframeLabel}
              onChangeText={setTimeframeLabel}
            />

            <View style={styles.switchRow}>
              <Text style={styles.switchLabel}>{t('fieldDiscloseSource')}</Text>
              <Switch
                accessibilityLabel={t('fieldDiscloseSource')}
                value={discloseSource}
                onValueChange={setDiscloseSource}
                trackColor={{ false: colors.borderStrong, true: colors.primary }}
              />
            </View>
          </SectionCard>

          <SectionCard title={t('fieldResources')}>
            {resources.map((item, idx) => (
              <View key={`${item.name}-${idx}`} style={styles.resRow}>
                <Text style={styles.resText}>
                  {item.name} — {item.quantity} {item.unit}
                </Text>
                <Pressable
                  accessibilityRole="button"
                  onPress={() =>
                    setResources((prev) => prev.filter((_, i) => i !== idx))
                  }
                >
                  <Text style={styles.removeLink}>{t('remove')}</Text>
                </Pressable>
              </View>
            ))}

            <FormField
              label={t('resourceName')}
              value={resName}
              onChangeText={setResName}
            />
            <View style={styles.rowPair}>
              <View style={styles.half}>
                <FormField
                  label={t('resourceQty')}
                  value={resQty}
                  onChangeText={setResQty}
                  keyboardType="numeric"
                />
              </View>
              <View style={styles.half}>
                <FormField
                  label={t('resourceUnit')}
                  value={resUnit}
                  onChangeText={setResUnit}
                  placeholder="kits / kg"
                />
              </View>
            </View>
            <MobileButton
              label={t('addResource')}
              variant="outline"
              onPress={handleAddResource}
            />
          </SectionCard>

          <AlertBanner
            tone="info"
            title={t('attachmentsTitle')}
            message={t('attachmentsNotSupportedIndependent')}
          />

          <View style={styles.actions}>
            <MobileButton
              label={t('saveDraft')}
              variant="outline"
              loading={saving}
              onPress={() => void handleSaveDraft()}
            />
            <MobileButton
              label={t('reviewAndSubmit')}
              disabled={!user?.canSubmitIndependentNeed}
              loading={submitting}
              onPress={() => void handleReviewSubmit()}
            />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>

      <ConfirmationModal
        visible={confirmOpen}
        title={t('confirmSubmitTitle')}
        body={t('confirmSubmitIndependent', { title: title.trim() })}
        checkboxLabel={t('confirmSubmitHuman')}
        confirmLabel={submitting ? t('submitting') : t('submitNow')}
        cancelLabel={t('cancel')}
        loading={submitting}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => void handleConfirmedSubmit()}
      />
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
  screenTitle: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.md,
  },
  switchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    paddingTop: spacing.sm,
  },
  switchLabel: {
    flex: 1,
    fontSize: typography.body,
    color: colors.textPrimary,
  },
  resRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    marginBottom: spacing.sm,
  },
  resText: {
    fontSize: typography.body,
    color: colors.textPrimary,
  },
  removeLink: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.danger,
  },
  rowPair: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  half: {
    flex: 1,
  },
  actions: {
    gap: spacing.sm,
    marginBottom: spacing.xl,
  },
});
