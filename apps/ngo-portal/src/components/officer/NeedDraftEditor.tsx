'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Eye,
  Flame,
  Loader2,
  Lock,
  Plus,
  Save,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedCategory,
  type NeedDraftAiAssistResponse,
  type NeedDraftDetail,
  type NeedIntakeAiExtractResponse,
  type NeedResourceRequirement,
  type NeedUrgency,
  type SkillCatalogCategoryItem,
  type SourceSubmissionSummary,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  DEFAULT_PORTAL_AI_ASSIST_ENABLED,
  readPortalAiPreference,
  savePortalAiPreferenceToBackend,
  syncPortalAiPreferenceFromBackend,
} from '@/lib/ai-preferences';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  CATEGORY_LABELS,
  DRAFT_AI_AVAILABILITY_LABELS,
  MISSING_FIELD_LABELS,
  WORKFLOW_STATUS_LABELS,
  WORKFLOW_STATUS_STYLES,
  formatOfficerDate,
  getDraftReadinessBadge,
} from '@/components/officer/officer-utils';
import { UrgencySlider } from '@/components/officer/UrgencySlider';
import { CategorySkillSelector } from '@/components/officer/CategorySkillSelector';
import { InventoryAssistancePanel } from '@/components/officer/InventoryAssistancePanel';
import { MultilingualTranslationPanel } from '@/components/officer/MultilingualTranslationPanel';
import { NeedIntakeAiPanel } from '@/components/officer/NeedIntakeAiPanel';
import {
  DEFAULT_SKILL_CATALOG,
  type SelectedSkillDraftItem,
  URGENCY_SCALE,
  computeTotalSkilledPeople,
  findCategoryForSkill,
  getSelectedCategoriesSummary,
  getUrgencyScaleLevel,
  hydrateSelectedSkills,
  resolveSkillCatalog,
  validateSkillCountInput,
} from '@/components/officer/skill-catalog-config';

export interface NeedDraftEditorProps {
  mode: 'create' | 'edit';
  initialDraft?: NeedDraftDetail | null;
  initialGroupId?: string | null;
  initialSubmissionIds?: string[];
  initialSourceSubmissions?: SourceSubmissionSummary[];
  focusAiIntake?: boolean;
}

