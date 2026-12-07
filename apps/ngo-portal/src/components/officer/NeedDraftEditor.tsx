'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Lock,
  Plus,
  Save,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type CategorySkillsReferenceItem,
  type NeedCategory,
  type NeedDraftAiAssistResponse,
  type NeedDraftDetail,
  type NeedResourceRequirement,
  type NeedUrgency,
  type SkillRequirementInput,
  type SourceSubmissionSummary,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  CATEGORY_LABELS,
  MISSING_FIELD_LABELS,
  URGENCY_LABELS,
  WORKFLOW_STATUS_LABELS,
  WORKFLOW_STATUS_STYLES,
  formatOfficerDate,
} from '@/components/officer/officer-utils';

export interface NeedDraftEditorProps {
  mode: 'create' | 'edit';
  initialDraft?: NeedDraftDetail | null;
  initialGroupId?: string | null;
  initialSubmissionIds?: string[];
  initialSourceSubmissions?: SourceSubmissionSummary[];
}

export function NeedDraftEditor({
  mode,
  initialDraft = null,
  initialGroupId = null,
  initialSubmissionIds = [],
  initialSourceSubmissions = [],
}: NeedDraftEditorProps) {
  const router = useRouter();
  const { context, selectedBranchId, refreshCounts } = useOfficerWorkspace();

  const [catalog, setCatalog] = useState<CategorySkillsReferenceItem[]>([]);
  const [catalogError, setCatalogError] = useState<string | null>(null);

  // Exact 8 formal Need fields
  const [title, setTitle] = useState(initialDraft?.title || '');
  const [description, setDescription] = useState(initialDraft?.description || '');
  const [addressLine, setAddressLine] = useState(initialDraft?.address_line || '');
  const [locality, setLocality] = useState(initialDraft?.locality || '');
  const [city, setCity] = useState(initialDraft?.city || '');
  const [district, setDistrict] = useState(initialDraft?.district || '');
  const [stateProvince, setStateProvince] = useState(initialDraft?.state_province || '');
  const [countryCode, setCountryCode] = useState(initialDraft?.country_code || 'IN');
  const [urgency, setUrgency] = useState<NeedUrgency>(initialDraft?.urgency || 'medium');
  const [category, setCategory] = useState<NeedCategory>(
    initialDraft?.category || 'disaster_relief'
  );
  const [skills, setSkills] = useState<SkillRequirementInput[]>(
    initialDraft?.required_skills || []
  );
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

  // Assistive AI state (non-PII synthesis; always officer-editable)
  const [aiProvenance, setAiProvenance] = useState<Record<string, unknown> | null>(
    initialDraft?.ai_provenance || null
  );
  const [aiAssistResult, setAiAssistResult] = useState<NeedDraftAiAssistResponse | null>(null);
  const [aiLoading, setAiLoading] = useState(false);

  // Compact Final Review confirmation before submission
  const [reviewModalOpen, setReviewModalOpen] = useState(false);
  const [humanConfirmedReview, setHumanConfirmedReview] = useState(false);

  // Skill picker local state
  const [skillToAdd, setSkillToAdd] = useState('');
  const [skillMinPeople, setSkillMinPeople] = useState('1');
  const [categoryPrunedNotice, setCategoryPrunedNotice] = useState<string | null>(null);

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
        setCatalog(res.categories);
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

  const activeCategoryConfig = useMemo(
    () => catalog.find((c) => c.category === category) || null,
    [catalog, category]
  );

  const allowedSkillsForCategory = useMemo(
    () => activeCategoryConfig?.skills || [],
    [activeCategoryConfig]
  );

  const handleCategoryChange = (nextCategory: NeedCategory) => {
    setCategory(nextCategory);
    setIsDirty(true);
    setSkillToAdd('');
    const nextAllowed = new Set(
      (catalog.find((c) => c.category === nextCategory)?.skills || []).map((s) => s.code)
    );
    if (catalog.length > 0 && skills.length > 0) {
      const kept = skills.filter((s) => nextAllowed.has(s.skill_code));
      if (kept.length !== skills.length) {
        setSkills(kept);
        setCategoryPrunedNotice(
          `Removed ${skills.length - kept.length} skill(s) from the previous category because they do not belong to ${nextCategory.replace(/_/g, ' ')}.`
        );
      } else {
        setCategoryPrunedNotice(null);
      }
    }
  };

  const handleAddSkill = () => {
    const chosenCode = skillToAdd || allowedSkillsForCategory[0]?.code;
    if (!chosenCode) return;
    if (skills.some((s) => s.skill_code === chosenCode)) {
      setInlineErrors((prev) => ({
        ...prev,
        skills: 'That skill is already added.',
      }));
      return;
    }
    const parsed = Number(skillMinPeople);
    if (!Number.isInteger(parsed) || parsed < 0) {
      setInlineErrors((prev) => ({
        ...prev,
        skills: 'Minimum people must be a non-negative whole number.',
      }));
      return;
    }
    const ref = allowedSkillsForCategory.find((s) => s.code === chosenCode);
    setSkills((prev) => [
      ...prev,
      {
        skill_code: chosenCode,
        skill_label: ref?.label || chosenCode,
        min_people: parsed,
      },
    ]);
    setSkillToAdd('');
    setSkillMinPeople('1');
    setIsDirty(true);
    setInlineErrors((prev) => {
      const next = { ...prev };
      delete next.skills;
      return next;
    });
  };

  const handleUpdateSkillCount = (code: string, rawVal: string) => {
    const parsed = rawVal === '' ? 0 : Number(rawVal);
    if (!Number.isInteger(parsed) || parsed < 0) return;
    setSkills((prev) =>
      prev.map((s) => (s.skill_code === code ? { ...s, min_people: parsed } : s))
    );
    setIsDirty(true);
  };

  const handleRemoveSkill = (code: string) => {
    setSkills((prev) => prev.filter((s) => s.skill_code !== code));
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

  const missingFields = useMemo(() => {
    const missing: string[] = [];
    if (title.trim().length < 3) missing.push('title');
    if (description.trim().length < 10) missing.push('description');
    if (!addressLine.trim() && !locality.trim()) missing.push('address_line');
    if (city.trim().length < 2) missing.push('city');
    if (stateProvince.trim().length < 2) missing.push('state_province');
    if (!urgency) missing.push('urgency');
    if (!category) missing.push('category');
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
      for (const s of skills) {
        if (!Number.isInteger(s.min_people) || s.min_people < 1) {
          errs.skills = `Skill "${s.skill_label || s.skill_code}" requires at least 1 person before submitting.`;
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
    country_code: countryCode.trim().toUpperCase() || 'IN',
    urgency,
    category,
    required_skills: skills.map((s) => ({
      skill_code: s.skill_code,
      skill_label: s.skill_label,
      min_people: s.min_people,
    })),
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
    ai_provenance: aiProvenance,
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
    setIsDirty(true);
  };

  const handleUpdateResource = (
    idx: number,
    patch: Partial<NeedResourceRequirement>
  ) => {
    setRequiredResources((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, ...patch } : item))
    );
    setIsDirty(true);
  };

  const handleRemoveResource = (idx: number) => {
    setRequiredResources((prev) => prev.filter((_, i) => i !== idx));
    setIsDirty(true);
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
      });
      setTitle(suggestion.suggested_title);
      setDescription(suggestion.problem_summary);
      handleCategoryChange(suggestion.category);
      setUrgency(suggestion.urgency);
      if (suggestion.locality) setLocality(suggestion.locality);
      if (suggestion.city) setCity(suggestion.city);
      if (suggestion.district) setDistrict(suggestion.district);
      if (suggestion.state_province) setStateProvince(suggestion.state_province);
      if (suggestion.country_code) setCountryCode(suggestion.country_code);
      setRequiredResources(suggestion.recommended_resources || []);
      setAiProvenance(suggestion.ai_provenance);
      setAiAssistResult(suggestion);
      setIsDirty(true);
      setBannerSuccess(
        'AI suggestion populated (non-PII synthesis only). Review and edit every field before saving or submitting.'
      );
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

  const handleSubmitForApproval = () => {
    setBannerError(null);
    setBannerSuccess(null);
    if (!validateForm(true)) {
      setBannerError('Please complete the highlighted required fields before submitting.');
      return;
    }
    setHumanConfirmedReview(false);
    setReviewModalOpen(true);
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
      setReviewModalOpen(false);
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

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <form
        onSubmit={handleSaveDraft}
        noValidate
        data-testid="need-draft-form"
        className="lg:col-span-2 space-y-5"
      >
        {initialDraft?.workflow_status === 'returned_for_correction' &&
          initialDraft.rejection_or_return_reason && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-900 space-y-1">
              <p className="font-bold flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 text-rose-700" />
                Returned for Correction
              </p>
              <p>{initialDraft.rejection_or_return_reason}</p>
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
            </div>

            {aiProvenance && (
              <div
                data-testid="ai-suggestion-warnings"
                className="p-3 rounded-lg bg-white border border-teal-200 space-y-1.5"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-semibold">
                    AI Suggested — Requires Human Verification
                  </span>
                  {uncertainFields.size > 0 && (
                    <span className="text-[11px] text-slate-600">
                      Review fields: {Array.from(uncertainFields).join(', ')}
                    </span>
                  )}
                </div>
                {aiAssistResult?.evidence_summary && (
                  <p className="text-[11px] text-slate-700">
                    <strong>Evidence summary:</strong> {aiAssistResult.evidence_summary}
                  </p>
                )}
                {aiAssistResult && aiAssistResult.verification_warnings.length > 0 && (
                  <ul className="list-disc pl-4 text-[11px] text-amber-800 space-y-0.5">
                    {aiAssistResult.verification_warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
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
              </label>
              <input
                id="need-title"
                data-testid="draft-title-input"
                type="text"
                value={title}
                onChange={(e) => {
                  setTitle(e.target.value);
                  setIsDirty(true);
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
              </label>
              <textarea
                id="need-description"
                data-testid="draft-description-input"
                rows={4}
                value={description}
                onChange={(e) => {
                  setDescription(e.target.value);
                  setIsDirty(true);
                }}
                placeholder="Explain what is needed, why it is needed, and verified context from field evidence..."
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              {inlineErrors.description && (
                <p className="text-rose-600 mt-1 text-[11px]">{inlineErrors.description}</p>
              )}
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
              </label>
              <input
                id="need-address-line"
                data-testid="draft-address-input"
                type="text"
                value={addressLine}
                onChange={(e) => {
                  setAddressLine(e.target.value);
                  setIsDirty(true);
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
              </label>
              <input
                id="need-locality"
                type="text"
                value={locality}
                onChange={(e) => {
                  setLocality(e.target.value);
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label htmlFor="need-city" className="block font-semibold text-slate-700 mb-1">
                City <span className="text-rose-600">*</span>
              </label>
              <input
                id="need-city"
                data-testid="draft-city-input"
                type="text"
                value={city}
                onChange={(e) => {
                  setCity(e.target.value);
                  setIsDirty(true);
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
              </label>
              <input
                id="need-district"
                type="text"
                value={district}
                onChange={(e) => {
                  setDistrict(e.target.value);
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label htmlFor="need-state" className="block font-semibold text-slate-700 mb-1">
                State / Province <span className="text-rose-600">*</span>
              </label>
              <input
                id="need-state"
                data-testid="draft-state-input"
                type="text"
                value={stateProvince}
                onChange={(e) => {
                  setStateProvince(e.target.value);
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
              {inlineErrors.state_province && (
                <p className="text-rose-600 mt-1 text-[11px]">{inlineErrors.state_province}</p>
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

        {/* Section 4 & 5: Urgency & Category */}
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4 text-xs">
          <h2 className="text-sm font-bold text-slate-900">4. Urgency &amp; 5. Category</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="need-urgency" className="block font-semibold text-slate-700 mb-1">
                4. Urgency <span className="text-rose-600">*</span>
              </label>
              <select
                id="need-urgency"
                data-testid="draft-urgency-select"
                value={urgency}
                onChange={(e) => {
                  setUrgency(e.target.value as NeedUrgency);
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                {(Object.keys(URGENCY_LABELS) as NeedUrgency[]).map((u) => (
                  <option key={u} value={u}>
                    {URGENCY_LABELS[u]}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="need-category" className="block font-semibold text-slate-700 mb-1">
                5. Category <span className="text-rose-600">*</span>
              </label>
              <select
                id="need-category"
                data-testid="draft-category-select"
                value={category}
                onChange={(e) => handleCategoryChange(e.target.value as NeedCategory)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                {catalog.length > 0 ? (
                  catalog.map((c) => (
                    <option key={c.category} value={c.category}>
                      {c.label}
                    </option>
                  ))
                ) : (
                  <>
                    <option value="disaster_relief">Disaster Relief</option>
                    <option value="healthcare">Healthcare</option>
                    <option value="education">Education</option>
                    <option value="child_welfare">Child Welfare</option>
                    <option value="community_development">Community Development</option>
                    <option value="food_and_nutrition">Food &amp; Nutrition</option>
                    <option value="housing_and_shelter">Housing &amp; Shelter</option>
                    <option value="environment">Environment &amp; WASH</option>
                    <option value="other">Other</option>
                  </>
                )}
              </select>
            </div>
          </div>
          {categoryPrunedNotice && (
            <div
              data-testid="category-pruned-notice"
              className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900"
            >
              {categoryPrunedNotice}
            </div>
          )}
        </section>

        {/* Section 6: Skills Required (Category-filtered) */}
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4 text-xs">
          <div>
            <h2 className="text-sm font-bold text-slate-900">6. Skills Required</h2>
            <p className="text-[11px] text-slate-500 mt-0.5">
              Skills shown are filtered by the selected Category ({activeCategoryConfig?.label || category}).
            </p>
          </div>

          <div className="flex flex-col sm:flex-row gap-2">
            <select
              aria-label="Select skill for chosen category"
              data-testid="draft-skill-select"
              value={skillToAdd}
              onChange={(e) => setSkillToAdd(e.target.value)}
              className="flex-1 px-3 py-2 rounded-lg border border-slate-300 bg-white"
            >
              <option value="">Select skill...</option>
              {allowedSkillsForCategory.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.label}
                </option>
              ))}
            </select>
            <input
              type="number"
              aria-label="Minimum people for skill"
              data-testid="draft-skill-min-people"
              min={0}
              step={1}
              value={skillMinPeople}
              onChange={(e) => setSkillMinPeople(e.target.value)}
              placeholder="Min people"
              className="w-28 px-3 py-2 rounded-lg border border-slate-300"
            />
            <button
              type="button"
              onClick={handleAddSkill}
              data-testid="draft-add-skill-btn"
              className="inline-flex items-center justify-center gap-1 px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold"
            >
              <Plus className="w-3.5 h-3.5" /> Add Skill
            </button>
          </div>

          {inlineErrors.skills && (
            <p className="text-rose-600 text-[11px]">{inlineErrors.skills}</p>
          )}

          {skills.length === 0 ? (
            <p className="text-slate-400">No specific skills selected yet.</p>
          ) : (
            <ul className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
              {skills.map((s) => (
                <li
                  key={s.skill_code}
                  data-testid={`selected-skill-${s.skill_code}`}
                  className="p-2.5 flex items-center justify-between gap-2"
                >
                  <span className="font-semibold text-slate-800">
                    {s.skill_label || s.skill_code}
                  </span>
                  <div className="flex items-center gap-2">
                    <label className="text-[11px] text-slate-500">Min people:</label>
                    <input
                      type="number"
                      min={0}
                      step={1}
                      value={s.min_people}
                      onChange={(e) => handleUpdateSkillCount(s.skill_code, e.target.value)}
                      className="w-20 px-2 py-1 rounded border border-slate-300"
                    />
                    <button
                      type="button"
                      onClick={() => handleRemoveSkill(s.skill_code)}
                      aria-label={`Remove ${s.skill_label || s.skill_code}`}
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

        {/* Supplies / Resource Quantities & Units (Officer Editable) */}
        <section
          data-testid="draft-resources-section"
          className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs"
        >
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900">
                Recommended Quantities &amp; Units
              </h2>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Verify and adjust exact items, quantities, and units before approval.
              </p>
            </div>
            {uncertainFields.has('recommended_resources') && (
              <span className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-semibold">
                Verify AI quantities
              </span>
            )}
          </div>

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

        {/* Section 7: Manpower Required? */}
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs">
          <h2 className="text-sm font-bold text-slate-900">7. Manpower Required?</h2>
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
              </label>
              <input
                id="need-target-date"
                type="date"
                value={targetDate}
                onChange={(e) => {
                  setTargetDate(e.target.value);
                  setIsDirty(true);
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label htmlFor="need-timeframe" className="block font-semibold text-slate-700 mb-1">
                Timeframe Note (Optional)
              </label>
              <input
                id="need-timeframe"
                type="text"
                value={timeframeLabel}
                onChange={(e) => {
                  setTimeframeLabel(e.target.value);
                  setIsDirty(true);
                }}
                placeholder="e.g. Within 72 hours"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 pt-1 text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={isSensitive}
              onChange={(e) => {
                setIsSensitive(e.target.checked);
                setIsDirty(true);
              }}
              className="rounded border-slate-300 text-teal-600"
            />
            <span>
              Flag as sensitive / high-impact Need (triggers additional approver check under NGO
              policy)
            </span>
          </label>
        </section>

        {/* Action Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <Link
            href="/officer/drafts"
            className="text-xs font-semibold text-slate-600 hover:text-slate-900"
          >
            Back to Drafts
          </Link>
          <div className="flex items-center gap-2">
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

      {/* Right Column: Missing Information Checklist & Source Evidence */}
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
      </div>

      {/* Compact Final Officer Review Modal before Submission */}
      {reviewModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="final-review-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-lg overflow-hidden text-xs">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-teal-700" />
                <h2 className="text-sm font-bold text-slate-900">
                  Officer Final Review Before Submission
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setReviewModalOpen(false)}
                aria-label="Close review modal"
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-5 space-y-3 max-h-[75vh] overflow-y-auto">
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                <p className="font-bold text-slate-900">{title}</p>
                <p className="text-slate-600 line-clamp-3">{description}</p>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div className="p-2.5 rounded-lg border border-slate-200">
                  <p className="text-[11px] text-slate-500">Category</p>
                  <p className="font-semibold text-slate-900">
                    {CATEGORY_LABELS[category] || category}
                  </p>
                </div>
                <div className="p-2.5 rounded-lg border border-slate-200">
                  <p className="text-[11px] text-slate-500">Priority</p>
                  <p className="font-semibold text-slate-900">{URGENCY_LABELS[urgency]}</p>
                </div>
              </div>

              <div className="p-2.5 rounded-lg border border-slate-200">
                <p className="text-[11px] text-slate-500">Location</p>
                <p className="font-semibold text-slate-900">
                  {[locality || addressLine, city, stateProvince].filter(Boolean).join(', ')}
                </p>
              </div>

              <div className="p-2.5 rounded-lg border border-slate-200">
                <p className="text-[11px] text-slate-500 mb-1">
                  Quantities &amp; Units ({requiredResources.length})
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

              <div className="p-2.5 rounded-lg border border-slate-200">
                <p className="text-[11px] text-slate-500">Evidence &amp; Source Reports</p>
                <p className="font-semibold text-slate-900">
                  {sourceSubs.length} linked Field Submission(s)
                </p>
              </div>

              {aiProvenance && (
                <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 space-y-1">
                  <p className="font-semibold">
                    AI Assistance Used — Confirm Officer Verification
                  </p>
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

              <label className="flex items-start gap-2 pt-2 border-t border-slate-200 cursor-pointer">
                <input
                  type="checkbox"
                  data-testid="final-review-confirm-checkbox"
                  checked={humanConfirmedReview}
                  onChange={(e) => setHumanConfirmedReview(e.target.checked)}
                  className="mt-0.5 rounded border-slate-300 text-teal-600"
                />
                <span className="text-slate-800">
                  I confirm I have reviewed the summary, location, quantities, priority, and source
                  evidence, and submit this Need to the Approval Queue for publication to NGO Active
                  Needs.
                </span>
              </label>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setReviewModalOpen(false)}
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
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
