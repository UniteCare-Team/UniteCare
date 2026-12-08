/**
 * Shared Unified Field Survey & Need Submission Form
 *
 * Used identically by BOTH:
 * - NGO Volunteers / NGO Field Workers (`mode="volunteer"` -> POST /api/v1/needs-officer/submissions)
 * - Independent Field Reporters / Independent Social Workers (`mode="independent"` -> POST /api/v1/needs)
 *
 * Guarantees:
 * - Identical section order, visual hierarchy, validation, UrgencySlider, dynamic categories,
 *   reliable foreground GPS capture (`expo-location`), observation timestamp, Supporting Evidence
 *   & Documents uploader, and offline draft support.
 * - AI-Assisted Form Filling defaults to ON for new users/forms via centralized preference store,
 *   while strictly preserving explicit user opt-out choices and never overwriting human-typed fields
 *   or auto-submitting.
 * - Independent mode provides real backend-backed NGO search/select (Specific Verified NGO) or
 *   All Eligible NGOs distribution with clear provenance and verification lifecycle guidance.
 */

import React, { useCallback, useEffect, useMemo, useState } from 'react';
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
  EligibleOrganizationItem,
  NeedCategory,
  NeedDistributionMode,
  NeedResourceRequirement,
  NeedUrgency,
} from '@unitecare/api-client';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { useReports } from '../context/ReportsContext';
import {
  AlertBanner,
  ChipSelector,
  ConfirmationModal,
  FormField,
  MobileButton,
  SectionCard,
  StatusBadge,
} from './MobileUI';
import { UrgencySlider } from './UrgencySlider';
import {
  DEFAULT_AI_ASSIST_ENABLED,
  loadAiAssistPreference,
  saveAiAssistPreference,
} from '../services/aiPreferences';
import {
  ExpoAttachmentFileReader,
  formatFileSize,
  pickPhotoFromCamera,
  pickPhotoFromLibrary,
  pickSupportingDocument,
} from '../services/attachments';
import {
  captureCurrentGpsLocation,
  formatCoordinatesForDisplay,
  openDeviceLocationSettings,
} from '../services/location';
import {
  detectPotentialBeneficiaryPii,
  mergeAiExtractedFields,
  NEED_CATEGORY_OPTIONS,
  SUPPORTING_EVIDENCE_EXAMPLES,
  validateDraftForSubmission,
  type LocalFieldReportRecord,
  type LocalReportAttachment,
} from '../services/offlineReports';
import { ExpoAsyncKeyValueStorage } from '../storage/keyValueStorage';
import { colors, radii, spacing, typography } from '../theme/tokens';

export type FieldReportFormMode = 'volunteer' | 'independent';

export interface FieldReportFormProps {
  mode: FieldReportFormMode;
  editingDraft?: LocalFieldReportRecord | null;
  onBack?: () => void;
  onClearEditingDraft?: () => void;
  onSubmitted?: (record: LocalFieldReportRecord) => void;
  onDeletedDraft?: () => void;
}