export function NeedDraftEditor({
  mode,
  initialDraft = null,
  initialGroupId = null,
  initialSubmissionIds = [],
  initialSourceSubmissions = [],
  focusAiIntake = false,
}: NeedDraftEditorProps) {
  const router = useRouter();
  const { context, selectedBranchId, refreshCounts } = useOfficerWorkspace();

  const [skillCatalog, setSkillCatalog] = useState<SkillCatalogCategoryItem[]>([
    ...DEFAULT_SKILL_CATALOG,
  ]);
  const [catalogError, setCatalogError] = useState<string | null>(null);

  // Formal Need Draft fields
  const [title, setTitle] = useState(initialDraft?.title || '');
  const [description, setDescription] = useState(initialDraft?.description || '');
  const [addressLine, setAddressLine] = useState(initialDraft?.address_line || '');
  const [locality, setLocality] = useState(initialDraft?.locality || '');
  const [city, setCity] = useState(initialDraft?.city || '');
  const [district, setDistrict] = useState(initialDraft?.district || '');
  const [stateProvince, setStateProvince] = useState(initialDraft?.state_province || '');
  const [pinCode, setPinCode] = useState(initialDraft?.pin_code || '');
  const [countryCode, setCountryCode] = useState(initialDraft?.country_code || 'IN');
  const [urgency, setUrgency] = useState<NeedUrgency>(initialDraft?.urgency || 'medium');
  const [category, setCategory] = useState<NeedCategory>(
    initialDraft?.category || 'healthcare'
  );
  const [primaryCategoryManuallySet, setPrimaryCategoryManuallySet] = useState<boolean>(
    Boolean(initialDraft?.category)
  );
  const [selectedSkills, setSelectedSkills] = useState<SelectedSkillDraftItem[]>(() =>
    hydrateSelectedSkills(
      initialDraft?.required_skills,
      initialDraft?.category || 'healthcare',
      [...DEFAULT_SKILL_CATALOG]
    )
  );
  const [showSkillValidation, setShowSkillValidation] = useState(false);

  const [manpowerRequired, setManpowerRequired] = useState<boolean>(
    initialDraft?.manpower_required ?? false
  );
  const [minManpower, setMinManpower] = useState<string>(
    initialDraft?.min_manpower_required != null ? String(initialDraft.min_manpower_required) : ''
  );
  const [contactName, setContactName] = useState(initialDraft?.contact_name || '');
  const [contactPhone, setContactPhone] = useState(initialDraft?.contact_phone || '');
  const [contactEmail, setContactEmail] = useState(initialDraft?.contact_email || '');
  const [branchId, setBranchId] = useState(
    initialDraft?.branch_id || selectedBranchId || ''
  );
  const [targetDate, setTargetDate] = useState(initialDraft?.target_date || '');
  const [timeframeLabel, setTimeframeLabel] = useState(initialDraft?.timeframe_label || '');
  const [isSensitive, setIsSensitive] = useState<boolean>(
    initialDraft?.is_sensitive_or_high_impact ?? false
  );
  const [requiredResources, setRequiredResources] = useState<NeedResourceRequirement[]>(
    initialDraft?.required_resources || []
  );
  const [resName, setResName] = useState('');
  const [resQty, setResQty] = useState('1');
  const [resUnit, setResUnit] = useState('kits');

  // Assistive AI state (backed by server worker_profiles.ai_assist_enabled; localStorage cache)
  const [aiAssistEnabled, setAiAssistEnabled] = useState<boolean>(
    () => readPortalAiPreference() ?? DEFAULT_PORTAL_AI_ASSIST_ENABLED
  );
  const [aiPrefSaving, setAiPrefSaving] = useState(false);
  const [aiPrefSyncNotice, setAiPrefSyncNotice] = useState<string | null>(null);
  const [aiProvenance, setAiProvenance] = useState<Record<string, unknown> | null>(
    initialDraft?.ai_provenance || null
  );
  const [suggestedFields, setSuggestedFields] = useState<string[]>(() => {
    const rawProv = initialDraft?.ai_provenance;
    const suggested =
      rawProv && Array.isArray(rawProv.suggested_fields)
        ? (rawProv.suggested_fields as string[])
        : [];
    const edited =
      rawProv && Array.isArray(rawProv.human_edited_fields)
        ? new Set(rawProv.human_edited_fields as string[])
        : new Set<string>();
    return suggested.filter((f) => !edited.has(f));
  });
  const [humanEditedFields, setHumanEditedFields] = useState<string[]>(() => {
    const rawProv = initialDraft?.ai_provenance;
    return rawProv && Array.isArray(rawProv.human_edited_fields)
      ? (rawProv.human_edited_fields as string[])
      : [];
  });
  const [aiAssistResult, setAiAssistResult] = useState<NeedDraftAiAssistResponse | null>(null);
  const [pendingAiSuggestion, setPendingAiSuggestion] =
    useState<NeedDraftAiAssistResponse | null>(null);
  const [preAiSnapshot, setPreAiSnapshot] = useState<{
    title: string;
    description: string;
    category: NeedCategory;
    urgency: NeedUrgency;
    locality: string;
    city: string;
    district: string;
    stateProvince: string;
    pinCode: string;
    countryCode: string;
    requiredResources: NeedResourceRequirement[];
    aiProvenance: Record<string, unknown> | null;
    suggestedFields: string[];
    humanEditedFields: string[];
  } | null>(null);
  const [aiLoading, setAiLoading] = useState(false);

  useEffect(() => {
    let active = true;
    syncPortalAiPreferenceFromBackend(apiClient).then((result) => {
      if (!active) return;
      setAiAssistEnabled(result.enabled);
      setAiPrefSyncNotice(result.synced ? null : result.error);
    });
    return () => {
      active = false;
    };
  }, []);

  const handleToggleAiAssist = async () => {
    if (aiPrefSaving) return;
    const previous = aiAssistEnabled;
    const next = !previous;
    setAiPrefSaving(true);
    setAiPrefSyncNotice(null);
    const result = await savePortalAiPreferenceToBackend(apiClient, next, previous);
    setAiAssistEnabled(result.enabled);
    if (!result.synced && result.error) {
      setAiPrefSyncNotice(result.error);
    }
    setAiPrefSaving(false);
  };

  // Need Draft Preview & Final Officer Review Modal
  const [reviewModalMode, setReviewModalMode] = useState<'closed' | 'preview' | 'submit'>('closed');
  const [humanConfirmedReview, setHumanConfirmedReview] = useState(false);

  const [isDirty, setIsDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [inlineErrors, setInlineErrors] = useState<Record<string, string>>({});
  const [bannerError, setBannerError] = useState<string | null>(null);
  const [bannerSuccess, setBannerSuccess] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiClient.needsOfficer
      .getCategoriesSkillsCatalog()
      .then((res) => {
        if (!active) return;
        const resolvedCatalog = resolveSkillCatalog(res);
        setSkillCatalog(resolvedCatalog);
        // Enrich hydrated skill labels/categories without overwriting entered counts
        setSelectedSkills((prev) =>
          prev.map((item) => {
            const meta = findCategoryForSkill(
              item.skill_code,
              resolvedCatalog,
              item.category_code
            );
            return {
              ...item,
              category_code: item.category_code || meta.category_code,
              category_label: meta.category_label || item.category_label,
              skill_label: item.skill_label || meta.skill_label || item.skill_code,
              description: item.description || meta.description,
            };
          })
        );
      })
      .catch((err) => {
        if (!active) return;
        setCatalogError(getSafeUserErrorMessage(err, 'Could not load category skills catalog.'));
      });
    return () => {
      active = false;
    };
  }, []);

  // Warn before accidental browser navigation when unsaved edits exist
  useEffect(() => {
    if (!isDirty) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [isDirty]);

  const markFieldEdited = (fieldKey: string) => {
    setIsDirty(true);
    setSuggestedFields((prev) =>
      prev.includes(fieldKey) ? prev.filter((f) => f !== fieldKey) : prev
    );
    setHumanEditedFields((prev) =>
      prev.includes(fieldKey) ? prev : [...prev, fieldKey]
    );
  };

  const handlePrimaryCategoryChange = (nextCategory: NeedCategory) => {
    setCategory(nextCategory);
    setPrimaryCategoryManuallySet(true);
    markFieldEdited('category');
  };

  const handleToggleSkill = (cat: SkillCatalogCategoryItem, skillCode: string) => {
    const skillDef = cat.skills.find((s) => s.code === skillCode);
    if (!skillDef) return;

    const alreadySelected = selectedSkills.some((s) => s.skill_code === skillCode);
    if (alreadySelected) {
      setSelectedSkills((prev) => prev.filter((s) => s.skill_code !== skillCode));
    } else {
      // Auto-align Primary Need Category on first domain skill selection if officer has not explicitly set one
      if (selectedSkills.length === 0 && !primaryCategoryManuallySet && cat.need_category) {
        setCategory(cat.need_category);
      }
      setSelectedSkills((prev) => [
        ...prev,
        {
          category_code: cat.code,
          category_label: cat.label,
          skill_code: skillDef.code,
          skill_label: skillDef.label,
          description: skillDef.description,
          // Never assign an arbitrary default count; explicitly prompt officer for required skilled people
          countInput: '',
        },
      ]);
    }
    setIsDirty(true);
    setInlineErrors((prev) => {
      if (!prev.skills) return prev;
      const next = { ...prev };
      delete next.skills;
      return next;
    });
  };

  const handleChangeSkillCount = (skillCode: string, rawVal: string) => {
    setSelectedSkills((prev) =>
      prev.map((item) =>
        item.skill_code === skillCode ? { ...item, countInput: rawVal } : item
      )
    );
    setIsDirty(true);
    setInlineErrors((prev) => {
      if (!prev.skills) return prev;
      const next = { ...prev };
      delete next.skills;
      return next;
    });
  };

  const handleRemoveSkill = (skillCode: string) => {
    setSelectedSkills((prev) => prev.filter((item) => item.skill_code !== skillCode));
    setIsDirty(true);
  };

  const handleToggleManpower = (enabled: boolean) => {
    setManpowerRequired(enabled);
    if (!enabled) {
      setMinManpower('');
      setInlineErrors((prev) => {
        const next = { ...prev };
        delete next.min_manpower_required;
        return next;
      });
    }
    setIsDirty(true);
  };

  const handleFillOrgContact = () => {
    if (!context) return;
    const selectedBranch = context.accessible_branches.find((b) => b.id === branchId);
    setContactName(context.user_full_name || context.organization_name || '');
    setContactEmail(
      selectedBranch?.contact_email || context.organization_contact_email || ''
    );
    setContactPhone(
      selectedBranch?.contact_phone || context.organization_contact_phone || ''
    );
    setIsDirty(true);
  };

  const totalSkilledPeople = useMemo(
    () => computeTotalSkilledPeople(selectedSkills),
    [selectedSkills]
  );

  const selectedCategorySummaries = useMemo(
    () => getSelectedCategoriesSummary(selectedSkills),
    [selectedSkills]
  );

  const currentUrgencyLevel = useMemo(() => getUrgencyScaleLevel(urgency), [urgency]);

  const missingFields = useMemo(() => {
    const missing: string[] = [];
    if (title.trim().length < 3) missing.push('title');
    if (description.trim().length < 10) missing.push('description');
    if (!addressLine.trim() && !locality.trim()) missing.push('address_line');
    if (city.trim().length < 2) missing.push('city');
    if (stateProvince.trim().length < 2) missing.push('state_province');
    if (!urgency) missing.push('urgency');
    if (!category) missing.push('category');
    if (
      selectedSkills.some((s) => validateSkillCountInput(s.countInput).status !== 'valid')
    ) {
      missing.push('skill_counts');
    }
    if (manpowerRequired) {
      const n = Number(minManpower);
      if (!minManpower || !Number.isInteger(n) || n < 1) {
        missing.push('min_manpower_required');
      }
    }
    if (!contactName.trim() || (!contactPhone.trim() && !contactEmail.trim())) {
      missing.push('contact_details');
    }
    return missing;
  }, [
    title,
    description,
    addressLine,
    locality,
    city,
    stateProvince,
    urgency,
    category,
    selectedSkills,
    manpowerRequired,
    minManpower,
    contactName,
    contactPhone,
    contactEmail,
  ]);

  const validateForm = (forSubmission: boolean): boolean => {
    const errs: Record<string, string> = {};
    if (title.trim().length < 3) {
      errs.title = 'Title is required (at least 3 characters).';
    }

    const trimmedPin = pinCode.trim();
    const normalizedCountry = (countryCode.trim() || 'IN').toUpperCase();
    if (trimmedPin) {
      if (normalizedCountry === 'IN' && !/^[1-9][0-9]{5}$/.test(trimmedPin)) {
        errs.pin_code =
          'Indian PIN code must be a 6-digit number not starting with 0 (e.g., 743370), or leave blank if unknown.';
      } else if (
        normalizedCountry !== 'IN' &&
        !/^[A-Za-z0-9][A-Za-z0-9 -]{1,14}[A-Za-z0-9]$/.test(trimmedPin)
      ) {
        errs.pin_code = 'Postal code must be 3 to 16 alphanumeric characters.';
      }
    }

    // Validate skill counts:
    // - Always reject invalid/negative/zero/decimal entries even when saving a draft.
    // - Require every selected skill to have an explicit positive whole number before submission.
    let skillErrorFound: string | null = null;
    for (const s of selectedSkills) {
      const check = validateSkillCountInput(s.countInput);
      if (check.status === 'invalid') {
        skillErrorFound = `Skill "${s.skill_label}": ${check.message}`;
        break;
      }
      if (forSubmission && check.status === 'empty') {
        skillErrorFound = `Enter required skilled people (at least 1) for "${s.skill_label}" before submitting.`;
        break;
      }
    }
    if (skillErrorFound) {
      errs.skills = skillErrorFound;
      setShowSkillValidation(true);
    }

    if (forSubmission) {
      if (description.trim().length < 10) {
        errs.description = 'Description is required (at least 10 characters).';
      }
      if (!addressLine.trim() && !locality.trim()) {
        errs.address_line = 'Provide a street/site address or locality.';
      }
      if (city.trim().length < 2) {
        errs.city = 'City is required.';
      }
      if (stateProvince.trim().length < 2) {
        errs.state_province = 'State / Province is required.';
      }
      if (manpowerRequired) {
        const parsed = Number(minManpower);
        if (!minManpower || !Number.isInteger(parsed) || parsed < 1) {
          errs.min_manpower_required =
            'Minimum manpower required must be a whole number of at least 1.';
        }
      }
      if (!contactName.trim() || (!contactPhone.trim() && !contactEmail.trim())) {
        errs.contact_details =
          'Provide an NGO coordination contact name along with a phone number or email.';
      }
    }
    setInlineErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const buildPayload = () => ({
    title: title.trim(),
    description: description.trim(),
    branch_id: branchId || null,
    assessment_group_id: initialDraft?.assessment_group_id || initialGroupId || null,
    source_submission_ids:
      mode === 'create' ? initialSubmissionIds : undefined,
    address_line: addressLine.trim() || null,
    locality: locality.trim() || null,
    city: city.trim(),
    district: district.trim() || null,
    state_province: stateProvince.trim(),
    pin_code: pinCode.trim() || null,
    country_code: countryCode.trim().toUpperCase() || 'IN',
    urgency,
    category,
    required_skills: selectedSkills.map((s) => {
      const check = validateSkillCountInput(s.countInput);
      return {
        category_code: s.category_code,
        category_label: s.category_label,
        skill_code: s.skill_code,
        skill_label: s.skill_label,
        min_people: check.status === 'valid' ? check.value : 0,
      };
    }),
    required_resources: requiredResources
      .filter((r) => r.name.trim().length > 0)
      .map((r) => ({
        name: r.name.trim(),
        quantity: Math.max(1, Number(r.quantity) || 1),
        unit: r.unit.trim() || 'units',
      })),
    manpower_required: manpowerRequired,
    min_manpower_required:
      manpowerRequired && minManpower !== '' ? Number(minManpower) : null,
    target_date: targetDate || null,
    timeframe_label: timeframeLabel.trim() || null,
    contact_name: contactName.trim() || null,
    contact_phone: contactPhone.trim() || null,
    contact_email: contactEmail.trim() || null,
    is_sensitive_or_high_impact: isSensitive,
    ai_provenance: aiProvenance
      ? {
          ...aiProvenance,
          human_edited:
            Boolean(aiProvenance.human_edited) || humanEditedFields.length > 0,
          human_edited_fields: humanEditedFields,
        }
      : null,
  });

  const effectiveGroupId = initialDraft?.assessment_group_id || initialGroupId || null;
  const sourceSubs = initialDraft?.source_submissions || initialSourceSubmissions;
  const effectiveSourceIds = useMemo(() => {
    const ids = new Set<string>(initialSubmissionIds);
    for (const s of sourceSubs) {
      ids.add(s.id);
    }
    return Array.from(ids);
  }, [initialSubmissionIds, sourceSubs]);

  const sourceBeneficiaryTotals = useMemo(() => {
    let families = 0;
    let people = 0;
    let hasFamilies = false;
    let hasPeople = false;
    for (const s of sourceSubs) {
      if (typeof s.affected_families_count === 'number') {
        families += s.affected_families_count;
        hasFamilies = true;
      }
      if (typeof s.affected_people_count === 'number') {
        people += s.affected_people_count;
        hasPeople = true;
      }
    }
    return {
      families: hasFamilies ? families : null,
      people: hasPeople ? people : null,
    };
  }, [sourceSubs]);

  const canUseAiAssist = Boolean(effectiveGroupId || effectiveSourceIds.length > 0);
  const uncertainFields = useMemo(() => {
    if (aiAssistResult?.uncertain_fields) return new Set(aiAssistResult.uncertain_fields);
    const stored = aiProvenance && Array.isArray(aiProvenance.uncertain_fields)
      ? (aiProvenance.uncertain_fields as string[])
      : [];
    return new Set(stored);
  }, [aiAssistResult, aiProvenance]);

  const handleAddResource = () => {
    const trimmed = resName.trim();
    if (!trimmed) return;
    const parsedQty = Math.max(1, Number(resQty) || 1);
    setRequiredResources((prev) => [
      ...prev,
      { name: trimmed, quantity: parsedQty, unit: resUnit.trim() || 'units' },
    ]);
    setResName('');
    setResQty('1');
    markFieldEdited('required_resources');
  };

  const handleUpdateResource = (
    idx: number,
    patch: Partial<NeedResourceRequirement>
  ) => {
    setRequiredResources((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, ...patch } : item))
    );
    markFieldEdited('required_resources');
  };

  const handleRemoveResource = (idx: number) => {
    setRequiredResources((prev) => prev.filter((_, i) => i !== idx));
    markFieldEdited('required_resources');
  };

  const applySuggestionFields = (
    suggestion: NeedDraftAiAssistResponse,
    onlyEmpty: boolean
  ) => {
    const populated: string[] = [];
    const canFill = (fieldKey: string, currentlyEmpty: boolean) =>
      !onlyEmpty || (currentlyEmpty && !humanEditedFields.includes(fieldKey));

    if (suggestion.suggested_title && canFill('title', !title.trim())) {
      setTitle(suggestion.suggested_title);
      populated.push('title');
    }
    if (suggestion.problem_summary && canFill('description', !description.trim())) {
      setDescription(suggestion.problem_summary);
      populated.push('description');
    }
    if (
      canFill('category', !primaryCategoryManuallySet)
    ) {
      setCategory(suggestion.category);
      setPrimaryCategoryManuallySet(true);
      populated.push('category');
    }
    if (!onlyEmpty || !humanEditedFields.includes('urgency')) {
      if (!onlyEmpty) {
        setUrgency(suggestion.urgency);
        populated.push('urgency');
      }
    }
    if (suggestion.locality && canFill('locality', !locality.trim())) {
      setLocality(suggestion.locality);
      populated.push('locality');
    }
    if (suggestion.city && canFill('city', !city.trim())) {
      setCity(suggestion.city);
      populated.push('city');
    }
    if (suggestion.district && canFill('district', !district.trim())) {
      setDistrict(suggestion.district);
      populated.push('district');
    }
    if (suggestion.state_province && canFill('state_province', !stateProvince.trim())) {
      setStateProvince(suggestion.state_province);
      populated.push('state_province');
    }
    if (suggestion.pin_code && canFill('pin_code', !pinCode.trim())) {
      setPinCode(suggestion.pin_code);
      populated.push('pin_code');
    }
    if (suggestion.country_code && (!onlyEmpty || !countryCode.trim())) {
      setCountryCode(suggestion.country_code);
    }
    if (
      (suggestion.recommended_resources || []).length > 0 &&
      canFill('required_resources', requiredResources.length === 0)
    ) {
      setRequiredResources(suggestion.recommended_resources || []);
      populated.push('required_resources');
    } else if (!onlyEmpty) {
      setRequiredResources(suggestion.recommended_resources || []);
    }
    if (suggestion.relevant_time_window && (!onlyEmpty || !timeframeLabel.trim())) {
      setTimeframeLabel(suggestion.relevant_time_window);
    }

    if (!onlyEmpty) {
      setSuggestedFields(populated);
      setHumanEditedFields((prev) => prev.filter((f) => !populated.includes(f)));
    } else {
      setSuggestedFields((prev) => Array.from(new Set([...prev, ...populated])));
    }

    setAiProvenance({
      ...suggestion.ai_provenance,
      suggested_fields: !onlyEmpty
        ? populated
        : Array.from(new Set([...suggestedFields, ...populated])),
    });
    setAiAssistResult(suggestion);
    setPendingAiSuggestion(null);
    setIsDirty(true);
  };

  const applyIntakeExtraction = (
    extraction: NeedIntakeAiExtractResponse,
    onlyEmpty: boolean
  ) => {
    if (!onlyEmpty) {
      setPreAiSnapshot({
        title,
        description,
        category,
        urgency,
        locality,
        city,
        district,
        stateProvince,
        pinCode,
        countryCode,
        requiredResources,
        aiProvenance,
        suggestedFields,
        humanEditedFields,
      });
    }

    const populated: string[] = [];
    const canFill = (fieldKey: string, currentlyEmpty: boolean) =>
      !onlyEmpty || (currentlyEmpty && !humanEditedFields.includes(fieldKey));

    if (extraction.title && canFill('title', !title.trim())) {
      setTitle(extraction.title);
      populated.push('title');
    }
    if (extraction.description && canFill('description', !description.trim())) {
      setDescription(extraction.description);
      populated.push('description');
    }
    if (extraction.category && canFill('category', !primaryCategoryManuallySet)) {
      setCategory(extraction.category);
      setPrimaryCategoryManuallySet(true);
      populated.push('category');
    }
    if (extraction.urgency && canFill('urgency', !humanEditedFields.includes('urgency'))) {
      setUrgency(extraction.urgency);
      populated.push('urgency');
    }
    if (extraction.address_line && canFill('address_line', !addressLine.trim())) {
      setAddressLine(extraction.address_line);
      populated.push('address_line');
    }
    if (extraction.locality && canFill('locality', !locality.trim())) {
      setLocality(extraction.locality);
      populated.push('locality');
    }
    if (extraction.city && canFill('city', !city.trim())) {
      setCity(extraction.city);
      populated.push('city');
    }
    if (extraction.district && canFill('district', !district.trim())) {
      setDistrict(extraction.district);
      populated.push('district');
    }
    if (extraction.state_province && canFill('state_province', !stateProvince.trim())) {
      setStateProvince(extraction.state_province);
      populated.push('state_province');
    }
    if (extraction.pin_code && canFill('pin_code', !pinCode.trim())) {
      setPinCode(extraction.pin_code);
      populated.push('pin_code');
    }
    if (extraction.country_code && (!onlyEmpty || !countryCode.trim())) {
      setCountryCode(extraction.country_code);
    }
    if (
      (extraction.required_resources || []).length > 0 &&
      canFill('required_resources', requiredResources.length === 0)
    ) {
      setRequiredResources(extraction.required_resources);
      populated.push('required_resources');
    }
    if (extraction.target_date && canFill('target_date', !targetDate.trim())) {
      setTargetDate(extraction.target_date);
      populated.push('target_date');
    }
    if (
      extraction.requested_deadline_text &&
      canFill('timeframe_label', !timeframeLabel.trim())
    ) {
      setTimeframeLabel(extraction.requested_deadline_text);
      populated.push('timeframe_label');
    }

    if (!onlyEmpty) {
      setSuggestedFields(populated);
      setHumanEditedFields((prev) => prev.filter((f) => !populated.includes(f)));
    } else {
      setSuggestedFields((prev) => Array.from(new Set([...prev, ...populated])));
    }

    setAiProvenance({
      ...extraction.ai_provenance,
      suggested_fields: !onlyEmpty
        ? populated
        : Array.from(new Set([...suggestedFields, ...populated])),
    });
    setIsDirty(true);
    setBannerError(null);
    setBannerSuccess(
      extraction.external_ai_used
        ? `AI extracted structured fields via ${extraction.provider_id || 'provider'} (${extraction.model_id || 'model'}). Review, complete missing details, and confirm every field before submitting.`
        : 'Offline test AI extraction populated draft suggestions. Review and edit every field before submitting.'
    );
  };

  const handleRejectAiSuggestion = () => {
    if (pendingAiSuggestion) {
      setPendingAiSuggestion(null);
      setBannerSuccess('New AI suggestion dismissed. Your current draft edits were preserved.');
      return;
    }
    if (preAiSnapshot) {
      setTitle(preAiSnapshot.title);
      setDescription(preAiSnapshot.description);
      setCategory(preAiSnapshot.category);
      setUrgency(preAiSnapshot.urgency);
      setLocality(preAiSnapshot.locality);
      setCity(preAiSnapshot.city);
      setDistrict(preAiSnapshot.district);
      setStateProvince(preAiSnapshot.stateProvince);
      setPinCode(preAiSnapshot.pinCode);
      setCountryCode(preAiSnapshot.countryCode);
      setRequiredResources(preAiSnapshot.requiredResources);
      setAiProvenance(preAiSnapshot.aiProvenance);
      setSuggestedFields(preAiSnapshot.suggestedFields);
      setHumanEditedFields(preAiSnapshot.humanEditedFields);
      setAiAssistResult(null);
      setPreAiSnapshot(null);
      setBannerSuccess('AI suggestion rejected and previous draft fields restored.');
    } else {
      setAiAssistResult(null);
      setSuggestedFields([]);
      setBannerSuccess('AI suggestion dismissed. Continue editing manually.');
    }
  };

  const handleAssistWithAi = async () => {
    if (!canUseAiAssist) return;
    setBannerError(null);
    setBannerSuccess(null);
    setAiLoading(true);
    try {
      const suggestion = await apiClient.needsOfficer.assistDraftWithAi({
        assessment_group_id: effectiveGroupId,
        source_submission_ids: effectiveSourceIds,
        draft_id: initialDraft?.id || undefined,
      });

      const hasExistingHumanContent =
        isDirty || Boolean(title.trim() || description.trim());

      const availLabel =
        DRAFT_AI_AVAILABILITY_LABELS[suggestion.ai_availability_state || 'ai_disabled'] ||
        'Draft suggestion prepared (human review required).';

      if (hasExistingHumanContent) {
        // NEVER silently overwrite human edits — present comparison panel instead
        setPendingAiSuggestion(suggestion);
        setAiAssistResult(suggestion);
        setBannerSuccess(
          `${availLabel}. Your existing edits were preserved — compare and apply or dismiss below.`
        );
      } else {
        setPreAiSnapshot({
          title,
          description,
          category,
          urgency,
          locality,
          city,
          district,
          stateProvince,
          pinCode,
          countryCode,
          requiredResources,
          aiProvenance,
          suggestedFields,
          humanEditedFields,
        });
        applySuggestionFields(suggestion, false);
        setBannerSuccess(
          suggestion.external_ai_used
            ? 'AI-assisted wording populated (non-PII source evidence only). Review and edit every field before saving or submitting.'
            : `${availLabel}. Review and edit every field before saving or submitting.`
        );
      }
    } catch (err) {
      setBannerError(getSafeUserErrorMessage(err, 'Unable to generate AI draft suggestion.'));
    } finally {
      setAiLoading(false);
    }
  };

  const handleSaveDraft = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setBannerError(null);
    setBannerSuccess(null);
    if (!validateForm(false)) return;

    setSaving(true);
    try {
      let saved: NeedDraftDetail;
      if (mode === 'create') {
        saved = await apiClient.needsOfficer.createDraft(buildPayload());
        setIsDirty(false);
        await refreshCounts();
        router.replace(`/officer/drafts/${saved.id}`);
      } else if (initialDraft) {
        saved = await apiClient.needsOfficer.updateDraft(initialDraft.id, buildPayload());
        setIsDirty(false);
        setBannerSuccess('Need Draft saved.');
        await refreshCounts();
      }
    } catch (err) {
      setBannerError(getSafeUserErrorMessage(err, 'Unable to save Need Draft.'));
    } finally {
      setSaving(false);
    }
  };

  const handleOpenPreview = () => {
    setBannerError(null);
    setHumanConfirmedReview(false);
    setReviewModalMode('preview');
  };

  const handleSubmitForApproval = () => {
    setBannerError(null);
    setBannerSuccess(null);
    if (!validateForm(true)) {
      setBannerError('Please complete the highlighted required fields before submitting.');
      return;
    }
    setHumanConfirmedReview(false);
    setReviewModalMode('submit');
  };

  const handleProceedFromPreviewToSubmit = () => {
    if (!validateForm(true)) {
      setReviewModalMode('closed');
      setBannerError('Please complete the highlighted required fields before submitting.');
      return;
    }
    setHumanConfirmedReview(false);
    setReviewModalMode('submit');
  };

  const executeSubmitForApproval = async () => {
    if (!humanConfirmedReview) return;
    setSubmitting(true);
    try {
      let needId = initialDraft?.id;
      if (mode === 'create') {
        const created = await apiClient.needsOfficer.createDraft(buildPayload());
        needId = created.id;
      } else if (initialDraft) {
        await apiClient.needsOfficer.updateDraft(initialDraft.id, buildPayload());
      }
      if (!needId) return;
      await apiClient.needsOfficer.submitDraft(needId);
      setReviewModalMode('closed');
      setIsDirty(false);
      await refreshCounts();
      router.push(`/officer/approvals/${needId}`);
    } catch (err) {
      setBannerError(
        getSafeUserErrorMessage(err, 'Unable to submit Need Draft for approval.')
      );
    } finally {
      setSubmitting(false);
    }
  };

  const primaryCategoryLabel = useMemo(() => {
    const match = skillCatalog.find(
      (c) => c.need_category === category || c.code === category
    );
    return match?.label || CATEGORY_LABELS[category] || category;
  }, [category, skillCatalog]);

  const isDeterministicFallbackMode = Boolean(
    (aiAssistResult && !aiAssistResult.external_ai_used) ||
      (aiProvenance && aiProvenance.external_ai_used === false)
  );

  const renderFieldReviewBadge = (fieldKey: string) => {
    if (suggestedFields.includes(fieldKey)) {
      return (
        <span
          data-testid={`field-suggested-badge-${fieldKey}`}
          className="ml-1.5 inline-flex items-center px-1.5 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-900 text-[10px] font-semibold"
        >
          {isDeterministicFallbackMode
            ? 'Fallback Suggested — Review Required'
            : 'Suggested — Review Required'}
        </span>
      );
    }
    if (humanEditedFields.includes(fieldKey) && (aiProvenance || aiAssistResult)) {
      return (
        <span
          data-testid={`field-edited-badge-${fieldKey}`}
          className="ml-1.5 inline-flex items-center px-1.5 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-semibold"
        >
          Edited by Officer
        </span>
      );
    }
    return null;
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <form
        onSubmit={handleSaveDraft}
        noValidate
        data-testid="need-draft-form"
        className="lg:col-span-2 space-y-5"
      >
        {initialDraft?.workflow_status === 'returned_for_correction' && (
          <div
            data-testid="draft-returned-for-correction-banner"
            className="p-3.5 rounded-xl bg-amber-50 border border-amber-300 text-xs text-amber-950 space-y-1"
          >
            <p className="font-bold flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-amber-700" />
              Returned for correction — review and update the highlighted information.
            </p>
            {initialDraft.rejection_or_return_reason && (
              <p className="text-amber-900">
                Reviewer note: {initialDraft.rejection_or_return_reason}
              </p>
            )}
          </div>
        )}

        {bannerError && (
          <div
            role="alert"
            className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center gap-2"
          >
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{bannerError}</span>
          </div>
        )}

        {bannerSuccess && (
          <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{bannerSuccess}</span>
          </div>
        )}

        {catalogError && (
          <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
            {catalogError}
          </div>
        )}

        {/* AI-Assisted Unstructured Need Intake (Standalone New Need Draft Mode) */}
        {mode === 'create' && !canUseAiAssist && (
          <NeedIntakeAiPanel
            branchId={branchId || null}
            aiAssistEnabled={aiAssistEnabled}
            aiPrefSaving={aiPrefSaving}
            onToggleAiAssist={handleToggleAiAssist}
            hasExistingEdits={isDirty || Boolean(title.trim() || description.trim())}
            onApplyExtraction={applyIntakeExtraction}
            onClearAiIntake={handleRejectAiSuggestion}
            focusOnMount={focusAiIntake}
          />
        )}

        {/* Assistive AI Synthesis Bar (Strictly Non-PII, Officer Review Required) */}
        {canUseAiAssist && (
          <section
            data-testid="ai-assist-panel"
            className="bg-teal-50/60 rounded-xl border border-teal-200 p-4 space-y-2.5 text-xs"
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <p className="font-bold text-slate-900 flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4 text-teal-700" />
                  AI-Assisted Need Draft Synthesis
                </p>
                <p className="text-[11px] text-slate-600 mt-0.5">
                  Synthesizes non-PII group &amp; report fields into an editable draft. Beneficiary
                  contacts and identity documents are never sent. Officer review is required before
                  submission.
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  role="switch"
                  aria-checked={aiAssistEnabled}
                  aria-label="Toggle AI-Assisted Need Draft Synthesis"
                  data-testid="draft-ai-assist-toggle"
                  disabled={aiPrefSaving}
                  onClick={handleToggleAiAssist}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold transition-colors disabled:opacity-60 ${
                    aiAssistEnabled
                      ? 'bg-teal-100 border-teal-300 text-teal-900'
                      : 'bg-white border-slate-300 text-slate-600'
                  }`}
                >
                  <span>
                    {aiPrefSaving ? 'Saving...' : `AI Assist: ${aiAssistEnabled ? 'ON' : 'OFF'}`}
                  </span>
                </button>
                {aiAssistEnabled && (
                  <button
                    type="button"
                    disabled={aiLoading || saving || submitting}
                    onClick={handleAssistWithAi}
                    data-testid="draft-ai-assist-btn"
                    className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-700 hover:bg-teal-800 text-white font-semibold shrink-0 disabled:opacity-50"
                  >
                    {aiLoading ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Sparkles className="w-3.5 h-3.5" />
                    )}
                    <span>{aiLoading ? 'Generating...' : 'Assist with AI'}</span>
                  </button>
                )}
              </div>
            </div>

            {aiPrefSyncNotice && (
              <div
                role="alert"
                data-testid="ai-pref-sync-notice"
                className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900"
              >
                {aiPrefSyncNotice}
              </div>
            )}

            {initialDraft?.ai_context_stale && !aiAssistResult && (
              <div
                data-testid="draft-stale-warning"
                className="p-2.5 rounded-lg bg-amber-100/80 border border-amber-300 text-[11px] text-amber-950"
              >
                <strong>Stale AI Draft Context:</strong> Linked source report(s) changed since this
                draft was assisted ({initialDraft.ai_context_stale_reason || 'source updated'}).
                Review source reports or regenerate a comparison suggestion without overwriting your
                edits.
              </div>
            )}

            {pendingAiSuggestion && (
              <div
                data-testid="draft-ai-compare-panel"
                className="p-3 rounded-lg bg-indigo-50/70 border border-indigo-200 space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-bold text-indigo-950 text-xs">
                    Compare New Suggestion (Your Current Edits Are Preserved)
                  </p>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <button
                      type="button"
                      data-testid="draft-ai-apply-all-btn"
                      onClick={() => applySuggestionFields(pendingAiSuggestion, false)}
                      className="px-2.5 py-1 rounded-md bg-teal-700 hover:bg-teal-800 text-white text-[11px] font-semibold"
                    >
                      Apply Suggestion
                    </button>
                    <button
                      type="button"
                      data-testid="draft-ai-apply-empty-btn"
                      onClick={() => applySuggestionFields(pendingAiSuggestion, true)}
                      className="px-2.5 py-1 rounded-md border border-teal-300 bg-white hover:bg-teal-50 text-teal-900 text-[11px] font-semibold"
                    >
                      Fill Empty Fields Only
                    </button>
                    <button
                      type="button"
                      data-testid="draft-ai-dismiss-compare-btn"
                      onClick={handleRejectAiSuggestion}
                      className="px-2.5 py-1 rounded-md border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-semibold"
                    >
                      Keep My Edits
                    </button>
                  </div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px]">
                  <div className="p-2 rounded bg-white border border-slate-200">
                    <p className="font-semibold text-slate-700 mb-0.5">Current Draft</p>
                    <p className="font-medium text-slate-900">{title || '—'}</p>
                    <p className="text-slate-600 line-clamp-3 mt-0.5">{description || '—'}</p>
                  </div>
                  <div className="p-2 rounded bg-white border border-indigo-200">
                    <p className="font-semibold text-indigo-900 mb-0.5">
                      {pendingAiSuggestion.external_ai_used
                        ? 'New AI-Assisted Suggestion'
                        : 'New Deterministic Synthesis'}
                    </p>
                    <p className="font-medium text-slate-900">
                      {pendingAiSuggestion.suggested_title}
                    </p>
                    <p className="text-slate-600 line-clamp-3 mt-0.5">
                      {pendingAiSuggestion.problem_summary}
                    </p>
                  </div>
                </div>
              </div>
            )}

            {(aiProvenance || aiAssistResult) && (() => {
              const readinessBadge = getDraftReadinessBadge({
                readinessState:
                  aiAssistResult?.readiness_state ||
                  initialDraft?.draft_readiness_state ||
                  (typeof aiProvenance?.readiness_state === 'string'
                    ? aiProvenance.readiness_state
                    : undefined),
                readinessLabel: aiAssistResult?.readiness_label,
                aiContextStale: Boolean(initialDraft?.ai_context_stale && !aiAssistResult),
                humanEdited: isDirty || Boolean(aiProvenance?.human_edited),
                workflowStatus: initialDraft?.workflow_status,
              });
              const availabilityState =
                aiAssistResult?.ai_availability_state ||
                (typeof aiProvenance?.ai_availability_state === 'string'
                  ? aiProvenance.ai_availability_state
                  : undefined);
              const availabilityLabel = availabilityState
                ? DRAFT_AI_AVAILABILITY_LABELS[availabilityState] || availabilityState
                : null;
              const missingList = aiAssistResult?.missing_information || [];
              const ambiguitiesList = aiAssistResult?.ambiguities || [];
              const conflictsList = aiAssistResult?.conflicting_evidence || [];

              return (
                <div
                  data-testid="ai-suggestion-warnings"
                  className="p-3 rounded-lg bg-white border border-teal-200 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        data-testid="draft-readiness-badge"
                        className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${readinessBadge.style}`}
                      >
                        {readinessBadge.label}
                      </span>
                      {availabilityLabel && (
                        <span
                          data-testid="draft-ai-availability-badge"
                          className="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-700 text-[10px] font-medium"
                        >
                          {availabilityLabel}
                        </span>
                      )}
                      {uncertainFields.size > 0 && (
                        <span className="text-[11px] text-slate-600">
                          Review fields: {Array.from(uncertainFields).join(', ')}
                        </span>
                      )}
                    </div>
                    {(aiAssistResult || preAiSnapshot) && !pendingAiSuggestion && (
                      <button
                        type="button"
                        data-testid="draft-ai-reject-btn"
                        onClick={handleRejectAiSuggestion}
                        className="px-2 py-1 rounded border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-800 text-[10px] font-semibold"
                      >
                        Reject AI Suggestion
                      </button>
                    )}
                  </div>
                  {isDeterministicFallbackMode && (
                    <div
                      data-testid="draft-deterministic-fallback-notice"
                      className="p-2.5 rounded-lg bg-slate-50 border border-slate-300 text-[11px] text-slate-700"
                    >
                      AI assistance is unavailable. Some fields were prepared using deterministic
                      fallback from linked field reports. Please review and edit all suggested
                      information before submission.
                    </div>
                  )}
                  {aiAssistResult?.evidence_summary && (
                    <p className="text-[11px] text-slate-700">
                      <strong>Evidence summary:</strong> {aiAssistResult.evidence_summary}
                    </p>
                  )}
                  {conflictsList.length > 0 && (
                    <div
                      data-testid="draft-ai-conflicts"
                      className="p-2 rounded bg-orange-50 border border-orange-200 text-[11px] text-orange-900"
                    >
                      <p className="font-semibold mb-0.5">Conflicting Source Information:</p>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {conflictsList.map((c, i) => (
                          <li key={`conf-${i}`}>{c}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {(missingList.length > 0 || ambiguitiesList.length > 0) && (
                    <div
                      data-testid="draft-ai-missing-info"
                      className="p-2 rounded bg-amber-50 border border-amber-200 text-[11px] text-amber-900"
                    >
                      <p className="font-semibold mb-0.5">Missing or Ambiguous Information:</p>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {missingList.map((m, i) => (
                          <li key={`miss-${i}`}>{m}</li>
                        ))}
                        {ambiguitiesList.map((a, i) => (
                          <li key={`amb-${i}`}>{a}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {aiAssistResult && aiAssistResult.verification_warnings.length > 0 && (
                    <ul className="list-disc pl-4 text-[11px] text-amber-800 space-y-0.5">
                      {aiAssistResult.verification_warnings.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })()}
          </section>
        )}

        {/* Section 1 & 2: Title & Description */}
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">1. Title &amp; 2. Description</h2>
            {initialDraft && (
              <span
                className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${WORKFLOW_STATUS_STYLES[initialDraft.workflow_status]}`}
              >
                {WORKFLOW_STATUS_LABELS[initialDraft.workflow_status]}
              </span>
            )}
          </div>

          <div className="space-y-3 text-xs">
            <div>
              <label htmlFor="need-title" className="block font-semibold text-slate-700 mb-1">
                1. Title <span className="text-rose-600">*</span>
                {renderFieldReviewBadge('title')}
              </label>
              <input
                id="need-title"
                data-testid="draft-title-input"
                type="text"
                value={title}
                onChange={(e) => {
                  setTitle(e.target.value);
                  markFieldEdited('title');
                }}
                placeholder="Clear, concise title of the formal Community Need"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              {inlineErrors.title && (
                <p className="text-rose-600 mt-1 text-[11px]">{inlineErrors.title}</p>
              )}
            </div>

            <div>
              <label htmlFor="need-description" className="block font-semibold text-slate-700 mb-1">
                2. Description <span className="text-rose-600">*</span>
                {renderFieldReviewBadge('description')}
              </label>
              <textarea
                id="need-description"
                data-testid="draft-description-input"
                rows={4}
                value={description}
                onChange={(e) => {
                  setDescription(e.target.value);
                  markFieldEdited('description');
                }}
                placeholder="Explain what is needed, why it is needed, and verified context from field evidence..."
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              {inlineErrors.description && (
                <p className="text-rose-600 mt-1 text-[11px]">{inlineErrors.description}</p>
              )}
              <div className="mt-2">
                <MultilingualTranslationPanel
                  needId={initialDraft?.id || null}
                  branchId={branchId || null}
                  sourceText={description}
                  contentKind="need_draft_description"
                  aiAssistEnabled={aiAssistEnabled}
                  persistedStale={Boolean(initialDraft?.translation_stale)}
                  persistedStaleReason={initialDraft?.translation_stale_reason || null}
                  onCopyOrUseTranslation={(translated) => {
                    setDescription(translated);
                    markFieldEdited('description');
                  }}
                />
              </div>
            </div>
          </div>
        </section>

        {/* Section 3: Address / Location */}
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-slate-900">3. Address / Location</h2>
            <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
              <Lock className="w-3 h-3" /> Exact private address is never exposed publicly
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label htmlFor="need-address-line" className="block font-semibold text-slate-700 mb-1">
                Private Address / Site Details <span className="text-rose-600">*</span>
                {renderFieldReviewBadge('address_line')}
              </label>
              <input
                id="need-address-line"
                data-testid="draft-address-input"
                type="text"
                value={addressLine}
                onChange={(e) => {
                  setAddressLine(e.target.value);
                  markFieldEdited('address_line');
                }}
                placeholder="Street, ward, shelter landmark (private to your NGO)"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              {inlineErrors.address_line && (
                <p className="text-rose-600 mt-1 text-[11px]">{inlineErrors.address_line}</p>
              )}
            </div>
            <div>
              <label htmlFor="need-locality" className="block font-semibold text-slate-700 mb-1">
                Locality / Ward
                {renderFieldReviewBadge('locality')}
              </label>
              <input
                id="need-locality"
                type="text"
                value={locality}
                onChange={(e) => {
                  setLocality(e.target.value);
                  markFieldEdited('locality');
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label htmlFor="need-city" className="block font-semibold text-slate-700 mb-1">
                City <span className="text-rose-600">*</span>
                {renderFieldReviewBadge('city')}
              </label>
              <input
                id="need-city"
                data-testid="draft-city-input"
                type="text"
                value={city}
                onChange={(e) => {
                  setCity(e.target.value);
                  markFieldEdited('city');
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              {inlineErrors.city && (
                <p className="text-rose-600 mt-1 text-[11px]">{inlineErrors.city}</p>
              )}
            </div>
            <div>
              <label htmlFor="need-district" className="block font-semibold text-slate-700 mb-1">
                District
                {renderFieldReviewBadge('district')}
              </label>
              <input
                id="need-district"
                type="text"
                value={district}
                onChange={(e) => {
                  setDistrict(e.target.value);
                  markFieldEdited('district');
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label htmlFor="need-state" className="block font-semibold text-slate-700 mb-1">
                State / Province <span className="text-rose-600">*</span>
                {renderFieldReviewBadge('state_province')}
              </label>
              <input
                id="need-state"
                data-testid="draft-state-input"
                type="text"
                value={stateProvince}
                onChange={(e) => {
                  setStateProvince(e.target.value);
                  markFieldEdited('state_province');
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              {inlineErrors.state_province && (
                <p className="text-rose-600 mt-1 text-[11px]">{inlineErrors.state_province}</p>
              )}
            </div>
            <div>
              <label htmlFor="need-pin-code" className="block font-semibold text-slate-700 mb-1">
                PIN / Postal Code
                {renderFieldReviewBadge('pin_code')}
              </label>
              <input
                id="need-pin-code"
                data-testid="draft-pin-code-input"
                type="text"
                inputMode="numeric"
                maxLength={16}
                value={pinCode}
                onChange={(e) => {
                  setPinCode(e.target.value);
                  markFieldEdited('pin_code');
                  setInlineErrors((prev) => {
                    if (!prev.pin_code) return prev;
                    const next = { ...prev };
                    delete next.pin_code;
                    return next;
                  });
                }}
                placeholder="6-digit Indian PIN code (e.g., 743370)"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              <p className="text-[10px] text-slate-500 mt-1">
                Optional. Enter only if known — format validation does not verify the physical
                address.
              </p>
              {inlineErrors.pin_code && (
                <p data-testid="draft-pin-code-error" className="text-rose-600 mt-1 text-[11px]">
                  {inlineErrors.pin_code}
                </p>
              )}
            </div>
            {context && context.accessible_branches.length > 0 && (
              <div>
                <label htmlFor="need-branch" className="block font-semibold text-slate-700 mb-1">
                  Responsible NGO Branch
                </label>
                <select
                  id="need-branch"
                  value={branchId}
                  onChange={(e) => {
                    setBranchId(e.target.value);
                    setIsDirty(true);
                  }}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                >
                  {context.is_org_wide_scope && <option value="">Organization HQ</option>}
                  {context.accessible_branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div>
              <label htmlFor="need-country" className="block font-semibold text-slate-700 mb-1">
                Country Code
              </label>
              <input
                id="need-country"
                type="text"
                maxLength={2}
                value={countryCode}
                onChange={(e) => {
                  setCountryCode(e.target.value.toUpperCase());
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
          </div>
        </section>

        {/* Section 4: Visual Urgency Slider */}
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs">
          {(suggestedFields.includes('urgency') ||
            (humanEditedFields.includes('urgency') && (aiProvenance || aiAssistResult))) && (
            <div className="flex items-center justify-end">
              {renderFieldReviewBadge('urgency')}
            </div>
          )}
          <UrgencySlider
            value={urgency}
            onChange={(nextUrgency) => {
              setUrgency(nextUrgency);
              markFieldEdited('urgency');
            }}
          />
        </section>

        {/* Section 5: Unified Required Categories & Skills Two-Panel Selector */}
        <div className="space-y-1.5">
          {(suggestedFields.includes('category') ||
            (humanEditedFields.includes('category') && (aiProvenance || aiAssistResult))) && (
            <div className="flex items-center justify-end text-xs">
              {renderFieldReviewBadge('category')}
            </div>
          )}
          <CategorySkillSelector
            catalog={skillCatalog}
            primaryCategory={category}
            onPrimaryCategoryChange={handlePrimaryCategoryChange}
            selectedSkills={selectedSkills}
            onToggleSkill={handleToggleSkill}
            onChangeSkillCount={handleChangeSkillCount}
            onRemoveSkill={handleRemoveSkill}
            showValidationErrors={showSkillValidation}
            sectionError={inlineErrors.skills || null}
          />
        </div>

        {/* Supplies / Resource Quantities & Units (Officer Editable) */}
        <section
          data-testid="draft-resources-section"
          className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs"
        >
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900">
                6. Recommended Supply Quantities &amp; Units
                {renderFieldReviewBadge('required_resources')}
              </h2>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Verify and adjust material items, quantities, and units before approval (distinct
                from skilled people required above).
              </p>
            </div>
            {uncertainFields.has('recommended_resources') && (
              <span className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-semibold">
                Verify AI quantities
              </span>
            )}
          </div>

          <InventoryAssistancePanel
            needId={initialDraft?.id || null}
            branchId={branchId || null}
            category={category}
            urgency={urgency}
            operationalSummary={`${title}. ${description}`.trim()}
            aiAssistEnabled={aiAssistEnabled}
            persistedStale={Boolean(initialDraft?.inventory_assistance_stale)}
            persistedStaleReason={initialDraft?.inventory_assistance_stale_reason || null}
            onAddResource={(item) => {
              setRequiredResources((prev) => [...prev, item]);
              setIsDirty(true);
            }}
          />

          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              aria-label="Resource item name"
              data-testid="draft-resource-name-input"
              value={resName}
              onChange={(e) => setResName(e.target.value)}
              placeholder="e.g. Dry Ration Kits or ORS Packets"
              className="flex-1 px-3 py-2 rounded-lg border border-slate-300"
            />
            <input
              type="number"
              min={1}
              step={1}
              aria-label="Resource quantity"
              data-testid="draft-resource-qty-input"
              value={resQty}
              onChange={(e) => setResQty(e.target.value)}
              className="w-24 px-3 py-2 rounded-lg border border-slate-300"
            />
            <input
              type="text"
              aria-label="Resource unit"
              data-testid="draft-resource-unit-input"
              value={resUnit}
              onChange={(e) => setResUnit(e.target.value)}
              placeholder="Unit (kits, packs)"
              className="w-32 px-3 py-2 rounded-lg border border-slate-300"
            />
            <button
              type="button"
              onClick={handleAddResource}
              data-testid="draft-add-resource-btn"
              className="inline-flex items-center justify-center gap-1 px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold"
            >
              <Plus className="w-3.5 h-3.5" /> Add Item
            </button>
          </div>

          {requiredResources.length > 0 && (
            <ul className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
              {requiredResources.map((res, idx) => (
                <li
                  key={`${res.name}-${idx}`}
                  data-testid={`resource-row-${idx}`}
                  className="p-2.5 flex flex-wrap items-center justify-between gap-2"
                >
                  <input
                    type="text"
                    aria-label={`Item name ${idx + 1}`}
                    value={res.name}
                    onChange={(e) => handleUpdateResource(idx, { name: e.target.value })}
                    className="flex-1 min-w-[160px] px-2 py-1 rounded border border-slate-200 font-semibold text-slate-800"
                  />
                  <div className="flex items-center gap-2">
                    <input
                      type="number"
                      min={1}
                      aria-label={`Quantity for ${res.name}`}
                      data-testid={`resource-qty-${idx}`}
                      value={res.quantity}
                      onChange={(e) =>
                        handleUpdateResource(idx, {
                          quantity: Math.max(1, Number(e.target.value) || 1),
                        })
                      }
                      className="w-20 px-2 py-1 rounded border border-slate-300"
                    />
                    <input
                      type="text"
                      aria-label={`Unit for ${res.name}`}
                      value={res.unit}
                      onChange={(e) => handleUpdateResource(idx, { unit: e.target.value })}
                      className="w-24 px-2 py-1 rounded border border-slate-300"
                    />
                    <button
                      type="button"
                      onClick={() => handleRemoveResource(idx)}
                      aria-label={`Remove ${res.name}`}
                      className="p-1 text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Section 7: General Manpower Required? */}
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs">
          <div>
            <h2 className="text-sm font-bold text-slate-900">7. General Manpower Required?</h2>
            <p className="text-[11px] text-slate-500 mt-0.5">
              Optional overall volunteer headcount requirement in addition to per-skill counts.
            </p>
          </div>
          <div className="flex items-center gap-4">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="radio"
                name="manpower_required"
                data-testid="draft-manpower-no"
                checked={!manpowerRequired}
                onChange={() => handleToggleManpower(false)}
                className="text-teal-600"
              />
              <span className="font-medium text-slate-800">No</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="radio"
                name="manpower_required"
                data-testid="draft-manpower-yes"
                checked={manpowerRequired}
                onChange={() => handleToggleManpower(true)}
                className="text-teal-600"
              />
              <span className="font-medium text-slate-800">Yes</span>
            </label>
          </div>

          {manpowerRequired && (
            <div className="pt-1">
              <label
                htmlFor="need-min-manpower"
                className="block font-semibold text-slate-700 mb-1"
              >
                Minimum Manpower Required <span className="text-rose-600">*</span>
              </label>
              <input
                id="need-min-manpower"
                data-testid="draft-min-manpower-input"
                type="number"
                min={1}
                step={1}
                value={minManpower}
                onChange={(e) => {
                  setMinManpower(e.target.value);
                  setIsDirty(true);
                }}
                placeholder="Enter whole number of people needed"
                className="w-48 px-3 py-2 rounded-lg border border-slate-300"
              />
              {inlineErrors.min_manpower_required && (
                <p className="text-rose-600 mt-1 text-[11px]">
                  {inlineErrors.min_manpower_required}
                </p>
              )}
            </div>
          )}
        </section>

        {/* Section 8: Contact Details & Optional Policy/Timeframe */}
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-slate-900">
              8. Contact Details (NGO Coordination)
            </h2>
            <button
              type="button"
              onClick={handleFillOrgContact}
              className="text-[11px] font-semibold text-teal-700 hover:underline"
            >
              Use NGO / Branch Contact
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label htmlFor="need-contact-name" className="block font-semibold text-slate-700 mb-1">
                Contact Name <span className="text-rose-600">*</span>
              </label>
              <input
                id="need-contact-name"
                data-testid="draft-contact-name"
                type="text"
                value={contactName}
                onChange={(e) => {
                  setContactName(e.target.value);
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label htmlFor="need-contact-phone" className="block font-semibold text-slate-700 mb-1">
                Contact Phone
              </label>
              <input
                id="need-contact-phone"
                data-testid="draft-contact-phone"
                type="text"
                value={contactPhone}
                onChange={(e) => {
                  setContactPhone(e.target.value);
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label htmlFor="need-contact-email" className="block font-semibold text-slate-700 mb-1">
                Contact Email
              </label>
              <input
                id="need-contact-email"
                data-testid="draft-contact-email"
                type="email"
                value={contactEmail}
                onChange={(e) => {
                  setContactEmail(e.target.value);
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
          </div>
          {inlineErrors.contact_details && (
            <p className="text-rose-600 text-[11px]">{inlineErrors.contact_details}</p>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-slate-100">
            <div>
              <label htmlFor="need-target-date" className="block font-semibold text-slate-700 mb-1">
                Target Date (Optional)
                {renderFieldReviewBadge('target_date')}
              </label>
              <input
                id="need-target-date"
                type="date"
                value={targetDate}
                onChange={(e) => {
                  setTargetDate(e.target.value);
                  markFieldEdited('target_date');
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label htmlFor="need-timeframe" className="block font-semibold text-slate-700 mb-1">
                Timeframe Note (Optional)
                {renderFieldReviewBadge('timeframe_label')}
              </label>
              <input
                id="need-timeframe"
                type="text"
                value={timeframeLabel}
                onChange={(e) => {
                  setTimeframeLabel(e.target.value);
                  markFieldEdited('timeframe_label');
                }}
                placeholder="e.g. Within 72 hours"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
          </div>

          <div className="pt-2 border-t border-slate-100 space-y-2">
            <label className="flex items-center gap-2 text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                data-testid="draft-sensitive-checkbox"
                checked={isSensitive}
                onChange={(e) => {
                  setIsSensitive(e.target.checked);
                  setIsDirty(true);
                }}
                className="rounded border-slate-300 text-teal-600"
              />
              <span className="font-semibold">
                Mark as sensitive need (requires two independent officer approvals)
              </span>
            </label>
            <p
              data-testid="draft-approval-policy-label"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
                isSensitive
                  ? 'bg-amber-50 border-amber-200 text-amber-900'
                  : 'bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
              <span>
                {isSensitive
                  ? 'Sensitive need — two independent officer approvals required.'
                  : 'Standard verification — one officer approval required.'}
              </span>
            </p>
          </div>
        </section>

        {/* Action Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <Link
            href="/officer/drafts"
            className="text-xs font-semibold text-slate-600 hover:text-slate-900"
          >
            Back to Drafts
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={saving || submitting}
              onClick={handleOpenPreview}
              data-testid="preview-need-draft-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 text-slate-800 text-xs font-semibold disabled:opacity-50"
            >
              <Eye className="w-3.5 h-3.5" />
              <span>Preview Draft</span>
            </button>
            <button
              type="submit"
              disabled={saving || submitting}
              data-testid="save-draft-btn"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold disabled:opacity-50"
            >
              {saving ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Save className="w-3.5 h-3.5" />
              )}
              <span>{saving ? 'Saving...' : 'Save Draft'}</span>
            </button>
            <button
              type="button"
              disabled={saving || submitting}
              onClick={handleSubmitForApproval}
              data-testid="submit-for-approval-btn"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
            >
              {submitting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Send className="w-3.5 h-3.5" />
              )}
              <span>{submitting ? 'Submitting...' : 'Submit for Approval'}</span>
            </button>
          </div>
        </div>
      </form>

      {/* Right Column: Live Summary, Readiness Check & Source Evidence */}
      <div className="space-y-5">
        <section className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-2.5 text-xs">
          <h2 className="text-sm font-bold text-slate-900">Readiness Check</h2>
          {missingFields.length === 0 ? (
            <p className="text-emerald-700 font-semibold flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              All required fields completed. Ready to submit for approval.
            </p>
          ) : (
            <div className="space-y-1.5">
              <p className="text-amber-800 font-medium">
                Missing required fields ({missingFields.length}):
              </p>
              <ul className="list-disc pl-4 text-slate-600 space-y-0.5">
                {missingFields.map((f) => (
                  <li key={f}>{MISSING_FIELD_LABELS[f] || f}</li>
                ))}
              </ul>
            </div>
          )}
        </section>

        <section
          data-testid="sidebar-draft-snapshot"
          className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3 text-xs"
        >
          <h2 className="text-sm font-bold text-slate-900">Draft Snapshot</h2>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Urgency</span>
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border text-[11px] font-bold ${currentUrgencyLevel.badgeClass}`}
            >
              {currentUrgencyLevel.label}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Primary Category</span>
            <span className="font-semibold text-slate-800 text-right">
              {primaryCategoryLabel}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Selected Skills</span>
            <span className="font-semibold text-slate-800">{selectedSkills.length}</span>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-100">
            <span className="text-slate-600 font-semibold">Total Skilled People</span>
            <span className="font-bold text-teal-800 text-sm">{totalSkilledPeople}</span>
          </div>
        </section>

        <section className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3 text-xs">
          <h2 className="text-sm font-bold text-slate-900">
            Source Evidence ({sourceSubs.length})
          </h2>
          {sourceSubs.length === 0 ? (
            <p className="text-slate-500">
              No source Field Submissions linked yet. Officer-entered values will be submitted for
              approval review.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {sourceSubs.map((sub) => (
                <li key={sub.id} className="py-2.5 space-y-1">
                  <Link
                    href={`/officer/submissions/${sub.id}`}
                    className="font-semibold text-teal-700 hover:underline block"
                  >
                    {sub.title}
                  </Link>
                  <p className="text-[11px] text-slate-500">
                    {sub.submitter_name} • {sub.city} • {formatOfficerDate(sub.submitted_at)}
                  </p>
                  <p className="text-[11px] text-slate-600">
                    Families: {sub.affected_families_count ?? '—'} • People:{' '}
                    {sub.affected_people_count ?? '—'} • {sub.attachment_count} attachment(s)
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>

        {(aiProvenance || (initialDraft?.audit_history && initialDraft.audit_history.length > 0)) && (
          <section
            data-testid="sidebar-ai-audit-trail"
            className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-2.5 text-xs"
          >
            <h2 className="text-sm font-bold text-slate-900">AI Provenance &amp; Audit Trail</h2>
            {aiProvenance && (
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1 text-[11px]">
                <p className="font-semibold text-slate-800">
                  {aiProvenance.external_ai_used
                    ? `AI Assisted (${String(aiProvenance.provider_id || 'provider')} / ${String(aiProvenance.model_id || 'model')})`
                    : aiProvenance.mode === 'gateway_ai_need_intake'
                      ? 'Offline AI Test Stub Used'
                      : 'Deterministic Synthesis Baseline'}
                </p>
                {humanEditedFields.length > 0 && (
                  <p className="text-emerald-800">
                    Human-edited/confirmed fields: {humanEditedFields.join(', ')}
                  </p>
                )}
                {suggestedFields.length > 0 && (
                  <p className="text-amber-900">
                    Pending officer review: {suggestedFields.join(', ')}
                  </p>
                )}
              </div>
            )}
            {initialDraft?.audit_history && initialDraft.audit_history.length > 0 && (
              <ul className="divide-y divide-slate-100 max-h-56 overflow-y-auto">
                {initialDraft.audit_history.slice(0, 8).map((entry) => (
                  <li key={entry.id} className="py-1.5 text-[11px]">
                    <p className="font-semibold text-slate-800">{entry.action}</p>
                    <p className="text-slate-500">
                      {entry.actor_name} • {formatOfficerDate(entry.created_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>

      {/* Need Draft Preview & Final Officer Review Modal */}
      {reviewModalMode !== 'closed' && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="final-review-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-2xl overflow-hidden text-xs">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2">
                {reviewModalMode === 'submit' ? (
                  <ShieldCheck className="w-4 h-4 text-teal-700" />
                ) : (
                  <Eye className="w-4 h-4 text-teal-700" />
                )}
                <h2 className="text-sm font-bold text-slate-900">
                  {reviewModalMode === 'submit'
                    ? 'Officer Final Review Before Submission'
                    : 'Need Draft Preview'}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setReviewModalMode('closed')}
                aria-label="Close review modal"
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-5 space-y-3.5 max-h-[78vh] overflow-y-auto">
              {/* Title & Description */}
              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5">
                <p className="font-bold text-sm text-slate-900">
                  {title.trim() || 'Untitled Need Draft'}
                </p>
                <p className="text-slate-700 whitespace-pre-line leading-relaxed">
                  {description.trim() || 'No description entered yet.'}
                </p>
              </div>

              {/* Visual Urgency Level & Location */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-3 rounded-lg border border-slate-200 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-semibold text-slate-500">Urgency Level</p>
                    <span
                      data-testid="preview-urgency-badge"
                      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border text-[11px] font-bold ${currentUrgencyLevel.badgeClass}`}
                    >
                      {currentUrgencyLevel.value === 'critical' && (
                        <Flame className="w-3 h-3" />
                      )}
                      {currentUrgencyLevel.label}
                    </span>
                  </div>
                  {/* Visual 4-segment urgency indicator */}
                  <div className="grid grid-cols-4 gap-1" aria-hidden="true">
                    {URGENCY_SCALE.map((stop) => (
                      <div
                        key={stop.value}
                        className={`h-1.5 rounded-full ${
                          stop.index <= currentUrgencyLevel.index
                            ? currentUrgencyLevel.accentBgClass
                            : 'bg-slate-200'
                        }`}
                      />
                    ))}
                  </div>
                  <p className="text-[11px] text-slate-600">{currentUrgencyLevel.description}</p>
                </div>

                <div className="p-3 rounded-lg border border-slate-200 space-y-1">
                  <p className="text-[11px] font-semibold text-slate-500">Location</p>
                  <p data-testid="preview-location-text" className="font-semibold text-slate-900">
                    {[
                      addressLine,
                      locality,
                      city,
                      district,
                      stateProvince,
                      pinCode.trim() ? `PIN ${pinCode.trim()}` : null,
                      countryCode,
                    ]
                      .filter(Boolean)
                      .join(', ') || 'Location not specified yet'}
                  </p>
                  {contactName && (
                    <p className="text-[11px] text-slate-500 pt-1">
                      NGO Contact: <strong className="text-slate-700">{contactName}</strong>
                      {contactPhone ? ` • ${contactPhone}` : ''}
                      {contactEmail ? ` • ${contactEmail}` : ''}
                    </p>
                  )}
                </div>
              </div>

              {/* Selected Categories & Skills with Individual + Total Skilled People Counts */}
              <div
                data-testid="preview-selected-skills"
                className="p-3.5 rounded-lg border border-slate-200 space-y-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-[11px] font-semibold text-slate-500">
                      Required Categories &amp; Skills
                    </p>
                    <div
                      data-testid="preview-selected-categories"
                      className="flex flex-wrap items-center gap-1.5 mt-1"
                    >
                      <span className="px-2 py-0.5 rounded-full bg-teal-50 border border-teal-200 text-teal-900 text-[10px] font-semibold">
                        Primary: {primaryCategoryLabel}
                      </span>
                      {selectedCategorySummaries.map((cat) => (
                        <span
                          key={cat.code}
                          className="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-700 text-[10px] font-semibold"
                        >
                          {cat.label} ({cat.skillCount})
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="px-3 py-1.5 rounded-lg bg-teal-50/70 border border-teal-200 text-right">
                    <span className="block text-[10px] uppercase tracking-wide font-semibold text-teal-800">
                      Total Skilled People Required
                    </span>
                    <span
                      data-testid="preview-total-skilled-people"
                      className="text-sm font-bold text-teal-950 flex items-center justify-end gap-1"
                    >
                      <Users className="w-3.5 h-3.5" />
                      {totalSkilledPeople}
                    </span>
                  </div>
                </div>

                {selectedSkills.length === 0 ? (
                  <p className="text-slate-600">No specialized skills selected.</p>
                ) : (
                  <ul className="divide-y divide-slate-100 border border-slate-200 rounded-lg bg-slate-50/40">
                    {selectedSkills.map((item) => {
                      const check = validateSkillCountInput(item.countInput);
                      return (
                        <li
                          key={item.skill_code}
                          className="px-3 py-2 flex items-center justify-between gap-2"
                        >
                          <div>
                            <span className="font-semibold text-slate-900">
                              {item.skill_label}
                            </span>
                            <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                              {item.category_label}
                            </span>
                          </div>
                          {check.status === 'valid' ? (
                            <span className="font-bold text-slate-900">
                              {check.value} skilled{' '}
                              {check.value === 1 ? 'person' : 'people'}
                            </span>
                          ) : (
                            <span className="text-rose-600 font-semibold">
                              Count required
                            </span>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>

              {/* Supply Quantities & Beneficiaries / Source Evidence */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-3 rounded-lg border border-slate-200">
                  <p className="text-[11px] font-semibold text-slate-500 mb-1">
                    Supply Quantities &amp; Units ({requiredResources.length})
                  </p>
                  {requiredResources.length === 0 ? (
                    <p className="text-slate-600">No supply quantities specified.</p>
                  ) : (
                    <ul className="list-disc pl-4 text-slate-800 space-y-0.5">
                      {requiredResources.map((r, i) => (
                        <li key={i}>
                          {r.name}: <strong>{r.quantity}</strong> {r.unit}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div
                  data-testid="preview-beneficiaries-summary"
                  className="p-3 rounded-lg border border-slate-200 space-y-1"
                >
                  <p className="text-[11px] font-semibold text-slate-500">
                    Evidence &amp; Beneficiaries (Separate from Skilled People)
                  </p>
                  <p className="font-semibold text-slate-900">
                    {sourceSubs.length} linked Field Submission(s)
                  </p>
                  {(sourceBeneficiaryTotals.families != null ||
                    sourceBeneficiaryTotals.people != null) && (
                    <p className="text-[11px] text-slate-600">
                      Reported beneficiaries:{' '}
                      {sourceBeneficiaryTotals.families != null
                        ? `${sourceBeneficiaryTotals.families} families`
                        : ''}
                      {sourceBeneficiaryTotals.families != null &&
                      sourceBeneficiaryTotals.people != null
                        ? ' • '
                        : ''}
                      {sourceBeneficiaryTotals.people != null
                        ? `${sourceBeneficiaryTotals.people} people`
                        : ''}
                    </p>
                  )}
                  {manpowerRequired && minManpower && (
                    <p className="text-[11px] text-slate-600">
                      General manpower target: <strong>{minManpower}</strong>
                    </p>
                  )}
                </div>
              </div>

              {aiPrefSyncNotice && (
              <div
                role="alert"
                data-testid="ai-pref-sync-notice"
                className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900"
              >
                {aiPrefSyncNotice}
              </div>
            )}

            {aiProvenance && (
                <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 space-y-1">
                  <p className="font-semibold">
                    {isDeterministicFallbackMode
                      ? 'Deterministic Fallback Suggestions Used — Confirm Officer Verification'
                      : 'AI Assistance Used — Confirm Officer Verification'}
                  </p>
                  {suggestedFields.length > 0 && (
                    <p data-testid="preview-unreviewed-suggested-fields" className="text-[11px]">
                      Suggested fields not yet edited manually: {suggestedFields.join(', ')}. Verify
                      each value before submitting.
                    </p>
                  )}
                  {aiAssistResult?.verification_warnings &&
                    aiAssistResult.verification_warnings.length > 0 && (
                      <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                        {aiAssistResult.verification_warnings.map((w, i) => (
                          <li key={i}>{w}</li>
                        ))}
                      </ul>
                    )}
                </div>
              )}

              {reviewModalMode === 'submit' ? (
                <>
                  <label className="flex items-start gap-2 pt-2 border-t border-slate-200 cursor-pointer">
                    <input
                      type="checkbox"
                      data-testid="final-review-confirm-checkbox"
                      checked={humanConfirmedReview}
                      onChange={(e) => setHumanConfirmedReview(e.target.checked)}
                      className="mt-0.5 rounded border-slate-300 text-teal-600"
                    />
                    <span className="text-slate-800">
                      I confirm I have reviewed the summary, location, urgency, required categories
                      &amp; skilled people counts, supply quantities, and source evidence, and
                      submit this Need to the Approval Queue for publication to NGO Active Needs.
                    </span>
                  </label>

                  <div className="flex items-center justify-end gap-2 pt-2">
                    <button
                      type="button"
                      data-testid="preview-back-to-edit-btn"
                      onClick={() => setReviewModalMode('closed')}
                      className="px-3 py-2 rounded-lg border border-slate-300 text-slate-700 font-semibold"
                    >
                      Back to Edit
                    </button>
                    <button
                      type="button"
                      disabled={!humanConfirmedReview || submitting}
                      onClick={executeSubmitForApproval}
                      data-testid="confirm-final-submit-btn"
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                    >
                      {submitting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      Confirm &amp; Submit for Approval
                    </button>
                  </div>
                </>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200">
                  {missingFields.length > 0 ? (
                    <span className="text-[11px] text-amber-800 font-medium">
                      {missingFields.length} required item{missingFields.length === 1 ? '' : 's'}{' '}
                      still needed before submission.
                    </span>
                  ) : (
                    <span className="text-[11px] text-emerald-700 font-semibold">
                      All required fields completed.
                    </span>
                  )}
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      data-testid="preview-back-to-edit-btn"
                      onClick={() => setReviewModalMode('closed')}
                      className="px-3 py-2 rounded-lg border border-slate-300 text-slate-700 font-semibold"
                    >
                      Back to Edit
                    </button>
                    <button
                      type="button"
                      data-testid="preview-proceed-to-submit-btn"
                      onClick={handleProceedFromPreviewToSubmit}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold"
                    >
                      <Send className="w-3.5 h-3.5" />
                      Proceed to Submit
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
