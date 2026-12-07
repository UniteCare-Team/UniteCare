'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  CheckCircle2,
  Copy,
  FileCheck2,
  Loader2,
  Plus,
  ShieldCheck,
  Stethoscope,
  Trash2,
  Utensils,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type FieldSubmissionDetail,
  type NeedCategory,
  type NeedResourceRequirement,
  type NeedUrgency,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  CLINICAL_REVIEW_LABELS,
  CLINICAL_REVIEW_STYLES,
  DUPLICATE_REVIEW_LABELS,
  DUPLICATE_REVIEW_STYLES,
  URGENCY_LABELS,
  formatOfficerDateTime,
} from './officer-utils';

export function DuplicateReviewTab({
  submission,
  onUpdated,
}: {
  submission: FieldSubmissionDetail;
  onUpdated: (updated: FieldSubmissionDetail) => void;
}) {
  const candidates = submission.duplicate_candidates || [];
  const merged = submission.merged_duplicates || [];

  const [selectedSecondaryIds, setSelectedSecondaryIds] = useState<string[]>([]);
  const [reason, setReason] = useState('');
  const [reconciledPeople, setReconciledPeople] = useState<string>(
    submission.affected_people_count != null ? String(submission.affected_people_count) : ''
  );
  const [reconciledFamilies, setReconciledFamilies] = useState<string>(
    submission.affected_families_count != null ? String(submission.affected_families_count) : ''
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    setSelectedSecondaryIds([]);
    setReason('');
    setReconciledPeople(
      submission.affected_people_count != null ? String(submission.affected_people_count) : ''
    );
    setReconciledFamilies(
      submission.affected_families_count != null ? String(submission.affected_families_count) : ''
    );
    setError(null);
    setSuccess(null);
  }, [submission.id, submission.affected_people_count, submission.affected_families_count]);

  const toggleCandidate = (cid: string) => {
    setSelectedSecondaryIds((prev) =>
      prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid]
    );
  };

  const runDuplicateAction = async (
    action: 'confirm_unique' | 'merge_into_primary' | 'keep_separate'
  ) => {
    const cleanReason =
      reason.trim() ||
      (action === 'confirm_unique'
        ? 'Verified report refers to a distinct household group / incident.'
        : action === 'keep_separate'
        ? 'Reviewed potential overlap; kept separate for distinct operational tracking.'
        : 'Merged overlapping reports into single primary record.');

    if (cleanReason.length < 5) {
      setError('Enter a brief duplicate decision reason (at least 5 characters).');
      return;
    }

    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const updated = await apiClient.needsOfficer.reviewSubmissionDuplicates(submission.id, {
        action,
        secondary_submission_ids:
          action === 'merge_into_primary' ? selectedSecondaryIds : [],
        primary_submission_id: submission.id,
        reason: cleanReason,
        reconcile_affected_people:
          action === 'merge_into_primary' && reconciledPeople !== ''
            ? Number(reconciledPeople)
            : undefined,
        reconcile_affected_families:
          action === 'merge_into_primary' && reconciledFamilies !== ''
            ? Number(reconciledFamilies)
            : undefined,
      });
      onUpdated(updated);
      setSuccess(
        action === 'merge_into_primary'
          ? 'Merged duplicate reports non-destructively while preserving original attribution.'
          : action === 'keep_separate'
          ? 'Marked as distinct and kept separate.'
          : 'Duplicate review cleared (confirmed unique).'
      );
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to update duplicate review.'));
    } finally {
      setBusy(false);
    }
  };

  const dupState = submission.duplicate_review_state || 'pending_review';

  return (
    <div data-testid="duplicate-review-tab" className="space-y-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 border border-slate-200 rounded-lg p-3">
        <div>
          <span className="text-[11px] font-semibold text-slate-600 block">
            Duplicate Review Status
          </span>
          <span
            className={`inline-block mt-1 px-2 py-0.5 rounded-full border text-[11px] font-semibold ${DUPLICATE_REVIEW_STYLES[dupState]}`}
          >
            {DUPLICATE_REVIEW_LABELS[dupState]}
          </span>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            data-testid="confirm-unique-btn"
            onClick={() => runDuplicateAction('confirm_unique')}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold disabled:opacity-50"
          >
            {busy && <Loader2 className="w-3 h-3 animate-spin" />}
            <span>Confirm Unique</span>
          </button>
          <button
            type="button"
            disabled={busy}
            data-testid="keep-separate-btn"
            onClick={() => runDuplicateAction('keep_separate')}
            className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-semibold disabled:opacity-50"
          >
            Keep Separate
          </button>
        </div>
      </div>

      {error && (
        <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {success && (
        <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{success}</span>
        </div>
      )}

      {/* Side-by-side Duplicate Candidates */}
      <div className="space-y-2">
        <h3 className="font-bold text-slate-900 flex items-center gap-1.5">
          <Copy className="w-3.5 h-3.5 text-teal-600" />
          <span>Potential Duplicate Reports ({candidates.length})</span>
        </h3>
        {candidates.length === 0 ? (
          <p className="text-slate-500 p-3 rounded-lg border border-slate-200 bg-slate-50">
            No matching location, domain, or keyword candidates found in this NGO branch scope.
          </p>
        ) : (
          <div className="space-y-2">
            {candidates.map((cand) => {
              const checked = selectedSecondaryIds.includes(cand.id);
              return (
                <div
                  key={cand.id}
                  data-testid={`duplicate-candidate-${cand.id}`}
                  className={`p-3 rounded-lg border transition-colors ${
                    checked ? 'border-teal-500 bg-teal-50/50' : 'border-slate-200 bg-white'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <label className="flex items-start gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleCandidate(cand.id)}
                        className="mt-0.5 rounded border-slate-300 text-teal-600"
                      />
                      <div>
                        <span className="font-bold text-slate-900">{cand.title}</span>
                        <p className="text-[11px] text-slate-500 mt-0.5">
                          Submitted by {cand.submitter_name} • {cand.locality || cand.city} •{' '}
                          {cand.affected_families_count != null
                            ? `${cand.affected_families_count} families`
                            : 'Families N/A'}{' '}
                          /{' '}
                          {cand.affected_people_count != null
                            ? `${cand.affected_people_count} people`
                            : 'People N/A'}
                        </p>
                      </div>
                    </label>
                    <Link
                      href={`/officer/submissions/${cand.id}`}
                      className="text-[11px] font-semibold text-teal-700 hover:underline shrink-0"
                    >
                      Inspect
                    </Link>
                  </div>
                  <div className="flex flex-wrap gap-1 mt-2 pl-6">
                    {cand.match_reasons.map((r) => (
                      <span
                        key={r}
                        className="px-2 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-900 text-[10px] font-medium"
                      >
                        {r}
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Non-destructive Merge Controls */}
      {candidates.length > 0 && (
        <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-3">
          <div>
            <h4 className="font-bold text-slate-900">
              Non-Destructive Merge (Preserves Original Attribution)
            </h4>
            <p className="text-[11px] text-slate-500">
              Selected reports stay archived and linked with full submitter attribution. Enter the
              verified household/people count below so overlapping reports are not double-counted.
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Reconciled Affected Families (Optional)
              </label>
              <input
                type="number"
                min="0"
                value={reconciledFamilies}
                onChange={(e) => setReconciledFamilies(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Reconciled Affected People (Optional)
              </label>
              <input
                type="number"
                min="0"
                value={reconciledPeople}
                onChange={(e) => setReconciledPeople(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
            </div>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-700 mb-1">
              Duplicate Audit Reason
            </label>
            <input
              type="text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Explain why selected reports overlap or differ..."
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
            />
          </div>
          <button
            type="button"
            disabled={busy || selectedSecondaryIds.length === 0}
            data-testid="merge-duplicates-btn"
            onClick={() => runDuplicateAction('merge_into_primary')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-45"
          >
            <Copy className="w-3.5 h-3.5" />
            <span>Merge Selected ({selectedSecondaryIds.length}) into Primary</span>
          </button>
        </div>
      )}

      {/* Preserved Linked Duplicates */}
      {merged.length > 0 && (
        <div className="space-y-2">
          <h4 className="font-bold text-slate-800">
            Preserved Merged Reports ({merged.length})
          </h4>
          <ul className="divide-y divide-slate-200 border border-slate-200 rounded-lg bg-white">
            {merged.map((m) => (
              <li key={m.id} className="p-2.5 flex items-center justify-between gap-2">
                <div>
                  <p className="font-semibold text-slate-800">{m.title}</p>
                  <p className="text-[11px] text-slate-500">
                    Reporter: {m.submitter_name} • {formatOfficerDateTime(m.submitted_at)}
                  </p>
                </div>
                <Link
                  href={`/officer/submissions/${m.id}`}
                  className="text-[11px] font-semibold text-teal-700 hover:underline"
                >
                  Original Record
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function DomainVerificationTab({
  submission,
  onUpdated,
}: {
  submission: FieldSubmissionDetail;
  onUpdated: (updated: FieldSubmissionDetail) => void;
}) {
  const domainData = submission.domain_verification_data;
  const gates = domainData?.verification_gates;

  const [category, setCategory] = useState<NeedCategory>(
    (submission.category || 'other') as NeedCategory
  );
  const [urgency, setUrgency] = useState<NeedUrgency>(submission.urgency);
  const [adminVerified, setAdminVerified] = useState<boolean>(gates?.admin_verified ?? false);
  const [evidenceVerified, setEvidenceVerified] = useState<boolean>(
    gates?.evidence_verified ?? false
  );
  const [contactVerified, setContactVerified] = useState<boolean>(
    gates?.contact_verified ?? false
  );

  // Food & Nutrition fields
  const [distributionMode, setDistributionMode] = useState(
    domainData?.food_details?.distribution_mode || 'dry_ration'
  );
  const [nutritionType, setNutritionType] = useState(
    domainData?.food_details?.nutrition_type || ''
  );
  const [urgencyWindow, setUrgencyWindow] = useState(
    domainData?.food_details?.urgency_window || ''
  );
  const [dietaryRestrictions, setDietaryRestrictions] = useState(
    domainData?.food_details?.dietary_restrictions || ''
  );
  const [foodItems, setFoodItems] = useState<NeedResourceRequirement[]>(
    domainData?.food_details?.food_items_needed || []
  );

  // Healthcare & Medical fields
  const [careCategory, setCareCategory] = useState(
    domainData?.medical_details?.care_category || 'medicines'
  );
  const [patientGroupSummary, setPatientGroupSummary] = useState(
    domainData?.medical_details?.patient_group_summary || ''
  );
  const [symptomsSummary, setSymptomsSummary] = useState(
    domainData?.medical_details?.symptoms_or_condition_summary || ''
  );
  const [specialistNeeded, setSpecialistNeeded] = useState(
    domainData?.medical_details?.specialist_needed || ''
  );
  const [prescriptionsVerified, setPrescriptionsVerified] = useState(
    domainData?.medical_details?.prescriptions_verified ?? false
  );
  const [transportNeeded, setTransportNeeded] = useState(
    domainData?.medical_details?.transport_needed ?? false
  );
  const [medicalItems, setMedicalItems] = useState<NeedResourceRequirement[]>(
    domainData?.medical_details?.medical_items_needed || []
  );

  // Shared item adder
  const [itemName, setItemName] = useState('');
  const [itemQty, setItemQty] = useState('10');
  const [itemUnit, setItemUnit] = useState(category === 'healthcare' ? 'units' : 'kits');

  // Clinical review fields
  const [clinicalNotes, setClinicalNotes] = useState(submission.clinical_review_notes || '');
  const [reviewerName, setReviewerName] = useState(submission.clinical_reviewer_name || '');
  const [verificationNotes, setVerificationNotes] = useState('');

  const [saving, setSaving] = useState(false);
  const [clinicalBusy, setClinicalBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    const nextGates = submission.domain_verification_data?.verification_gates;
    setCategory((submission.category || 'other') as NeedCategory);
    setUrgency(submission.urgency);
    setAdminVerified(nextGates?.admin_verified ?? false);
    setEvidenceVerified(nextGates?.evidence_verified ?? false);
    setContactVerified(nextGates?.contact_verified ?? false);
    setDistributionMode(
      submission.domain_verification_data?.food_details?.distribution_mode || 'dry_ration'
    );
    setNutritionType(submission.domain_verification_data?.food_details?.nutrition_type || '');
    setUrgencyWindow(submission.domain_verification_data?.food_details?.urgency_window || '');
    setDietaryRestrictions(
      submission.domain_verification_data?.food_details?.dietary_restrictions || ''
    );
    setFoodItems(submission.domain_verification_data?.food_details?.food_items_needed || []);
    setCareCategory(
      submission.domain_verification_data?.medical_details?.care_category || 'medicines'
    );
    setPatientGroupSummary(
      submission.domain_verification_data?.medical_details?.patient_group_summary || ''
    );
    setSymptomsSummary(
      submission.domain_verification_data?.medical_details?.symptoms_or_condition_summary || ''
    );
    setSpecialistNeeded(
      submission.domain_verification_data?.medical_details?.specialist_needed || ''
    );
    setPrescriptionsVerified(
      submission.domain_verification_data?.medical_details?.prescriptions_verified ?? false
    );
    setTransportNeeded(
      submission.domain_verification_data?.medical_details?.transport_needed ?? false
    );
    setMedicalItems(
      submission.domain_verification_data?.medical_details?.medical_items_needed || []
    );
    setClinicalNotes(submission.clinical_review_notes || '');
    setReviewerName(submission.clinical_reviewer_name || '');
    setError(null);
    setSuccess(null);
  }, [submission]);

  const handleAddDomainItem = () => {
    const qty = Number(itemQty);
    if (!itemName.trim() || !itemUnit.trim() || !Number.isFinite(qty) || qty <= 0) return;
    const entry = { name: itemName.trim(), quantity: qty, unit: itemUnit.trim() };
    if (category === 'healthcare') {
      setMedicalItems((prev) => [...prev, entry]);
    } else {
      setFoodItems((prev) => [...prev, entry]);
    }
    setItemName('');
  };

  const handleSaveVerification = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      const updated = await apiClient.needsOfficer.updateSubmissionVerification(submission.id, {
        category,
        urgency,
        admin_verified: adminVerified,
        evidence_verified: evidenceVerified,
        contact_verified: contactVerified,
        food_details:
          category === 'food_and_nutrition'
            ? {
                distribution_mode: distributionMode,
                nutrition_type: nutritionType || undefined,
                urgency_window: urgencyWindow || undefined,
                dietary_restrictions: dietaryRestrictions || undefined,
                beneficiaries_count: submission.affected_people_count ?? undefined,
                family_count: submission.affected_families_count ?? undefined,
                food_items_needed: foodItems,
              }
            : undefined,
        medical_details:
          category === 'healthcare'
            ? {
                care_category: careCategory,
                patient_group_summary: patientGroupSummary || undefined,
                symptoms_or_condition_summary: symptomsSummary || undefined,
                specialist_needed: specialistNeeded || undefined,
                prescriptions_verified: prescriptionsVerified,
                transport_needed: transportNeeded,
                medical_items_needed: medicalItems,
              }
            : undefined,
        verification_notes: verificationNotes.trim() || undefined,
      });
      onUpdated(updated);
      setSuccess('Verification checks and domain details saved.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to save verification details.'));
    } finally {
      setSaving(false);
    }
  };

  const handleClinicalAction = async (action: 'request' | 'start_review' | 'complete') => {
    setClinicalBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const updated = await apiClient.needsOfficer.updateSubmissionClinicalReview(submission.id, {
        action,
        notes: clinicalNotes.trim() || undefined,
        reviewer_name: reviewerName.trim() || undefined,
        clinical_verified: action === 'complete',
      });
      onUpdated(updated);
      setSuccess(
        action === 'request'
          ? 'Clinical review requested. Officer triage will remain separate from licensed clinical review.'
          : action === 'complete'
          ? 'Clinical review completion recorded.'
          : 'Clinical review marked in progress.'
      );
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to update clinical review status.'));
    } finally {
      setClinicalBusy(false);
    }
  };

  const clinicalStatus = submission.clinical_review_status || 'not_required';

  return (
    <form
      onSubmit={handleSaveVerification}
      data-testid="domain-verification-tab"
      className="space-y-4 text-xs"
    >
      {error && (
        <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {success && (
        <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{success}</span>
        </div>
      )}

      {/* Domain & Triage Urgency Selector */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 rounded-lg bg-slate-50 border border-slate-200">
        <div>
          <label className="block text-[11px] font-semibold text-slate-700 mb-1">
            Assistance Domain
          </label>
          <select
            data-testid="verification-category-select"
            value={category}
            onChange={(e) => setCategory(e.target.value as NeedCategory)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium"
          >
            <option value="food_and_nutrition">Food &amp; Nutrition</option>
            <option value="healthcare">Healthcare &amp; Medical Assistance</option>
            <option value="disaster_relief">Disaster Relief</option>
            <option value="housing_and_shelter">Housing &amp; Shelter</option>
            <option value="other">Other</option>
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-700 mb-1">
            Confirmed Triage Urgency
          </label>
          <select
            data-testid="verification-urgency-select"
            value={urgency}
            onChange={(e) => setUrgency(e.target.value as NeedUrgency)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium"
          >
            {(Object.keys(URGENCY_LABELS) as NeedUrgency[]).map((u) => (
              <option key={u} value={u}>
                {URGENCY_LABELS[u]}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Distinct Verification Gates */}
      <div className="p-3.5 rounded-xl border border-slate-200 space-y-2.5">
        <h3 className="font-bold text-slate-900 flex items-center gap-1.5">
          <ShieldCheck className="w-4 h-4 text-teal-600" />
          <span>Distinguished Verification Gates</span>
        </h3>
        <label className="flex items-start gap-2.5 p-2 rounded-lg border border-slate-200 bg-white cursor-pointer">
          <input
            type="checkbox"
            checked={adminVerified}
            data-testid="gate-admin-verified"
            onChange={(e) => setAdminVerified(e.target.checked)}
            className="mt-0.5 rounded border-slate-300 text-teal-600"
          />
          <div>
            <span className="font-semibold text-slate-900">1. Administrative Verification</span>
            <p className="text-[11px] text-slate-500">
              NGO branch eligibility, locality accuracy, household scale, and human confirmation of
              any AI fields checked.
            </p>
          </div>
        </label>
        <label className="flex items-start gap-2.5 p-2 rounded-lg border border-slate-200 bg-white cursor-pointer">
          <input
            type="checkbox"
            checked={evidenceVerified}
            data-testid="gate-evidence-verified"
            onChange={(e) => setEvidenceVerified(e.target.checked)}
            className="mt-0.5 rounded border-slate-300 text-teal-600"
          />
          <div>
            <span className="font-semibold text-slate-900">2. Field Evidence Verification</span>
            <p className="text-[11px] text-slate-500">
              Uploaded documents, prescriptions/forms, or photographs reviewed (EXIF/GPS treated as
              supporting context only).
            </p>
          </div>
        </label>
        <label className="flex items-start gap-2.5 p-2 rounded-lg border border-slate-200 bg-white cursor-pointer">
          <input
            type="checkbox"
            checked={contactVerified}
            data-testid="gate-contact-verified"
            onChange={(e) => setContactVerified(e.target.checked)}
            className="mt-0.5 rounded border-slate-300 text-teal-600"
          />
          <div>
            <span className="font-semibold text-slate-900">3. Contact Confirmation</span>
            <p className="text-[11px] text-slate-500">
              Reporter or anonymized beneficiary representative confirmed (see Contact Log tab).
            </p>
          </div>
        </label>
      </div>

      {/* Domain Specific Panel */}
      {category === 'food_and_nutrition' && (
        <div
          data-testid="food-verification-fields"
          className="p-3.5 rounded-xl border border-amber-200 bg-amber-50/40 space-y-3"
        >
          <h3 className="font-bold text-slate-900 flex items-center gap-1.5">
            <Utensils className="w-4 h-4 text-amber-600" />
            <span>Food &amp; Nutrition Verification Details</span>
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Distribution Mode
              </label>
              <select
                value={distributionMode}
                onChange={(e) => setDistributionMode(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              >
                <option value="dry_ration">Dry Ration Kits</option>
                <option value="cooked_meals">Cooked Meals / Community Kitchen</option>
                <option value="infant_nutrition">Infant &amp; Maternal Nutrition</option>
                <option value="mixed">Mixed Ration + Meals</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Delivery Window
              </label>
              <input
                type="text"
                value={urgencyWindow}
                onChange={(e) => setUrgencyWindow(e.target.value)}
                placeholder="e.g. Immediate within 24h / Weekly kit"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Nutrition / Ration Focus
              </label>
              <input
                type="text"
                value={nutritionType}
                onChange={(e) => setNutritionType(e.target.value)}
                placeholder="e.g. Staple grain, protein, ORS"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Dietary / Infant Restrictions
              </label>
              <input
                type="text"
                value={dietaryRestrictions}
                onChange={(e) => setDietaryRestrictions(e.target.value)}
                placeholder="e.g. Low-sodium / infant formula needed"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <span className="block text-[11px] font-semibold text-slate-700">
              Verified Food &amp; Ration Items
            </span>
            {foodItems.map((it, idx) => (
              <div
                key={`${it.name}-${idx}`}
                className="flex items-center justify-between px-2.5 py-1.5 bg-white rounded border border-slate-200"
              >
                <span>
                  <strong>{it.name}</strong> — {it.quantity} {it.unit}
                </span>
                <button
                  type="button"
                  onClick={() => setFoodItems((prev) => prev.filter((_, i) => i !== idx))}
                  className="text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
            <div className="grid grid-cols-4 gap-1.5">
              <input
                type="text"
                value={itemName}
                onChange={(e) => setItemName(e.target.value)}
                placeholder="Ration item..."
                className="col-span-2 px-2 py-1 rounded border border-slate-300 bg-white"
              />
              <input
                type="number"
                min="1"
                value={itemQty}
                onChange={(e) => setItemQty(e.target.value)}
                className="px-2 py-1 rounded border border-slate-300 bg-white"
              />
              <div className="flex gap-1">
                <input
                  type="text"
                  value={itemUnit}
                  onChange={(e) => setItemUnit(e.target.value)}
                  className="w-full px-2 py-1 rounded border border-slate-300 bg-white"
                />
                <button
                  type="button"
                  onClick={handleAddDomainItem}
                  className="px-2 py-1 rounded bg-slate-900 text-white"
                  aria-label="Add food item"
                >
                  <Plus className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {category === 'healthcare' && (
        <div
          data-testid="medical-verification-fields"
          className="p-3.5 rounded-xl border border-rose-200 bg-rose-50/30 space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold text-slate-900 flex items-center gap-1.5">
              <Stethoscope className="w-4 h-4 text-rose-600" />
              <span>Healthcare &amp; Medical Verification</span>
            </h3>
            <span
              data-testid="clinical-review-status-badge"
              className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${CLINICAL_REVIEW_STYLES[clinicalStatus]}`}
            >
              {CLINICAL_REVIEW_LABELS[clinicalStatus]}
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Medical Care Type
              </label>
              <select
                value={careCategory}
                onChange={(e) => setCareCategory(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              >
                <option value="medicines">Essential Medicines</option>
                <option value="consultation">Clinic / Doctor Consultation</option>
                <option value="diagnostics">Diagnostics / Lab Support</option>
                <option value="equipment">Medical Device / Equipment</option>
                <option value="emergency_transfer">Hospital Referral / Transfer</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Anonymized Patient Group
              </label>
              <input
                type="text"
                value={patientGroupSummary}
                onChange={(e) => setPatientGroupSummary(e.target.value)}
                placeholder="e.g. Elderly patient (no public PII)"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Reported Condition / Care Summary (Private NGO View)
              </label>
              <input
                type="text"
                value={symptomsSummary}
                onChange={(e) => setSymptomsSummary(e.target.value)}
                placeholder="Summary from prescription/field report..."
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Specialist / Clinic Required
              </label>
              <input
                type="text"
                value={specialistNeeded}
                onChange={(e) => setSpecialistNeeded(e.target.value)}
                placeholder="e.g. General Physician / Pharmacist"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
            </div>
            <div className="flex flex-col justify-center gap-1.5 pt-2">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={prescriptionsVerified}
                  onChange={(e) => setPrescriptionsVerified(e.target.checked)}
                />
                <span>Prescription / medical slip checked</span>
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={transportNeeded}
                  onChange={(e) => setTransportNeeded(e.target.checked)}
                />
                <span>Patient transport needed</span>
              </label>
            </div>
          </div>

          <div className="space-y-1.5">
            <span className="block text-[11px] font-semibold text-slate-700">
              Medicines / Equipment / Services Needed
            </span>
            {medicalItems.map((it, idx) => (
              <div
                key={`${it.name}-${idx}`}
                className="flex items-center justify-between px-2.5 py-1.5 bg-white rounded border border-slate-200"
              >
                <span>
                  <strong>{it.name}</strong> — {it.quantity} {it.unit}
                </span>
                <button
                  type="button"
                  onClick={() => setMedicalItems((prev) => prev.filter((_, i) => i !== idx))}
                  className="text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
            <div className="grid grid-cols-4 gap-1.5">
              <input
                type="text"
                value={itemName}
                onChange={(e) => setItemName(e.target.value)}
                placeholder="Medicine / equipment..."
                className="col-span-2 px-2 py-1 rounded border border-slate-300 bg-white"
              />
              <input
                type="number"
                min="1"
                value={itemQty}
                onChange={(e) => setItemQty(e.target.value)}
                className="px-2 py-1 rounded border border-slate-300 bg-white"
              />
              <div className="flex gap-1">
                <input
                  type="text"
                  value={itemUnit}
                  onChange={(e) => setItemUnit(e.target.value)}
                  className="w-full px-2 py-1 rounded border border-slate-300 bg-white"
                />
                <button
                  type="button"
                  onClick={handleAddDomainItem}
                  className="px-2 py-1 rounded bg-slate-900 text-white"
                  aria-label="Add medical item"
                >
                  <Plus className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>

          {/* Dedicated Clinical Review Workflow — Officer is NOT treated as a doctor */}
          <div className="p-3 rounded-lg bg-white border border-rose-200 space-y-2">
            <p className="font-bold text-slate-900">
              Clinical Verification Escalation (Non-Diagnostic)
            </p>
            <p className="text-[11px] text-slate-600">
              Needs Officers verify operational eligibility and documentation only. Escalate cases
              requiring medical sign-off via <strong>Request Clinical Review</strong>.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <input
                type="text"
                value={reviewerName}
                onChange={(e) => setReviewerName(e.target.value)}
                placeholder="Assigned clinician / partner doctor name"
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
              />
              <input
                type="text"
                value={clinicalNotes}
                onChange={(e) => setClinicalNotes(e.target.value)}
                placeholder="Clinical referral note / pharmacist comment..."
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={clinicalBusy}
                data-testid="request-clinical-review-btn"
                onClick={() => handleClinicalAction('request')}
                className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-semibold disabled:opacity-50"
              >
                Request Clinical Review
              </button>
              {(clinicalStatus === 'requested' || clinicalStatus === 'in_review') && (
                <button
                  type="button"
                  disabled={clinicalBusy}
                  data-testid="complete-clinical-review-btn"
                  onClick={() => handleClinicalAction('complete')}
                  className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold disabled:opacity-50"
                >
                  Record Clinical Sign-Off Complete
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      <div>
        <label className="block text-[11px] font-semibold text-slate-700 mb-1">
          Verification Summary Note
        </label>
        <input
          type="text"
          value={verificationNotes}
          onChange={(e) => setVerificationNotes(e.target.value)}
          placeholder="Optional verification remark recorded in audit log..."
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
        />
      </div>

      <button
        type="submit"
        disabled={saving}
        data-testid="save-verification-btn"
        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold disabled:opacity-50"
      >
        {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileCheck2 className="w-3.5 h-3.5" />}
        <span>Save Verification Progress</span>
      </button>
    </form>
  );
}