export function FieldReportForm({
  mode,
  editingDraft = null,
  onBack,
  onClearEditingDraft,
  onSubmitted,
  onDeletedDraft,
}: FieldReportFormProps) {
  const { user, authService } = useAuth();
  const { saveDraft, deleteDraft, submitReport, extractIntake } = useReports();
  const { t } = useLocale();
  const prefStorage = useMemo(() => new ExpoAsyncKeyValueStorage(), []);

  const isVolunteer = mode === 'volunteer';
  const track = isVolunteer ? 'volunteer_field_submission' : 'independent_need_report';
  const branches = user?.membership.accessibleBranches ?? [];
  const defaultBranch = user?.membership.homeBranch ?? branches[0] ?? null;

  // Dynamic category catalog from backend with safe fallback
  const [categoryOptions, setCategoryOptions] =
    useState<Array<{ value: NeedCategory; label: string }>>(NEED_CATEGORY_OPTIONS);

  useEffect(() => {
    let active = true;
    authService.api.needsOfficer
      .getCategoriesSkillsCatalog()
      .then((res) => {
        if (!active || !res?.categories?.length) return;
        setCategoryOptions(
          res.categories.map((cat) => ({
            value: cat.category,
            label: cat.label,
          }))
        );
      })
      .catch(() => {
        // Keep safe built-in NEED_CATEGORY_OPTIONS fallback
      });
    return () => {
      active = false;
    };
  }, [authService.api.needsOfficer]);

  // Centralized AI Assistance preference (defaults ON; preserves explicit user choice)
  const [aiAssistEnabled, setAiAssistEnabled] = useState<boolean>(
    user?.profile.aiAssistEnabled ?? DEFAULT_AI_ASSIST_ENABLED
  );
  useEffect(() => {
    let active = true;
    loadAiAssistPreference(prefStorage, user?.userId, user?.profile.aiAssistEnabled).then(
      (enabled) => {
        if (active) setAiAssistEnabled(enabled);
      }
    );
    return () => {
      active = false;
    };
  }, [prefStorage, user?.userId, user?.profile.aiAssistEnabled]);

  const handleToggleAiAssist = (nextVal: boolean) => {
    setAiAssistEnabled(nextVal);
    void saveAiAssistPreference(prefStorage, user?.userId, nextVal);
    // Persist best-effort to backend profile so preference follows canonical user account
    void authService.api.members
      .updateMyProfile({ ai_assist_enabled: nextVal })
      .catch(() => undefined);
  };

  // Form fields (unified across NGO Volunteer & Independent Field Reporter)
  const [editingLocalId, setEditingLocalId] = useState<string | undefined>(undefined);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState<NeedCategory>('food_and_nutrition');
  const [additionalCategories, setAdditionalCategories] = useState<NeedCategory[]>([]);
  const [urgency, setUrgency] = useState<NeedUrgency>('medium');

  // Location & GPS state
  const [locality, setLocality] = useState('');
  const [pinCode, setPinCode] = useState('');
  const [wardOrGp, setWardOrGp] = useState('');
  const [landmark, setLandmark] = useState('');
  const [city, setCity] = useState(
    isVolunteer ? defaultBranch?.city || user?.membership.organizationCity || '' : ''
  );
  const [district, setDistrict] = useState('');
  const [stateProvince, setStateProvince] = useState(
    isVolunteer
      ? defaultBranch?.state_province || user?.membership.organizationState || ''
      : ''
  );
  const [addressLine, setAddressLine] = useState('');
  const [geoLatitude, setGeoLatitude] = useState<number | null>(null);
  const [geoLongitude, setGeoLongitude] = useState<number | null>(null);
  const [geoAccuracyMeters, setGeoAccuracyMeters] = useState<number | null>(null);
  const [geoCapturedAt, setGeoCapturedAt] = useState<string | null>(null);
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsTone, setGpsTone] = useState<'info' | 'success' | 'warning' | 'danger'>('info');
  const [gpsStatusNote, setGpsStatusNote] = useState<string | null>(null);
  const [gpsCanOpenSettings, setGpsCanOpenSettings] = useState(false);
  const [observedAt, setObservedAt] = useState<string>(() => new Date().toISOString());

  // Role-specific routing / context fields
  const [branchId, setBranchId] = useState<string | null>(defaultBranch?.id ?? null);
  const [distributionMode, setDistributionMode] =
    useState<NeedDistributionMode>('all_eligible_ngos');
  const [ngoSearch, setNgoSearch] = useState('');
  const [eligibleNgos, setEligibleNgos] = useState<EligibleOrganizationItem[]>([]);
  const [loadingNgos, setLoadingNgos] = useState(false);
  const [ngoLoadError, setNgoLoadError] = useState<string | null>(null);
  const [selectedOrgId, setSelectedOrgId] = useState<string | null>(null);
  const [selectedOrgName, setSelectedOrgName] = useState<string | null>(null);

  // Affected population (kept semantically distinct from Required Resources)
  const [peopleCount, setPeopleCount] = useState('');
  const [familiesCount, setFamiliesCount] = useState('');
  const [beneficiaryFamilyInfo, setBeneficiaryFamilyInfo] = useState('');
  const [timeframeLabel, setTimeframeLabel] = useState('');
  const [discloseSource, setDiscloseSource] = useState(false);

  // Volunteer-private contact & survey metadata
  const [contactName, setContactName] = useState('');
  const [contactPhone, setContactPhone] = useState('');
  const [contactEmail, setContactEmail] = useState('');
  const [sourceOfInfo, setSourceOfInfo] = useState('');
  const [additionalFeedback, setAdditionalFeedback] = useState('');
  const [additionalNotes, setAdditionalNotes] = useState('');

  // Independent required resources
  const [resources, setResources] = useState<NeedResourceRequirement[]>([]);
  const [resName, setResName] = useState('');
  const [resQty, setResQty] = useState('');
  const [resUnit, setResUnit] = useState('');

  // Shared supporting evidence & documents
  const [attachments, setAttachments] = useState<LocalReportAttachment[]>([]);
  const [showEvidenceExamples, setShowEvidenceExamples] = useState(false);

  // AI intake state
  const [intakeNotesInput, setIntakeNotesInput] = useState('');
  const [extractingIntake, setExtractingIntake] = useState(false);
  const [aiPrefilledFields, setAiPrefilledFields] = useState<string[]>([]);
  const [pendingOverwritePayload, setPendingOverwritePayload] = useState<Record<
    string,
    unknown
  > | null>(null);
  const [skippedManualFields, setSkippedManualFields] = useState<string[]>([]);
  const [intakeUncertainFields, setIntakeUncertainFields] = useState<string[]>([]);
  const [intakeMissingFields, setIntakeMissingFields] = useState<string[]>([]);
  const [intakeWarnings, setIntakeWarnings] = useState<string[]>([]);
  const [intakeProvenance, setIntakeProvenance] = useState<Record<string, unknown> | null>(null);

  // Submission & modal state
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [savingDraft, setSavingDraft] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const [pendingSubmitLocalId, setPendingSubmitLocalId] = useState<string | null>(null);

  // Hydrate form when editing an existing local draft
  useEffect(() => {
    if (!editingDraft) {
      setEditingLocalId(undefined);
      return;
    }
    setEditingLocalId(editingDraft.localId);
    setTitle(editingDraft.title);
    setDescription(editingDraft.description);
    setCategory(editingDraft.category);
    setAdditionalCategories(editingDraft.additionalCategories ?? []);
    setUrgency(editingDraft.urgency);
    setLocality(editingDraft.locality);
    setPinCode(editingDraft.pinCode ?? '');
    setWardOrGp(editingDraft.wardOrGp ?? '');
    setLandmark(editingDraft.landmark ?? '');
    setCity(editingDraft.city);
    setDistrict(editingDraft.district);
    setStateProvince(editingDraft.stateProvince);
    setAddressLine(editingDraft.addressLine ?? '');
    setGeoLatitude(editingDraft.geoLatitude ?? null);
    setGeoLongitude(editingDraft.geoLongitude ?? null);
    setGeoAccuracyMeters(editingDraft.geoAccuracyMeters ?? null);
    setGeoCapturedAt(editingDraft.geoCapturedAt ?? null);
    setGpsStatusNote(null);
    setGpsCanOpenSettings(false);
    setObservedAt(editingDraft.observedAt ?? editingDraft.createdAt ?? new Date().toISOString());
    setBranchId(editingDraft.branchId ?? defaultBranch?.id ?? null);
    setDistributionMode(editingDraft.distributionMode ?? 'all_eligible_ngos');
    setSelectedOrgId(editingDraft.targetOrganizationId ?? null);
    setSelectedOrgName(editingDraft.targetOrganizationName ?? null);
    setPeopleCount(
      editingDraft.affectedPeopleCount !== null && editingDraft.affectedPeopleCount !== undefined
        ? String(editingDraft.affectedPeopleCount)
        : ''
    );
    setFamiliesCount(
      editingDraft.affectedFamiliesCount !== null && editingDraft.affectedFamiliesCount !== undefined
        ? String(editingDraft.affectedFamiliesCount)
        : ''
    );
    setBeneficiaryFamilyInfo(editingDraft.beneficiaryFamilyInfo ?? '');
    setTimeframeLabel(editingDraft.timeframeLabel ?? '');
    setDiscloseSource(Boolean(editingDraft.discloseSource));
    setContactName(editingDraft.beneficiaryContactName ?? '');
    setContactPhone(editingDraft.beneficiaryContactPhone ?? '');
    setContactEmail(editingDraft.beneficiaryContactEmail ?? '');
    setSourceOfInfo(editingDraft.sourceOfInformation ?? '');
    setAdditionalFeedback(editingDraft.additionalFeedback ?? '');
    setAdditionalNotes(editingDraft.additionalNotes ?? '');
    setResources(editingDraft.requiredResources ?? []);
    setAttachments(editingDraft.attachments ?? []);
    setIntakeProvenance(editingDraft.intakeProvenance ?? null);
    setError(editingDraft.lastError ?? null);
    setSuccess(null);
  }, [defaultBranch?.id, editingDraft]);

  // Searchable verified NGO directory for Independent Option A (Specific NGO)
  const loadEligibleNgos = useCallback(
    async (query?: string) => {
      if (isVolunteer) return;
      setLoadingNgos(true);
      setNgoLoadError(null);
      try {
        const res = await authService.listEligibleOrganizations(query?.trim() || undefined);
        const deduped = new Map<string, EligibleOrganizationItem>();
        for (const item of res.items ?? []) {
          if (item?.id && !deduped.has(item.id)) {
            deduped.set(item.id, item);
          }
        }
        setEligibleNgos(Array.from(deduped.values()));
      } catch (err) {
        setNgoLoadError(
          err instanceof Error
            ? err.message
            : 'Unable to load verified NGOs right now. Retry or choose All Eligible NGOs.'
        );
      } finally {
        setLoadingNgos(false);
      }
    },
    [authService, isVolunteer]
  );

  useEffect(() => {
    if (!isVolunteer && distributionMode === 'specific_ngo') {
      const timer = setTimeout(() => {
        void loadEligibleNgos(ngoSearch);
      }, 250);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [distributionMode, isVolunteer, loadEligibleNgos, ngoSearch]);

  const resetFormFields = () => {
    setEditingLocalId(undefined);
    setTitle('');
    setDescription('');
    setCategory('food_and_nutrition');
    setAdditionalCategories([]);
    setUrgency('medium');
    setLocality('');
    setPinCode('');
    setWardOrGp('');
    setLandmark('');
    setCity(isVolunteer ? defaultBranch?.city || user?.membership.organizationCity || '' : '');
    setDistrict('');
    setStateProvince(
      isVolunteer ? defaultBranch?.state_province || user?.membership.organizationState || '' : ''
    );
    setAddressLine('');
    setGeoLatitude(null);
    setGeoLongitude(null);
    setGeoAccuracyMeters(null);
    setGeoCapturedAt(null);
    setGpsStatusNote(null);
    setGpsCanOpenSettings(false);
    setObservedAt(new Date().toISOString());
    setBranchId(defaultBranch?.id ?? null);
    setDistributionMode('all_eligible_ngos');
    setSelectedOrgId(null);
    setSelectedOrgName(null);
    setPeopleCount('');
    setFamiliesCount('');
    setBeneficiaryFamilyInfo('');
    setTimeframeLabel('');
    setDiscloseSource(false);
    setContactName('');
    setContactPhone('');
    setContactEmail('');
    setSourceOfInfo('');
    setAdditionalFeedback('');
    setAdditionalNotes('');
    setResources([]);
    setResName('');
    setResQty('');
    setResUnit('');
    setAttachments([]);
    setIntakeNotesInput('');
    setAiPrefilledFields([]);
    setPendingOverwritePayload(null);
    setSkippedManualFields([]);
    setIntakeUncertainFields([]);
    setIntakeMissingFields([]);
    setIntakeWarnings([]);
    setIntakeProvenance(null);
    onClearEditingDraft?.();
  };

  // AI extraction merge helper (never overwrites human-entered fields by default)
  const applyExtractedFields = (
    res: {
      suggested_fields: Record<string, unknown>;
      uncertain_fields: string[];
      missing_fields: string[];
      warnings: string[];
      intake_provenance?: Record<string, unknown>;
    },
    allowOverwriteManual = false
  ) => {
    const merged = mergeAiExtractedFields(
      {
        title,
        description,
        locality,
        pinCode,
        wardOrGp,
        landmark,
        addressLine,
        city,
        district,
        stateProvince,
        contactName,
        contactPhone,
        contactEmail,
        peopleCount,
        familiesCount,
        beneficiaryFamilyInfo,
        additionalFeedback,
        category,
        urgency,
      },
      res.suggested_fields || {},
      allowOverwriteManual
    );

    const next = merged.nextState;
    setTitle(next.title);
    setDescription(next.description);
    setLocality(next.locality);
    setPinCode(next.pinCode);
    setWardOrGp(next.wardOrGp);
    setLandmark(next.landmark);
    setAddressLine(next.addressLine);
    setCity(next.city);
    setDistrict(next.district);
    setStateProvince(next.stateProvince);
    setContactName(next.contactName);
    setContactPhone(next.contactPhone);
    setContactEmail(next.contactEmail);
    setPeopleCount(next.peopleCount);
    setFamiliesCount(next.familiesCount);
    setBeneficiaryFamilyInfo(next.beneficiaryFamilyInfo);
    setAdditionalFeedback(next.additionalFeedback);
    setCategory(next.category);
    setUrgency(next.urgency);

    setAiPrefilledFields(merged.prefilledFields);
    setSkippedManualFields(merged.skippedManualFields);
    setPendingOverwritePayload(
      !allowOverwriteManual && merged.skippedManualFields.length > 0
        ? res.suggested_fields || null
        : null
    );
    setIntakeUncertainFields(res.uncertain_fields || []);
    setIntakeMissingFields(res.missing_fields || []);
    setIntakeWarnings(res.warnings || []);
    setIntakeProvenance(res.intake_provenance || { used_ai: true });
    setSuccess(
      merged.skippedManualFields.length > 0 && !allowOverwriteManual
        ? 'AI filled empty fields without overwriting your manual entries. Review and edit every field before submitting.'
        : 'AI extracted editable suggestions. Review and confirm all fields before submitting.'
    );
  };

  const handleExtractFromNotes = async () => {
    if (!intakeNotesInput.trim()) {
      setError('Paste survey notes or field text to extract editable suggestions.');
      return;
    }
    setError(null);
    setSuccess(null);
    setExtractingIntake(true);
    try {
      const res = await extractIntake({ raw_text: intakeNotesInput.trim() });
      applyExtractedFields(res, false);
    } catch (err) {
      setError(
        err instanceof Error
          ? `${err.message} You can continue filling the form manually.`
          : 'AI extraction is temporarily unavailable. Please fill the form manually.'
      );
    } finally {
      setExtractingIntake(false);
    }
  };

  const handleExtractFromFile = async (source: 'camera' | 'gallery' | 'document') => {
    setError(null);
    setSuccess(null);
    setExtractingIntake(true);
    try {
      const picked =
        source === 'camera'
          ? await pickPhotoFromCamera()
          : source === 'gallery'
            ? await pickPhotoFromLibrary()
            : await pickSupportingDocument();
      if (!picked) {
        return;
      }
      const localAttachment: LocalReportAttachment = {
        localId: `att-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
        uri: picked.uri,
        fileName: picked.fileName,
        mimeType: picked.mimeType,
        fileSizeBytes: picked.fileSizeBytes,
        attachmentKind: 'form_document',
        uploadStatus: 'pending',
      };
      // Always preserve the original uploaded evidence file untouched
      setAttachments((prev) => [...prev, localAttachment]);

      const reader = new ExpoAttachmentFileReader();
      const base64 = await reader.readBase64(picked.uri);
      const res = await extractIntake({
        file_name: picked.fileName,
        mime_type: picked.mimeType,
        file_content_base64: base64,
        raw_text: intakeNotesInput.trim() || undefined,
      });
      applyExtractedFields(res, false);
    } catch (err) {
      setError(
        err instanceof Error
          ? `${err.message} Your file stays attached — please enter details manually.`
          : 'Document extraction unavailable right now. Your file is still attached; enter fields manually.'
      );
    } finally {
      setExtractingIntake(false);
    }
  };

  const handleCaptureGps = async () => {
    setGpsLoading(true);
    setGpsCanOpenSettings(false);
    setGpsTone('info');
    setGpsStatusNote('Acquiring fresh foreground GPS fix...');
    try {
      const res = await captureCurrentGpsLocation();
      if (res.ok) {
        // Store validated numeric coordinates without swapping or truncating
        setGeoLatitude(res.coords.latitude);
        setGeoLongitude(res.coords.longitude);
        setGeoAccuracyMeters(res.coords.accuracyMeters);
        setGeoCapturedAt(res.coords.capturedAt);
        setGpsCanOpenSettings(res.isApproximateOnly);
        if (res.warningMessage) {
          setGpsTone('warning');
          setGpsStatusNote(
            `Fresh GPS captured: ${formatCoordinatesForDisplay(res.coords)}. ${res.warningMessage}`
          );
        } else {
          setGpsTone('success');
          setGpsStatusNote(
            `Fresh GPS captured: ${formatCoordinatesForDisplay(res.coords)}.`
          );
        }
      } else {
        // NEVER overwrite existing valid saved coordinates on error/timeout!
        setGpsTone(
          res.status === 'permission_permanently_denied' || res.status === 'services_disabled'
            ? 'warning'
            : 'info'
        );
        setGpsCanOpenSettings(res.canOpenSettings);
        setGpsStatusNote(res.message);
      }
    } finally {
      setGpsLoading(false);
    }
  };

  const handleAddAttachment = async (source: 'camera' | 'gallery' | 'document') => {
    setError(null);
    try {
      const picked =
        source === 'camera'
          ? await pickPhotoFromCamera()
          : source === 'gallery'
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
      setError(err instanceof Error ? err.message : 'Unable to attach supporting evidence.');
    }
  };

  const handleAddResource = () => {
    const qtyNum = Number(resQty.trim());
    if (!resName.trim() || !resUnit.trim() || !Number.isFinite(qtyNum) || qtyNum <= 0) {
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

  const toggleAdditionalCategory = (catVal: NeedCategory) => {
    if (catVal === category) return;
    setAdditionalCategories((prev) =>
      prev.includes(catVal) ? prev.filter((c) => c !== catVal) : [...prev, catVal]
    );
  };

  const persistCurrentDraft = async (): Promise<LocalFieldReportRecord> => {
    const parsedPeople = peopleCount.trim() ? Number(peopleCount.trim()) : null;
    const parsedFamilies = familiesCount.trim() ? Number(familiesCount.trim()) : null;
    const chosenBranch = branches.find((b) => b.id === branchId) ?? null;

    return saveDraft({
      localId: editingLocalId,
      track,
      title,
      description,
      category,
      additionalCategories,
      urgency,
      locality,
      pinCode,
      wardOrGp,
      landmark,
      city,
      district,
      stateProvince,
      countryCode: 'IN',
      geoLatitude,
      geoLongitude,
      geoAccuracyMeters,
      geoCapturedAt,
      observedAt,
      branchId: isVolunteer ? branchId : null,
      branchName: isVolunteer ? chosenBranch?.name ?? null : null,
      addressLine: isVolunteer ? addressLine : '',
      affectedPeopleCount: parsedPeople,
      affectedFamiliesCount: parsedFamilies,
      beneficiaryFamilyInfo: isVolunteer ? beneficiaryFamilyInfo : '',
      beneficiaryContactName: isVolunteer ? contactName : '',
      beneficiaryContactPhone: isVolunteer ? contactPhone : '',
      beneficiaryContactEmail: isVolunteer ? contactEmail : '',
      sourceOfInformation: isVolunteer ? sourceOfInfo : '',
      additionalFeedback: isVolunteer ? additionalFeedback : '',
      additionalNotes: isVolunteer ? additionalNotes : '',
      intakeProvenance,
      attachments,
      requiredResources: isVolunteer ? [] : resources,
      discloseSource: isVolunteer ? false : discloseSource,
      timeframeLabel: isVolunteer ? '' : timeframeLabel,
      distributionMode: isVolunteer ? undefined : distributionMode,
      targetOrganizationId:
        !isVolunteer && distributionMode === 'specific_ngo' ? selectedOrgId : null,
      targetOrganizationName:
        !isVolunteer && distributionMode === 'specific_ngo' ? selectedOrgName : null,
    });
  };

  const handleSaveDraft = async () => {
    setError(null);
    setSuccess(null);
    setSavingDraft(true);
    try {
      const saved = await persistCurrentDraft();
      setEditingLocalId(saved.localId);
      setSuccess(t('draftSaved'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save draft.');
    } finally {
      setSavingDraft(false);
    }
  };

  const handleReviewAndSubmit = async () => {
    setError(null);
    setSuccess(null);
    try {
      const saved = await persistCurrentDraft();
      setEditingLocalId(saved.localId);
      const issues = validateDraftForSubmission(saved);
      if (issues.length > 0) {
        setError(issues.map((i) => i.message).join(' '));
        return;
      }
      setPendingSubmitLocalId(saved.localId);
      setConfirmOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to prepare report for submission.');
    }
  };

  const handleConfirmedSubmit = async () => {
    if (!pendingSubmitLocalId) return;
    setSubmitting(true);
    setError(null);
    try {
      const submitted = await submitReport(pendingSubmitLocalId, { humanConfirmed: true });
      setConfirmOpen(false);
      setPendingSubmitLocalId(null);
      setSuccess(
        t('submittedConfirmation', {
          ref: (submitted.backendRecordId || submitted.localId).slice(0, 8).toUpperCase(),
        })
      );
      resetFormFields();
      onSubmitted?.(submitted);
    } catch (err) {
      setConfirmOpen(false);
      setError(
        err instanceof Error
          ? err.message
          : 'Submission failed. Your draft and attachments are preserved safely on this device.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteLocalDraft = async () => {
    if (!editingLocalId) return;
    await deleteDraft(editingLocalId);
    setDeleteConfirmOpen(false);
    resetFormFields();
    onDeletedDraft?.();
  };

  const piiWarning = detectPotentialBeneficiaryPii(
    `${title} ${description} ${additionalNotes} ${additionalFeedback}`
  );
  const canSubmit = isVolunteer
    ? Boolean(user?.canSubmitVolunteerFieldReport)
    : Boolean(user?.canSubmitIndependentNeed);

  const sourceBannerText = isVolunteer
    ? `Submitting as NGO Volunteer / Field Worker (${user?.membership.organizationName || 'Verified NGO'}). Report goes privately to your NGO Needs Officer workspace.`
    : 'Submitting as an Independent Field Reporter / Social Worker. Your report will be reviewed and verified by an eligible NGO before becoming operational or entering the Verified Needs Pool.';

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
          <View style={styles.headerRow}>
            {onBack ? (
              <Pressable
                accessibilityRole="button"
                onPress={onBack}
                style={styles.backBtn}
              >
                <Text style={styles.backBtnText}>← Back</Text>
              </Pressable>
            ) : null}
            <Text style={styles.screenTitle}>
              {editingLocalId
                ? t('editorEdit')
                : isVolunteer
                  ? t('editorNewVolunteer')
                  : t('editorNewIndependent')}
            </Text>
          </View>

          <AlertBanner tone="info" message={sourceBannerText} />
          {error ? <AlertBanner tone="danger" message={error} /> : null}
          {success ? <AlertBanner tone="success" message={success} /> : null}
          {piiWarning.detected ? (
            <AlertBanner
              tone="warning"
              title={t('piiWarningTitle')}
              message={piiWarning.reasons.join(' ')}
            />
          ) : null}

          {/* AI-Assisted Form Filling (Enabled by Default; User Choice Preserved) */}
          <SectionCard
            title="AI-Assisted Form Filling"
            subtitle="Enabled by default to extract editable suggestions from field notes or photos. AI never submits automatically or overwrites fields you already typed."
            rightElement={
              <Switch
                accessibilityLabel="Enable AI-Assisted Form Filling"
                value={aiAssistEnabled}
                onValueChange={handleToggleAiAssist}
                trackColor={{ false: colors.borderStrong, true: colors.primary }}
              />
            }
          >
            {aiAssistEnabled ? (
              <View style={styles.aiStack}>
                <FormField
                  label="Paste Survey Notes / Observation Text"
                  value={intakeNotesInput}
                  onChangeText={setIntakeNotesInput}
                  placeholder="Paste field notes, WhatsApp summary, or survey observations..."
                  multiline
                  numberOfLines={3}
                  editable={!extractingIntake}
                />
                <View style={styles.rowBtns}>
                  <View style={styles.half}>
                    <MobileButton
                      label={extractingIntake ? 'Extracting...' : 'Extract from Notes'}
                      variant="outline"
                      loading={extractingIntake}
                      disabled={!intakeNotesInput.trim() || extractingIntake}
                      onPress={() => void handleExtractFromNotes()}
                    />
                  </View>
                  <View style={styles.half}>
                    <MobileButton
                      label="Scan Form / Photo"
                      variant="outline"
                      disabled={extractingIntake}
                      onPress={() => void handleExtractFromFile('camera')}
                    />
                  </View>
                </View>
                <View style={styles.rowBtns}>
                  <View style={styles.half}>
                    <MobileButton
                      label="Extract from Gallery"
                      variant="outline"
                      disabled={extractingIntake}
                      onPress={() => void handleExtractFromFile('gallery')}
                    />
                  </View>
                  <View style={styles.half}>
                    <MobileButton
                      label="Extract PDF / Doc"
                      variant="outline"
                      disabled={extractingIntake}
                      onPress={() => void handleExtractFromFile('document')}
                    />
                  </View>
                </View>

                {pendingOverwritePayload && skippedManualFields.length > 0 ? (
                  <View style={styles.warnBox}>
                    <Text style={styles.warnText}>
                      Kept your existing manual entries for: {skippedManualFields.join(', ')}.
                    </Text>
                    <MobileButton
                      label="Overwrite My Manual Entries with AI Suggestions"
                      variant="outline"
                      onPress={() =>
                        applyExtractedFields(
                          {
                            suggested_fields: pendingOverwritePayload,
                            uncertain_fields: intakeUncertainFields,
                            missing_fields: intakeMissingFields,
                            warnings: intakeWarnings,
                            intake_provenance: intakeProvenance ?? { used_ai: true },
                          },
                          true
                        )
                      }
                    />
                  </View>
                ) : null}

                {intakeUncertainFields.length > 0 ? (
                  <Text style={styles.aiHint}>
                    Review uncertain AI fields: {intakeUncertainFields.join(', ')}
                  </Text>
                ) : null}
                {intakeMissingFields.length > 0 ? (
                  <Text style={styles.aiHint}>
                    Missing details to verify: {intakeMissingFields.join(', ')}
                  </Text>
                ) : null}
                {intakeWarnings.map((w, idx) => (
                  <Text key={`ai-warn-${idx}`} style={styles.aiWarnLine}>
                    • {w}
                  </Text>
                ))}
              </View>
            ) : (
              <Text style={styles.mutedNote}>
                AI assistance is turned off (your preference is saved). Toggle on anytime for
                editable field extraction.
              </Text>
            )}
          </SectionCard>

          {/* Independent Reporter Distribution Destination OR Volunteer NGO Branch */}
          {!isVolunteer ? (
            <SectionCard
              title="1. Distribution Destination"
              subtitle="Choose whether to route this field report to one specific verified NGO or distribute it to all eligible verified NGOs for review."
            >
              <View style={styles.distGrid}>
                <Pressable
                  accessibilityRole="radio"
                  accessibilityState={{ selected: distributionMode === 'all_eligible_ngos' }}
                  onPress={() => {
                    setDistributionMode('all_eligible_ngos');
                    setError(null);
                  }}
                  style={[
                    styles.distOption,
                    distributionMode === 'all_eligible_ngos' && styles.distOptionSelected,
                  ]}
                >
                  <View style={styles.distHeader}>
                    <Text style={styles.distTitle}>Submit to All Eligible NGOs</Text>
                    {distributionMode === 'all_eligible_ngos' ? (
                      <StatusBadge label="Selected" tone="primary" />
                    ) : null}
                  </View>
                  <Text style={styles.distBody}>
                    Routes through the verified NGO review queue. The first eligible NGO to verify
                    and accept becomes the sole active operational owner.
                  </Text>
                </Pressable>

                <Pressable
                  accessibilityRole="radio"
                  accessibilityState={{ selected: distributionMode === 'specific_ngo' }}
                  onPress={() => {
                    setDistributionMode('specific_ngo');
                    setError(null);
                  }}
                  style={[
                    styles.distOption,
                    distributionMode === 'specific_ngo' && styles.distOptionSelected,
                  ]}
                >
                  <View style={styles.distHeader}>
                    <Text style={styles.distTitle}>Submit to a Specific Verified NGO</Text>
                    {distributionMode === 'specific_ngo' ? (
                      <StatusBadge label="Selected" tone="primary" />
                    ) : null}
                  </View>
                  <Text style={styles.distBody}>
                    Search and choose a verified NGO directly. If they verify the need but cannot
                    fulfill it, they can release it into the Verified Needs Pool.
                  </Text>
                </Pressable>
              </View>

              {distributionMode === 'specific_ngo' ? (
                <View style={styles.ngoPickerBox}>
                  <FormField
                    label="Search Verified NGOs"
                    value={ngoSearch}
                    onChangeText={setNgoSearch}
                    placeholder="Search by NGO name, city, or focus area..."
                  />
                  {ngoLoadError ? (
                    <View style={styles.retryWrap}>
                      <AlertBanner tone="danger" message={ngoLoadError} />
                      <MobileButton
                        label="Retry Loading NGOs"
                        variant="outline"
                        onPress={() => void loadEligibleNgos(ngoSearch)}
                      />
                    </View>
                  ) : loadingNgos ? (
                    <Text style={styles.mutedNote}>Searching verified NGOs...</Text>
                  ) : eligibleNgos.length === 0 ? (
                    <Text style={styles.mutedNote}>
                      No verified NGOs matched your search. Try another term or select All Eligible
                      NGOs.
                    </Text>
                  ) : (
                    <View style={styles.ngoList}>
                      {eligibleNgos.slice(0, 8).map((org) => {
                        const isSelected = selectedOrgId === org.id;
                        return (
                          <Pressable
                            key={org.id}
                            accessibilityRole="radio"
                            accessibilityState={{ selected: isSelected }}
                            onPress={() => {
                              setSelectedOrgId(org.id);
                              setSelectedOrgName(org.display_name || org.name);
                              setError(null);
                            }}
                            style={[styles.ngoRow, isSelected && styles.ngoRowSelected]}
                          >
                            <View style={styles.ngoRowInfo}>
                              <Text style={styles.ngoName}>{org.display_name || org.name}</Text>
                              <Text style={styles.ngoMeta}>
                                {org.city}, {org.state_province} · {org.category.replace(/_/g, ' ')}
                              </Text>
                            </View>
                            {isSelected ? <StatusBadge label="Selected" tone="success" /> : null}
                          </Pressable>
                        );
                      })}
                    </View>
                  )}
                  {selectedOrgName ? (
                    <Text style={styles.selectedNgoConfirm}>
                      Target NGO: {selectedOrgName}
                    </Text>
                  ) : null}
                </View>
              ) : null}
            </SectionCard>
          ) : branches.length > 1 ? (
            <SectionCard title="1. NGO Branch Assignment">
              <ChipSelector
                label="Select NGO Branch"
                selected={branchId ?? branches[0]?.id ?? ''}
                onSelect={(val) => setBranchId(val)}
                options={branches.map((b) => ({ value: b.id, label: b.name }))}
              />
            </SectionCard>
          ) : null}

          {/* Core Need & Survey Details */}
          <SectionCard title="2. Field Observation & Need Details">
            <FormField
              label={t('fieldTitle')}
              value={title}
              onChangeText={setTitle}
              helperText={
                aiPrefilledFields.includes('title') ? 'AI Suggested — please verify' : undefined
              }
              maxLength={200}
            />
            <ChipSelector
              label="Primary Need Category"
              selected={category}
              onSelect={(nextCat) => {
                setCategory(nextCat);
                setAdditionalCategories((prev) => prev.filter((c) => c !== nextCat));
              }}
              options={categoryOptions}
            />
            <Text style={styles.subFieldLabel}>Additional Categories (Optional)</Text>
            <View style={styles.multiChipWrap}>
              {categoryOptions
                .filter((opt) => opt.value !== category)
                .map((opt) => {
                  const active = additionalCategories.includes(opt.value);
                  return (
                    <Pressable
                      key={`add-cat-${opt.value}`}
                      accessibilityRole="checkbox"
                      accessibilityState={{ checked: active }}
                      onPress={() => toggleAdditionalCategory(opt.value)}
                      style={[styles.multiChip, active && styles.multiChipActive]}
                    >
                      <Text
                        style={[styles.multiChipText, active && styles.multiChipTextActive]}
                      >
                        {active ? '✓ ' : '+ '}
                        {opt.label}
                      </Text>
                    </Pressable>
                  );
                })}
            </View>

            <UrgencySlider
              label={t('fieldUrgency')}
              value={urgency}
              onChange={setUrgency}
              aiSuggested={aiPrefilledFields.includes('urgency')}
            />

            <FormField
              label={t('fieldDescription')}
              value={description}
              onChangeText={setDescription}
              helperText={
                aiPrefilledFields.includes('description')
                  ? 'AI Suggested — verify all facts and keep beneficiary identities private.'
                  : t('fieldDescriptionHint')
              }
              multiline
              numberOfLines={4}
              maxLength={4000}
            />
          </SectionCard>

          {/* Location, Foreground GPS & Observation Time */}
          <SectionCard
            title="3. Location, GPS & Observation Time"
            subtitle="Tap Capture GPS for an on-demand foreground coordinate fix, or enter location details manually. Background tracking is never used."
          >
            <View style={styles.gpsCard}>
              <View style={styles.gpsHeaderRow}>
                <Text style={styles.gpsTitle}>Foreground GPS Coordinates</Text>
                {geoLatitude !== null && geoLongitude !== null ? (
                  <StatusBadge label="Captured" tone="success" />
                ) : (
                  <StatusBadge label="Optional" tone="neutral" />
                )}
              </View>
              {geoLatitude !== null && geoLongitude !== null ? (
                <View style={styles.gpsCoordsBox}>
                  <Text style={styles.gpsCoordsText}>
                    {formatCoordinatesForDisplay({
                      latitude: geoLatitude,
                      longitude: geoLongitude,
                      accuracyMeters: geoAccuracyMeters,
                      capturedAt: geoCapturedAt ?? new Date().toISOString(),
                    })}
                  </Text>
                  {geoCapturedAt ? (
                    <Text style={styles.gpsMetaText}>
                      Captured: {new Date(geoCapturedAt).toLocaleString()}
                    </Text>
                  ) : null}
                </View>
              ) : (
                <Text style={styles.mutedNote}>
                  UniteCare requests foreground location only when you tap Capture GPS so reviewers
                  can verify where the need is located.
                </Text>
              )}

              {gpsStatusNote ? (
                <AlertBanner tone={gpsTone} message={gpsStatusNote} />
              ) : null}

              <View style={styles.rowBtns}>
                <View style={styles.half}>
                  <MobileButton
                    label={
                      gpsLoading
                        ? 'Capturing GPS...'
                        : geoLatitude !== null
                          ? 'Retry / Refresh GPS'
                          : 'Capture GPS'
                    }
                    variant="outline"
                    loading={gpsLoading}
                    onPress={() => void handleCaptureGps()}
                  />
                </View>
                {gpsCanOpenSettings ? (
                  <View style={styles.half}>
                    <MobileButton
                      label="Open App Settings"
                      variant="outline"
                      onPress={() => void openDeviceLocationSettings()}
                    />
                  </View>
                ) : geoLatitude !== null ? (
                  <View style={styles.half}>
                    <MobileButton
                      label="Clear GPS"
                      variant="outline"
                      onPress={() => {
                        setGeoLatitude(null);
                        setGeoLongitude(null);
                        setGeoAccuracyMeters(null);
                        setGeoCapturedAt(null);
                        setGpsStatusNote(null);
                        setGpsCanOpenSettings(false);
                      }}
                    />
                  </View>
                ) : null}
              </View>
            </View>

            <View style={styles.obsRow}>
              <View style={styles.obsInfo}>
                <Text style={styles.subFieldLabel}>Observation Timestamp</Text>
                <Text style={styles.obsValue}>{new Date(observedAt).toLocaleString()}</Text>
              </View>
              <Pressable
                accessibilityRole="button"
                onPress={() => setObservedAt(new Date().toISOString())}
                style={styles.obsRefreshBtn}
              >
                <Text style={styles.obsRefreshText}>Set Now</Text>
              </Pressable>
            </View>

            <FormField label={t('fieldLocality')} value={locality} onChangeText={setLocality} />
            <View style={styles.rowBtns}>
              <View style={styles.half}>
                <FormField
                  label="PIN / Postal Code"
                  value={pinCode}
                  onChangeText={setPinCode}
                  keyboardType="numeric"
                  maxLength={16}
                />
              </View>
              <View style={styles.half}>
                <FormField label="Ward / GP" value={wardOrGp} onChangeText={setWardOrGp} />
              </View>
            </View>
            <FormField label="Nearby Landmark" value={landmark} onChangeText={setLandmark} />
            {isVolunteer ? (
              <FormField
                label="Street / Site Address (NGO Internal)"
                value={addressLine}
                onChangeText={setAddressLine}
              />
            ) : null}
            <View style={styles.rowBtns}>
              <View style={styles.half}>
                <FormField label={t('fieldCity')} value={city} onChangeText={setCity} />
              </View>
              <View style={styles.half}>
                <FormField label={t('fieldDistrict')} value={district} onChangeText={setDistrict} />
              </View>
            </View>
            <FormField
              label={t('fieldState')}
              value={stateProvince}
              onChangeText={setStateProvince}
            />
          </SectionCard>

          {/* Affected Population & Impact (Distinct from Required Resources) */}
          <SectionCard
            title="4. Affected Population & Scope"
            subtitle="Record estimated people and families affected. Keep beneficiary counts separate from required supplies."
          >
            <View style={styles.rowBtns}>
              <View style={styles.half}>
                <FormField
                  label="Affected People (Optional)"
                  value={peopleCount}
                  onChangeText={setPeopleCount}
                  keyboardType="numeric"
                  placeholder="e.g. 45"
                />
              </View>
              <View style={styles.half}>
                <FormField
                  label="Affected Families (Optional)"
                  value={familiesCount}
                  onChangeText={setFamiliesCount}
                  keyboardType="numeric"
                  placeholder="e.g. 12"
                />
              </View>
            </View>
            {isVolunteer ? (
              <FormField
                label="Beneficiary / Family Context (Optional)"
                value={beneficiaryFamilyInfo}
                onChangeText={setBeneficiaryFamilyInfo}
                multiline
                numberOfLines={2}
              />
            ) : (
              <FormField
                label={t('fieldTimeframe')}
                value={timeframeLabel}
                onChangeText={setTimeframeLabel}
                placeholder="e.g. Within 24 hours / This week"
              />
            )}
          </SectionCard>

          {/* Section 5: Required Resources (Independent) OR Contact & Source Info (Volunteer) */}
          {!isVolunteer ? (
            <SectionCard
              title="5. Required Resources & Source Disclosure"
              subtitle="Specify tangible supplies or assistance items required (distinct from affected families)."
            >
              {resources.map((item, idx) => (
                <View key={`${item.name}-${idx}`} style={styles.resRow}>
                  <Text style={styles.resText}>
                    {item.name} — {item.quantity} {item.unit}
                  </Text>
                  <Pressable
                    accessibilityRole="button"
                    onPress={() => setResources((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    <Text style={styles.removeLink}>{t('remove')}</Text>
                  </Pressable>
                </View>
              ))}
              <FormField
                label={t('resourceName')}
                value={resName}
                onChangeText={setResName}
                placeholder="e.g. Drinking water, ORS kits, tarpaulins"
              />
              <View style={styles.rowBtns}>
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
                    placeholder="kits / liters / kg"
                  />
                </View>
              </View>
              <MobileButton label={t('addResource')} variant="outline" onPress={handleAddResource} />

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
          ) : (
            <SectionCard
              title="5. Contact & Source Notes (NGO Private)"
              subtitle="Stored privately for your NGO's Needs Officer verification workflow."
            >
              <FormField
                label="Local Contact Name (Optional)"
                value={contactName}
                onChangeText={setContactName}
              />
              <View style={styles.rowBtns}>
                <View style={styles.half}>
                  <FormField
                    label="Contact Phone (Optional)"
                    value={contactPhone}
                    onChangeText={setContactPhone}
                    keyboardType="phone-pad"
                  />
                </View>
                <View style={styles.half}>
                  <FormField
                    label="Contact Email (Optional)"
                    value={contactEmail}
                    onChangeText={setContactEmail}
                    keyboardType="email-address"
                    autoCapitalize="none"
                  />
                </View>
              </View>
              <FormField
                label="Source of Information"
                value={sourceOfInfo}
                onChangeText={setSourceOfInfo}
                placeholder="e.g. Direct field visit, local community leader"
              />
              <FormField
                label="Additional Feedback / Field Notes"
                value={additionalFeedback}
                onChangeText={setAdditionalFeedback}
                multiline
                numberOfLines={2}
              />
            </SectionCard>
          )}

          {/* Section 6: Supporting Evidence & Documents (Shared across BOTH roles!) */}
          <SectionCard
            title="6. Supporting Evidence & Documents"
            subtitle="Attach field photos, consent sheets, or PDF documents. Original files are stored privately and never overwritten by AI."
          >
            <Pressable
              accessibilityRole="button"
              onPress={() => setShowEvidenceExamples((v) => !v)}
              style={styles.examplesToggle}
            >
              <Text style={styles.examplesToggleText}>
                {showEvidenceExamples ? 'Hide' : 'Show'} suggested supporting evidence examples
              </Text>
            </Pressable>
            {showEvidenceExamples ? (
              <View style={styles.examplesList}>
                {SUPPORTING_EVIDENCE_EXAMPLES.map((ex, i) => (
                  <Text key={`ev-ex-${i}`} style={styles.exampleItem}>
                    • {ex}
                  </Text>
                ))}
              </View>
            ) : null}

            <View style={styles.rowBtns}>
              <View style={styles.third}>
                <MobileButton
                  label="Camera"
                  variant="outline"
                  onPress={() => void handleAddAttachment('camera')}
                />
              </View>
              <View style={styles.third}>
                <MobileButton
                  label="Gallery"
                  variant="outline"
                  onPress={() => void handleAddAttachment('gallery')}
                />
              </View>
              <View style={styles.third}>
                <MobileButton
                  label="Document"
                  variant="outline"
                  onPress={() => void handleAddAttachment('document')}
                />
              </View>
            </View>

            {attachments.length > 0 ? (
              <View style={styles.attList}>
                {attachments.map((att) => (
                  <View key={att.localId} style={styles.attRow}>
                    <View style={styles.attInfo}>
                      <Text style={styles.attName} numberOfLines={1}>
                        {att.fileName}
                      </Text>
                      <Text style={styles.attMeta}>
                        {formatFileSize(att.fileSizeBytes)} · {att.uploadStatus}
                      </Text>
                    </View>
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
                    ) : (
                      <StatusBadge label="Uploaded" tone="success" />
                    )}
                  </View>
                ))}
              </View>
            ) : (
              <Text style={styles.mutedNote}>No supporting evidence attached yet.</Text>
            )}
          </SectionCard>

          {/* Actions */}
          <View style={styles.actions}>
            <MobileButton
              label={t('saveDraft')}
              variant="outline"
              loading={savingDraft}
              onPress={() => void handleSaveDraft()}
            />
            <MobileButton
              label={t('reviewAndSubmit')}
              disabled={!canSubmit}
              loading={submitting}
              onPress={() => void handleReviewAndSubmit()}
            />
            {editingLocalId ? (
              <MobileButton
                label={t('deleteDraft')}
                variant="danger"
                onPress={() => setDeleteConfirmOpen(true)}
              />
            ) : null}
          </View>

          <ConfirmationModal
            visible={confirmOpen}
            title={t('confirmSubmitTitle')}
            body={
              isVolunteer
                ? `Submit this field report to ${user?.membership.organizationName || 'your NGO'} for Needs Officer review?`
                : distributionMode === 'specific_ngo' && selectedOrgName
                  ? `Submit this Independent Field Reporter need directly to ${selectedOrgName} for legitimacy verification? It will not enter the public Needs Pool until verified.`
                  : 'Submit this Independent Field Reporter need to all eligible verified NGOs for legitimacy verification? It will not appear in the Verified Needs Pool until verified by an NGO.'
            }
            checkboxLabel={t('confirmSubmitHuman')}
            confirmLabel={submitting ? t('submitting') : t('submitNow')}
            cancelLabel={t('cancel')}
            loading={submitting}
            onCancel={() => setConfirmOpen(false)}
            onConfirm={() => void handleConfirmedSubmit()}
          />

          <ConfirmationModal
            visible={deleteConfirmOpen}
            title={t('deleteDraft')}
            body={t('confirmDeleteDraft')}
            confirmLabel={t('deleteDraft')}
            cancelLabel={t('cancel')}
            danger
            onCancel={() => setDeleteConfirmOpen(false)}
            onConfirm={() => void handleDeleteLocalDraft()}
          />
        </ScrollView>
      </KeyboardAvoidingView>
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
    paddingBottom: spacing.xxl,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  backBtn: {
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  backBtnText: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.primaryDarkText,
  },
  screenTitle: {
    flex: 1,
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  aiStack: {
    gap: spacing.sm,
  },
  aiHint: {
    fontSize: typography.micro,
    color: colors.primaryDarkText,
    fontWeight: '600',
  },
  aiWarnLine: {
    fontSize: typography.micro,
    color: colors.warningText,
  },
  warnBox: {
    gap: spacing.xs,
    padding: spacing.sm,
    borderRadius: radii.sm,
    backgroundColor: colors.warningSoft,
    borderWidth: 1,
    borderColor: colors.warning,
  },
  warnText: {
    fontSize: typography.caption,
    color: colors.warningText,
  },
  mutedNote: {
    fontSize: typography.caption,
    color: colors.textMuted,
    lineHeight: 18,
  },
  distGrid: {
    gap: spacing.sm,
  },
  distOption: {
    padding: spacing.md,
    borderRadius: radii.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    backgroundColor: colors.background,
    gap: spacing.xs,
  },
  distOptionSelected: {
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
  },
  distHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.xs,
  },
  distTitle: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
    flex: 1,
  },
  distBody: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    lineHeight: 18,
  },
  ngoPickerBox: {
    marginTop: spacing.md,
    paddingTop: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    gap: spacing.xs,
  },
  ngoList: {
    gap: spacing.xs,
    marginTop: spacing.xs,
  },
  ngoRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: spacing.sm,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    gap: spacing.sm,
  },
  ngoRowSelected: {
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
  },
  ngoRowInfo: {
    flex: 1,
  },
  ngoName: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  ngoMeta: {
    fontSize: typography.micro,
    color: colors.textSecondary,
    marginTop: 2,
  },
  selectedNgoConfirm: {
    marginTop: spacing.xs,
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.primaryDarkText,
  },
  retryWrap: {
    gap: spacing.xs,
  },
  subFieldLabel: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textSecondary,
    marginBottom: spacing.xs,
  },
  multiChipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
    marginBottom: spacing.md,
  },
  multiChip: {
    paddingHorizontal: spacing.sm,
    paddingVertical: 6,
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.background,
  },
  multiChipActive: {
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
  },
  multiChipText: {
    fontSize: typography.micro,
    fontWeight: '600',
    color: colors.textSecondary,
  },
  multiChipTextActive: {
    color: colors.primaryDarkText,
    fontWeight: '700',
  },
  gpsCard: {
    padding: spacing.md,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.background,
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  gpsHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  gpsTitle: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  gpsCoordsBox: {
    gap: 2,
  },
  gpsCoordsText: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.primaryDarkText,
  },
  gpsMetaText: {
    fontSize: typography.micro,
    color: colors.textMuted,
  },
  obsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.xs,
    marginBottom: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  obsInfo: {
    flex: 1,
  },
  obsValue: {
    fontSize: typography.caption,
    color: colors.textPrimary,
    fontWeight: '600',
  },
  obsRefreshBtn: {
    paddingHorizontal: spacing.sm,
    paddingVertical: 6,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.primary,
  },
  obsRefreshText: {
    fontSize: typography.micro,
    fontWeight: '700',
    color: colors.primaryDarkText,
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
  third: {
    flex: 1,
    minWidth: 90,
  },
  resRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    marginBottom: spacing.xs,
  },
  resText: {
    fontSize: typography.body,
    color: colors.textPrimary,
    flex: 1,
  },
  removeLink: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.dangerText,
  },
  switchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: spacing.md,
    paddingTop: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    gap: spacing.sm,
  },
  switchLabel: {
    flex: 1,
    fontSize: typography.caption,
    color: colors.textSecondary,
    lineHeight: 18,
  },
  examplesToggle: {
    marginBottom: spacing.sm,
  },
  examplesToggleText: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.primaryDarkText,
  },
  examplesList: {
    padding: spacing.sm,
    borderRadius: radii.sm,
    backgroundColor: colors.background,
    borderWidth: 1,
    borderColor: colors.border,
    marginBottom: spacing.sm,
    gap: 2,
  },
  exampleItem: {
    fontSize: typography.micro,
    color: colors.textSecondary,
    lineHeight: 16,
  },
  attList: {
    marginTop: spacing.sm,
    gap: spacing.xs,
  },
  attRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: spacing.sm,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.background,
    gap: spacing.sm,
  },
  attInfo: {
    flex: 1,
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
  actions: {
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
});
